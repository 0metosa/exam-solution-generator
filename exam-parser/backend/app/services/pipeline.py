"""Core pipeline: orchestrates the full problem → solution workflow."""

import re

from backend.app.services.mineru_service import extract_text
from backend.app.services.search_service import search_web, build_search_queries
from backend.app.services.llm_service import solve_problem, analyze_diagram
from backend.app.services.latex_service import generate_latex, compile_pdf


def process_single_problem(
    image_path: str,
    subject: str = "",
    is_diagram: bool = False,
) -> dict:
    """
    Process a single problem image and return the solution.
    
    Pipeline:
    1. MinerU extracts text + formulas
    2. (If diagram) VLM analyzes the visual content
    3. Bing Search finds related content
    4. LLM generates the solution
    
    Returns:
        dict with problem_text, answer, solution, knowledge_points
    """
    # Step 1: Extract text
    extracted = extract_text(image_path)
    problem_text = extracted.get("markdown", "") or extracted.get("text", "")

    # Step 2: Analyze diagram if present
    diagram_desc = ""
    if is_diagram:
        diagram_desc = analyze_diagram(image_path)
        if diagram_desc:
            problem_text = f"{problem_text}\n\n【图形描述】\n{diagram_desc}"

    if not problem_text.strip():
        return {
            "problem_text": "（无法提取题目文字）",
            "answer": "提取失败",
            "solution": f"图片文字提取失败，请检查图片清晰度。错误：{extracted.get('error', '未知')}",
            "knowledge_points": "",
            "extraction_method": "failed",
        }

    # Step 3: Search the web
    queries = build_search_queries(problem_text, subject)
    all_results = []
    for q in queries:
        results = search_web(q)
        all_results.extend(results)
        if len(all_results) >= 5:
            break

    # Step 4: LLM generates solution
    solution = solve_problem(
        problem_text=problem_text,
        search_results=all_results[:5],
        subject=subject,
    )

    # Parse LLM output into structured parts
    answer, analysis, steps, knowledge = _parse_solution(solution)

    # Fix: extract answer from the end of 详解 to ensure consistency
    # Only override if current answer is empty or doesn't have sub-questions
    has_subquestions = bool(re.search(r'\(\d+\)', answer)) if answer else False
    if not has_subquestions:
        derived_answer = _extract_answer_from_steps(steps)
        if derived_answer:
            answer = derived_answer
    else:
        # For multi-part: always patch (3) from derivation to prevent hallucination
        # Extract the conclusion paragraph(s) from the end of 详解
        paragraphs = [p.strip() for p in steps.split('\n\n') if p.strip()]
        conclusion = '\n'.join(paragraphs[-2:])  # last 2 paragraphs
        idx3 = answer.find('(3)')
        if idx3 >= 0 and conclusion:
            answer = answer[:idx3] + '(3) ' + conclusion

    return {
        "problem_text": problem_text,
        "answer": answer,
        "analysis": analysis,
        "solution": steps,
        "knowledge_points": knowledge,
        "extraction_method": "mineru" if not is_diagram else "mineru+vlm",
        "has_formulas": extracted.get("has_formulas", False),
        "search_sources": len(all_results),
    }


def process_batch(
    image_paths: list[str],
    subject: str = "",
    title: str = "试卷解析",
) -> str:
    """
    Process a batch of problem images and generate a PDF.
    
    Args:
        image_paths: List of paths to problem images
        subject: Subject name
        title: Document title
    
    Returns:
        Path to the generated PDF file
    """
    if not image_paths:
        raise ValueError("No images provided")

    # Process all problems
    problems = []
    for i, path in enumerate(image_paths):
        # Quick heuristic: if MinerU extracts very little text, it's likely a diagram
        # We do a fast extraction first to decide
        extracted = extract_text(path)
        is_diagram = extracted.get("text_length", 0) < 20

        result = process_single_problem(
            image_path=path,
            subject=subject,
            is_diagram=is_diagram,
        )
        problems.append(result)

    # Generate LaTeX
    latex_source = generate_latex(problems, title=title, subject=subject)

    # Compile PDF
    from backend.app.config import OUTPUT_DIR
    pdf_path = compile_pdf(latex_source, OUTPUT_DIR)

    return pdf_path


def _parse_solution(solution_text: str) -> tuple[str, str, str, str]:
    """Parse LLM output into answer, analysis, steps, and knowledge points."""
    import re

    answer = ""
    analysis = ""
    steps = ""
    knowledge = ""

    # Match four sections: 【答案】→【分析】→【详解】→【知识点】
    answer_match = re.search(r'【答案】\s*(.*?)(?=【分析】|【详解】|【知识点】|$)', solution_text, re.DOTALL)
    analysis_match = re.search(r'【分析】\s*(.*?)(?=【详解】|【知识点】|$)', solution_text, re.DOTALL)
    steps_match = re.search(r'【详解】\s*(.*?)(?=【知识点】|$)', solution_text, re.DOTALL)
    knowledge_match = re.search(r'【知识点】\s*(.*?)$', solution_text, re.DOTALL)

    if answer_match:
        answer = answer_match.group(1).strip()
    if analysis_match:
        analysis = analysis_match.group(1).strip()
    if steps_match:
        steps = steps_match.group(1).strip()
    if knowledge_match:
        knowledge = knowledge_match.group(1).strip()

    # Backward compat: if old format with 【解析】
    if not steps:
        steps_match = re.search(r'【解析】\s*(.*?)(?=【知识点】|$)', solution_text, re.DOTALL)
        if steps_match:
            steps = steps_match.group(1).strip()

    # If parsing failed, return raw text as steps
    if not answer and not steps:
        steps = solution_text.strip()

    return answer, analysis, steps, knowledge


def _extract_answer_from_steps(steps_text: str) -> str:
    """Extract final answer from the end of the 详解 section.
    
    This ensures the 【答案】section always matches the derivation.
    Looks for patterns like '故...', '因此...', '值域为...' near the end.
    """
    import re
    if not steps_text:
        return ""

    # Get the last few paragraphs as they typically contain the conclusion
    paragraphs = [p.strip() for p in steps_text.split("\n\n") if p.strip()]
    if not paragraphs:
        return ""

    # Take last 3 paragraphs and look for conclusion patterns
    tail = "\n".join(paragraphs[-3:])

    patterns = [
        r'(?:故|因此|所以|综上|综上所述|即)[^。]*?值域为\s*(.+?)(?:。|$)',
        r'值域为\s*(.+?)(?:。|$)',
        r'答案为\s*(.+?)(?:。|$)',
    ]

    for pat in patterns:
        match = re.search(pat, tail)
        if match:
            result = match.group(1).strip()
            # Clean up: if it's too long (>200 chars), it's probably not just the answer
            if len(result) < 200:
                return result
            return result[:200] + "..."

    # Fallback: return last non-empty line
    return paragraphs[-1]
