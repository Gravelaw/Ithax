"""``Domain`` and how the installed ones are found (#604). A domain from a package outside the
repository is run in ``tests/engines/test_domain_extension.py``."""

from collections.abc import Iterator
from dataclasses import replace
from importlib.metadata import EntryPoint
from typing import Any

import pytest

from ithax.model import domain as module
from ithax.model.catalogue import PROCESS_TYPES, BlockType, SettingKind, SettingSpec
from ithax.model.domain import (
    ENTRY_POINT_GROUP,
    PRODUCT_DOMAINS,
    TOP_LEVEL_KEYS,
    Domain,
    discover,
    domains,
)
from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.schema import model_schema

HARBOUR = BlockType(
    name="harbour",
    inputs=(),
    outputs=(),
    outputs_from=None,
    settings=(SettingSpec("depth", SettingKind.NUMBER, True),),
    metrics=(),
    description="Where the tide comes in.",
)
TIDES = replace(
    domains()["agent"], name="tides", component_types={"harbour": HARBOUR}, checks=(), warnings=()
)


class Point:
    """An entry point of a package that is not Ithax."""

    value = "moon:DOMAIN"

    def __init__(self, name: str, given: object) -> None:
        self.name, self.given = name, given

    def load(self) -> object:
        return self.given


@pytest.fixture
def points(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    """The entry points that discovery sees beside the product's."""
    extra: list[Any] = []
    own = [EntryPoint(n, f"ithax.model.domains.{n}:DOMAIN", ENTRY_POINT_GROUP) for n in domains()]
    monkeypatch.setattr(module, "entry_points", lambda *, group: [*extra, *own])
    clear()
    yield extra
    clear()


def clear() -> None:
    from ithax.model import schema

    module.installed.cache_clear()
    module.component_types.cache_clear()
    for name in ("_schema", "_validator", "_domain_keys", "_experiment_keys_forbidden"):
        getattr(schema, name).cache_clear()


def test_the_product_s_domains_come_first_and_have_no_problem(points: list[Any]) -> None:
    points.append(Point("a_tide", replace(TIDES, name="a_tide")))
    found = discover()
    assert list(found.items) == [*PRODUCT_DOMAINS, "a_tide"]
    assert found.issues == ()


def test_the_schema_s_keys_are_the_ones_a_domain_may_ask_for() -> None:
    common = {"format_version", "meta", "domain", "run"}
    assert set(TOP_LEVEL_KEYS) == set(model_schema()["properties"]) - common


@pytest.mark.parametrize(
    ("name", "given", "why"),
    [
        ("tides", object(), "it does not name a Domain"),
        ("moon", TIDES, "its domain is named 'tides'"),
        ("process", replace(TIDES, name="process"), "Ithax's own domain has this name"),
        ("chain", replace(TIDES, name="chain"), "a domain cannot be named 'chain'"),
        ("Tides", replace(TIDES, name="Tides"), "a domain cannot be named 'Tides'"),
        ("tides", replace(TIDES, allowed=("moons",)), "a model file has no key 'moons'"),
        ("tides", replace(TIDES, experiments=None), "or neither"),
        ("tides", replace(TIDES, component_types={"pier": HARBOUR}), "'pier' is not described"),
        (
            "tides",
            replace(TIDES, component_types={"server": PROCESS_TYPES["server"]}),
            "the domain 'process' has a component type 'server'",
        ),
    ],
)
def test_a_domain_that_cannot_be_used_is_left_out(
    points: list[Any], name: str, given: object, why: str
) -> None:
    points.append(Point(name, given))
    found = discover()
    assert list(found.items) == list(PRODUCT_DOMAINS)
    [issue] = found.issues
    assert issue.code == "E103" and why in issue.message


def test_two_extensions_do_not_share_a_component_type(points: list[Any]) -> None:
    points += [Point("tides", TIDES), Point("waves", replace(TIDES, name="waves"))]
    found = discover()
    assert list(found.items) == [*PRODUCT_DOMAINS, "tides"]
    assert "the domain 'tides' has a component type 'harbour'" in found.issues[0].message


def tides(**changes: Any) -> tuple[Domain, dict[str, Any]]:
    given = replace(TIDES, **changes)
    pier = {"id": "pier", "type": "harbour", "params": {"depth": 3}}
    model = {"format_version": "0.23", "meta": {"name": "T"}, "domain": "tides"}
    return given, {**model, **given.new_model, "components": [pier]}


def test_a_check_of_an_extension_that_raises_stops_the_model_alone(points: list[Any]) -> None:
    def broken(model: object) -> list[Issue]:
        raise RuntimeError("no moon")

    given, document = tides(checks=(broken,))
    points.append(Point("tides", given))
    result = load_document(document)
    assert result.model is None
    [issue] = result.issues
    assert (issue.code, issue.path) == ("E104", "/domain")
    assert "A check of the domain 'tides' failed: RuntimeError: no moon." in issue.message


def test_a_domain_s_block_is_checked_by_its_description(points: list[Any]) -> None:
    given, document = tides()
    points.append(Point("tides", given))
    assert load_document(document).issues == ()
    document["components"][0]["type"] = "server"
    [issue] = load_document(document).issues
    assert (issue.code, issue.path) == ("E120", "/components/0/type")
    document["connections"] = []
    [issue] = load_document(document).issues
    assert (issue.code, issue.path) == ("E100", "/connections")
