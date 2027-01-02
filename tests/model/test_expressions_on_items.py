"""The settings that hold an expression on an item, in a model file (#1168)."""

from typing import Any

import pytest

from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.edits import apply_edits
from ithax.model.issues import Issue
from ithax.model.loading import load_document


def workshop(**given: Any) -> dict[str, Any]:
    """Plates of a size go by it to a saw or a laser; ``check`` is a measure, where given."""
    params: dict[str, dict[str, Any]] = {
        "plates": {
            "interarrival": {"dist": "constant", "value": "10 min"},
            "attributes": {"width": {"dist": "constant", "value": 3}},
        },
        "measure": {"set": {"area": "width ^ 2", "big": "area * $scale"}},
        "split": {
            "routes": ["saw", "laser"],
            "rule": "condition",
            "conditions": {"saw": "area > $limit and big >= 1"},
        },
        "saw": {
            "capacity": 1,
            "service": {"dist": "constant", "value": "1 min"},
            "service_factor": "area / $limit",
        },
        "laser": {"time": {"dist": "constant", "value": "1 min"}, "time_factor": "area"},
        "exit": {},
    }
    for name, changed in given.items():
        params.setdefault(name, {}).update(changed)
    kinds = {"plates": "source", "measure": "assign", "split": "branch", "laser": "delay"}
    kinds |= {"saw": "server", "exit": "sink", "check": "measure"}
    links = ["plates.out measure.in", "measure.out split.in", "split.saw saw.in"]
    links += ["split.laser laser.in", "saw.out exit.in"]
    links += (
        ["laser.out check.in", "check.out exit.in"] if "check" in params else ["laser.out exit.in"]
    )
    return {
        "format_version": "0.23",
        "meta": {"name": "Workshop"},
        "domain": "process",
        "parameters": {
            "limit": {"type": "number", "value": 4},
            "scale": {"type": "integer", "value": 2},
            "pause": {"type": "quantity", "value": "1 min"},
        },
        "components": [
            {"id": name, "type": kinds[name], "params": each} for name, each in params.items()
        ],
        "connections": [dict(zip(("from", "to"), link.split(), strict=True)) for link in links],
        "experiments": [{"id": "day", "length": "24 h", "warmup": "0 h", "replications": 2}],
        "run": {"target": "local", "fidelity": "standard"},
    }


def issues(**given: Any) -> list[Issue]:
    return list(load_document(workshop(**given)).issues)


def test_every_place_loads_without_an_issue() -> None:
    assert issues() == []


@pytest.mark.parametrize(
    ("given", "code", "path", "says"),
    [
        ({"measure": {"set": {}}}, "E123", "1/params/set", "no entry"),
        ({"measure": {"set": {"Big area": "1"}}}, "E111", "1/params/set/Big area", ""),
        ({"measure": {"set": {"time": "width"}}}, "E111", "1/params/set/time", "another meaning"),
        ({"measure": {"set": {"and": "width"}}}, "E111", "1/params/set/and", "another meaning"),
        ({"measure": {"set": {"or": "width"}}}, "E111", "1/params/set/or", "another meaning"),
        ({"measure": {"set": {"area": "width +"}}}, "E404", "1/params/set/area", "character 8"),
        ({"measure": {"set": {"area": 3}}}, "E123", "1/params/set/area", "written as text"),
        ({"saw": {"service_factor": "$none"}}, "E150", "3/params/service_factor", "'none'"),
        ({"saw": {"service_factor": "$pause"}}, "E152", "3/params/service_factor", "'pause'"),
        (
            {"split": {"conditions": {"saw": "area"}}},
            "E404",
            "2/params/conditions/saw",
            "the condition 'area'",
        ),
        ({"split": {"conditions": {"saw": None}}}, "E123", "2/params/conditions/saw", ""),
        ({"split": {"conditions": {"drill": "1 > 0"}}}, "E121", "2/params/conditions/drill", ""),
        ({"check": {"time_target": "5 min"}}, "E122", "6/params/since", "measures no time"),
        ({"check": {"since": "saw"}}, "E124", "6/params/since", ""),
        ({"check": {"value": "weight"}}, "W501", "6/params/value", "'weight'"),
        ({"laser": {"time_factor": "lenght"}}, "W501", "4/params/time_factor", "'lenght'"),
        (
            {"split": {"conditions": {"saw": "area > 1 or weight > 2"}}},
            "W501",
            "2/params/conditions/saw",
            "'weight'",
        ),
    ],
)
def test_a_wrong_expression_is_reported_where_it_is(
    given: dict[str, Any], code: str, path: str, says: str
) -> None:
    found = [issue for issue in issues(**given) if issue.code == code]
    assert [issue.path for issue in found] == [f"/components/{path}"]
    assert says in found[0].message


