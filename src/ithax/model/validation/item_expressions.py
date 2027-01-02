"""The expressions on an item of a process model (spec 2 "Item expressions"; #1168)."""

from __future__ import annotations

from collections.abc import Mapping

from ithax.model.issues import Issue
from ithax.model.item_expressions import RESERVED_NAMES
from ithax.model.model import Component, Model
from ithax.model.references import model_references
from ithax.model.validation._common import _issue, _quote
from ithax.model.validation.structure import names_not_identifiers
from ithax.model.validation.system_dynamics import beyond_floats, parameter_issues


def item_expression_issues(model: Model) -> list[Issue]:
    """- E123: an ``assign`` that sets nothing.
    - E111: a name it sets that is not an identifier, or that means something else in an
      expression, so that none could read it.
    - E122: a ``measure`` with a target for a time that it does not measure (#1172).
    - E150, E152, E123: a parameter an expression names that the model lacks, whose value is a
      quantity, or whose value no float holds.
    """
    if model.domain != "process":
        return []
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        given = component.settings.get("set")
        if component.type == "measure" and "time_target" in component.settings:
            issues += _without_since(component, index)
        if component.type != "assign" or not isinstance(given, Mapping):
            continue
        at = ("components", index, "params", "set")
        owner = _quote(component.id)
        if not given:
            issues.append(
                _issue(
                    "E123",
                    at,
                    f"The 'set' of {owner} has no entry; it needs at least one attribute.",
                    'Add one, as in {"area": "width * length"}, or remove the block.',
                    component.id,
                )
            )
        issues += names_not_identifiers(component.id, f"An attribute set by {owner}", given, at)
        issues += [
            _issue(
                "E111",
                (*at, name),
                f"An attribute set by {owner} is named '{name}', which has another meaning in an "
                "expression, so none could use it.",
                f"Choose another name, such as '{name}_1'.",
                component.id,
            )
            for name in given
            if name in RESERVED_NAMES
        ]
    beyond = beyond_floats(model)
    for ref in model_references(model):
        if ref.kind == "parameter" and ref.how in ("item expression", "condition"):
            component = model.components[int(ref.path[1])]
            place = "/".join(str(part) for part in ref.path[3:])
            where = f"The '{place}' of {_quote(component.id)}"
            hint = "'number'"
            issues += parameter_issues(
                model, ref.path, where, ref.target, beyond, component.id, hint
            )
    return issues


def _without_since(measure: Component, index: int) -> list[Issue]:
    if "since" in measure.settings:
        return []
    return [
        _issue(
            "E122",
            ("components", index, "params", "since"),
            f"{_quote(measure.id)} has a 'time_target' and no 'since', so it measures no time.",
            "Name in 'since' the measure that the time runs from, or remove 'time_target'.",
            measure.id,
        )
    ]
