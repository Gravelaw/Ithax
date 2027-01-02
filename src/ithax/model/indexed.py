"""Expanding an indexed ``optimization`` model into the flat layout (spec 2 "Mathematical
optimization in the model file", "Indexed problems"; spec 1 "Indexed optimization"; AKS-123).

A variable declared ``over`` sets stands for one variable per combination of their members,
named by ``expanded_name``: ``ship[north,city]``. A constraint declared ``for`` sets stands
for one constraint per combination, named the same way. A term adds its variable times its
coefficient (a plain number, or a table's value at the members of the table's sets), summed
over the variable's sets that the constraint's ``for`` does not name; a set the ``for``
names takes the constraint's member. Combinations follow the members' order, the first set
outermost; coefficients of one variable from ``linear`` and from terms add up. A term with
an ``index`` reads its variable with each position filled by the set ``index`` names there
(an alias, format 0.4), and a bound that is a table gives each variable its member's value
(#258). An expression's tables, indexed variables and sums over sets become numbers, flat names
and plain sums (#853).

``expand`` assumes a declaration the loader has checked (every set, table and variable a
term or ``$table`` names exists, every table is complete and every index is bound); the
loader reports the codes E175 to E178 before it expands, and does not expand one for which
``repeats_a_long_name``. Nothing here solves anything: the
expansion is bookkeeping, and HiGHS solves the flat program (guide rule 7).
"""

from __future__ import annotations

import itertools
import math
import operator
from collections.abc import Callable, Iterator, Mapping, Sequence
from types import MappingProxyType

from ithax.model.issues import MAX_NAME_SHOWN
from ithax.model.model import (
    Expression,
    IndexedProgram,
    IndexedVariable,
    LinearConstraint,
    LinearObjective,
    LinearProgram,
    TableRef,
    Term,
    Variable,
)
from ithax.strict_json import floats_exactly

__all__ = [
    "CoefficientTooLarge",
    "bound_of",
    "combinations",
    "expand",
    "expanded_name",
    "repeats_a_long_name",
]


class CoefficientTooLarge(Exception):
    """Adding a term's coefficient to the other coefficients of one variable gives no float:
    a whole number too large for a float (the loader accepts any JSON integer) added to a
    float. ``constraint`` is the declared constraint's position, ``None`` for the objective;
    ``term`` the term's position; ``variable`` the expanded name (review of PR #53)."""

    def __init__(
        self, constraint: int | None, term: int, variable: str, inexact: bool = False
    ) -> None:
        super().__init__(f"the coefficients of {variable} add up to a number too large")
        self.constraint = constraint
        self.term = term
        self.variable = variable
        #: The sum is a whole number a float cannot hold exactly (E197, #259), not one too
        #: large for a float at all (E123).
        self.inexact = inexact


def expanded_name(identifier: str, members: Sequence[str]) -> str:
    """``identifier`` for no members; else ``identifier[member,member]``."""
    return f"{identifier}[{','.join(members)}]" if members else identifier


def combinations(
    sets: Mapping[str, tuple[str, ...]], over: Sequence[str]
) -> Iterator[dict[str, str]]:
    """Each combination of members of the sets ``over``, as set id to member, the first
    set outermost; one empty combination for no sets."""
    for members in itertools.product(*(sets[name] for name in over)):
        yield dict(zip(over, members, strict=True))


def _coefficient(
    program: IndexedProgram, coefficient: int | float | TableRef, binding: Mapping[str, str]
) -> int | float:
    if not isinstance(coefficient, TableRef):
        return coefficient
    table = program.tables[coefficient.table]
    return table.values[tuple(binding[name] for name in table.over)]


def bound_of(
    program: IndexedProgram, bound: int | float | TableRef | None, binding: Mapping[str, str]
) -> int | float | None:
    """A variable's ``lower`` or ``upper`` for the members of ``binding``: the number, the
    table's value at those members (format 0.4; #258), or ``None`` for no bound."""
    return None if bound is None else _coefficient(program, bound, binding)


def _reader(places: Sequence[int]) -> Callable[[tuple[str, ...]], tuple[str, ...]]:
    """Reads the members at ``places`` of a tuple of members, as a tuple."""
    if len(places) > 1:
        return operator.itemgetter(*places)
    if not places:
        return lambda _members: ()
    (place,) = places
    return lambda members: (members[place],)


def _entries(
    program: IndexedProgram, term: Term, bound: Mapping[str, str], sets: Sequence[str]
) -> Iterator[tuple[str, int | float]]:
    """The expanded name and the coefficient ``term`` adds for each combination of the members
    of its variable's ``sets`` that ``bound`` does not fix. Which member stands at which place
    is worked out once a term, not once a combination: a plan has a hundred thousand (#696)."""
    free = [name for name in sets if name not in bound]
    # Where each set's member stands in a combination; of a set named twice, the last.
    place = {name: at for at, name in enumerate((*bound, *free))}
    named = _reader([place[name] for name in sets])
    fixed = tuple(bound.values())
    combined = (
        fixed + chosen for chosen in itertools.product(*(program.sets[name] for name in free))
    )
    coefficient = term.coefficient
    if not isinstance(coefficient, TableRef):
        for members in combined:
            yield expanded_name(term.variable, named(members)), coefficient
        return
    table = program.tables[coefficient.table]
    keyed = _reader([place[name] for name in table.over])
    for members in combined:
        yield expanded_name(term.variable, named(members)), table.values[keyed(members)]


