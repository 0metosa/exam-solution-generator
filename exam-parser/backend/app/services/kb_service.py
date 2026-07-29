"""Local knowledge base search — finds similar problems from the user's answer docs."""

import json
import re
import os


_KB = None  # lazy loaded


def _load_kb():
    global _KB
    if _KB is None:
        path = os.path.join(
            os.path.dirname(__file__), "..", "..", "..", "data", "knowledge_base", "problems.json"
        )
        # Normalize
        path = os.path.normpath(path)
        if not os.path.exists(path):
            # Try relative to project root
            alt = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "data", "knowledge_base", "problems.json")
            alt = os.path.normpath(alt)
            if os.path.exists(alt):
                path = alt
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                _KB = json.load(f)
        else:
            _KB = []
    return _KB


def search_kb(problem_text: str, subject: str = "", top_k: int = 3) -> list[dict]:
    """
    Find the most similar problems in the local knowledge base.
    Uses keyword overlap + subject matching.
    """
    kb = _load_kb()
    if not kb:
        return []

    # Extract keywords from query
    q_keywords = set(re.findall(r'[\u4e00-\u9fa5]{2,}', problem_text))
    # Also extract math expressions
    q_exprs = set(re.findall(r'[fxgh]\s*\([^)]+\)\s*=\s*[^，。;]+', problem_text))

    scored = []
    for entry in kb:
        score = 0

        # Subject match
        if subject and entry.get("subject", "") == subject:
            score += 20

        # Keyword overlap
        entry_text = entry.get("problem", "")
        e_keywords = set(re.findall(r'[\u4e00-\u9fa5]{2,}', entry_text))
        overlap = len(q_keywords & e_keywords)
        score += overlap * 5

        # Expression match (most discriminative)
        e_exprs = set(re.findall(r'[fxgh]\s*\([^)]+\)\s*=\s*[^，。;]+', entry_text))
        expr_overlap = len(q_exprs & e_exprs)
        score += expr_overlap * 15

        if score > 0:
            scored.append((score, entry))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [entry for _, entry in scored[:top_k]]


def format_kb_reference(matches: list[dict]) -> str:
    """Format KB matches as reference text for the LLM prompt."""
    if not matches:
        return ""

    lines = ["【知识库匹配（标准答案参考）】"]
    for i, m in enumerate(matches, 1):
        lines.append(f"\n--- 匹配 {i} (来源: {m.get('source', '')}) ---")
        lines.append(f"题目: {m.get('problem', '')[:150]}")
        lines.append(f"答案: {m.get('answer', '')[:200]}")
        if m.get("analysis"):
            lines.append(f"分析: {m.get('analysis', '')[:150]}")
        # Include full solution for the top match
        if i == 1 and m.get("solution"):
            sol = m.get("solution", "")
            if len(sol) > 500:
                sol = sol[:500] + "..."
            lines.append(f"详解: {sol}")

    return "\n".join(lines)
