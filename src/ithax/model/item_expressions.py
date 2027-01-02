"""Expressions on an item of a process model (spec 2 "Item expressions").

The grammar is that of system dynamics (``ithax.model.sd_expressions``), read by Ithax itself
and never with ``eval``. Here a name is an attribute of the item, ``$id`` a parameter, and
``time`` is refused, since an item has none. A condition is comparisons joined by ``and`` and
``or``, ``and`` first; the two words are no attribute's name.

``parse_item`` and ``parse_condition`` return what the text holds or a ``SyntaxProblem``
(E404), and never raise. ``expression_of`` and ``condition_of`` make a function of an item's
attributes, which raises ``NoNumber`` where the answer is no finite number. ``renamed_item``
renames a parameter inside either kind of text.

The interface ports the splitting of a condition (``ui/src/canvas/itemExpression.ts``).
"""

from __future__ import annotations

import math
import operator
import re
from collections.abc import Callable, Mapping
from types import MappingProxyType

from ithax.model.sd_expressions import (
    COMPARISONS,
    Binary,
    Call,
    Comparison,
    Expr,
    Name,
    Negate,
    Number,
    Param,
    SyntaxProblem,
    names,
    parameters,
    parse,
    renamed,
)

__all__ = [
    "CONDITION_HELP",
    "ITEM_HELP",
    "RESERVED_NAMES",
    "Condition",
    "NoNumber",
    "condition_of",
    "expression_of",
    "names_in",
    "parse_condition",
    "parse_item",
    "renamed_item",
]

#: How to write one, for a client that has not seen one: ``GET /v1/schema`` gives it with each
#: type that has such a setting.
ITEM_HELP: Mapping[str, object] = MappingProxyType(
    {
        "grammar": (
            "Text. Numbers; the item's attributes by name, 0 where it has none; parameters "
            "written $id. Operators + - * / ^ (^ binds to the right) and parentheses. A "
            "comparison stands only as the first argument of if_then_else."
        ),
        "functions": (
            "min(a, b)",
            "max(a, b)",
            "exp(a)",
            "ln(a)",
            "abs(a)",
            "if_then_else(a < b, c, d)",
        ),
        "comparisons": COMPARISONS,
        "example": "if_then_else(size > $large, 2 * size, size)",
    }
)
CONDITION_HELP: Mapping[str, object] = MappingProxyType(
    {
        "grammar": (
            "Text. One comparison between two item expressions, or several joined by 'and' and "
            "'or'; 'and' binds first, and no parentheses stand around a comparison."
        ),
        "example": "size > $large and urgent == 1",
    }
)
#: The names no attribute an expression reads can have: each means something else there.
RESERVED_NAMES = ("time", "and", "or")

#: A condition: it holds when every comparison of one of its groups does.
Condition = tuple[tuple[Comparison, ...], ...]
Attributes = Mapping[str, float]

_TIME = re.compile(r"(?<![$\w])time(?!\w)")
_JOINS = re.compile(r"(?<![$\w])(?:and|or)(?!\w)")
# A comparison is read as the first argument of a call with these around it.
_BEFORE, _AFTER = "if_then_else(", ", 1, 0)"


class NoNumber(ArithmeticError):
    """An expression has no finite answer for an item: why, in words."""


def parse_item(text: str) -> Expr | SyntaxProblem:
    """The expression ``text`` holds, or why it holds none."""
    return _timeless(text, parse(text))


def _timeless(text: str, tree: Expr | SyntaxProblem) -> Expr | SyntaxProblem:
    found = _TIME.search(text)
    if isinstance(tree, SyntaxProblem) or found is None:
        return tree
    return SyntaxProblem("'time' has no meaning for an item", found.start())


def parse_condition(text: str) -> Condition | SyntaxProblem:
    """The condition ``text`` holds, or why it holds none."""
    groups: list[tuple[Comparison, ...]] = []
    group: list[Comparison] = []
    for start, end, joined in _parts(text):
        found = _comparison(text[start:end])
        if isinstance(found, SyntaxProblem):
            return SyntaxProblem(found.message, start + found.position)
        group.append(found)
        if joined != "and":
            groups.append(tuple(group))
            group = []
    return tuple(groups)


def _parts(text: str) -> list[tuple[int, int, str]]:
    """Where each comparison of a condition starts and ends, and the word after it."""
    parts: list[tuple[int, int, str]] = []
    start = 0
    for word in _JOINS.finditer(text):
        parts.append((start, word.start(), word.group()))
        start = word.end()
    return [*parts, (start, len(text), "")]


def _comparison(text: str) -> Comparison | SyntaxProblem:
    whole = f"{_BEFORE}{text}{_AFTER}"
    tree = _timeless(whole, parse(whole))
    if isinstance(tree, SyntaxProblem):
        at = tree.position - len(_BEFORE)
        if at < len(text):
            return SyntaxProblem(tree.message, max(at, 0))
        # What follows the text was put there here, so it is not what the user wrote.
        wanted, _, _ = tree.message.partition(" but found ")
        return SyntaxProblem(f"{wanted} but found the end of the comparison", len(text))
    # The text could close the call and open another: then the tree is not the one call.
    if isinstance(tree, Call) and isinstance(tree.arguments[0], Comparison):
        return tree.arguments[0]
    return SyntaxProblem("this is not one comparison", 0)