def _linear(
    program: IndexedProgram,
    linear: Mapping[str, int | float],
    terms: Sequence[Term],
    bound: Mapping[str, str],
    constraint: int | None,
    over: Mapping[str, tuple[str, ...]],
) -> Mapping[str, int | float]:
    """``linear`` plus every term, with the sets of ``bound`` fixed to its members.
    ``CoefficientTooLarge`` when a sum cannot be computed (``constraint`` names where)."""
    coefficients: dict[str, int | float] = dict(linear)
    last: dict[str, int] = {}
    for position, term in enumerate(terms):
        sets = term.index if term.index is not None else over[term.variable]
        for name, value in _entries(program, term, bound, sets):
            try:
                total = coefficients.get(name, 0) + value
            except OverflowError:
                raise CoefficientTooLarge(constraint, position, name) from None
            # Float addition overflows to infinity without raising (review of PR #53).
            if isinstance(total, float) and not math.isfinite(total):
                raise CoefficientTooLarge(constraint, position, name)
            coefficients[name] = total
            last[name] = position
    # Exactness is judged on each finished sum, so whole terms that cancel (2**60 + 1 - 1)
    # load whatever their order (review of PR #374); the last term adding to it is named.
    for name, position in last.items():
        if not floats_exactly(coefficients[name]):
            raise CoefficientTooLarge(constraint, position, name, inexact=True)
    return MappingProxyType(coefficients)


def _written_out(
    program: IndexedProgram,
    node: Expression,
    bound: Mapping[str, str],
    over: Mapping[str, tuple[str, ...]],
) -> Expression:
    """A declared expression in flat names and numbers (#853), for the members ``bound`` fixes;
    ``node`` itself where nothing in it depends on them, so that a large one is not copied."""
    if node.kind == "table":
        number = _coefficient(program, TableRef(str(node.name)), bound)
        return Expression("number", number=number)
    if node.kind == "variable":
        sets = node.sets if node.sets is not None else over.get(str(node.name), ())
        if not sets:
            return node
        name = expanded_name(str(node.name), [bound[item] for item in sets])
        return Expression("variable", name=name)
    if node.kind == "sum_over":
        return Expression(
            "sum",
            tuple(
                _written_out(program, node.args[0], {**bound, **chosen}, over)
                for chosen in combinations(program.sets, node.sets or ())
            ),
        )
    args = tuple(_written_out(program, item, bound, over) for item in node.args)
    if all(new is old for new, old in zip(args, node.args, strict=True)):
        return node
    return Expression(node.kind, args)


def repeats_a_long_name(program: IndexedProgram) -> bool:
    """Whether ``expand`` would write a name longer than any message shows once for each member:
    an indexed variable's or constraint's id, or a member of a set. Such a name is E111, so the
    program cannot run, and its expansion would grow with the square of the file (#727)."""
    variables = (variable.id for variable in program.variables if variable.over)
    constraints = (constraint.id for constraint in program.constraints if constraint.over)
    names = itertools.chain(variables, constraints, *program.sets.values())
    return any(len(name) > MAX_NAME_SHOWN for name in names)


def _variables(program: IndexedProgram, variable: IndexedVariable) -> Iterator[Variable]:
    """The variables ``variable`` stands for, one for each combination of its sets' members."""
    lower, upper = variable.lower, variable.upper
    by_table = isinstance(lower, TableRef) or isinstance(upper, TableRef)
    for members in itertools.product(*(program.sets[name] for name in variable.over)):
        # The members are looked up by set only for a bound that is a table.
        binding = dict(zip(variable.over, members, strict=True)) if by_table else {}
        yield Variable(
            id=expanded_name(variable.id, members),
            type=variable.type,
            lower=bound_of(program, lower, binding),
            upper=bound_of(program, upper, binding),
        )


def expand(program: IndexedProgram) -> LinearProgram:
    """The flat program ``program`` declares (spec 2 "Indexed problems")."""
    # Each variable's sets by its id (the first of a repeated id), made once: made for each
    # constraint, it took a time that grew with their product (#566).
    over = {variable.id: variable.over for variable in reversed(program.variables)}
    variables = tuple(
        expanded for variable in program.variables for expanded in _variables(program, variable)
    )
    objective = LinearObjective(
        sense=program.objective.sense,
        linear=_linear(program, program.objective.linear, program.objective.terms, {}, None, over),
        expression=program.objective.expression
        and _written_out(program, program.objective.expression, {}, over),
    )
    constraints = tuple(
        LinearConstraint(
            id=expanded_name(constraint.id, list(combination.values())),
            linear=_linear(
                program, constraint.linear, constraint.terms, combination, position, over
            ),
            op=constraint.op,
            rhs=_coefficient(program, constraint.rhs, combination),
            expression=constraint.expression
            and _written_out(program, constraint.expression, combination, over),
        )
        for position, constraint in enumerate(program.constraints)
        for combination in combinations(program.sets, constraint.over)
    )
    return LinearProgram(
        variables=variables,
        objective=objective,
        constraints=constraints,
        trade_off=program.trade_off,
    )
