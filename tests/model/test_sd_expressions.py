"""System dynamics expressions (spec 5 "System dynamics", Expressions; #438)."""

import inspect
import os
import sys
import tracemalloc
from collections.abc import Callable

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ithax.model.sd_expressions import (
    FUNCTIONS,
    HELP,
    MAX_DEPTH,
    RESERVED,
    Binary,
    Call,
    Comparison,
    Name,
    Negate,
    Number,
    Param,
    SyntaxProblem,
    Time,
    find_loop,
    names,
    parameters,
    parse,
    render,
)


def tree(text: str) -> object:
    parsed = parse(text)
    assert not isinstance(parsed, SyntaxProblem), parsed
    return parsed


def test_the_help_names_every_function_and_its_example_parses() -> None:
    """What ``get_schema`` tells a client that has not written an expression (#807)."""
    functions = HELP["functions"]
    assert isinstance(functions, tuple)
    assert [text.split("(")[0] for text in functions] == list(FUNCTIONS)
    for text in (*functions, str(HELP["example"])):
        assert not isinstance(parse(text), SyntaxProblem), text


def test_operands() -> None:
    assert tree("2.5e-1") == Number(0.25)
    assert tree("infected") == Name("infected")
    assert tree("$beta") == Param("beta")
    assert tree("time") == Time()


def test_precedence_loosest_first() -> None:
    a, b, c = Name("a"), Name("b"), Name("c")
    assert tree("a + b * c") == Binary("+", a, Binary("*", b, c))
    assert tree("a - b - c") == Binary("-", Binary("-", a, b), c)
    assert tree("a / b * c") == Binary("*", Binary("/", a, b), c)
    assert tree("(a + b) * c") == Binary("*", Binary("+", a, b), c)


def test_unary_minus_is_looser_than_power_which_binds_to_the_right() -> None:
    a, b, c = Name("a"), Name("b"), Name("c")
    assert tree("-a ^ b") == Negate(Binary("^", a, b))
    assert tree("a ^ b ^ c") == Binary("^", a, Binary("^", b, c))
    assert tree("a ^ -b") == Binary("^", a, Negate(b))
    assert tree("-a * b") == Binary("*", Negate(a), b)


def test_functions_and_the_one_comparison() -> None:
    assert tree("min(a, 1)") == Call("min", (Name("a"), Number(1.0)))
    assert tree("ln(exp(a))") == Call("ln", (Call("exp", (Name("a"),)),))
    assert tree("if_then_else(time >= 10, a, 0)") == Call(
        "if_then_else", (Comparison(">=", Time(), Number(10.0)), Name("a"), Number(0.0))
    )


@pytest.mark.parametrize(
    ("text", "position", "fragment"),
    [
        ("", 0, "the end of the text"),
        ("a +", 3, "the end of the text"),
        ("a b", 2, "'b' does not continue"),
        ("1.", 1, "'.'"),
        ("01", 1, "'1' does not continue"),
        ("+1", 0, "found '+'"),
        ("(a", 2, "expected ')'"),
        ("a < b", 2, "'<' does not continue"),
        ("min(a)", 0, "takes 2 arguments, not 1"),
        ("abs(a, b)", 0, "takes 1 arguments, not 2"),
        ("sqrt(a)", 0, "'sqrt' is not a function"),
        ("if_then_else(a, b, c)", 14, "expected a comparison"),
        ("Infected", 0, "'I' cannot start"),
        ("a # b", 2, "'#' cannot start"),
        ("1e400", 0, "too large"),
        ("$", 0, "'$' cannot start"),
    ],
)
def test_syntax_problems_name_the_place(text: str, position: int, fragment: str) -> None:
    problem = parse(text)
    assert isinstance(problem, SyntaxProblem)
    assert problem.position == position
    assert fragment in problem.message


def test_nesting_is_bounded() -> None:
    assert not isinstance(parse("(" * MAX_DEPTH + "a" + ")" * MAX_DEPTH), SyntaxProblem)
    deep = parse("(" * (MAX_DEPTH + 1) + "a" + ")" * (MAX_DEPTH + 1))
    assert isinstance(deep, SyntaxProblem)
    assert f"deeper than {MAX_DEPTH}" in deep.message
    assert isinstance(parse("-" * 10_000 + "a"), SyntaxProblem)
    assert isinstance(parse("a^" * 10_000 + "a"), SyntaxProblem)


def test_a_long_flat_sum_parses() -> None:
    assert not isinstance(parse(" + ".join(["a"] * 10_000)), SyntaxProblem)


def test_names_and_parameters_in_first_use_order() -> None:
    expression = tree("b * $k + a - b * if_then_else(c > $j, $k, time)")
    assert isinstance(expression, Binary)
    assert names(expression) == ("b", "a", "c")
    assert parameters(expression) == ("k", "j")


def test_reserved_words() -> None:
    assert RESERVED == ("time", "min", "max", "exp", "ln", "abs", "if_then_else")


def test_find_loop() -> None:
    assert find_loop({"a": ["b"], "b": ["c"], "c": []}) is None
    assert find_loop({"a": ["b"], "b": ["c"], "c": ["a"]}) == ("a", "b", "c", "a")
    assert find_loop({"a": ["a"]}) == ("a", "a")
    assert find_loop({"x": ["a"], "a": ["b"], "b": ["a"]}) == ("a", "b", "a")
    assert find_loop({"a": ["stock", "b"], "b": []}) is None  # a stock breaks a loop
    assert find_loop({"a": ["b", "c"], "b": ["d"], "c": ["d"], "d": []}) is None


