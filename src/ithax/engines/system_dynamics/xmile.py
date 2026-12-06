"""A ``system_dynamics`` model as an XMILE 1.0 file (spec 5 "System dynamics"; #440).

Each component becomes a ``<stock>``, ``<flow>`` or ``<aux>`` named ``c_<id>``, never its
id, so an id can never be a name XMILE gives a meaning (``dt``, ``time``, function names,
which XMILE matches without regard to case). Each expression is the tree the model layer
checked, rendered by ``ithax.model.sd_expressions.render``, with each parameter as its
number in the scenario. A stock lists the flows that fill it as ``<inflow>`` and those that
drain it as ``<outflow>``; a flow with no ``from`` or ``to`` crosses the model's boundary
there. Times are in the model's ``time_unit``; the method is Euler, PySD's only one.

The file is built with ``xml.etree.ElementTree``, which escapes ``<``, ``>`` and ``&`` in
the equations.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping

from ithax.model.model import Model
from ithax.model.sd_expressions import SyntaxProblem, parse, render

__all__ = ["NAMESPACE", "engine_name", "xmile_text"]

NAMESPACE = "http://docs.oasis-open.org/xmile/ns/XMILE/v1.0"
_TAGS = {"stock": "stock", "flow": "flow", "auxiliary": "aux"}
_EXPRESSION = {"stock": "initial", "flow": "rate", "auxiliary": "equation"}


def engine_name(component_id: str) -> str:
    """The name XMILE and PySD see for a component (spec 5 "Names in an engine's input")."""
    return f"c_{component_id}"


def xmile_text(
    model: Model,
    parameter: Callable[[str], float],
    times: Mapping[str, float],
    product_version: str,
) -> bytes:
    """The model as an XMILE document. ``parameter`` gives each parameter's number in the
    scenario; ``times`` holds ``start``, ``stop`` and ``dt`` in ``time_unit``."""
    ET.register_namespace("", NAMESPACE)
    root = ET.Element(f"{{{NAMESPACE}}}xmile", {"version": "1.0"})
    header = ET.SubElement(root, _tag("header"))
    ET.SubElement(header, _tag("vendor")).text = "Ithax"
    ET.SubElement(header, _tag("product"), {"version": product_version}).text = "Ithax"
    specs = ET.SubElement(
        root, _tag("sim_specs"), {"method": "Euler", "time_units": str(model.time_unit)}
    )
    for key in ("start", "stop", "dt"):
        ET.SubElement(specs, _tag(key)).text = repr(times[key])
    variables = ET.SubElement(ET.SubElement(root, _tag("model")), _tag("variables"))
    for component in model.components:
        element = ET.SubElement(
            variables, _tag(_TAGS[component.type]), {"name": engine_name(component.id)}
        )
        text = component.settings[_EXPRESSION[component.type]]
        tree = parse(text) if isinstance(text, str) else None
        if tree is None or isinstance(tree, SyntaxProblem):
            raise ValueError(f"component {component.id!r} has no expression that parses")
        ET.SubElement(element, _tag("eqn")).text = render(tree, engine_name, parameter)
        if component.type == "stock":
            for flow in model.components:
                if flow.type == "flow" and flow.settings.get("to") == component.id:
                    ET.SubElement(element, _tag("inflow")).text = engine_name(flow.id)
            for flow in model.components:
                if flow.type == "flow" and flow.settings.get("from") == component.id:
                    ET.SubElement(element, _tag("outflow")).text = engine_name(flow.id)
    ET.indent(root)
    body: bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return body + b"\n"


def _tag(name: str) -> str:
    return f"{{{NAMESPACE}}}{name}"
