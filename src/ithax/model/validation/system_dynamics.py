"""The ``system_dynamics`` checks of the meaning pass (spec 5 "System dynamics"; #438).

Each expression parsed when the model loaded (E404 there). Here:

- E403: an expression names something that is not a stock, flow or auxiliary of the
  model (a ``$parameter`` that is not in ``parameters`` is E150, as anywhere);
- E152: an expression names a parameter whose ``type`` is ``quantity``; expressions are
  plain numbers, a rate being per ``time_unit``;
- E405: a loop in what must be evaluated before it is known, in either of spec 5's two
  graphs: within a step, a flow's ``rate`` or an auxiliary's ``equation`` that needs
  itself through other flows and auxiliaries (a stock breaks such a loop); before the
  first step, stocks' ``initial`` expressions and the flows and auxiliaries they name,
  where no stock is known yet, so stocks are in the graph too.

A flow's ``from`` and ``to`` naming no stock are E124 (``setting_issues``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ithax.model.exact import to_float
from ithax.model.issues import Issue
from ithax.model.model import Component, Model
from ithax.model.references import Reference, model_references
from ithax.model.sd_expressions import Expr, SyntaxProblem, find_loop, parse
from ithax.model.units import Quantity
from ithax.model.validation._common import _issue, _quote

__all__ = ["EXPRESSION_SETTINGS", "expressions_of", "system_dynamics_issues"]

#: The setting that holds each type's expression.
EXPRESSION_SETTINGS: Mapping[str, str] = {
    "stock": "initial",
    "flow": "rate",
    "auxiliary": "equation",
}


def expressions_of(model: Model) -> dict[str, Expr]:
    """Each component's parsed expression, by component id; one that does not parse (it
    was E404 at load) is left out."""
    found: dict[str, Expr] = {}
    for component in model.components:
        text = component.settings.get(EXPRESSION_SETTINGS.get(component.type, ""))
        parsed = parse(text) if isinstance(text, str) else None
        if parsed is not None and not isinstance(parsed, SyntaxProblem):
            found.setdefault(component.id, parsed)
    return found


def system_dynamics_issues(model: Model) -> list[Issue]:
    """E403, E150, E152 and E405 for a ``system_dynamics`` model."""
    if model.domain != "system_dynamics":
        return []
    trees = expressions_of(model)
    places = {component.id: (index, component) for index, component in enumerate(model.components)}
    # What each expression names, read by the one reference walker (#485).
    named: dict[str, list[Reference]] = {}
    for ref in model_references(model):
        if ref.how == "expression":
            named.setdefault(model.components[int(ref.path[1])].id, []).append(ref)
    issues: list[Issue] = []
    for component_id in trees:
        index, component = places[component_id]
        issues += _name_issues(model, index, component, named.get(component_id, []))
    if issues:
        return issues  # a loop through an unknown name is not worth reporting
    kinds = {component.id: component.type for component in model.components}
    needs = {
        node: [ref.target for ref in named.get(node, []) if ref.kind == "component"]
        for node in trees
    }
    in_step = {
        node: [need for need in needs[node] if kinds.get(need) != "stock"]
        for node in trees
        if kinds[node] != "stock"
    }
    loop = find_loop(in_step)
    if loop is not None:
        issues.append(_loop_issue(places, loop, "in each step"))
    before = needs
    reach = _reachable(before, [node for node in trees if kinds[node] == "stock"])
    loop = find_loop({node: before[node] for node in before if node in reach})
    if loop is not None:
        issues.append(_loop_issue(places, loop, "before the first step"))
    return issues


def _name_issues(
    model: Model, index: int, component: Component, refs: Sequence[Reference]
) -> list[Issue]:
    setting = EXPRESSION_SETTINGS[component.type]
    at = ("components", index, "params", setting)
    where = f"The '{setting}' of {_quote(component.id)}"
    known = {item.id for item in model.components}
    issues = [
        _issue(
            "E403",
            at,
            f"{where} names {_quote(name)}, which is not a stock, flow or auxiliary of the model.",
            "Name a stock, flow or auxiliary, write a parameter as $id, or add "
            f"{_quote(name)} to the model.",
            component.id,
        )
        for name in (ref.target for ref in refs if ref.kind == "component")
        if name not in known
    ]
    for name in (ref.target for ref in refs if ref.kind == "parameter"):
        parameter = model.parameters.get(name)
        if parameter is None:
            issues.append(
                _issue(
                    "E150",
                    at,
                    f"{where} refers to the parameter {_quote(name)}, which is not in "
                    "'parameters'.",
                    f"Add a parameter {_quote(name)} to 'parameters', or correct the name.",
                    component.id,
                )
            )
        elif parameter.type == "quantity":
            issues.append(
                _issue(
                    "E152",
                    at,
                    f"{where} refers to the parameter {_quote(name)}, whose 'type' is "
                    "'quantity'; an expression takes plain numbers, so the parameter's 'type' "
                    "must be 'integer' or 'number'.",
                    f"Change the 'type' of {_quote(name)} to 'number', written in the model's "
                    "'time_unit'.",
                    component.id,
                )
            )
        else:
            issues += _beyond_floats(model, at, where, name, component.id)
    return issues


def _beyond_floats(
    model: Model, at: tuple[str | int, ...], where: str, name: str, component: str
) -> list[Issue]:
    """E123 for a parameter an expression names whose value, or a scenario's value for it,
    no float holds: the engine computes in floats (review of PR #486; checked through
    ``ithax.model.exact``)."""
    cases = [("its 'value'", model.parameters[name].value)] + [
        (f"scenario {_quote(scenario.id)} of {_quote(experiment.id)}", scenario.set[name])
        for experiment in model.experiments
        for scenario in experiment.scenarios
        if name in scenario.set
    ]
    for case, value in cases:
        if not isinstance(value, Quantity) and to_float(value) is None:
            return [
                _issue(
                    "E123",
                    at,
                    f"{where} refers to the parameter {_quote(name)}, which in {case} is "
                    "beyond the largest number a float holds (about 1.8e308); an expression "
                    "is computed in floats.",
                    f"Give {_quote(name)} a value below 1.8e308.",
                    component,
                )
            ]
    return []


def _reachable(graph: Mapping[str, Sequence[str]], starts: Sequence[str]) -> set[str]:
    """The nodes of ``graph`` that ``starts`` need, directly or not, ``starts`` included."""
    seen: set[str] = set()
    pending = [node for node in starts if node in graph]
    while pending:  # bound: each node is added to ``seen`` once
        node = pending.pop()
        if node in seen:
            continue
        seen.add(node)
        pending += [need for need in graph[node] if need in graph and need not in seen]
    return seen


def _loop_issue(
    places: Mapping[str, tuple[int, Component]], loop: Sequence[str], when: str
) -> Issue:
    index, component = places[loop[0]]
    setting = EXPRESSION_SETTINGS[component.type]
    path = " → ".join(_quote(node) for node in loop)
    return _issue(
        "E405",
        ("components", index, "params", setting),
        f"The '{setting}' of {_quote(component.id)} needs itself {when}: {path}. Nothing on "
        "this loop is known before the others.",
        "Break the loop with a stock, whose value is known at the start of each step."
        if when == "in each step"
        else "Give one stock on the loop an 'initial' that does not depend on the others.",
        component.id,
    )
