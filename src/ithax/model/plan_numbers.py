"""The numbers of a plan that a parameter or a product gives (#835; spec 2 "Mathematical
optimization in the model file", "Parameters and scenarios").

Where a plan takes a number, its file may name a parameter or write a product. The loader works
each out at the parameters' own values, so that a loaded ``IndexedProgram`` holds numbers and
tables alone, and keeps what was written in its ``varied``. ``with_values`` works them out again
for other values of the parameters, and ``scenario_program`` does so for a scenario. A product
that reads a table becomes a table of its own, over the sets of its tables, whose name starts
with ``#``, as no identifier does. Nothing here solves anything.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import Any

from ithax.model.indexed import combinations, expand
from ithax.model.model import (
    Amount,
    Expression,
    IndexedProgram,
    LinearProgram,
    Model,
    Parameter,
    ParamRef,
    Product,
    Scenario,
    Segments,
    Table,
    TableRef,
)
from ithax.strict_json import floats_exactly

__all__ = [
    "AmountTooLarge",
    "number_of",
    "parameter_values",
    "product_table",
    "scenario_declared",
    "scenario_program",
    "tables_of",
    "used_parameters",
    "with_values",
]


class AmountTooLarge(Exception):
    """A product or a parameter's value that is no number a solver can use: too large for a
    float or, when ``inexact``, a whole number a float cannot hold exactly (E197, #259). ``at``
    is the place in the file that names it, as far as it is known."""

    def __init__(self, inexact: bool, at: Segments = ()) -> None:
        super().__init__("the number is too large")
        self.inexact = inexact
        self.at = at


def _factors(amount: Amount) -> tuple[int | float | TableRef | ParamRef, ...]:
    return amount.factors if isinstance(amount, Product) else (amount,)


def tables_of(amount: Amount) -> tuple[TableRef, ...]:
    """The tables ``amount`` reads, in order."""
    return tuple(item for item in _factors(amount) if isinstance(item, TableRef))


def _expressions(program: IndexedProgram) -> Iterator[tuple[Segments, Expression]]:
    """Each expression of ``program``, with its place in the file."""
    if program.objective.expression is not None:
        yield ("objective", "expression"), program.objective.expression
    for n, item in enumerate(program.constraints):
        if item.expression is not None:
            yield ("constraints", n, "expression"), item.expression
    for n, goal in enumerate(program.trade_off.goals if program.trade_off else ()):
        if goal.expression is not None:
            yield ("trade_off", "objectives", n, "expression"), goal.expression


def _named(node: Expression) -> Iterator[str]:
    """The parameters that ``node`` and those under it name (#853)."""
    if node.kind == "number" and node.name is not None:
        yield node.name
    for item in node.args:
        yield from _named(item)


def _valued(node: Expression, values: Mapping[str, int | float]) -> Expression:
    """``node`` with each parameter it names at its value in ``values``."""
    if node.kind == "number":
        return node if node.name is None else replace(node, number=_usable(values[node.name]))
    args = tuple(_valued(item, values) for item in node.args)
    if all(new is old for new, old in zip(args, node.args, strict=True)):
        return node
    return replace(node, args=args)


def used_parameters(program: IndexedProgram) -> frozenset[str]:
    """The parameters that a number of ``program`` names."""
    in_expressions = [name for _, item in _expressions(program) for name in _named(item)]
    written = [
        *program.varied.places.values(),
        *(item for item, _ in program.varied.products.values()),
    ]
    return frozenset(
        item.parameter
        for amount in written
        for item in _factors(amount)
        if isinstance(item, ParamRef)
    ) | frozenset(in_expressions)


def parameter_values(
    parameters: Mapping[str, Parameter], chosen: Mapping[str, object] = MappingProxyType({})
) -> dict[str, int | float]:
    """Each parameter that is a plain number, at its value in ``chosen`` or else its own."""
    values = {name: chosen.get(name, item.value) for name, item in parameters.items()}
    return {name: value for name, value in values.items() if isinstance(value, int | float)}


def _times(one: int | float, other: int | float) -> int | float:
    try:
        return one * other
    except OverflowError:  # a whole number too large for the float beside it
        raise AmountTooLarge(inexact=False) from None


def _usable(number: int | float) -> int | float:
    if isinstance(number, float) and not math.isfinite(number):
        raise AmountTooLarge(inexact=False)
    if not floats_exactly(number):
        raise AmountTooLarge(inexact=True)
    return number


def _multiplied(amount: Amount, values: Mapping[str, int | float]) -> int | float:
    """The product of the factors of ``amount`` that are no table, exact in whole numbers."""
    total: int | float = 1
    for factor in _factors(amount):
        if isinstance(factor, ParamRef):
            total = _times(total, values[factor.parameter])
        elif not isinstance(factor, TableRef):
            total = _times(total, factor)
    return total


def number_of(amount: Amount, values: Mapping[str, int | float]) -> int | float:
    """The number of an ``amount`` that reads no table. ``AmountTooLarge`` for one that no
    solver can use."""
    return _usable(_multiplied(amount, values))


def product_table(
    product: Product,
    tables: Mapping[str, Table],
    sets: Mapping[str, tuple[str, ...]],
    values: Mapping[str, int | float],
) -> Table:
    """The table of a ``product`` that reads one or more of ``tables``, over all of their sets.
    The limit or the decisions that read it are over those sets too, so it has no more members
    than they."""
    read = [tables[item.table] for item in tables_of(product)]
    over = tuple(dict.fromkeys(name for table in read for name in table.over))
    factor = _multiplied(product, values)
    made: dict[tuple[str, ...], int | float] = {}
    for binding in combinations(sets, over):
        total = factor
        for table in read:
            total = _times(total, table.values[tuple(binding[name] for name in table.over)])
        made[tuple(binding.values())] = _usable(total)
    return Table(over, MappingProxyType(made))


def _placed(
    program: IndexedProgram, numbers: Mapping[Segments, int | float | Expression]
) -> IndexedProgram:
    """``program`` with each of ``numbers``, or an expression, at its place in the file."""
    tables: dict[str, dict[tuple[str, ...], int | float]] = {}
    inside: dict[Segments, dict[Any, Any]] = {}
    for at, number in numbers.items():
        if at[0] == "tables":
            name = str(at[1])
            cells = tables.setdefault(name, dict(program.tables[name].values))
            assert not isinstance(number, Expression)
            cells[tuple(str(member) for member in at[3:])] = number
        else:  # by what holds it: a variable, the 'linear' or a term of a limit, or a limit
            inside.setdefault(at[:-1], {})[at[-1]] = number

    def holder(item: Any, at: Segments) -> Any:  # noqa: ANN401 - a limit, a goal, an objective
        own = inside.get(at, {})
        linear = {**item.linear, **inside.get((*at, "linear"), {})}
        terms = tuple(
            replace(
                term,
                **{str(key): value for key, value in inside.get((*at, "terms", n), {}).items()},
            )
            for n, term in enumerate(getattr(item, "terms", ()))
        )
        more = {"terms": terms} if terms else {}
        own = {**own, **inside.get((*at, "soft"), {})}
        return replace(item, linear=MappingProxyType(linear), **more, **own)

    trade_off = program.trade_off
    return replace(
        program,
        tables=MappingProxyType(
            {
                name: replace(table, values=MappingProxyType(tables[name]))
                if name in tables
                else table
                for name, table in program.tables.items()
            }
        ),
        variables=tuple(
            replace(item, **inside.get(("variables", n), {}))
            for n, item in enumerate(program.variables)
        ),
        objective=holder(program.objective, ("objective",)),
        constraints=tuple(
            holder(item, ("constraints", n)) for n, item in enumerate(program.constraints)
        ),
        trade_off=trade_off
        and replace(
            trade_off,
            goals=tuple(
                holder(goal, ("trade_off", "objectives", n))
                for n, goal in enumerate(trade_off.goals)
            ),
        ),
    )


def with_values(program: IndexedProgram, values: Mapping[str, int | float]) -> IndexedProgram:
    """``program`` with each number its file writes as a parameter or a product worked out for
    the parameters' ``values``. ``AmountTooLarge`` at the first that no solver can use."""
    numbers: dict[Segments, int | float | Expression] = {}
    for at, amount in program.varied.places.items():
        try:
            numbers[at] = number_of(amount, values)
        except AmountTooLarge as problem:
            raise AmountTooLarge(problem.inexact, at) from None
    for at, expression in _expressions(program):
        try:
            numbers[at] = _valued(expression, values)
        except AmountTooLarge as problem:
            raise AmountTooLarge(problem.inexact, at) from None
    placed = _placed(program, numbers)
    tables = dict(placed.tables)
    for name, (product, at) in program.varied.products.items():
        try:
            tables[name] = product_table(product, tables, program.sets, values)
        except AmountTooLarge as problem:
            raise AmountTooLarge(problem.inexact, at) from None
    return replace(placed, tables=MappingProxyType(tables))


def scenario_declared(model: Model, scenario: Scenario) -> IndexedProgram:
    """A plan's program as declared, at the values of ``scenario``."""
    assert model.declared is not None
    return with_values(model.declared, parameter_values(model.parameters, scenario.set))


def scenario_program(model: Model, scenario: Scenario) -> LinearProgram:
    """A plan's program at the values of ``scenario``, written out for an engine.
    ``AmountTooLarge`` or ``CoefficientTooLarge`` when it has none, which the meaning pass
    reports (``ithax.model.validation.program``)."""
    assert model.program is not None
    return replace(expand(scenario_declared(model, scenario)), settings=model.program.settings)
