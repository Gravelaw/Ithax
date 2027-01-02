"""Every reference a model file makes to a component or a parameter, in one walk (review
of PR #483: the edits missed the references written inside expressions).

``references`` walks a model file as parsed JSON, the form the edits change, and yields
each place that names a component or a parameter:

- a component setting the catalogue marks ``refers_to`` (a server's ``pool``, a flow's
  ``to``), as text or a list of texts;
- each key of an object setting marked ``keys_refer_to`` (a place's ``distance_to``);
- a ``{"$param": id}`` anywhere in a component's settings;
- an expression setting (``SettingKind.EXPRESSION``, spec 5 "System dynamics"): each
  component it names and each ``$parameter``, read by ``ithax.model.sd_expressions``, the
  parser validation uses, never by matching text;
- a connection's ends;
- an objective's or constraint's metric (``<component>.<measure>``);
- a ``{"$param": id}`` where a plan takes a number: in its variables, its objective, its
  constraints, its tables and its trade-off (#835);
- a scenario's ``set`` and a search's ``variables``, which name parameters.

``ithax.model.edits`` renames and removes through it; ``tests/test_conventions.py`` fails
when the edits look for references by any other means.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from ithax.model.catalogue import BlockType, SettingKind, SettingSpec
from ithax.model.domain import domains
from ithax.model.item_expressions import names_in
from ithax.model.model import Distribution, Model, ParamRef
from ithax.model.sd_expressions import SyntaxProblem, names, parameters, parse

__all__ = ["PARAM_KEY", "Kind", "Reference", "model_references", "references"]

Kind = Literal["component", "parameter"]
#: The one key of an object that stands for a parameter's value.
PARAM_KEY = "$param"


@dataclass(frozen=True)
class Reference:
    """One place in a model file that names ``target``, a component or a parameter.

    ``path`` is the JSON path to the value that holds the name; ``how`` is how it holds
    it: ``"text"`` (the whole value), ``"item"`` (an entry of a list value), ``"param"``
    (a ``{"$param": id}`` object), ``"expression"`` (inside an expression), ``"item
    expression"`` and ``"condition"`` (inside one on an item; #1168), ``"end"`` (a
    connection end, ``<id>.<port>``), ``"metric"`` (``<id>.<measure>``) or ``"key"`` (a
    key of a scenario's ``set``, or of an object setting); ``where`` says the place in plain
    language. ``allowed`` is the component types the place may name, for a setting that names
    a component (a server's ``pool``: a pool), and empty where any component may be named."""

    kind: Kind
    target: str
    path: tuple[str | int, ...]
    how: str
    where: str
    allowed: tuple[str, ...] = ()


def _objects(value: object) -> list[tuple[int, dict[str, Any]]]:
    return (
        [(i, item) for i, item in enumerate(value) if isinstance(item, dict)]
        if isinstance(value, list)
        else []
    )


def references(document: Mapping[str, Any], types: Mapping[str, BlockType]) -> Iterator[Reference]:
    """Every reference in ``document``; ``types`` are its domain's component types. What
    cannot be read (a wrong shape, an expression with a syntax error) names nothing."""
    for index, item in _objects(document.get("components")):
        yield from _component_references(index, item, types)
    for index, connection in _objects(document.get("connections")):
        for end in ("from", "to"):
            value = connection.get(end)
            if isinstance(value, str) and "." in value:
                where = f"connection {index + 1}'s '{end}'"
                at = ("connections", index, end)
                yield Reference("component", value.split(".", 1)[0], at, "end", where)
    for key in ("objectives", "constraints"):
        for index, entry in _objects(document.get(key)):
            metric = entry.get("metric")
            if isinstance(metric, str) and "." in metric:
                where = f"the metric of {key[:-1]} '{entry.get('id')}'"
                at = (key, index, "metric")
                yield Reference("component", metric.split(".", 1)[0], at, "metric", where)
    for index, experiment in _objects(document.get("experiments")):
        yield from _experiment_references(index, experiment)
    if document.get("domain") == "optimization":
        yield from _plan_references(document)


def _plan_references(document: Mapping[str, Any]) -> Iterator[Reference]:
    """The parameters a plan's numbers name, and its scenarios (#835)."""
    for key, noun in (("variables", "variable"), ("constraints", "constraint")):
        for index, item in _objects(document.get(key)):
            yield from _param_objects(item, (key, index), f"{noun} '{item.get('id')}'")
    tables = document.get("tables")
    for name, table in tables.items() if isinstance(tables, dict) else ():
        yield from _param_objects(table, ("tables", name), f"table '{name}'")
    for key, where in (("objective", "the objective"), ("trade_off", "the trade-off")):
        yield from _param_objects(document.get(key), (key,), where)
    yield from _scenario_references(document.get("scenarios"), (), "the plan")


def model_references(model: Model) -> Iterator[Reference]:
    """The references of a built ``model``'s components, the same walk over its typed
    settings (``ParamRef``, tuples, distributions), for validation (#485). Paths are the
    file's, as the loader keeps every component at its index."""
    types = domains()[model.domain].component_types
    for index, component in enumerate(model.components):
        block = types.get(component.type)
        yield from _setting_references(index, component.id, component.settings, block)


def _component_references(
    index: int, item: Mapping[str, Any], types: Mapping[str, BlockType]
) -> Iterator[Reference]:
    params = item.get("params")
    if not isinstance(params, dict):
        return
    kind = item.get("type")
    block = types.get(kind) if isinstance(kind, str) else None
    yield from _setting_references(index, item.get("id"), params, block)


def _setting_references(
    index: int, ident: object, params: Mapping[str, Any], block: BlockType | None
) -> Iterator[Reference]:
    """One component's references, from its settings as written or as built."""
    specs = {spec.name: spec for spec in block.settings} if block else {}
    for name, value in params.items():
        at = ("components", index, "params", name)
        where = f"'{ident}' (its '{name}' setting)"
        spec = specs.get(name)
        if spec is not None and spec.kind is SettingKind.EXPRESSION and isinstance(value, str):
            tree = parse(value)
            if not isinstance(tree, SyntaxProblem):
                for target in names(tree):
                    yield Reference("component", target, at, "expression", where)
                for target in parameters(tree):
                    yield Reference("parameter", target, at, "expression", where)
            continue
        yield from _item_references(spec, value, at, where)
        if spec is not None and spec.refers_to:
            if isinstance(value, str):
                yield Reference("component", value, at, "text", where, spec.refers_to)
            elif isinstance(value, list | tuple):
                for n, entry in enumerate(value):
                    if isinstance(entry, str):
                        yield Reference("component", entry, (*at, n), "item", where, spec.refers_to)
        if spec is not None and spec.keys_refer_to and isinstance(value, Mapping):
            for name in value:
                yield Reference("component", name, (*at, name), "key", where, spec.keys_refer_to)
        yield from _param_objects(value, at, where)


def _item_references(
    spec: SettingSpec | None, value: object, at: tuple[str | int, ...], where: str
) -> Iterator[Reference]:
    if spec is None:
        return
    kind = spec.kind if spec.values is None else spec.values.kind
    for path, _, used in item_texts(spec, value):
        for target in used:
            if kind is SettingKind.CONDITION:
                yield Reference("parameter", target, (*at, *path), "condition", where)
            else:
                yield Reference("parameter", target, (*at, *path), "item expression", where)


def item_texts(
    spec: SettingSpec, value: object
) -> Iterator[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]]:
    """Each expression or condition on an item in a setting (spec 2 "Item expressions"; #1168):
    where it is in the setting, and the attributes and the parameters it names."""
    if spec.kind in _ITEM_KINDS:
        if isinstance(value, str):
            yield ((), *names_in(value, condition=spec.kind is SettingKind.CONDITION))
    elif spec.values is not None and spec.values.kind in _ITEM_KINDS and isinstance(value, Mapping):
        for key, entry in value.items():
            for _, attributes, used in item_texts(spec.values, entry):
                yield (key,), attributes, used


_ITEM_KINDS = (SettingKind.ITEM_EXPRESSION, SettingKind.CONDITION)


def _param_objects(value: object, at: tuple[str | int, ...], where: str) -> Iterator[Reference]:
    """Each ``{"$param": id}`` in ``value`` (a ``ParamRef`` once built), walked with a stack
    (a value's depth is the file's); a built distribution's fields and values are at the
    file's keys."""
    stack: list[tuple[object, tuple[str | int, ...]]] = [(value, at)]
    while stack:  # bound: the values of a finite JSON document
        current, path = stack.pop()
        if isinstance(current, ParamRef):
            yield Reference("parameter", current.parameter, path, "param", where)
        elif isinstance(current, Distribution):
            stack += [(item, (*path, key)) for key, item in current.fields.items()]
            stack += [(item, (*path, "values", n)) for n, item in enumerate(current.values or ())]
        elif isinstance(current, Mapping):
            if list(current) == [PARAM_KEY] and isinstance(current[PARAM_KEY], str):
                yield Reference("parameter", current[PARAM_KEY], path, "param", where)
                continue
            stack += [(item, (*path, key)) for key, item in current.items()]
        elif isinstance(current, list | tuple):
            stack += [(item, (*path, n)) for n, item in enumerate(current)]


def _scenario_references(
    scenarios: object, above: tuple[str | int, ...], owner: str
) -> Iterator[Reference]:
    for number, scenario in _objects(scenarios):
        values = scenario.get("set")
        where = f"the scenario '{scenario.get('id')}' of {owner}"
        for name in values if isinstance(values, dict) else ():
            yield Reference(
                "parameter", name, (*above, "scenarios", number, "set", name), "key", where
            )


def _experiment_references(index: int, experiment: Mapping[str, Any]) -> Iterator[Reference]:
    owner = f"'{experiment.get('id')}'"
    yield from _scenario_references(experiment.get("scenarios"), ("experiments", index), owner)
    search = experiment.get("search")
    variables = search.get("variables") if isinstance(search, dict) else None
    for number, name in enumerate(variables if isinstance(variables, list) else ()):
        if isinstance(name, str):
            place: tuple[str | int, ...] = ("experiments", index, "search", "variables", number)
            where = f"the search of '{experiment.get('id')}'"
            yield Reference("parameter", name, place, "item", where)
