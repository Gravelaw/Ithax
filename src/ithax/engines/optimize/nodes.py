"""A formula as JSON nodes, as an engine's input file and the SCIP driver have it
(#348, #1160)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ithax.model.model import Expression, JsonValue

__all__ = ["expression_of", "node_of"]


def node_of(expression: Expression) -> JsonValue:
    """``expression`` as the driver's JSON node."""
    if expression.kind == "number":
        return float(expression.number or 0)
    if expression.kind == "variable":
        return {"variable": expression.name}
    if len(expression.args) == 1 and expression.kind not in ("sum", "product"):
        return {expression.kind: node_of(expression.args[0])}
    return {expression.kind: [node_of(arg) for arg in expression.args]}


def expression_of(node: Mapping[str, Any] | float) -> Expression:
    """The expression that ``node_of`` wrote as ``node``."""
    if isinstance(node, int | float):
        return Expression("number", number=node)
    ((kind, value),) = node.items()
    if kind == "variable":
        return Expression("variable", name=value)
    args = value if isinstance(value, list) else [value]
    return Expression(kind, tuple(expression_of(item) for item in args))