def test_a_parameter_beyond_the_floats_is_refused() -> None:
    document = workshop()
    document["parameters"]["scale"]["value"] = 10**400
    found = [(issue.code, issue.path) for issue in load_document(document).issues]
    assert ("E123", "/components/1/params/set/big") in found


def test_a_branch_by_condition_needs_its_conditions() -> None:
    document = workshop()
    del document["components"][2]["params"]["conditions"]
    assert [issue.code for issue in load_document(document).issues] == ["E122"]


def test_an_older_file_cannot_hold_them() -> None:
    document = workshop() | {"format_version": "0.22"}
    assert {issue.code for issue in load_document(document).issues} == {"E100"}


def test_a_renamed_parameter_is_renamed_in_every_expression() -> None:
    edit = {"edit": "rename_parameter", "id": "limit", "new_id": "most"}
    outcome = apply_edits(workshop(), [edit], PROCESS_TYPES)
    after = outcome.model
    assert after is not None, outcome
    params = {each["id"]: each["params"] for each in after["components"]}
    assert params["split"]["conditions"] == {"saw": "area > $most and big >= 1"}
    assert params["saw"]["service_factor"] == "area / $most"
    assert load_document(after).issues == ()


def test_a_warning_of_load_needs_a_known_time() -> None:
    """An item each 10 min and 20 min of service: too much, unless each item has its own time."""
    slow = {"service": {"dist": "constant", "value": "20 min"}}
    always = {
        "rule": "probability",
        "weights": {"saw": 1, "laser": 0},
        "conditions": {"saw": "1 > 0"},
    }
    document = workshop(saw=slow, split=always)
    assert [issue.code for issue in load_document(document).issues] == []
    del document["components"][3]["params"]["service_factor"]
    assert [issue.code for issue in load_document(document).issues] == ["W201"]


def test_a_pool_is_overloaded_by_what_else_uses_it() -> None:
    """#1168: one server of two alone needs more than the pool; the other's times are the
    items' own."""
    slow = {"service": {"dist": "constant", "value": "20 min"}, "pool": "crew"}
    document = workshop(saw=slow, split={"rule": "probability", "weights": {"saw": 1, "laser": 0}})
    document["components"] += [
        {"id": "crew", "type": "resource_pool", "params": {"capacity": 1}},
        {"id": "last", "type": "server", "params": {"capacity": 5, **slow}},
    ]
    document["connections"] = [
        {"from": "plates.out", "to": "last.in"},
        {"from": "last.out", "to": "measure.in"},
        *document["connections"][1:],
    ]
    found = [issue for issue in load_document(document).issues if issue.code == "W201"]
    assert [issue.component for issue in found] == ["crew"]
    assert "'saw' counted as 0 as the items decide it" in found[0].message


def test_a_server_that_never_works_is_overloaded_whatever_its_factor() -> None:
    document = workshop(split={"rule": "probability", "weights": {"saw": 1, "laser": 0}})
    shift = {"start": "0 h", "end": "24 h", "capacity": 0}
    document["components"].append(
        {"id": "shut", "type": "schedule", "params": {"target": "saw", "shifts": [shift]}}
    )
    found = [issue for issue in load_document(document).issues if issue.code == "W201"]
    assert [issue.component for issue in found] == ["saw"]
    assert "(0 s, counted as 0 since its items decide it)" in found[0].message
