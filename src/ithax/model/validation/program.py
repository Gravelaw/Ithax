"""The meaning pass for ``optimization`` models: E175, crossed bounds (E123), E179 and
W520 (numbers too far apart for the solver)."""

from __future__ import annotations

import itertools
import sys
from collections.abc import Iterator, Mapping, Sequence
from fractions import Fraction

from ithax.model.formula_values import no_value
from ithax.model.indexed import (
    CoefficientTooLarge,
    bound_of,
    chosen,
    combinations,
    expand,
    expanded_name,
)
from ithax.model.issues import Issue, pointer
from ithax.model.model import (
    FUNCTIONS,
    Expression,
    IndexedConstraint,
    IndexedProgram,
    LinearConstraint,
    LinearObjective,
    LinearProgram,
    Model,
    Scenario,
    TableRef,
    Variable,
)
from ithax.model.plan_numbers import AmountTooLarge, scenario_declared
from ithax.model.planning import NeedsBound, RoomTooLarge, plain, relief
from ithax.model.validation._common import (
    _LISTED_IDS,
    Segment,
    _figures,
    _issue,
    _number_text,
    _quote,
    _words,
)


def program_issues(model: Model) -> list[Issue]:
    """E175 for each coefficient of an ``optimization`` model's objective or constraints
    that names no variable in ``variables`` (AKS-108), at the coefficient's key, in file
    order: the objective's first, then each constraint's. A ``process`` model has none.
    """
    program = model.program
    declared = model.declared
    if program is None or declared is None:
        return []
    # A `linear` key names a variable of the flat program: an expanded name for an indexed
    # variable (spec 2 "Indexed problems"); paths point into the declared constraints.
    ids = [variable.id for variable in program.variables]
    known = set(ids)
    owners: list[tuple[tuple[Segment, ...], str, Mapping[str, int | float]]] = [
        (("objective",), "the objective", declared.objective.linear)
    ]
    owners += [
        (("constraints", index), f"constraint {_quote(constraint.id)}", constraint.linear)
        for index, constraint in enumerate(declared.constraints)
    ]
    if declared.trade_off is not None:
        owners += [
            (("trade_off", "objectives", index), f"goal {_quote(goal.id)}", goal.linear)
            for index, goal in enumerate(declared.trade_off.goals)
        ]
    issues: list[Issue] = []
    for at, owner, linear in owners:
        for name in linear:
            if name in known:
                continue
            if not ids:
                hint = f"Add a variable {_quote(name)} to 'variables'."
            elif len(ids) > _LISTED_IDS:
                hint = (
                    f"Correct the name to one of the variables, or add a variable {_quote(name)}."
                )
            else:
                hint = (
                    f"Correct the name to one of the variables, {_words(ids)}, or add a "
                    f"variable {_quote(name)}."
                )
            issues.append(
                _issue(
                    "E175",
                    (*at, "linear", name),
                    f"The coefficient of {_quote(name)} in {owner} names no variable in "
                    "'variables'.",
                    hint,
                )
            )
    issues += _expression_variable_issues(declared, known)
    issues += _one_member_issues(declared, known)
    issues += _trade_off_sum_issues(program)
    issues += _valueless_issues(declared, program)
    issues += _planning_issues(declared, program)
    issues += _scenario_issues(model)
    return issues


def _declared_rows(
    declared: IndexedProgram, program: LinearProgram
) -> Iterator[tuple[int, IndexedConstraint, list[LinearConstraint]]]:
    """Each constraint as the file declares it, by its place, with those it stands for."""
    rows = iter(program.constraints)
    for number, item in enumerate(declared.constraints):
        count = sum(1 for _ in chosen(declared, item.over, item.where))
        yield number, item, list(itertools.islice(rows, count))


def _planning_issues(declared: IndexedProgram, program: LinearProgram) -> list[Issue]:
    """What is wrong with the planning words (#1158): E123 for a penalty that is not above 0,
    E175 for a ``when`` on no yes/no variable, E525 for a bound that a large number needs."""
    found = [(at, *said) for at, said in _planning_problems(declared, program)]
    return [_issue(code, at, message, hint) for at, code, message, hint in found]