def names_in(text: str, *, condition: bool) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The attributes and the parameters a text names, first use first; none when it does not
    parse."""
    trees: list[Expr] = []
    if not condition:
        tree = parse_item(text)
        trees = [] if isinstance(tree, SyntaxProblem) else [tree]
    else:
        found = parse_condition(text)
        groups = () if isinstance(found, SyntaxProblem) else found
        trees = [side for group in groups for each in group for side in (each.left, each.right)]
    return (
        tuple(dict.fromkeys(name for tree in trees for name in names(tree))),
        tuple(dict.fromkeys(name for tree in trees for name in parameters(tree))),
    )


def renamed_item(text: str, old: str, new: str, *, condition: bool) -> str:
    """``text`` with the parameter ``$old`` named ``$new``; one that does not parse is returned
    unchanged."""
    parsed = parse_condition(text) if condition else parse_item(text)
    if isinstance(parsed, SyntaxProblem):
        return text
    if not condition:
        return renamed(text, old, new, parameter=True)
    pieces: list[str] = []
    done = 0
    for start, end, _ in _parts(text):
        whole = renamed(f"{_BEFORE}{text[start:end]}{_AFTER}", old, new, parameter=True)
        pieces += [text[done:start], whole[len(_BEFORE) : -len(_AFTER)]]
        done = end
    return "".join(pieces)


def expression_of(tree: Expr, values: Mapping[str, float]) -> Callable[[Attributes], float]:
    """``tree`` as a function of an item's attributes, with each parameter's value."""
    if isinstance(tree, Number | Param):
        value = tree.value if isinstance(tree, Number) else values[tree.id]
        return lambda _attributes: value
    if isinstance(tree, Name):
        name = tree.id
        return lambda attributes: attributes.get(name, 0.0)
    if isinstance(tree, Negate):
        operand = expression_of(tree.operand, values)
        return lambda attributes: -operand(attributes)
    if isinstance(tree, Call):
        return _call(tree, values)
    assert isinstance(tree, Binary)  # ``parse_item`` refuses ``Time``
    return _chain(tree, values)


def _chain(tree: Binary, values: Mapping[str, float]) -> Callable[[Attributes], float]:
    """Operations one after another: a long sum is a deep tree to the left, so it is unrolled,
    and the nesting left is the text's own (``MAX_DEPTH``)."""
    steps: list[tuple[str, Callable[[Attributes], float]]] = []
    node: Expr = tree
    while isinstance(node, Binary):  # bound: the depth of a finite tree
        steps.append((node.op, expression_of(node.right, values)))
        node = node.left
    first = expression_of(node, values)
    steps.reverse()

    def value(attributes: Attributes) -> float:
        result = first(attributes)
        for op, right in steps:
            result = _checked(op, result, right(attributes))
        return result

    return value


def _call(tree: Call, values: Mapping[str, float]) -> Callable[[Attributes], float]:
    if isinstance(tree.arguments[0], Comparison):
        holds = _comparing(tree.arguments[0], values)
        _, chosen, other = tree.arguments
        assert not isinstance(chosen, Comparison) and not isinstance(other, Comparison)
        then, otherwise = expression_of(chosen, values), expression_of(other, values)
        # Only the one chosen is worked out: the other may have no answer for this item.
        return lambda attributes: (then if holds(attributes) else otherwise)(attributes)
    arguments = [
        expression_of(each, values) for each in tree.arguments if not isinstance(each, Comparison)
    ]

    return lambda attributes: _checked(tree.function, *[each(attributes) for each in arguments])


def _checked(name: str, *given: float) -> float:
    """The answer of the operation or function ``name``, which must be a finite number."""
    try:
        result = _FUNCTIONS[name](*given)
    except (ValueError, OverflowError, ZeroDivisionError):
        result = math.nan
    if isinstance(result, complex) or not math.isfinite(result):
        numbers = [f"{each:g}" for each in given]
        shown = f" {name} ".join(numbers) if name in "+-*/^" else f"{name}({', '.join(numbers)})"
        raise NoNumber(f"{shown} is not a finite number")
    return result


def _comparing(tree: Comparison, values: Mapping[str, float]) -> Callable[[Attributes], bool]:
    left, right = expression_of(tree.left, values), expression_of(tree.right, values)
    compares = _COMPARES[tree.op]
    return lambda attributes: compares(left(attributes), right(attributes))


def condition_of(condition: Condition, values: Mapping[str, float]) -> Callable[[Attributes], bool]:
    """``condition`` as a function of an item's attributes, with each parameter's value."""
    groups = [[_comparing(each, values) for each in group] for group in condition]
    return lambda attributes: any(all(each(attributes) for each in group) for group in groups)


_FUNCTIONS: Mapping[str, Callable[..., float]] = MappingProxyType(
    {
        "+": operator.add,
        "-": operator.sub,
        "*": operator.mul,
        "/": operator.truediv,
        "^": operator.pow,
        "min": min,
        "max": max,
        "exp": math.exp,
        "ln": math.log,
        "abs": abs,
    }
)
_COMPARES: Mapping[str, Callable[[float, float], bool]] = MappingProxyType(
    {
        "<": operator.lt,
        "<=": operator.le,
        ">": operator.gt,
        ">=": operator.ge,
        "==": operator.eq,
        "!=": operator.ne,
    }
)
