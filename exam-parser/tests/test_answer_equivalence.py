from backend.app.services.answer_equivalence import answers_equivalent


def test_equivalent_fraction_decimal_and_latex_forms():
    assert answers_equivalent("1/2", r"$\frac{1}{2}$")
    assert answers_equivalent("0.5", r"\frac{1}{2}")


def test_equivalent_algebraic_forms():
    assert answers_equivalent("(x+1)^2", "x^2+2*x+1")
    assert answers_equivalent("x=1", "2*x=2")


def test_multi_part_answers_are_compared_part_by_part():
    assert answers_equivalent(
        "(1) A (2) 1/2 (3) 证明见详解",
        r"（1）A （2）$\frac{1}{2}$ （3）证明见详解",
    )
    assert not answers_equivalent("(1) A (2) 1/2", "(1) B (2) 1/2")


def test_non_equivalent_answers_remain_different():
    assert not answers_equivalent("A", "B")
    assert not answers_equivalent("1/2", "2/3")