def test_render_writes_xmile() -> None:
    expression = tree("-a ^ 2 / $k + if_then_else(time != 3, min(a, b), ln(abs(b)))")
    assert isinstance(expression, Binary)
    text = render(expression, lambda id_: f"c_{id_}", {"k": 4.0}.__getitem__)
    assert text == (
        "((-(c_a ^ 2.0)) / (4.0)) + (IF (TIME <> 3.0) THEN MIN(c_a, c_b) ELSE LN(ABS(c_b)))"
    )


@pytest.mark.parametrize(
    ("text", "xmile"),
    [
        ("a - b - c", "a - b - c"),
        ("a - (b - c)", "a - (b - c)"),
        ("a / b * c", "a / b * c"),
        ("a / (b * c)", "a / (b * c)"),
        ("a * b + c", "(a * b) + c"),
        ("a + b * c", "a + (b * c)"),
        ("a ^ b ^ c", "a ^ (b ^ c)"),
        ("(a ^ b) ^ c", "(a ^ b) ^ c"),
        ("-(a + b)", "(-(a + b))"),
        ("if_then_else(a + 1 > b, a + b, -a)", "(IF ((a + 1.0) > b) THEN (a + b) ELSE (-a))"),
    ],
)
def test_render_keeps_the_tree_s_grouping(text: str, xmile: str) -> None:
    """Only a chain's left operand goes unparenthesised; every other operation is grouped,
    so XMILE's precedence never decides."""
    expression = tree(text)
    assert isinstance(expression, Binary | Negate | Call)
    assert render(expression, str, float) == xmile


def test_render_uses_memory_in_proportion_to_its_text() -> None:
    """Review of PR #458: keeping each subtree's text made a 10,000-term sum take about
    190 MiB for 40 KB of output."""
    expression = tree(" + ".join(["a"] * 10_000))
    assert isinstance(expression, Binary)
    tracemalloc.start()
    try:
        render(expression, str, float)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 8 * 1024 * 1024


def test_render_writes_a_long_sum_flat_without_recursion() -> None:
    """Review of PR #458: a valid 10,000-term sum is a deep tree, which a recursive render
    could not walk."""
    expression = tree(" + ".join(["a"] * 10_000))
    assert isinstance(expression, Binary)
    assert render(expression, str, float) == " + ".join(["a"] * 10_000)


@given(st.text(alphabet="ab$_()+-*/^,<>=! 0123456789.eE\tmintfhlsxp", max_size=60))
def test_parse_never_raises(text: str) -> None:
    parsed = parse(text)
    if isinstance(parsed, SyntaxProblem):
        assert 0 <= parsed.position <= len(text)
        assert parsed.message


@given(st.text(max_size=40))
def test_parse_never_raises_on_any_text(text: str) -> None:
    parse(text)


@pytest.mark.parametrize("op", ["+", "-", "*", "/"])
def test_every_walker_takes_a_long_flat_expression(op: str) -> None:
    """The class of the reviews of PR #458: a valid expression of many terms is a deep tree,
    and each function that walks a tree must neither recurse nor keep a copy per level."""
    text = f" {op} ".join(f"a{index % 7} * $p{index % 3}" for index in range(10_000))
    expression = tree(text)
    assert isinstance(expression, Binary)
    tracemalloc.start()
    try:
        assert names(expression) == tuple(f"a{index}" for index in range(7))
        assert parameters(expression) == ("p0", "p1", "p2")
        written = render(expression, str, lambda _: 2.0)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert len(written) < 300_000
    assert peak < 16 * 1024 * 1024


#: Frames the parser may use above its caller for the deepest text the test parses, the
#: refused one at ``MAX_DEPTH + 1``. At ``MAX_DEPTH`` 32 the deepest kind, ``if_then_else``
#: nested in its condition, needs about 235 (nested calls 201 accepted, 204 refused); at 64
#: it needed about 460, which under mutmut's trampolines passed Python's limit (#494). 250
#: leaves about 15 frames of margin: ``MAX_DEPTH`` 34 still passes, and 35 or more fails
#: here, not only in the weekly mutation run.
STACK_BUDGET = 250


@pytest.mark.skipif(
    "MUTANT_UNDER_TEST" in os.environ,
    reason="mutmut puts frames of its own between the parser's (#675)",
)
@pytest.mark.parametrize(
    "nest",
    [
        lambda depth: "(" * depth + "a" + ")" * depth,
        lambda depth: "abs(" * depth + "a" + ")" * depth,
        lambda depth: "max(1, " * depth + "a" + ")" * depth,
        lambda depth: "-" * depth + "a",
        lambda depth: "a^" * depth + "a",
        lambda depth: "if_then_else(" * depth + "a" + " > 0, 1, 0)" * depth,
    ],
    ids=["parentheses", "calls", "two-argument calls", "minus", "powers", "conditions"],
)
def test_the_parser_stays_within_its_stack_budget(nest: Callable[[int], str]) -> None:
    """#494: the limit is set from the current depth, not as an absolute number, so pytest,
    xdist and coverage, which change the caller's depth, change nothing here."""
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(len(inspect.stack(0)) + STACK_BUDGET)
    try:
        accepted = parse(nest(MAX_DEPTH))
        refused = parse(nest(MAX_DEPTH + 1))
    finally:
        sys.setrecursionlimit(limit)
    assert not isinstance(accepted, SyntaxProblem)
    assert isinstance(refused, SyntaxProblem)
