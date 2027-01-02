"""A process block's expressions on its items, from the engine input (spec 2 "Item
expressions"; #1168): the text and its parameters' values, read and worked out by
``ithax.model.item_expressions``."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, TypeVar

from ithax.model.item_expressions import (
    NoNumber,
    condition_of,
    expression_of,
    parse_condition,
    parse_item,
)
from ithax.model.sd_expressions import SyntaxProblem

__all__ = [
    "NoAnswer",
    "calculation_from_json",
    "condition_from_json",
    "factor_from_json",
    "multiplied",
]

Attributes = Mapping[str, float]
_Answer = TypeVar("_Answer", float, bool)


class NoAnswer(Exception):
    """An expression of ``block``, at ``place`` in its settings, has no usable answer for an
    item: ``why``, in words. The run stops with E503."""

    def __init__(self, block: str, place: tuple[str, ...], why: str) -> None:
        super().__init__(block, place, why)
        self.block, self.place, self.why = block, place, why


def calculation_from_json(
    block: str, place: tuple[str, ...], written: Mapping[str, Any]
) -> Callable[[Attributes], float]:
    tree = parse_item(written["text"])
    assert not isinstance(tree, SyntaxProblem)  # the loader refused it (E404)
    return _stopping(block, place, expression_of(tree, written["parameters"]))


def condition_from_json(
    block: str, place: tuple[str, ...], written: Mapping[str, Any]
) -> Callable[[Attributes], bool]:
    condition = parse_condition(written["text"])
    assert not isinstance(condition, SyntaxProblem)  # the loader refused it (E404)
    return _stopping(block, place, condition_of(condition, written["parameters"]))


def _stopping(
    block: str, place: tuple[str, ...], answer: Callable[[Attributes], _Answer]
) -> Callable[[Attributes], _Answer]:
    def found(attributes: Attributes) -> _Answer:
        try:
            return answer(attributes)
        except NoNumber as none:
            raise NoAnswer(block, place, str(none)) from None

    return found


def factor_from_json(
    block: str, settings: Mapping[str, Any], name: str
) -> Callable[[Attributes], float] | None:
    """What multiplies a time, which cannot be below 0; ``None`` without the setting."""
    if name not in settings:
        return None
    value = calculation_from_json(block, (name,), settings[name])

    def factor(attributes: Attributes) -> float:
        found = value(attributes)
        if found < 0.0:
            raise NoAnswer(block, (name,), f"its value is {found:g}, and no time is below 0")
        return found

    return factor


def multiplied(time: float, factor: float) -> float:
    """A drawn time times its factor: 0 with a factor of 0, also of a draw beyond the largest
    float, whose product would be no number."""
    return time * factor if factor > 0.0 else 0.0
