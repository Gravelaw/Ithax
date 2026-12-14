"""A ``system_dynamics`` model as an XMILE 1.0 file (spec 5 "System dynamics"; #440).

Each component becomes a ``<stock>``, ``<flow>`` or ``<aux>`` named ``c_<id>``, never its
id, so an id can never be a name XMILE gives a meaning (``dt``, ``time``, function names,
which XMILE matches without regard to case). Each expression is the tree the model layer
checked, rendered by ``ithax.model.sd_expressions.render``, with each parameter as its
number in the scenario. A stock lists the flows that fill it as ``<inflow>`` and those that
drain it as ``<outflow>``; a flow with no ``from`` or ``to`` crosses the model's boundary
there. The method is Euler, PySD's only one.

The model runs in steps, not in ``time_unit`` (review of PR #486): ``dt`` is 1 and every
time PySD keeps is a whole number, so its float tolerance on times never drops a record,
however long or fine the grid. A flow keeps its value per ``time_unit`` (it is what the
run reports) and is written as an ``<aux>``; the stocks are filled and drained by a hidden
``<flow>`` named ``c__step_<id>``, the flow times ``step`` (its amount in one step), and
``time`` is the grid time correctly rounded, ``(TIME * n / d)`` from the exact step. No
component id starts with ``_``, so a hidden name never meets ``c_<id>``.

Every value is computed where a failure can be named (third review of PR #486): a stock's
``initial`` is a hidden ``<aux>`` ``c__initial_<id>``, so a failure there names its stock,
and the hidden stock ``c__seen``, filled by ``c__seen_each`` (each component times 0),
has PySD compute every component at every step, not only at the records.

The file is built with ``xml.etree.ElementTree``, which escapes ``<``, ``>`` and ``&`` in
the equations.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Callable
from fractions import Fraction

from ithax.model.exact import reported
from ithax.model.model import Model
from ithax.model.sd_expressions import SyntaxProblem, parse, render

__all__ = ["NAMESPACE", "engine_name", "initial_name", "step_name", "xmile_text"]

NAMESPACE = "http://docs.oasis-open.org/xmile/ns/XMILE/v1.0"
_TAGS = {"stock": "stock", "flow": "flow", "auxiliary": "aux"}
_EXPRESSION = {"stock": "initial", "flow": "rate", "auxiliary": "equation"}


def engine_name(component_id: str) -> str:
    """The name XMILE and PySD see for a component (spec 5 "Names in an engine's input")."""
    return f"c_{component_id}"


def xmile_text(
    model: Model,
    parameter: Callable[[str], float],
    steps: int,
    step: Fraction,
    product_version: str,
) -> bytes:
    """The model as an XMILE document run for ``steps`` steps of ``step`` (in
    ``time_unit``) each. ``parameter`` gives the number in the scenario of each parameter
    an expression names; it is asked for no other."""
    ET.register_namespace("", NAMESPACE)
    root = ET.Element(f"{{{NAMESPACE}}}xmile", {"version": "1.0"})
    header = ET.SubElement(root, _tag("header"))
    ET.SubElement(header, _tag("vendor")).text = "Ithax"
    ET.SubElement(header, _tag("product"), {"version": product_version}).text = "Ithax"
    specs = ET.SubElement(
        root, _tag("sim_specs"), {"method": "Euler", "time_units": str(model.time_unit)}
    )
    amount = reported(step)  # a step's share of one time unit, for the hidden flows
    for key, value in (("start", 0), ("stop", steps), ("dt", 1)):
        ET.SubElement(specs, _tag(key)).text = str(value)
    variables = ET.SubElement(ET.SubElement(root, _tag("model")), _tag("variables"))
    initials: list[tuple[str, str]] = []
    for component in model.components:
        tag = "aux" if component.type == "flow" else _TAGS[component.type]
        element = ET.SubElement(variables, _tag(tag), {"name": engine_name(component.id)})
        text = component.settings[_EXPRESSION[component.type]]
        tree = parse(text) if isinstance(text, str) else None
        if tree is None or isinstance(tree, SyntaxProblem):
            raise ValueError(f"component {component.id!r} has no expression that parses")
        # The grid time, correctly rounded: whole steps times the exact step's numerator,
        # over its denominator (review of PR #486: 6 * 0.1 is 0.6000000000000001).
        time = f"(TIME * {step.numerator} / {step.denominator})"
        equation = render(tree, engine_name, parameter, time)
        if component.type == "stock":
            initials.append((component.id, equation))
            equation = initial_name(component.id)
        ET.SubElement(element, _tag("eqn")).text = equation
        if component.type == "flow":
            hidden = ET.SubElement(variables, _tag("flow"), {"name": step_name(component.id)})
            ET.SubElement(hidden, _tag("eqn")).text = f"{engine_name(component.id)} * {amount!r}"
        if component.type == "stock":
            for flow in model.components:
                if flow.type == "flow" and flow.settings.get("to") == component.id:
                    ET.SubElement(element, _tag("inflow")).text = step_name(flow.id)
            for flow in model.components:
                if flow.type == "flow" and flow.settings.get("from") == component.id:
                    ET.SubElement(element, _tag("outflow")).text = step_name(flow.id)
    _hidden(variables, model, initials)
    ET.indent(root)
    body: bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return body + b"\n"


def step_name(component_id: str) -> str:
    """The hidden flow that moves a flow's amount in one step between its stocks."""
    return f"c__step_{component_id}"


def initial_name(component_id: str) -> str:
    """The hidden auxiliary that holds a stock's ``initial``."""
    return f"c__initial_{component_id}"


def _hidden(variables: ET.Element, model: Model, initials: list[tuple[str, str]]) -> None:
    """The stocks' initial values, and ``c__seen`` with its flow, which has PySD compute
    every component at every step."""
    for component_id, equation in initials:
        element = ET.SubElement(variables, _tag("aux"), {"name": initial_name(component_id)})
        ET.SubElement(element, _tag("eqn")).text = equation
    seen = ET.SubElement(variables, _tag("stock"), {"name": "c__seen"})
    ET.SubElement(seen, _tag("eqn")).text = "0"
    ET.SubElement(seen, _tag("inflow")).text = "c__seen_each"
    each = ET.SubElement(variables, _tag("flow"), {"name": "c__seen_each"})
    terms = [f"{engine_name(item.id)} * 0" for item in model.components] or ["0"]
    ET.SubElement(each, _tag("eqn")).text = _balanced_sum(terms)


def _balanced_sum(terms: list[str]) -> str:
    """``terms`` added in pairs, then pairs of pairs, so the sum nests about log2 of their
    number deep, however many components there are (fourth review of PR #486: a flat sum of
    199 terms or more failed in the checked module)."""
    level = terms
    while len(level) > 1:  # bound: each pass halves the number of terms, rounding up
        level = [f"({' + '.join(level[index : index + 2])})" for index in range(0, len(level), 2)]
    return level[0]


def _tag(name: str) -> str:
    return f"{{{NAMESPACE}}}{name}"