def _planning_problems(
    declared: IndexedProgram, program: LinearProgram
) -> Iterator[tuple[tuple[Segment, ...], tuple[str, str, str]]]:
    variables = {item.id: item for item in program.variables}
    for number, _, rows in _declared_rows(declared, program):
        for row in rows:
            problem = _row_problem(row, variables)
            if problem:
                place, *said = problem
                yield ("constraints", number, *place), (said[0], said[1], said[2])
                break
    for number, variable in enumerate(declared.variables):
        if not variable.or_zero:
            continue
        names = (
            expanded_name(variable.id, list(each.values()))
            for each in combinations(declared.sets, variable.over)
        )
        for name in names:
            try:
                plain(LinearProgram((variables[name],), LinearObjective("minimize", {}), ()))
            except NeedsBound as problem:
                yield (
                    ("variables", number, "or_zero"),
                    (
                        "E525",
                        f"Variable {_quote(name)} may be 0 or within its bounds, and it has no "
                        f"'{problem.side}'.",
                        f"Give it an '{problem.side}', the "
                        f"{'most' if problem.side == 'upper' else 'least'} it can ever be.",
                    ),
                )
                break


def _row_problem(
    row: LinearConstraint, variables: Mapping[str, Variable]
) -> tuple[tuple[Segment, ...], str, str, str] | None:
    """Where under its constraint, the code, the message and the hint of what is wrong."""
    owner = f"constraint {_quote(row.id)}"
    if row.penalty is not None and row.penalty <= 0:
        return (
            ("soft", "penalty"),
            "E123",
            f"The 'penalty' of {owner} is {_number_text(row.penalty)}, so missing the limit costs "
            "nothing and it holds nothing back.",
            "Write what each unit missed costs, a number above 0, or remove the constraint.",
        )
    if row.when is None:
        return None
    switch = variables.get(row.when[0])
    if switch is None or switch.type != "binary":
        what = "not a variable in 'variables'" if switch is None else "not a yes/no variable"
        return (
            ("when", "variable"),
            "E175",
            f"The 'when' of {owner} names {_quote(row.when[0])}, which is {what}.",
            "Name a variable of type 'binary'.",
        )
    try:
        relief(row, variables)
    except NeedsBound as problem:
        return (
            ("when",),
            "E525",
            f"{owner[0].upper()}{owner[1:]} has a 'when': it holds only when "
            f"{_quote(row.when[0])} is {row.when[1]}, and {_quote(problem.variable)} has no "
            f"'{problem.side}', so how far the limit must give way otherwise is not known.",
            f"Give {_quote(problem.variable)} an '{problem.side}', the "
            f"{'most' if problem.side == 'upper' else 'least'} it can ever be.",
        )
    except RoomTooLarge:
        return (
            ("when",),
            "E525",
            f"{owner[0].upper()}{owner[1:]} has a 'when': it holds only when "
            f"{_quote(row.when[0])} is {row.when[1]}, and how far it must give way otherwise, "
            "from the bounds of its decisions, is a number too large.",
            "Give its decisions the smallest bounds that still leave room for any plan.",
        )
    return None


def _valueless_issues(declared: IndexedProgram, program: LinearProgram) -> list[Issue]:
    """E123 (#853) at each expression with a part that has no value whatever is decided, as a
    division by a table's 0 or the logarithm of a parameter of 0: once for each declared limit."""
    return [
        _issue(
            "E123",
            (*at, "expression"),
            f"The 'expression' of {owner} {why}, so it has no value.",
            "Correct the number, the parameter or the table that the expression reads there.",
        )
        for at, owner, why in _valueless(declared, program)
    ]


def _valueless(
    declared: IndexedProgram, program: LinearProgram
) -> Iterator[tuple[tuple[Segment, ...], str, str]]:
    """The place, the owner and the reason of each declared expression with no value."""
    if program.objective.expression is not None and (why := no_value(program.objective.expression)):
        yield ("objective",), "the objective", why
    for number, item, made in _declared_rows(declared, program):
        for limit in made if item.expression is not None else ():
            if limit.expression is not None and (why := no_value(limit.expression)):
                yield ("constraints", number), f"constraint {_quote(limit.id)}", why
                break
    for number, goal in enumerate(program.trade_off.goals if program.trade_off else ()):
        if goal.expression is not None and (why := no_value(goal.expression)):
            yield ("trade_off", "objectives", number), f"goal {_quote(goal.id)}", why


