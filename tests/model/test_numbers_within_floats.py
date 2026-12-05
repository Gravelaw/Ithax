"""Every plain number of a ``process`` model is a float (reviews of PR #402; guide rule 8,
the class "a model whole number reaches a float conversion without a range check"). The
engine converts settings to floats, so a whole number beyond about 1.8e308 raised there; the
loader reports it as E123 instead. This test is driven by the validation walk over the
shipped models, not a hand list: every plain-number place it yields (number settings, keyed
values such as ``weights`` and ``matches``, distribution fields of either dimension and
``empirical`` values) is set to 10**309, directly and through a parameter, and the loader
answers with an issue, never a raise. Every number setting of the catalogue must appear in
one of the models, so a setting added later is covered once a model uses it."""

import copy
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from ithax.model.catalogue import DISTRIBUTIONS, PROCESS_TYPES, FieldKind, SettingKind, SettingSpec
from ithax.model.loading import load_document
from ithax.model.units import Dimension
from ithax.model.validation._common import _setting_values

ROOT = Path(__file__).resolve().parents[2]
HUGE = 10**309

#: A source with ``max_items``, which no shipped model sets.
LIMITED = {
    "format_version": "0.1",
    "meta": {"name": "Limited"},
    "domain": "process",
    "components": [
        {
            "id": "arrivals",
            "type": "source",
            "params": {"interarrival": {"dist": "constant", "value": "1 min"}, "max_items": 5},
        },
        {"id": "exit", "type": "sink", "params": {}},
    ],
    "connections": [{"from": "arrivals.out", "to": "exit.in"}],
    "experiments": [{"id": "e", "length": "1 h", "replications": 2, "seed": 1}],
    "run": {"target": "local", "fidelity": "standard"},
}


def documents() -> Iterator[tuple[str, dict[str, Any]]]:
    paths = [
        *sorted((ROOT / "benchmarks").glob("*/model.json")),
        *sorted((ROOT / "examples").glob("*.json")),
        *sorted((ROOT / "templates").rglob("model.json")),
    ]
    for path in paths:
        document = json.loads(path.read_text("utf-8"))
        if isinstance(document, dict) and document.get("domain") == "process":
            yield str(path.relative_to(ROOT)), document
    yield "max_items", LIMITED


def places() -> Iterator[tuple[str, dict[str, Any], tuple[Any, ...], str, str, str]]:
    """Each plain-number place of each model: the model, its path, the component's type,
    the setting's top-level name and the parameter type it takes."""
    for name, document in documents():
        model = load_document(document).model
        assert model is not None, name
        for index, component in enumerate(model.components):
            slots, _, _ = _setting_values(index, component)
            for slot in slots:
                if slot.expects != "quantity":
                    kind = "integer" if slot.expects == "integer" else "number"
                    yield name, document, slot.at, component.type, str(slot.at[3]), kind


PLACES = list(places())


def number_settings() -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()

    def walk(kind: str, spec: SettingSpec, top: str) -> None:
        dimensionless = (
            spec.kind is SettingKind.DISTRIBUTION and spec.dimension is Dimension.DIMENSIONLESS
        )
        if spec.kind is SettingKind.NUMBER or dimensionless:
            found.add((kind, top))
        for field in spec.fields:
            walk(kind, field, top)
        if spec.values is not None:
            walk(kind, spec.values, top)

    for block in PROCESS_TYPES.values():
        for spec in block.settings:
            walk(block.name, spec, spec.name)
    return found


def test_every_number_setting_of_the_catalogue_is_tried() -> None:
    assert number_settings() <= {(kind, top) for _, _, _, kind, top, _ in PLACES}


def set_at(document: dict[str, Any], at: tuple[Any, ...], value: Any) -> None:
    holder: Any = document
    for key in at[:-1]:
        holder = holder[key]
    holder[at[-1]] = value


