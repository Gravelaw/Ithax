"""Reading a plan's nonlinear ``expression`` (spec 1 "Nonlinear expressions"; #348), which may
read tables, parameters and indexed variables, and sum over sets (format 0.23; #853)."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ithax.model.issues import quoted
from ithax.model.loading._common import OBJECTIVE, Segments, _Index, _missing_hint, _show
from ithax.model.loading.planning import idle_outside, read_lags, read_where
from ithax.model.model import FUNCTIONS, Expression, TableRef
from ithax.model.plan_numbers import parameter_values
from ithax.strict_json import is_number

if TYPE_CHECKING:
    from ithax.model.loading.building import _Builder

__all__ = ["MAX_PARTS", "read_expression"]

#: The most numbers, variables and operations one formula may come to once its sums are written
#: out, in all the limits that a ``for`` makes of it: a line may sum over several sets at once,
#: and the work and the memory grow with their product.
MAX_PARTS = 500_000

#: Each node with a list of arguments, and whether a count of them fits (#348).
_LAGGED = {"variable", "index", "outside"}
_ARITY: dict[str, Callable[[int], bool]] = {
    "sum": lambda count: count >= 1,
    "product": lambda count: count >= 1,
    "divide": lambda count: count == 2,
    "power": lambda count: count == 2,
}


def read_expression(
    builder: _Builder,
    holder: Mapping[str, Any],
    owner: str,
    at: Segments,
    bound: tuple[str, ...] | None,
    index: _Index,
) -> Expression | None:
    """The ``expression`` of the objective or of a constraint whose ``for`` is ``bound`` (``None``
    when that has issues, so nothing is checked against it); ``None`` when there is none or it
    has issues, which the caller counts."""
    if "expression" not in holder:
        return None
    place = (*at, "expression")
    found = _Reader(builder, owner, index).node(holder["expression"], place, bound)
    if found is None or bound is None or "sum_over" not in _kinds(found):
        return found
    parts = math.prod(len(index.sets[name]) for name in bound) * _parts(found, index.sets)
    if parts <= MAX_PARTS:
        return found
    builder.issue(
        "E178",
        place,
        f"The 'expression' of {owner} comes to {parts:,} numbers, variables and operations once "
        f"its sums are written out, more than the {MAX_PARTS:,} that a formula may have.",
        "Sum over fewer sets at once, or over sets with fewer members.",
    )
    return None


def _kinds(node: Expression) -> set[str]:
    return {node.kind}.union(*map(_kinds, node.args))


def _parts(node: Expression, sets: Mapping[str, tuple[str, ...]]) -> int:
    """How many nodes ``node`` has once its sums are written out."""
    times = math.prod(len(sets[name]) for name in node.sets or ()) if node.kind == "sum_over" else 1
    return 1 + times * sum(_parts(item, sets) for item in node.args)


def _is_place(item: object) -> bool:
    """Whether ``item`` can fill a place of an ``index``: a set, or one with a lag (#1158)."""
    return isinstance(item, str) or (
        isinstance(item, dict) and set(item) == {"set", "lag"} and isinstance(item["set"], str)
    )


class _Reader:
    """Reads the nodes of one expression. The JSON nesting limit (64 levels) bounds it."""

    def __init__(self, builder: _Builder, owner: str, index: _Index) -> None:
        self.builder, self.owner, self.index = builder, owner, index
        self.where = f"the 'expression' of {owner}"
        self.start = f"The 'expression' of {owner}"

    def node(self, raw: object, at: Segments, bound: tuple[str, ...] | None) -> Expression | None:
        """One node and those under it, where the sets ``bound`` have a member each: E520 for one
        of no known form, E123 or E197 for a number."""
        if is_number(raw):
            number = self.builder.exact_number(raw, self.where, at)
            return None if number is None else Expression("number", number=number)
        if isinstance(raw, dict) and {"variable", "index"} <= set(raw) <= _LAGGED:
            return self.variable(raw["variable"], raw["index"], at, bound, raw.get("outside"))
        if isinstance(raw, dict) and len(raw) == 1:
            ((kind, value),) = raw.items()
            if kind == "variable" and isinstance(value, str):
                return self.variable(value, None, at, bound)
            if kind in ("$param", "$table") and isinstance(value, str):
                return self.constant(kind, value, at, bound)
            if kind == "sum_over":
                return self.sum_over(value, (*at, kind), bound)
            if kind in FUNCTIONS:
                child = self.node(value, (*at, kind), bound)
                return None if child is None else Expression(kind, (child,))
            fits = _ARITY.get(kind)
            if fits is not None and isinstance(value, list) and fits(len(value)):
                return self.operation(kind, value, (*at, kind), bound)
        place = (*at, "variable") if isinstance(raw, dict) and set(raw) == {"variable"} else at
        self.unknown(raw, place)
        return None

    def unknown(self, raw: object, at: Segments) -> None:
        self.builder.issue(
            "E520",
            at,
            f"In {self.where}, {_show(raw)} is not an expression node.",
            'Write a number, {"variable": "<id>"}, {"$param": "<id>"}, {"$table": "<id>"}, '
            '{"sum": [...]}, {"product": [...]}, {"divide": [a, b]}, {"power": [a, <number>]}, '
            '{"sum_over": {"sets": [...], "of": a}}, or one of '
            f"{', '.join(FUNCTIONS)} with one expression.",
        )

    def operation(
        self, kind: str, value: Sequence[object], at: Segments, bound: tuple[str, ...] | None
    ) -> Expression | None:
        """A ``sum``, ``product``, ``divide`` or ``power`` node whose argument count fits."""
        args = [self.node(item, (*at, place), bound) for place, item in enumerate(value)]
        found = [item for item in args if item is not None]
        if kind == "power" and args[1] is not None and args[1].kind not in ("number", "table"):
            self.builder.issue(
                "E520",
                (*at, 1),
                f"In {self.where}, the exponent {_show(value[1])} is not a number.",
                'Write the exponent as a plain number, as in {"power": [x, 2]}, or as a '
                "parameter or a table.",
            )
            return None
        return Expression(kind, tuple(found)) if len(found) == len(args) else None

    def constant(
        self, kind: str, name: str, at: Segments, bound: tuple[str, ...] | None
    ) -> Expression | None:
        """A parameter, at its own value (E150 or E152), or a table (E176; E178 for one over a
        set that has no member here)."""
        if kind == "$param":
            if self.builder.plan_parameter(name, self.where, at) is None:
                return None
            value = parameter_values(self.builder.parameters)[name]
            number = self.builder.exact_number(value, self.where, at)
            return None if number is None else Expression("number", number=number, name=name)
        table = self.builder.known_table(TableRef(name), self.start, at, self.index)
        if table is None or not self.chosen(f"the table {quoted(name)}", table.over, at, bound):
            return None
        return Expression("table", name=name)

    def variable(
        self,
        name: object,
        index: object,
        at: Segments,
        bound: tuple[str, ...] | None,
        outside: object = None,
    ) -> Expression | None:
        """A variable: a flat or an expanded name, which the meaning pass checks (E175), or one
        over sets by its id, each place filled by its own set or the one ``index`` names, or by
        the member before it (#1158), with ``outside``, a number, where there is none."""
        if not isinstance(name, str) or not (
            index is None or (isinstance(index, list) and all(map(_is_place, index)))
        ):
            self.unknown({"variable": name, "index": index}, at)
            return None
        known = self.index.variables
        if name not in known:
            if index is None:
                return Expression("variable", name=name)
            self.builder.issue(
                "E175",
                (*at, "variable"),
                f"{self.start} names {quoted(name)}, which is not a variable in 'variables'.",
                _missing_hint("variable", name, known, "variables"),
            )
            return None
        over = known[name]
        if over is None:  # its 'over' has issues of its own
            return None
        assert index is None or isinstance(index, list)
        where = f"The 'index' of {quoted(name)} in {self.where}"
        lagged = read_lags(self.builder, index or (), where, at)
        if lagged is None:
            return None
        places, lags = lagged
        read, named = self.builder.variable_index(
            None if index is None else places, name, where, at, self.index
        )
        before = None
        if lags is None and outside is not None:
            idle_outside(self.builder, f"{quoted(name)} in {self.where}", at)
            return None
        if lags is not None:
            outside = 0 if outside is None else outside
            before = self.node(outside, (*at, "outside"), bound)
            if before is None or before.kind not in ("number", "table"):
                if before is not None:
                    self.unknown(outside, (*at, "outside"))
                return None
        sets = over if named is None else named
        if not read or not self.chosen(quoted(name), sets, at, bound):
            return None
        args = () if before is None else (before,)
        return Expression("variable", args, name=name, sets=sets or None, lags=lags)

    def chosen(
        self,
        what: str,
        over: Sequence[str],
        at: Segments,
        bound: tuple[str, ...] | None,
    ) -> bool:
        """Whether each set of ``over`` has a member here; E178 for the first that has none."""
        free = [name for name in over if bound is not None and name not in bound]
        if not free:
            return True
        named = "no 'sum_over' around it names" + (
            "" if self.owner == OBJECTIVE else f", nor the 'for' of {self.owner}"
        )
        self.builder.issue(
            "E178",
            at,
            f"{self.start} reads {what} over the set {quoted(free[0])}, which {named}, so no "
            "member of it is chosen.",
            f"Read a table over other sets here, or repeat the limit for each of {quoted(free[0])}."
            if at[-1] == 1 and "power" in at[-2:]  # an exponent is no sum
            else f'Sum over it: {{"sum_over": {{"sets": ["{free[0]}"], "of": ...}}}}.',
        )
        return False

    def sum_over(
        self, raw: object, at: Segments, bound: tuple[str, ...] | None
    ) -> Expression | None:
        """``{"sets": [...], "of": <expression>}``: E176 or E178 for a set that is not one, or
        that has a member here already."""
        if (
            not isinstance(raw, dict)
            or not {"sets", "of"} <= set(raw) <= {"sets", "of", "where"}
            or not isinstance(raw["sets"], list)
            or not raw["sets"]
            or not all(isinstance(name, str) for name in raw["sets"])
        ):
            self.unknown({"sum_over": raw}, at[:-1])
            return None
        place = (*at, "sets")
        where = f"A 'sum_over' in {self.where}"
        sets = self.builder.index_sets(raw["sets"], self.index.sets, where, place)
        for position, name in enumerate(sets or ()):
            if bound is not None and name in bound:
                self.builder.issue(
                    "E178",
                    (*place, position),
                    f"{where} sums over the set {quoted(name)}, which has a member here already, "
                    "from the 'for' or from a sum around it.",
                    f"Sum over an alias of {quoted(name)}, or take the sum out.",
                )
                sets = None
                break
        inner = None if bound is None or sets is None else (*bound, *sets)
        of = self.node(raw["of"], (*at, "of"), inner)
        filtered, pairs = read_where(
            self.builder, raw, inner, f"a 'sum_over' in {self.where}", at, self.index
        )
        if of is None or sets is None or not filtered:
            return None
        return Expression("sum_over", (of,), sets=sets, where=pairs)