def _scenario_issues(model: Model) -> list[Issue]:
    """E123 (#835) at each scenario of a plan whose values give a number too large for a solver,
    or a lower bound above its upper one: the plan as written has none of these."""
    issues: list[Issue] = []
    for number, scenario in enumerate(model.scenarios):
        problem = _scenario_problem(model, scenario)
        if problem:
            issues.append(
                _issue(
                    "E123",
                    ("scenarios", number, "set"),
                    f"With the values of scenario {_quote(scenario.id)}, {problem}.",
                    "Correct the values of the scenario, or what the plan does with them.",
                )
            )
    return issues


def _scenario_problem(model: Model, scenario: Scenario) -> str:
    try:
        declared = scenario_declared(model, scenario)
        crossed = next(_crossed_bounds(declared), None)
        if crossed is None:
            program = expand(declared)
            for _, owner, why in _valueless(declared, program):
                return f"the 'expression' of {owner} {why}, so it has no value"
            for _, (_, message, _) in _planning_problems(declared, program):
                return f"{message[0].lower()}{message[1:-1]}"
            too_large = _trade_off_sums(program)
            return (
                f"the coefficients of {_words(too_large, last='and')} in the objective and the "
                "trade-off's goals add up to a number too large"
                if too_large
                else ""
            )
    except AmountTooLarge as problem:
        why = "a whole number a float cannot hold exactly" if problem.inexact else "too large"
        return f"the number at {pointer(*problem.at)} is {why} for the solver"
    except CoefficientTooLarge as problem:
        total = (
            "whole number a float cannot hold exactly" if problem.inexact else "number too large"
        )
        return f"the coefficients of {_quote(problem.variable)} add up to a {total}"
    _, name, low, high = crossed
    return (
        f"the 'lower' of variable {_quote(name)} is {_number_text(low)}, which is above its "
        f"'upper', {_number_text(high)}"
    )


def _trade_off_sums(program: LinearProgram) -> list[str]:
    """The variables whose coefficients ``_trade_off_sum_issues`` reports."""
    if program.trade_off is None:
        return []
    totals: dict[str, Fraction] = {}
    for linear in (program.objective.linear, *(g.linear for g in program.trade_off.goals)):
        for name, coefficient in linear.items():
            totals[name] = totals.get(name, Fraction(0)) + abs(Fraction(coefficient))
    largest = Fraction(sys.float_info.max)
    return [name for name, total in totals.items() if total > largest]


def _trade_off_sum_issues(program: LinearProgram) -> list[Issue]:
    """E521 when a variable's coefficients in the objective and the trade-off's goals sum,
    in absolute value, beyond the largest float (review of PR #377): the front's payoff
    table adds them into one objective for HiGHS, which would read infinity."""
    too_large = _trade_off_sums(program)
    return (
        [
            _issue(
                "E521",
                ("trade_off", "objectives"),
                f"The coefficients of {_words(too_large, last='and')} in the "
                "objective and the trade-off's goals add up to more than the largest number a "
                "float holds, about 1.8e308; the trade-off solves them together.",
                "Scale the goals down, for example by measuring them in larger units.",
            )
        ]
        if too_large
        else []
    )


def expression_variables(
    node: Expression, at: tuple[Segment, ...]
) -> Iterator[tuple[tuple[Segment, ...], str]]:
    """Each variable a nonlinear expression names (#348), with the path to its node: a
    ``sum``'s third argument is under ``("sum", 2)``, a function's under its name."""
    if node.kind == "variable":
        yield at, str(node.name)
    elif node.kind == "sum_over":
        yield from expression_variables(node.args[0], (*at, node.kind, "of"))
    elif node.kind in FUNCTIONS:
        yield from expression_variables(node.args[0], (*at, node.kind))
    else:
        for position, child in enumerate(node.args):
            yield from expression_variables(child, (*at, node.kind, position))


