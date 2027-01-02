"""Expressions and conditions on an item (spec 2 "Item expressions"; #1168)."""

import pytest

from ithax.model.item_expressions import (
    NoNumber,
    condition_of,
    expression_of,
    names_in,
    parse_condition,
    parse_item,
    renamed_item,
)
from ithax.model.sd_expressions import SyntaxProblem

ITEM = {"size": 12.0, "urgent": 1.0, "zero": 0.0}
VALUES = {"large": 10.0, "and": 3.0}


def value(text: str) -> float:
    tree = parse_item(text)
    assert not isinstance(tree, SyntaxProblem), tree
    return expression_of(tree, VALUES)(ITEM)


def holds(text: str) -> bool:
    condition = parse_condition(text)
    assert not isinstance(condition, SyntaxProblem), condition
    return condition_of(condition, VALUES)(ITEM)


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("size / 10", 1.2),
        ("2 + 3 * size - 8 / 4 / 2", 37.0),
        ("-size ^ 2", -144.0),
        ("2 ^ 3 ^ 2", 512.0),
        ("2 ^ -1", 0.5),
        ("$large * urgent + absent", 10.0),
        ("min(size, $large) + max(1, 2) + abs(-3) + ln(exp(2))", 17.0),
        ("if_then_else(size > $large, 2 * size, size)", 24.0),
        ("if_then_else(zero == 0, 7, size / zero)", 7.0),
        (" + ".join(["size"] * 20_000), 240_000.0),
    ],
)
def test_an_expression_has_its_value(text: str, answer: float) -> None:
    assert value(text) == pytest.approx(answer)


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("size / zero", "12 / 0 is not a finite number"),
        ("ln(zero)", r"ln\(0\) is not"),
        ("exp(size ^ 5)", r"exp\(248832\) is not"),
        ("(-size) ^ 0.5", r"-12 \^ 0.5 is not"),
        ("1e308 * size - 1e308 * size", r"1e\+308 \* 12 is not"),
    ],
)
def test_an_expression_without_a_finite_answer_says_why(text: str, why: str) -> None:
    with pytest.raises(NoNumber, match=why):
        value(text)


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("size > $large", True),
        ("size <= 11", False),
        ("size >= 12 and urgent != 1", False),
        ("size < 1 and urgent == 1 or zero == 0", True),
        ("zero == 0 or size < 1 and urgent == 0", True),
        ("size < 1 or urgent == 0", False),
        ("$and == 3", True),
        ("(size + 1) * 2 == 26", True),
    ],
)
def test_a_condition_holds_or_not(text: str, answer: bool) -> None:
    assert holds(text) is answer


@pytest.mark.parametrize(
    ("text", "position"),
    [
        ("", 0),
        ("size", 4),
        ("size > 1 and", 12),
        ("size > 1 and urgent", 19),
        ("and size > 1", 0),
        ("size > 1 or time < 3", 12),
        ("size < 1, 1, 0) + if_then_else(size < 2", 0),
        ("size < 1, 2", 0),
        ("(size < 1)", 6),
        ("size > 1 and size ? 2", 18),
    ],
)
def test_a_text_that_is_no_condition_says_where(text: str, position: int) -> None:
    found = parse_condition(text)
    assert isinstance(found, SyntaxProblem)
    assert found.position == position, found


def test_an_item_has_no_time() -> None:
    assert parse_item("size + time") == SyntaxProblem("'time' has no meaning for an item", 7)
    assert not isinstance(parse_item("size + time_left + $time"), SyntaxProblem)
    assert isinstance(parse_item("size +"), SyntaxProblem)


def test_the_names_of_a_text() -> None:
    assert names_in("size * $a + size - $b", condition=False) == (("size",), ("a", "b"))
    assert names_in("x > $a and y < x or $b == 1", condition=True) == (("x", "y"), ("a", "b"))
    assert names_in("x >", condition=True) == names_in("x +", condition=False) == ((), ())


def test_a_parameter_is_renamed_in_place() -> None:
    assert renamed_item("a * $a+$ab", "a", "long", condition=False) == "a * $long+$ab"
    text = "a > $a  and $ab<1 or $a == $a"
    assert renamed_item(text, "a", "long", condition=True) == (
        "a > $long  and $ab<1 or $long == $long"
    )
    assert renamed_item("a > $a and", "a", "b", condition=True) == "a > $a and"


@pytest.mark.parametrize("text", ["size", "size >", "size > 1 and order =="])
def test_a_comparison_that_ends_too_soon_is_said_to_end(text: str) -> None:
    found = parse_condition(text)
    assert isinstance(found, SyntaxProblem)
    assert found.message.endswith("but found the end of the comparison")
    assert found.position == len(text)


def test_an_expression_that_names_the_time_keeps_its_parameters() -> None:
    assert renamed_item("time * $x", "x", "y", condition=False) == "time * $x"
