"""Compare answer text while tolerating harmless mathematical notation changes."""

from __future__ import annotations

import re
import unicodedata

import sympy as sp


_PART_MARKER = re.compile(r"(?:^|\s)(?:\(|（)(\d+)(?:\)|）)\s*")


def _extract_braced(text: str, start: int) -> tuple[str, int] | None:
    if start >= len(text) or text[start] != "{":
        return None
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:index], index + 1
    return None


def _replace_latex_command(text: str, command: str, arity: int) -> str:
    cursor = 0
    while True:
        position = text.find(command, cursor)
        if position < 0:
            return text
        next_pos = position + len(command)
        arguments = []
        valid = True
        for _ in range(arity):
            extracted = _extract_braced(text, next_pos)
            if not extracted:
                valid = False
                break
            value, next_pos = extracted
            arguments.append(value)
        if not valid:
            cursor = position + len(command)
            continue
        if arity == 2:
            replacement = f"(({arguments[0]})/({arguments[1]}))"
        else:
            replacement = f"sqrt({arguments[0]})"
        text = text[:position] + replacement + text[next_pos:]
        cursor = position + len(replacement)


def _math_source(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).strip()
    text = text.replace("$", "").replace("\\left", "").replace("\\right", "")
    text = text.replace("−", "-").replace("×", "*").replace("÷", "/")
    text = text.replace("\\cdot", "*").replace("\\times", "*").replace("\\div", "/")
    text = text.replace("\\pi", "pi").replace("\\%", "%")
    text = re.sub(r"\\(?:,|;|!|quad|qquad)\s*", "", text)
    text = _replace_latex_command(text, "\\frac", 2)
    text = _replace_latex_command(text, "\\dfrac", 2)
    text = _replace_latex_command(text, "\\sqrt", 1)
    text = re.sub(r"\\(?:text|mathrm|operatorname)\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\^\{([^{}]+)\}", r"^(\1)", text)
    text = re.sub(r"_\{([^{}]+)\}", r"_\1", text)
    text = text.replace("{", "(").replace("}", ")")
    text = re.sub(r"(?<=\d)\s*%", "/100", text)
    text = re.sub(r"\s+", "", text)
    return text


def _symbolic_value(value: str):
    source = _math_source(value)
    if not source or "__" in source:
        return None
    if not re.fullmatch(r"[0-9A-Za-z_+\-*/^().=<>]+", source):
        return None
    source = source.replace("^", "**")
    names = set(re.findall(r"[A-Za-z_]\w*", source))
    known = {
        "pi": sp.pi,
        "E": sp.E,
        "sqrt": sp.sqrt,
        "sin": sp.sin,
        "cos": sp.cos,
        "tan": sp.tan,
        "log": sp.log,
        "ln": sp.log,
        "exp": sp.exp,
        "abs": sp.Abs,
    }
    local_dict = {name: known.get(name, sp.Symbol(name)) for name in names}
    try:
        if source.count("=") == 1 and not any(op in source for op in (">=", "<=", "==")):
            left, right = source.split("=", 1)
            return ("equation", sp.sympify(left, locals=local_dict) - sp.sympify(right, locals=local_dict))
        return ("expression", sp.sympify(source, locals=local_dict))
    except (TypeError, ValueError, SyntaxError, sp.SympifyError):
        return None


def _normalized_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).strip().casefold()
    text = re.sub(r"[\s，,；;。.!！：:]+", "", text)
    return text


def _single_answer_equivalent(previous: str, current: str) -> bool:
    if _normalized_text(previous) == _normalized_text(current):
        return True
    old_symbolic = _symbolic_value(previous)
    new_symbolic = _symbolic_value(current)
    if not old_symbolic or not new_symbolic or old_symbolic[0] != new_symbolic[0]:
        return False
    try:
        if old_symbolic[0] == "expression":
            return sp.simplify(old_symbolic[1] - new_symbolic[1]) == 0
        old_equation = sp.expand(old_symbolic[1])
        new_equation = sp.expand(new_symbolic[1])
        if sp.simplify(old_equation - new_equation) == 0:
            return True
        if new_equation == 0:
            return old_equation == 0
        ratio = sp.simplify(old_equation / new_equation)
        return bool(ratio != 0 and not ratio.free_symbols)
    except (TypeError, ValueError, ZeroDivisionError):
        return False


def _split_parts(value: str) -> list[str]:
    matches = list(_PART_MARKER.finditer(value))
    if len(matches) < 2:
        return [value]
    parts = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(value)
        parts.append(value[match.end():end].strip())
    return parts


def answers_equivalent(previous: str, current: str) -> bool:
    """Return whether two answer strings express the same answer.

    Multi-part answers are compared part by part. Expressions that cannot be
    parsed safely fall back to normalized text comparison.
    """
    old_parts = _split_parts(previous)
    new_parts = _split_parts(current)
    if len(old_parts) != len(new_parts):
        return _single_answer_equivalent(previous, current)
    return all(
        _single_answer_equivalent(old, new)
        for old, new in zip(old_parts, new_parts)
    )
