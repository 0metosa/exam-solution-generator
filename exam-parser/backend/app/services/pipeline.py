"""Core pipeline: orchestrates the full problem → solution workflow."""

import re

from backend.app.services.mineru_service import extract_text
from backend.app.services.llm_service import solve_problem, repair_solution_format, is_hard_problem
from backend.app.services.latex_service import generate_latex, compile_pdf
from backend.app.services.kb_service import search_kb, format_kb_reference
from backend.app.services.cache_service import cache_get, cache_put
from backend.app.services.answer_equivalence import answers_equivalent
from backend.app.services.formula_service import (
    normalize_formula_delimiters,
    normalize_solution_fields,
    validate_formula_text,
    validate_solution_formulas,
)
from backend.app.services.reliability import StageError, StageFailure, failed_problem


CORRECTION_MODES = {"initial", "reidentify", "resolve", "rewrite", "specified_answer"}


def _normalized_visible_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _analyze_graph(image_path: str, subject: str = "") -> str:
    """Extract graph/geometry information from the problem image.

    Returns empty string if no graph is detected or analysis fails.
    """
    import base64
    from backend.app.config import VLM_API_KEY, VLM_BASE_URL, VLM_MODEL

    if not VLM_API_KEY:
        return ""

    try:
        with open(image_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode()

        from openai import OpenAI
        client = OpenAI(api_key=VLM_API_KEY, base_url=VLM_BASE_URL or None)

        prompt = (
            "请检查这张图片中是否包含以下图形元素。如果没有，只回复'无图形'。\n"
            "如果包含，请精确提取图形中的所有信息：\n\n"
            "1. 函数图像：开口方向、顶点坐标、与坐标轴的交点、对称轴、渐近线\n"
            "2. 几何图形：边长、角度、坐标、辅助线标注\n"
            "3. 数据图表：坐标轴标签、数据点数值、趋势\n"
            "4. 所有标注的数字和符号必须原样保留\n\n"
            "仅输出图形信息，不要解题。"
        )

        response = client.chat.completions.create(
            model=VLM_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                ],
            }],
            max_tokens=1024,
            temperature=0.0,
        )
        text = response.choices[0].message.content.strip()
        if text and "无图形" not in text:
            return text
        return ""
    except Exception:
        return ""


