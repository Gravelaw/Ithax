"""The meaning pass for ``optimization`` models: E175, crossed bounds (E123) and E179."""

from __future__ import annotations

from collections.abc import Mapping

from ithax.model.indexed import bound_of, combinations, expanded_name
from ithax.model.issues import Issue
from ithax.model.model import (
    Model,
    TableRef,
)
from ithax.model.validation._common import (
    _LISTED_IDS,
    Segment,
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
    return issues


def bound_issues(model: Model) -> list[Issue]:
    """E123 (#81) for each ``optimization`` variable, as the file declares it, whose
    ``lower`` is above its ``upper``: no value meets both, at its ``lower``. Equal bounds
    fix the variable and pass. With a table as a bound (format 0.4; #258), the first member
    whose bounds cross is named."""
    declared = model.declared
    if declared is None:
        return []
    issues: list[Issue] = []
    for index, variable in enumerate(declared.variables):
        per_member = isinstance(variable.lower, TableRef) or isinstance(variable.upper, TableRef)
        over = variable.over if per_member else ()
        for combination in combinations(declared.sets, over):
            low = bound_of(declared, variable.lower, combination)
            high = bound_of(declared, variable.upper, combination)
            if low is None or high is None or low <= high:
                continue
            name = expanded_name(variable.id, list(combination.values()))
            issues.append(
                _issue(
                    "E123",
                    ("variables", index, "lower"),
                    f"The 'lower' of variable {_quote(name)} is {_number_text(low)}, which "
                    f"is above its 'upper', {_number_text(high)}, so no value can meet both.",
                    "Make 'lower' no larger than 'upper'.",
                )
            )
            break
    return issues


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
        if constraint.linear or constraint.terms:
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