def _expression_variable_issues(declared: IndexedProgram, known: set[str]) -> list[Issue]:
    """E175 for each variable a nonlinear expression names that is not in ``variables``."""
    holders: list[tuple[tuple[Segment, ...], str, Expression | None]] = [
        (("objective",), "the objective", declared.objective.expression)
    ]
    holders += [
        (("constraints", index), f"constraint {_quote(item.id)}", item.expression)
        for index, item in enumerate(declared.constraints)
    ]
    holders += [
        (("trade_off", "objectives", index), f"goal {_quote(goal.id)}", goal.expression)
        for index, goal in enumerate(declared.trade_off.goals if declared.trade_off else ())
    ]
    issues: list[Issue] = []
    # One by its own id is over sets: the loader has checked that each has a member there.
    known = known | {variable.id for variable in declared.variables}
    for at, owner, expression in holders:
        if expression is None:
            continue
        for path, name in expression_variables(expression, (*at, "expression")):
            if name not in known:
                issues.append(
                    _issue(
                        "E175",
                        (*path, "variable"),
                        f"The expression of {owner} names {_quote(name)}, which is not a "
                        "variable in 'variables'.",
                        f"Correct the name to one of the variables, or add a variable "
                        f"{_quote(name)}.",
                    )
                )
    return issues


def _one_member_issues(declared: IndexedProgram, known: set[str]) -> list[Issue]:
    """W521 (#853) for a constraint with a ``for`` whose expression names one member's decision,
    ``w[a]``, where the decision is over a set of the ``for``: it is the same in every constraint
    declared, so that of ``b`` reads ``w[a]`` too."""
    over = {item.id: item.over for item in declared.variables if item.over}
    base = declared.aliases
    issues: list[Issue] = []
    for position, item in enumerate(declared.constraints):
        if item.expression is None or not item.over:
            continue
        fixed = {base.get(name, name) for name in item.over}
        for path, name in expression_variables(
            item.expression, ("constraints", position, "expression")
        ):
            variable = name.partition("[")[0]
            sets = [each for each in over.get(variable, ()) if base.get(each, each) in fixed]
            if name == variable or name not in known or not sets:
                continue
            issues.append(
                _issue(
                    "W521",
                    (*path, "variable"),
                    f"A 'variable' in the expression of constraint {_quote(item.id)} is "
                    f"{_quote(name)}, and the constraint has a 'for' over {_quote(sets[0])}: every "
                    f"one of its constraints reads {_quote(name)}, not its own member's.",
                    f'Write {{"variable": "{variable}"}} to read the member of each constraint, or '
                    "keep this if one member is meant for all.",
                )
            )
            break
    return issues


def bound_issues(model: Model) -> list[Issue]:
    """E123 (#81) for each ``optimization`` variable, as the file declares it, whose
    ``lower`` is above its ``upper``: no value meets both, at its ``lower``. Equal bounds
    fix the variable and pass. With a table as a bound (format 0.4; #258), the first member
    whose bounds cross is named."""
    declared = model.declared
    if declared is None:
        return []
    return [
        _issue(
            "E123",
            ("variables", index, "lower"),
            f"The 'lower' of variable {_quote(name)} is {_number_text(low)}, which "
            f"is above its 'upper', {_number_text(high)}, so no value can meet both.",
            "Make 'lower' no larger than 'upper'.",
        )
        for index, name, low, high in _crossed_bounds(declared)
    ]


def _crossed_bounds(
    declared: IndexedProgram,
) -> Iterator[tuple[int, str, int | float, int | float]]:
    """Each declared variable whose bounds cross, by its place, with the first member that
    does and its bounds."""
    for index, variable in enumerate(declared.variables):
        per_member = isinstance(variable.lower, TableRef) or isinstance(variable.upper, TableRef)
        over = variable.over if per_member else ()
        for combination in combinations(declared.sets, over):
            low = bound_of(declared, variable.lower, combination)
            high = bound_of(declared, variable.upper, combination)
            if low is None or high is None or low <= high:
                continue
            yield index, expanded_name(variable.id, list(combination.values())), low, high
            break


