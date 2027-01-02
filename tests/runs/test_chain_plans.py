"""A model that is solved once as a member of a chain (#1159): a plan runs without an
experiment, passes its objective or a decision on, and takes its parameters from a link."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.loading import load_text
from ithax.model.model import ChainLink
from ithax.runs.chain import ChainRun, _answer, _NoValue
from ithax.runs.manifest import read_manifest
from ithax.runs.targets import LocalTarget, now
from ithax.strict_json import encode_json, read_json_object_file
from routing_models import changed, day


def demand() -> dict[str, Any]:
    """People who come in an hour: 40 now, and 2 more each day."""
    return {
        "format_version": "0.23",
        "meta": {"name": "Demand"},
        "domain": "system_dynamics",
        "time_unit": "d",
        "parameters": {},
        "components": [
            {"id": "people", "type": "stock", "params": {"initial": "40"}},
            {"id": "more", "type": "flow", "params": {"from": None, "to": "people", "rate": "2"}},
        ],
        "experiments": [{"id": "base", "length": "10 d", "time_step": "1 d"}],
    }


def crew(**more: Any) -> dict[str, Any]:
    """The cheapest crew, at 20 each an hour: one serves 16 people an hour."""
    return {
        "format_version": "0.23",
        "meta": {"name": "Crew"},
        "domain": "optimization",
        "parameters": {"people": {"type": "number", "value": 30}},
        "variables": [{"id": "clerks", "type": "integer", "lower": 0, "upper": 10}],
        "constraints": [
            {
                "id": "enough",
                "linear": {"clerks": 16},
                "op": ">=",
                "rhs": {"$param": "people"},
            }
        ],
        "objective": {"sense": "minimize", "linear": {"clerks": 20}},
        **more,
    }


def shop() -> dict[str, Any]:
    """One comes each minute and takes 3 minutes and 45 seconds, always."""
    return {
        "format_version": "0.23",
        "meta": {"name": "Shop"},
        "domain": "process",
        "parameters": {
            "clerks": {"type": "integer", "value": 9},
            "cost": {"type": "number", "value": 0},
        },
        "components": [
            {
                "id": "people",
                "type": "source",
                "params": {"interarrival": {"dist": "constant", "value": "1 min"}},
            },
            {
                "id": "desk",
                "type": "server",
                "params": {
                    "capacity": {"$param": "clerks"},
                    "service": {"dist": "constant", "value": "3.75 min"},
                },
            },
            {"id": "out", "type": "sink", "params": {}},
        ],
        "connections": [
            {"from": "people.out", "to": "desk.in"},
            {"from": "desk.out", "to": "out.in"},
        ],
        "experiments": [{"id": "base", "length": "5 h", "warmup": "1 h", "replications": 2}],
    }


def link(start: dict[str, str], end: dict[str, str], **more: Any) -> dict[str, Any]:
    return {"from": start, "to": end, **more}


CLERKS = link({"model": "crew", "variable": "clerks"}, {"model": "shop", "parameter": "clerks"})
COST = link({"model": "crew", "metric": "objective"}, {"model": "shop", "parameter": "cost"})
PEOPLE = link(
    {"model": "demand", "metric": "people.value.final"}, {"model": "crew", "parameter": "people"}
)


def chain(models: dict[str, dict[str, Any]], *links: dict[str, Any]) -> bytes:
    members = [
        {"id": name, **({"experiment": "base"} if "experiments" in model else {}), "model": model}
        for name, model in models.items()
    ]
    return encode_json(
        {
            "format_version": "0.23",
            "meta": {"name": "Plan, then try"},
            "domain": "chain",
            "models": members,
            "links": list(links),
        }
    )


def started(root: Path, raw: bytes) -> ChainRun:
    loaded = load_text(raw)
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    return ChainRun(LocalTarget(root), raw, loaded.model, now=now)


def test_a_forecast_feeds_a_plan_whose_crew_is_then_simulated(tmp_path: Path) -> None:
    """By hand: 40 + 10 x 2 = 60 people an hour; 60 / 16 = 3.75, so 4 clerks at 80 an hour.
    One person a minute, each 3.75 minutes, keeps 3.75 of the 4 busy: 0.9375."""
    raw = chain({"shop": shop(), "crew": crew(), "demand": demand()}, CLERKS, COST, PEOPLE)
    run = started(tmp_path, raw)
    assert run.execute() == "done", run.manifest["error"]
    members = run.manifest["chain"]["members"]
    assert [(item["id"], item["experiment_id"]) for item in members] == [
        ("demand", "base"),
        ("crew", None),
        ("shop", "base"),
    ]
    given = [
        [(each["member"], each["metric"], each["variable"], each["value"]) for each in item]
        for item in (member["inputs"] for member in members)
    ]
    assert given == [
        [],
        [("demand", "people.value.final", None, 60)],
        [("crew", None, "clerks", 4), ("crew", "objective", None, 80)],
    ]
    plan, tried = (tmp_path / member["run_id"] for member in members[1:])
    assert read_json_object_file(plan / "summary.json")["variables"] == {"clerks": 4}
    ran = json.loads((tried / "model.json").read_text("utf-8"))
    assert json.dumps(ran["parameters"]["clerks"]["value"]) == "4"
    metrics = read_json_object_file(tried / "summary.json")["scenarios"]["default"]["metrics"]
    assert metrics["desk.utilization"]["mean"] == pytest.approx(0.9375, abs=1e-9)
    clerks, cost = read_manifest(tried)["chain_inputs"]
    assert (clerks["variable"], clerks["statistic"], clerks["run_id"]) == (
        "clerks",
        None,
        members[1]["run_id"],
    )
    assert (cost["metric"], cost["value"]) == ("objective", 80)


def test_a_plan_nothing_feeds_is_reused_and_passes_the_answer_of_the_model_as_written(
    tmp_path: Path,
) -> None:
    busy = crew(scenarios=[{"id": "busy", "set": {"people": 100}}])
    raw = chain({"crew": busy, "shop": shop()}, CLERKS)
    for reused in (False, True):
        run = started(tmp_path, raw)
        assert run.execute() == "done", run.manifest["error"]
        plan, tried = run.manifest["chain"]["members"]
        assert plan["reused"] is reused
        assert tried["inputs"][0]["value"] == 2  # 30 people need two; the busy scenario, seven


NO_PLAN = {"linear": {"clerks": 1}, "op": "<=", "rhs": 1, "id": "few"}


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        (
            {"constraints": [*crew()["constraints"], NO_PLAN]},
            "its limits cannot all be met, so it has no plan",
        ),
        (
            {
                "variables": [{"id": "clerks", "type": "integer", "lower": 0}],
                "objective": {"sense": "maximize", "linear": {"clerks": 1}},
            },
            "its goal can be improved without limit, so it has no best plan",
        ),
    ],
)
@pytest.mark.parametrize("taken", [CLERKS, COST])
def test_a_link_from_a_plan_without_an_answer_fails_with_the_reason(
    tmp_path: Path, changes: dict[str, Any], why: str, taken: dict[str, Any]
) -> None:
    run = started(tmp_path, chain({"crew": crew(**changes), "shop": shop()}, taken))
    assert run.execute() == "failed"
    error = run.manifest["error"]
    plan = run.manifest["chain"]["members"][0]["run_id"]
    assert (error["code"], error["path"]) == ("E422", "/links/0")
    assert error["message"] == (
        f"Member 'crew' of the chain (run {plan}) gave no value to pass on: {why}."
    )
    assert error["hint"] == "Open that run's results: they say what to change in its model."


def test_a_plan_whose_results_lack_what_a_link_takes_is_solved_again(tmp_path: Path) -> None:
    raw = chain({"crew": crew(), "shop": shop()}, CLERKS)
    first = started(tmp_path, raw)
    assert first.execute() == "done"
    held = tmp_path / first.manifest["chain"]["members"][0]["run_id"] / "summary.json"
    held.write_bytes(encode_json({"status": "optimal", "objective": 40, "variables": []}))
    run = started(tmp_path, raw)
    assert run.execute() == "done"
    assert run.manifest["chain"]["members"][0]["reused"] is False


def test_an_answer_that_is_not_there_gives_no_value() -> None:
    link = ChainLink("crew", None, "shop", "clerks", None, "clerks")
    upstream = {"run_id": "r1", "summary": {"status": 3, "variables": {"clerks": "two"}}}
    with pytest.raises(_NoValue) as raised:
        _answer(link, 0, upstream)
    assert "its summary holds no finite value of 'clerks'" in raised.value.issue.message


def test_a_member_refused_for_what_it_was_given_says_what_that_was(tmp_path: Path) -> None:
    """A shop with no clerk is refused: the plan needs none for nobody."""
    nobody = crew(parameters={"people": {"type": "number", "value": 0}})
    run = started(tmp_path, chain({"crew": nobody, "shop": shop()}, CLERKS))
    assert run.execute() == "failed"
    tried = run.manifest["chain"]["members"][1]
    assert tried["run_id"] is None
    assert [item["value"] for item in tried["inputs"]] == [0]


@pytest.mark.parametrize("most", [None, 9])
def test_a_routing_model_passes_what_its_routes_cost(tmp_path: Path, most: int | None) -> None:
    routes = day() if most is None else changed(day(), "van", max_distance=most)
    taken = link({"model": "day", "metric": "objective"}, {"model": "shop", "parameter": "cost"})
    run = started(tmp_path, chain({"day": routes, "shop": shop()}, taken))
    ended = run.execute()
    plan, tried = run.manifest["chain"]["members"]
    held = read_json_object_file(tmp_path / plan["run_id"] / "summary.json")
    if most is None:
        assert ended == "done", run.manifest["error"]
        assert tried["inputs"][0]["value"] == held["objective"] > 0
    else:
        assert ended == "failed"
        assert "its search found no plan that keeps every limit" in run.manifest["error"]["message"]


def test_one_decision_of_many_feeds_a_quantity(tmp_path: Path) -> None:
    """An indexed decision is named as the results name it, and a plain number is read in the
    link's unit."""
    plan = crew(
        sets={"desk": ["front", "back"]},
        variables=[{"id": "minutes", "type": "continuous", "over": ["desk"], "lower": 2.5}],
        constraints=[],
        objective={"sense": "minimize", "terms": [{"variable": "minutes"}]},
    )
    place = shop()
    place["parameters"]["clerks"]["value"] = 4
    place["parameters"]["service"] = {"type": "quantity", "value": "1 min"}
    place["components"][1]["params"]["service"]["value"] = {"$param": "service"}
    taken = link(
        {"model": "crew", "variable": "minutes[back]"},
        {"model": "shop", "parameter": "service"},
        unit="min",
    )
    run = started(tmp_path, chain({"crew": plan, "shop": place}, taken))
    assert run.execute() == "done", run.manifest["error"]
    tried = tmp_path / run.manifest["chain"]["members"][1]["run_id"]
    metrics = read_json_object_file(tried / "summary.json")["scenarios"]["default"]["metrics"]
    assert metrics["desk.utilization"]["mean"] == pytest.approx(2.5 / 4, abs=1e-9)