@pytest.mark.parametrize(
    ("name", "document", "at", "kind"),
    [(name, document, at, kind) for name, document, at, _, _, kind in PLACES],
    ids=[f"{name}:{'/'.join(map(str, at[1:]))}" for name, _, at, _, _, _ in PLACES],
)
def test_a_number_beyond_the_floats_is_e123(
    name: str, document: dict[str, Any], at: tuple[Any, ...], kind: str
) -> None:
    pointer = "/" + "/".join(map(str, at))
    direct = copy.deepcopy(document)
    set_at(direct, at, HUGE)
    found = [(issue.code, issue.path) for issue in load_document(direct).issues]
    assert ("E123", pointer) in found, (name, found)
    bound = copy.deepcopy(document)
    bound.setdefault("parameters", {})["huge"] = {"value": HUGE, "type": kind}
    set_at(bound, at, {"$param": "huge"})
    found = [(issue.code, issue.path) for issue in load_document(bound).issues]
    assert ("E123", pointer) in found, (name, found)


# --- every distribution type in every distribution setting (review of PR #402) -------------
#
# The walk above sees only the distributions the shipped models hold, and none holds a
# normal attribute, whose mean reached a float() in the clipping warning. This part is
# driven by the catalogue: every distribution type, every field of it that takes a plain
# number in a setting (a quantity in a time setting is bounded when read, E141), in every
# distribution setting a shipped model holds, set to 10**309; the full load and the load of
# a partial model (one component that does not build) both answer E123, never a raise.

#: A value for each field that, with the others, makes a valid distribution.
BASELINE = {"value": 1, "mean": 1, "sd": 1, "min": 0, "mode": 1, "max": 2, "shape": 1, "scale": 1}


def distribution_places() -> Iterator[tuple[str, dict[str, Any], tuple[Any, ...], Dimension]]:
    seen: set[tuple[str, tuple[Any, ...]]] = set()
    for name, document in documents():
        model = load_document(document).model
        assert model is not None, name
        for index, component in enumerate(model.components):
            _, uses, _ = _setting_values(index, component)
            for use in uses:
                shape = tuple(part if isinstance(part, str) else 0 for part in use.at[3:])
                if (component.type, shape) not in seen:
                    seen.add((component.type, shape))
                    yield (
                        f"{component.type}/{'/'.join(map(str, use.at[3:]))}",
                        document,
                        use.at,
                        use.dimension,
                    )


def distribution_cases() -> Iterator[
    tuple[str, dict[str, Any], tuple[Any, ...], dict[str, Any], str]
]:
    for place, document, at, dimension in distribution_places():
        plain = dimension is Dimension.DIMENSIONLESS
        for dist, spec in DISTRIBUTIONS.items():
            for field in spec.forms[0]:
                if field.kind is FieldKind.DATA or not (plain or field.kind is FieldKind.NUMBER):
                    continue
                if field.name == "values":
                    distribution: dict[str, Any] = {"dist": dist, "values": [1, HUGE]}
                    yield place, document, at, distribution, "values/1"
                    continue
                distribution = {"dist": dist}
                for other in spec.forms[0]:
                    number = BASELINE[other.name]
                    quantity = other.kind is FieldKind.QUANTITY and not plain
                    distribution[other.name] = f"{number} s" if quantity else number
                distribution[field.name] = HUGE
                yield place, document, at, distribution, field.name


DISTRIBUTION_CASES = list(distribution_cases())


def test_attributes_and_times_are_both_tried() -> None:
    places = {place for place, *_ in DISTRIBUTION_CASES}
    assert any("/attributes/" in place for place in places)
    assert any(place.startswith("server/service") for place in places)


@pytest.mark.parametrize("partial", [False, True])
@pytest.mark.parametrize(
    ("place", "document", "at", "distribution", "field"),
    DISTRIBUTION_CASES,
    ids=[f"{place}:{d['dist']}.{field}" for place, _, _, d, field in DISTRIBUTION_CASES],
)
def test_a_distribution_field_beyond_the_floats_is_e123(
    place: str,
    document: dict[str, Any],
    at: tuple[Any, ...],
    distribution: dict[str, Any],
    field: str,
    partial: bool,
) -> None:
    changed = copy.deepcopy(document)
    set_at(changed, at, distribution)
    if partial:  # a component that does not build: the loader checks the rest alone
        changed["components"].append({"id": "broken", "type": "no_such_type", "params": {}})
    pointer = "/" + "/".join(map(str, at)) + "/" + field
    found = [(issue.code, issue.path) for issue in load_document(changed).issues]
    assert ("E123", pointer) in found, (place, found)
