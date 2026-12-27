"""A ``routing`` model: what it holds and what is refused (``docs/specs/domains/routing.md``;
#627)."""

from typing import Any

import pytest

from ithax.model.catalogue import ROUTING_TYPES
from ithax.model.edits import apply_edits
from ithax.model.loading import load_document
from ithax.model.validation import InstalledEngine
from routing_models import changed, day, part, routing, table

ENGINES = (InstalledEngine("pyvrp", ("routing",)),)


def found(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in load_document(document, engines=ENGINES).issues]


def test_a_model_loads_with_every_setting_in_base_units() -> None:
    loaded = load_document(day(), engines=ENGINES)
    assert loaded.issues == ()
    assert loaded.model is not None
    van = loaded.model.components[3].settings
    assert van["speed"].magnitude * 3600 == 50  # type: ignore[union-attr]
    assert found(table()) == []


def test_a_file_of_an_older_format_has_no_routing() -> None:
    assert found({**day(), "format_version": "0.22"}) == [("E100", "/domain")]


@pytest.mark.parametrize("given", [(), ("yard",), ("yard", "bakery"), ("van", "yard")])
def test_a_model_without_all_three_parts_has_nothing_to_plan(given: tuple[str, ...]) -> None:
    document = day()
    document["components"] = [item for item in document["components"] if item["id"] in given]
    [issue] = load_document(document, engines=ENGINES).issues
    assert (issue.code, issue.path) == ("E550", "/components")
    for name, ident in (("depot", "yard"), ("stop", "bakery"), ("vehicle", "van")):
        assert (f"a {name}" in issue.message) == (ident not in given)


def test_more_stops_than_one_plan_takes() -> None:
    stops = [part(f"s{n}", "stop", x=n, y=0) for n in range(1001)]
    document = routing(
        part("yard", "depot", x=0, y=0), *stops, part("van", "vehicle", start="yard")
    )
    assert found(document) == [("E551", "/components/1001")]
    del document["components"][5]
    assert found(document) == []


@pytest.mark.parametrize(
    ("ident", "params", "expected"),
    [
        ("bakery", {"latest": "59 min"}, [("E552", "/components/1/params/latest")]),
        ("bakery", {"latest": "1 h"}, []),
        ("van", {"latest": "0 s"}, [("E552", "/components/3/params/latest")]),
        ("van", {"earliest": "8 h", "latest": "8 h"}, [("E552", "/components/3/params/latest")]),
        ("van", {"earliest": "8 h", "latest": "9 h"}, []),
        ("school", {"x": None}, [("E122", "/components/2/params/x")]),
        ("yard", {"y": None}, [("E122", "/components/0/params/y")]),
        ("van", {"speed": None}, [("E122", "/components/3/params/speed")]),
        ("van", {"speed": "0 1/h"}, [("E123", "/components/3/params/speed")]),
        (
            "van",
            {"distance_cost": 0, "time_cost": None},
            [("E553", "/components/3/params/distance_cost")],
        ),
        ("van", {"distance_cost": 0}, []),
        ("van", {"start": "school"}, [("E124", "/components/3/params/start")]),
        ("van", {"end": "gone"}, [("E124", "/components/3/params/end")]),
        ("van", {"count": 0}, [("E123", "/components/3/params/count")]),
        ("van", {"count": 1.5}, [("E123", "/components/3/params/count")]),
        ("school", {"demand": -1}, [("E123", "/components/2/params/demand")]),
        ("school", {"demand": 1e-10}, [("E123", "/components/2/params/demand")]),
        ("school", {"x": -2e12}, [("E123", "/components/2/params/x")]),
        ("school", {"service": "1e10 h"}, [("E123", "/components/2/params/service")]),
        ("school", {"demand": 4}, [("W550", "/components/2/params/demand")]),
        ("school", {"demand": 2}, [("W550", "/components")]),
        ("van", {"capacity": None}, []),
        ("van", {"colour": "red"}, [("E121", "/components/3/params/colour")]),
        ("van", {"capacity": {"$param": "gone"}}, [("E150", "/components/3/params/capacity")]),
        ("van", {"count": {"$param": "gone"}}, [("E150", "/components/3/params/count")]),
    ],
)
def test_a_setting_that_cannot_be_meant_has_an_issue_at_its_place(
    ident: str, params: dict[str, Any], expected: list[tuple[str, str]]
) -> None:
    assert found(changed(day(), ident, **params)) == expected


