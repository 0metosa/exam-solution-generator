from backend.app.services.formula_service import (
    normalize_formula_delimiters,
    validate_formula_text,
    validate_solution_formulas,
)


def test_normalizes_legacy_delimiters():
    assert normalize_formula_delimiters(r"\(x^2\) and \[y^2\]") == "$x^2$ and $$y^2$$"
    assert normalize_formula_delimiters("＄x＄") == "$x$"


def test_keeps_canonical_delimiters():
    value = "A $x^2$ and $$y^2$$"
    assert normalize_formula_delimiters(value) == value


def test_rejects_unclosed_formula_and_unbalanced_braces():
    assert validate_formula_text("value $x") == (False, "公式分隔符未闭合")
    valid, reason = validate_formula_text(r"$\frac{1}{2$")
    assert not valid
    assert reason == "公式花括号不匹配"


def test_rejects_bare_latex_command():
    valid, reason = validate_formula_text(r"速度为 \frac{1}{2}")
    assert not valid
    assert reason == "LaTeX 命令缺少公式分隔符"


def test_accepts_chemistry_formula():
    assert validate_formula_text(r"反应为 $\ce{H2O}$")[0]


def test_solution_sections_report_section_name():
    valid, reason = validate_solution_formulas("A", r"推导 $x", "ok")
    assert not valid
    assert reason.startswith("分析中的")