def process_single_problem(
    image_path: str,
    subject: str = "",
    is_diagram: bool = False,
    bypass_cache: bool = False,
    progress_callback=None,
    correction_mode: str = "initial",
    previous_result: dict | None = None,
    specified_answer: str = "",
    correction_note: str = "",
) -> dict:
    """
    Process a single problem image and return the solution.
    
    Pipeline:
    1. MinerU extracts text + formulas
    2. (If diagram) VLM analyzes the visual content
    3. Local knowledge base finds verified references
    4. LLM generates the solution
    
    Returns:
        Structured success or failure result for one problem.
    """
    if correction_mode not in CORRECTION_MODES:
        raise ValueError(f"Unsupported correction mode: {correction_mode}")
    mode = "reidentify" if bypass_cache and correction_mode == "initial" else correction_mode
    previous = previous_result or {}

    def report(stage: str, message: str) -> None:
        if progress_callback:
            progress_callback(stage, message)

    # Step 0: Regeneration explicitly bypasses the previous result cache.
    if mode == "initial" and not bypass_cache:
        cached = cache_get(image_path)
        if cached:
            cached["status"] = "success"
            cached["cached"] = True
            cached.pop("knowledge_points", None)
            report("cached", "已从缓存载入")
            return cached

    # Step 1: Re-identification reads the image again; the other correction
    # modes deliberately reuse the accepted problem text.
    extracted = {}
    graph_desc = ""
    if mode in ("initial", "reidentify"):
        report("extracting", "正在重新读取题目" if mode == "reidentify" else "正在读取题目")
        if mode == "reidentify" and correction_note.strip():
            extracted = extract_text(image_path, correction_note=correction_note)
        else:
            extracted = extract_text(image_path)
        problem_text = extracted.get("markdown", "") or extracted.get("text", "")
        graph_desc = extracted.get("graph_desc", "")
        if graph_desc:
            problem_text = f"{problem_text}\n\n【图形信息】\n{graph_desc}"
    else:
        problem_text = previous.get("problem_text", "")
        report("preparing", {
            "resolve": "正在使用已有题目",
            "rewrite": "正在保留当前答案",
            "specified_answer": "正在采用指定答案",
        }[mode])

    if not problem_text.strip():
        return failed_problem(
            StageError(
                stage="extraction",
                code="problem_text_unavailable",
                user_message="无法提取题目内容，请检查图片清晰度后重试。",
                retryable=bool(extracted.get("retryable", False)),
                detail=extracted.get("error", "题目内容为空"),
            ),
            problem_text="（无法提取题目内容）",
            image_path=image_path,
        )

    fixed_answer = ""
    if mode == "rewrite":
        fixed_answer = previous.get("answer", "").strip()
    elif mode == "specified_answer":
        fixed_answer = specified_answer.strip()
    fixed_answer = normalize_formula_delimiters(fixed_answer)
    if mode in ("rewrite", "specified_answer") and not fixed_answer:
        return failed_problem(
            StageError(
                stage="validation",
                code="fixed_answer_required",
                user_message="缺少可用答案，无法生成分析和详解。",
                retryable=False,
            ),
            problem_text=problem_text,
            image_path=image_path,
        )
    if fixed_answer:
        fixed_valid, fixed_reason = validate_formula_text(fixed_answer)
        if not fixed_valid:
            return failed_problem(
                StageError(
                    stage="validation",
                    code="fixed_answer_formula_invalid",
                    user_message=f"指定答案公式格式无效：{fixed_reason}",
                    retryable=False,
                ),
                problem_text=problem_text,
                image_path=image_path,
            )

    # Step 3: Use only the local knowledge base (user-verified answers).
    report("searching", "正在查询本地参考资料")
    try:
        kb_matches = search_kb(problem_text, subject)
        kb_reference = format_kb_reference(kb_matches)
    except Exception:
        kb_matches = []
        kb_reference = ""

    # Step 4: LLM generates solution (auto-upgrade to reasoner for hard problems).
    # Web search is deliberately excluded: evaluation showed that noisy public
    # results reduced answer accuracy.
    use_reasoner = mode == "resolve" or is_hard_problem(problem_text, subject)
    solving_message = {
        "initial": "正在生成解析",
        "reidentify": "正在完整解题",
        "resolve": "正在重新解题",
        "rewrite": "正在生成分析与详解",
        "specified_answer": "正在按指定答案生成解析",
    }[mode]
    formula_error = ""
    answer = analysis = steps = ""
    for formula_attempt in range(2):
        if formula_attempt == 0:
            report("solving", solving_message)
            attempt_note = correction_note
        else:
            report("formula_retry", "检测到公式格式异常，正在自动重新生成")
            attempt_note = "\n".join(
                part for part in (
                    correction_note.strip(),
                    "上一次输出的公式格式无效。请重新独立生成完整解析，确保所有公式都使用成对的 $...$ 或 $$...$$，LaTeX 命令必须位于公式分隔符内。",
                ) if part
            )

        try:
            solution = solve_problem(
                problem_text=problem_text,
                kb_reference=kb_reference,
                subject=subject,
                use_reasoner=use_reasoner,
                correction_mode=mode,
                fixed_answer=fixed_answer,
                rejected_answer=previous.get("answer", "") if mode == "resolve" else "",
                correction_note=attempt_note,
            )
        except StageFailure as exc:
            return failed_problem(exc.error, problem_text=problem_text, image_path=image_path)
        except Exception as exc:
            return failed_problem(
                StageError(
                    stage="solving",
                    code="unexpected_solver_failure",
                    user_message="答案生成失败，请重新生成此题。",
                    retryable=False,
                    detail=str(exc),
                ),
                problem_text=problem_text,
                image_path=image_path,
            )

        # Parse and validate the three-section output contract.
        solution = normalize_formula_delimiters(solution)
        report("validating", "正在校验解析与公式格式")
        parsed = _parse_solution(solution)
        if not _is_valid_solution(solution, parsed):
            try:
                report("repairing", "正在修复解析格式")
                repaired = repair_solution_format(
                    problem_text=problem_text,
                    invalid_output=solution,
                    subject=subject,
                    use_reasoner=use_reasoner,
                    fixed_answer=fixed_answer,
                )
                solution = normalize_formula_delimiters(repaired)
                parsed = _parse_solution(solution)
            except StageFailure as exc:
                return failed_problem(exc.error, problem_text=problem_text, image_path=image_path)
            except Exception as exc:
                return failed_problem(
                    StageError(
                        stage="validation",
                        code="format_repair_failed",
                        user_message="解析格式修复失败，请重新生成此题。",
                        retryable=False,
                        detail=str(exc),
                    ),
                    problem_text=problem_text,
                    image_path=image_path,
                )

        if not _is_valid_solution(solution, parsed):
            return failed_problem(
                StageError(
                    stage="validation",
                    code="invalid_solution_contract",
                    user_message="模型未返回完整的答案、分析和详解，请重新生成此题。",
                    retryable=False,
                    detail="Required solution sections are missing or contain failure placeholders.",
                ),
                problem_text=problem_text,
                image_path=image_path,
            )

        answer, analysis, steps = normalize_solution_fields(*parsed)
        if fixed_answer:
            answer = fixed_answer
        formulas_valid, formula_error = validate_solution_formulas(answer, analysis, steps)
        if formulas_valid:
            break
    else:
        return failed_problem(
            StageError(
                stage="validation",
                code="invalid_formula_contract",
                user_message="公式格式校验失败，请重新生成此题。",
                retryable=True,
                detail=formula_error,
            ),
            problem_text=problem_text,
            image_path=image_path,
        )

    old_answer = previous.get("answer", "")
    old_analysis = previous.get("analysis", "")
    old_solution = previous.get("solution", "")
    same_analysis = _normalized_visible_text(analysis) == _normalized_visible_text(old_analysis)
    same_solution = _normalized_visible_text(steps) == _normalized_visible_text(old_solution)
    if mode == "resolve" and old_answer and answers_equivalent(old_answer, answer):
        return failed_problem(
            StageError(
                stage="validation",
                code="answer_unchanged",
                user_message="未能得到不同答案，请使用指定答案",
                retryable=False,
            ),
            problem_text=problem_text,
            image_path=image_path,
        )
    if mode == "rewrite" and same_analysis and same_solution:
        return failed_problem(
            StageError(
                stage="validation",
                code="explanation_unchanged",
                user_message="未能生成不同解析，请稍后重试",
                retryable=True,
            ),
            problem_text=problem_text,
            image_path=image_path,
        )
    if (
        mode == "specified_answer"
        and old_answer
        and answers_equivalent(old_answer, answer)
        and same_analysis
        and same_solution
    ):
        return failed_problem(
            StageError(
                stage="validation",
                code="specified_result_unchanged",
                user_message="未能生成不同解析，请稍后重试",
                retryable=True,
            ),
            problem_text=problem_text,
            image_path=image_path,
        )

    detected_diagram = (
        previous.get("is_diagram", False)
        if mode not in ("initial", "reidentify")
        else is_diagram or bool(graph_desc) or extracted.get("text_length", 0) < 20
    )

    result = {
        "status": "success",
        "cached": False,
        "problem_text": problem_text,
        "image_path": image_path,
        "answer": answer,
        "analysis": analysis,
        "solution": steps,
        "extraction_method": "vlm" if not detected_diagram else "vlm+diagram",
        "is_diagram": detected_diagram,
        "has_formulas": extracted.get("has_formulas", False),
        "kb_matches": len(kb_matches),
        "correction_mode": mode,
    }

    # Cache the result for future instant recall
    cache_put(image_path, result, subject)
    report("completed", {
        "initial": "处理成功",
        "reidentify": "重新识题完成",
        "resolve": "重新解题成功",
        "rewrite": "解析已重写",
        "specified_answer": "已采用指定答案并生成解析",
    }[mode])
    return result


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


def _parse_solution(solution_text: str) -> tuple[str, str, str]:
    """Parse LLM output into the required answer, analysis, and solution fields."""
    import re

    answer = ""
    analysis = ""
    steps = ""
    answer_match = re.search(r'【答案】\s*(.*?)(?=【分析】|【详解】|$)', solution_text, re.DOTALL)
    analysis_match = re.search(r'【分析】\s*(.*?)(?=【详解】|$)', solution_text, re.DOTALL)
    steps_match = re.search(r'【详解】\s*(.*?)$', solution_text, re.DOTALL)

    if answer_match:
        answer = answer_match.group(1).strip()
    if analysis_match:
        analysis = analysis_match.group(1).strip()
    if steps_match:
        steps = steps_match.group(1).strip()
    return answer, analysis, steps


def _is_valid_solution(solution_text: str, parsed: tuple[str, str, str]) -> bool:
    """Validate that the model returned the complete three-section contract."""
    answer, analysis, steps = parsed
    if not answer or not analysis or not steps:
        return False
    forbidden = ("生成失败", "请稍后重试", "无法生成", "调用失败", "【知识点】")
    return not any(marker in solution_text for marker in forbidden)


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