def decision_issues(model: Model) -> list[Issue]:
    """E179 (#80; owner decision 2026-11-07, item 14; D2): an ``optimization`` model whose
    ``variables`` is empty, at ``/variables``, and each constraint as the file declares it
    with an empty ``linear`` and no ``terms``, at its ``linear``. Neither has an answer to
    give: the solver would report 0 for a plan that decides nothing."""
    declared = model.declared
    if declared is None:
        return []
    issues: list[Issue] = []
    if not declared.variables:
        issues.append(
            _issue(
                "E179",
                ("variables",),
                "The plan has no decisions: 'variables' is empty, so there is nothing to choose.",
                "Add a variable to 'variables', a quantity the optimizer chooses, such as how "
                "many chairs to make.",
            )
        )
    for index, constraint in enumerate(declared.constraints):
        if constraint.linear or constraint.terms or constraint.expression is not None:
            continue
        name = _quote(constraint.id)
        issues.append(
            _issue(
                "E179",
                ("constraints", index, "linear"),
                f"The constraint {name} has an empty 'linear', so it limits no variable.",
                f"Give {name} at least one coefficient in 'linear', or remove the constraint.",
            )
        )
    return issues


#: From this ratio between the largest and smallest coefficient of a constraint, a solver's
#: tolerance, 1e-6 on a yes/no decision, times the large number is as big as the small
#: numbers: wrong plans were seen at 1e7 and none at 1e6 (#787).
APART = 10**7
#: HiGHS refuses a coefficient of this size (its ``large_matrix_value``).
TOO_LARGE = 10**15


def coefficient_issues(model: Model) -> list[Issue]:
    """W520 (#787) for each constraint, as the file declares it, whose largest coefficient is
    ``APART`` times its smallest or more, or is ``TOO_LARGE`` or more: a solver works to a
    tolerance, so it may find no plan that meets the constraint or miss a better one. The
    first member of an indexed constraint that does so is named."""
    program, declared = model.program, model.declared
    if program is None or declared is None:
        return []
    issues: list[Issue] = []
    variables = {item.id: item for item in program.variables}
    for index, constraint, members in _declared_rows(declared, program):
        if constraint.when is not None and (issue := _room_issue(index, members, variables)):
            issues.append(issue)
        found = next((row for row in members if _too_far_apart(row.linear)), None)
        if found is not None:
            written = "terms" if constraint.terms else "linear"
            issues.append(_coefficient_issue((index, written), found))
    return issues


def _room_issue(
    index: int, rows: Sequence[LinearConstraint], variables: Mapping[str, Variable]
) -> Issue | None:
    """W520 (#1158) for a limit with ``when`` that gives way by ``APART`` or more when it does
    not hold: the yes/no decision is whole only to a solver's tolerance, which is then a unit."""
    for row in rows:
        try:
            most = max(relief(row, variables).values())
        except (NeedsBound, RoomTooLarge):  # E525
            return None
        if most >= APART:
            return _issue(
                "W520",
                ("constraints", index, "when"),
                f"When {_quote(row.id)} does not hold, it can be missed by as much as "
                f"{_figures(Fraction(most))}, from the bounds of its decisions: a number too large "
                "for a solver, which may find no plan or miss a better one.",
                "Give its decisions the smallest bounds that still leave room for any plan.",
            )
    return None


def _sizes(linear: Mapping[str, int | float]) -> list[tuple[int | float, str]]:
    return [(abs(value), name) for name, value in linear.items() if value != 0]


def _too_far_apart(linear: Mapping[str, int | float]) -> bool:
    sizes = [size for size, _ in _sizes(linear)]
    return bool(sizes) and (max(sizes) >= TOO_LARGE or max(sizes) / APART >= min(sizes))


def _coefficient_issue(at: tuple[int, str], row: LinearConstraint) -> Issue:
    sizes = _sizes(row.linear)
    (large, many), (small, few) = max(sizes), min(sizes)
    beside = f" and that of {_quote(few)} is {_figures(Fraction(small))}" if few != many else ""
    return _issue(
        "W520",
        ("constraints", *at),
        f"In the '{at[1]}' of constraint {_quote(row.id)} the coefficient of {_quote(many)} is "
        f"{_figures(Fraction(large))}{beside}, in size: numbers too large or too far apart for "
        "a solver, which may find no plan or miss a better one.",
        "If the large number only means 'no limit', use the smallest one that still leaves room "
        "for any plan, such as the total demand; otherwise measure the variables in units that "
        "bring the numbers closer.",
    )