@pytest.mark.parametrize(
    ("ident", "params"),
    [
        ("bakery", {"earliest": "1 h"}),
        ("bakery", {"latest": "1 h"}),
        ("van", {"latest": "1 h"}),
        ("van", {"max_time": "1 h"}),
        ("van", {"time_cost": "1 1/h"}),
    ],
)
def test_a_speed_is_asked_for_only_where_time_counts(ident: str, params: dict[str, Any]) -> None:
    document = changed(day(), "van", speed=None, time_cost=None)
    changed(document, "bakery", earliest=None, latest=None)
    assert found(document) == []
    assert found(changed(document, ident, **params)) == [("E122", "/components/3/params/speed")]
    times = changed(document, "yard", time_to={"school": "5 min"})
    assert found(times) == []


@pytest.mark.parametrize(
    ("ident", "params", "expected"),
    [
        ("yard", {"distance_to": {"gone": 5}, "time_to": None}, ("E124", "distance_to/gone")),
        ("yard", {"distance_to": {"van": 5}, "time_to": None}, ("E124", "distance_to/van")),
        ("yard", {"distance_to": {"bakery": -5}}, ("E123", "distance_to/bakery")),
        ("yard", {"distance_to": {"bakery": 5, "yard": 2}}, ("E123", "distance_to/yard")),
        ("yard", {"distance_to": {"bakery": 5, "yard": 0}}, None),
        ("yard", {"time_to": None}, ("E122", "time_to/bakery")),
        ("yard", {"distance_to": None}, ("E122", "distance_to/bakery")),
        ("yard", {"distance_to": 5}, ("E123", "distance_to")),
    ],
)
def test_a_table_has_an_issue_at_the_way_that_is_wrong(
    ident: str, params: dict[str, Any], expected: tuple[str, str] | None
) -> None:
    issues = found(changed(table(), ident, **params))
    if expected is None:
        assert issues == []
    else:
        code, place = expected
        assert (code, f"/components/0/params/{place}") in issues


def test_a_parameter_can_set_a_number() -> None:
    document = changed(day(), "van", capacity={"$param": "room"})
    document["parameters"] = {"room": {"type": "integer", "value": 3}}
    assert found(document) == []
    document["parameters"]["room"]["value"] = 1
    assert found(document) == [("W550", "/components/1/params/demand")]


def edited(document: dict[str, Any], **edit: Any) -> dict[str, Any]:
    outcome = apply_edits(document, [edit], ROUTING_TYPES)
    assert outcome.issues == () and outcome.model is not None
    return outcome.model


def test_an_edit_renames_and_removes_the_ways_to_a_place() -> None:
    after = edited(table(), edit="rename_component", id="bakery", new_id="baker")
    assert after["components"][0]["params"] == {
        "distance_to": {"baker": 5},
        "time_to": {"baker": "6 min"},
    }
    assert found(after) == []
    after = edited(table(), edit="remove_component", id="bakery")
    assert after["components"][0]["params"] == {"distance_to": {}, "time_to": {}}


def test_a_rename_keeps_the_order_and_drops_a_way_to_nowhere() -> None:
    document = changed(table(), "yard", distance_to={"bakery": 5, "baker": 9, "far": 7})
    after = edited(document, edit="rename_component", id="bakery", new_id="baker")
    row = after["components"][0]["params"]["distance_to"]
    assert list(row.items()) == [("baker", 5), ("far", 7)]
