"""``Domain`` and how the installed ones are found (#604). A domain from a package outside the
repository is run in ``tests/engines/test_domain_extension.py``."""

import sys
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
    Experiments,
    discover,
    domains,
)
from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.schema import model_schema
from ithax.model.validation import InstalledEngine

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
DEPTH = HARBOUR.settings[0]


def other(**changes: Any) -> Domain:
    """``TIDES`` with ``changes``, of the declared types or not."""
    return replace(TIDES, **changes)


def starting(**changes: Any) -> Domain:
    return replace(TIDES, new_model={**TIDES.new_model, **changes})


DAY = {"length": "1 d", "time_step": "1 h"}


def experimenting(**how: Any) -> Domain:
    """``TIDES`` whose experiments run as ``how`` says."""
    return replace(TIDES, experiments=Experiments(**how))


def depth(**changes: Any) -> SettingSpec:
    return replace(DEPTH, **changes)


def block(**changes: Any) -> Domain:
    """``TIDES`` with its component type described otherwise."""
    return replace(TIDES, component_types={"harbour": replace(HARBOUR, **changes)})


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
        ("tides", other(checks=print), "its 'checks' is not of the type"),
        ("tides", other(words=3), "its 'words' is not of the type"),
        ("tides", other(model_measures=None), "its 'model_measures' is not"),
        ("tides", block(settings=HARBOUR.settings[0]), "'component_types.harbour.settings' is not"),
        ("tides", block(settings=("depth",)), "'component_types.harbour.settings.0' is not"),
        ("tides", block(settings=(depth(minimum="0"),)), "settings.0.minimum' is not"),
        ("tides", block(settings=(depth(kind=SettingKind.QUANTITY),)), "no 'dimension'"),
        ("tides", block(since="0.23"), "a 'since' is not a minor"),
        ("tides", replace(TIDES, since="99"), "a 'since' is not a minor"),
        ("tides", replace(TIDES, words=" "), "it has no words"),
        (
            "tides",
            starting(components={}),
            "a new model does not fit the model file at 'components'",
        ),
        ("tides", starting(components=[1]), "does not fit the model file at 'components/0'"),
        ("tides", starting(seas=[]), "'seas' was unexpected"),
        ("tides", starting(domain="process", connections=[]), "sets 'domain'"),
        (
            "tides",
            experimenting(new={**DAY, "tide": 1}, stepped=True),
            "a new experiment does not fit",
        ),
        ("tides", experimenting(new=DAY), "'experiments/0/time_step'"),
        (
            "tides",
            experimenting(new={**DAY, "replications": 3}, stepped=True, deterministic=True),
            "experiments/0/replications",
        ),
        ("tides", starting(parameters=[]), "does not fit the model file at 'parameters'"),
        (
            "tides",
            replace(TIDES, experiments=Experiments(new={"length": "1 d"}, stepped=True)),
            "'time_step' is a required property",
        ),
        ("tides", replace(TIDES, every_check=True), "or have ports"),
        ("tides", replace(TIDES, program=True), "or have ports"),
        ("tides", replace(TIDES, allowed=("connections",)), "or have 'connections'"),
        ("tides", replace(TIDES, new_model={"components": object()}), "is not JSON"),
        (
            "tides",
            replace(TIDES, new_model={"components": []}),
            "'experiments' is a required property",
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


def test_a_refused_domain_takes_no_component_type(points: list[Any]) -> None:
    both = {"harbour": HARBOUR, "server": PROCESS_TYPES["server"]}
    points += [Point("a", replace(TIDES, name="a", component_types=both)), Point("tides", TIDES)]
    assert list(discover().items) == [*PRODUCT_DOMAINS, "tides"]


def raises(model: object) -> list[Issue]:
    raise RuntimeError("no moon")


@pytest.mark.parametrize(
    ("check", "why"),
    [
        (raises, "RuntimeError: no moon"),
        (lambda _: sys.exit(3), "SystemExit: 3"),
        (lambda _: None, "TypeError: it did not give a list of issues"),
        (lambda _: ["bad"], "TypeError: it did not give a list of issues"),
    ],
)
def test_a_check_of_an_extension_that_fails_stops_the_model_alone(
    points: list[Any], check: Any, why: str
) -> None:
    given, document = tides(checks=(check,))
    points.append(Point("tides", given))
    result = load_document(document)
    assert result.model is None
    [issue] = result.issues
    assert (issue.code, issue.path) == ("E104", "/domain")
    assert f"A check of the domain 'tides' failed: {why}" in issue.message


def test_the_user_s_interrupt_is_not_a_check_s_error(points: list[Any]) -> None:
    def stopped(model: object) -> list[Issue]:
        raise KeyboardInterrupt

    given, document = tides(checks=(stopped,))
    points.append(Point("tides", given))
    with pytest.raises(KeyboardInterrupt):
        load_document(document)


def test_a_limit_on_a_measure_of_an_unknown_kind_takes_any_value(points: list[Any]) -> None:
    given, document = tides(
        component_types={"harbour": replace(HARBOUR, metrics=("ships",))},
        experiments=Experiments(new={"length": "1 d"}),
        new_model={"components": [], "experiments": [{"id": "base", "length": "1 d"}]},
        required=("components", "experiments"),
        allowed=("constraints",),
    )
    points.append(Point("tides", given))
    limit = {"id": "few", "metric": "pier.ships", "op": "<=", "value": 3}
    assert load_document({**document, "constraints": [limit]}).issues == ()


@pytest.mark.parametrize("engines", [None, (InstalledEngine("simpy", ("process", "gone")),)])
def test_a_misspelled_domain_is_told_the_ones_there_are(engines: Any) -> None:
    [issue] = load_document({**tides()[1], "domain": "proces"}, engines=engines).issues
    assert (issue.code, issue.path) == ("E102", "/domain")
    assert issue.hint.startswith("Set 'domain' to ") and "'process'" in issue.hint
    assert "gone" not in issue.hint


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
