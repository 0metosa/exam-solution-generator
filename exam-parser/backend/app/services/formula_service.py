"""Normalize and validate the formula contract used by previews and PDFs."""

from __future__ import annotations

import re


_BARE_MATH_COMMAND = re.compile(
    r"\\(?:frac|dfrac|tfrac|sqrt|sum|prod|int|lim|vec|overline|underline|"
    r"mathrm|mathbf|mathit|text|ce|begin|end)(?:\b|\{)"
)


def normalize_formula_delimiters(text: str) -> str:
    """Convert legacy delimiters to the canonical dollar form."""
    if not text:
        return ""
    normalized = text.replace("＄", "$")
    normalized = normalized.replace(r"\[", "$$").replace(r"\]", "$$")
    normalized = normalized.replace(r"\(", "$").replace(r"\)", "$")
    return normalized


def _balanced(value: str, opening: str, closing: str) -> bool:
    depth = 0
    escaped = False
    for char in value:
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
        elif char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _split_math(text: str) -> tuple[list[tuple[bool, str]], str]:
    parts: list[tuple[bool, str]] = []
    buffer: list[str] = []
    in_math = False
    delimiter = ""
    index = 0
    while index < len(text):
        if text[index] == "\\" and index + 1 < len(text):
            buffer.append(text[index:index + 2])
            index += 2
            continue
        if text[index] == "$":
            current = "$$" if text[index:index + 2] == "$$" else "$"
            if not in_math:
                parts.append((False, "".join(buffer)))
                buffer = []
                in_math, delimiter = True, current
                index += len(current)
                continue
            if current == delimiter:
                parts.append((True, "".join(buffer)))
                buffer = []
                in_math, delimiter = False, ""
                index += len(current)
                continue
        buffer.append(text[index])
        index += 1
    if in_math:
        return parts, "公式分隔符未闭合"
    parts.append((False, "".join(buffer)))
    return parts, ""


def validate_formula_text(text: str) -> tuple[bool, str]:
    normalized = normalize_formula_delimiters(text)
    parts, delimiter_error = _split_math(normalized)
    if delimiter_error:
        return False, delimiter_error
    for is_math, value in parts:
        if not is_math:
            if _BARE_MATH_COMMAND.search(value):
                return False, "LaTeX 命令缺少公式分隔符"
            continue
        if not value.strip():
            return False, "公式内容为空"
        if not _balanced(value, "{", "}"):
            return False, "公式花括号不匹配"
        if value.count(r"\left") != value.count(r"\right"):
            return False, "公式左右定界符不匹配"
        environments = re.findall(r"\\begin\{([^{}]+)\}", value)
        endings = re.findall(r"\\end\{([^{}]+)\}", value)
        if environments != endings:
            return False, "公式环境未正确闭合"
    return True, ""


def normalize_solution_fields(answer: str, analysis: str, solution: str) -> tuple[str, str, str]:
    return tuple(normalize_formula_delimiters(value) for value in (answer, analysis, solution))


def validate_solution_formulas(answer: str, analysis: str, solution: str) -> tuple[bool, str]:
    for section, value in (("答案", answer), ("分析", analysis), ("详解", solution)):
        valid, reason = validate_formula_text(value)
        if not valid:
            return False, f"{section}中的{reason}"
    return True, ""
