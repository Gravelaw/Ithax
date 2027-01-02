"""The finding rules of spec 4 "Finding rules" (AKS-117).

Spec 4's acceptance row "Each finding rule fires on its `_fires` fixture and is silent on its
`_silent` fixture" (M8), with the wording of spec 4's patterns as the research note
``docs/research/spec-4-findings-wording.md`` reads them, the thresholds as an input with
spec 4's defaults, n_required and its rounding, and the same findings for the same input.

The fixtures are real runs (``tests/findings/make_fixtures.py``); cases no example
exercises are made here by editing a copy of a fixture's summary or model, as each test
says.
"""

import json
import threading
from collections.abc import Mapping
from dataclasses import replace
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

import pytest
from findings_support import Run, read_run

from ithax.engines.optimize.adapter import ALTERNATE_OPTIMA, HighsAdapter
from ithax.engines.process.adapter import ProcessAdapter
from ithax.findings import (
    BLANK,
    DEFAULT_THRESHOLDS,
    RULES,
    Finding,
    KeyMeasure,
    Thresholds,
    find,
    n_required,
)
from ithax.findings.rules import _cannot_tell_apart, _reaching, _Units, key_metrics
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.validation import load_issues
from ithax.runs.manager import run_experiment

LINE_WAIT = (
    "The estimate of the average wait at weld is still uncertain: 15.7 min plus or minus "
    "2.09 min. About 60 repeat runs would be needed for a 10% interval."
)


def rules_of(found: list[Finding]) -> list[str]:
    return [item.rule for item in found]


def besides(found: list[Finding]) -> list[Finding]:
    """The findings besides ``answer`` and ``busiest``, which nearly every run has."""
    return [item for item in found if item.rule not in ("answer", "busiest")]


#: The fixtures of a rule that has none of its own: other rules' runs show it.
FIXTURES = {
    "answer_fires": "bottleneck_silent",
    "answer_silent": "optimization_result_fires",
    "busiest_fires": "pool_use_silent",
    "busiest_silent": "bottleneck_fires",
    "no_answer_silent": "below_zero_fires",
}


def texts(found: list[Finding], rule: str) -> list[str]:
    return [item.text for item in found if item.rule == rule]


# --- the acceptance row --------------------------------------------------------------------


@pytest.mark.parametrize("rule", RULES)
def test_each_rule_fires_on_its_fires_fixture(rule: str) -> None:
    summary, model = read_run(FIXTURES.get(f"{rule}_fires", f"{rule}_fires"))
    assert rule in rules_of(find(summary, model))


@pytest.mark.parametrize("rule", RULES)
def test_each_rule_is_silent_on_its_silent_fixture(rule: str) -> None:
    summary, model = read_run(FIXTURES.get(f"{rule}_silent", f"{rule}_silent"))
    assert rule not in rules_of(find(summary, model))


def test_the_rules_are_those_of_spec_4() -> None:
    assert RULES == (
        "bottleneck",
        "unstable",
        "lost_items",
        "below_zero",
        "unfinished",
        "idle_capacity",
        "pool_use",
        "not_enough_runs",
        "optimization_result",
        "sketch_preview",
        "answer",
        "busiest",
        "no_answer",
    )


def test_the_three_machine_line_fires_bottleneck_and_not_enough_runs() -> None:
    summary, model = read_run("bottleneck_fires")
    found = besides(find(summary, model))
    assert [item.as_dict() for item in found] == [
        {
            "rule": "bottleneck",
            "severity": "info",
            "component": "weld",
            "scenario": "default",
            "text": "weld is the bottleneck: busy 90% of the time, with an average wait of "
            "15.7 min.",
            "evidence": {
                "weld.utilization": summary["scenarios"]["default"]["metrics"]["weld.utilization"][
                    "mean"
                ],
                "weld.wait.mean": summary["scenarios"]["default"]["metrics"]["weld.wait.mean"][
                    "mean"
                ],
            },
        },
        {
            "rule": "not_enough_runs",
            "severity": "warning",
            "component": None,
            "scenario": "default",
            "text": LINE_WAIT,
            "evidence": {
                "weld.wait.mean": summary["scenarios"]["default"]["metrics"]["weld.wait.mean"],
                "n_required": 60,
            },
        },
    ]


def test_the_coffee_shop_fires_nothing_more_than_its_answer() -> None:
    summary, model = read_run("bottleneck_silent")
    assert besides(find(summary, model)) == []


def test_the_fixtures_hold_the_measured_values_logged_in_decisions() -> None:
    """The utilizations and half-widths recorded in docs/DECISIONS.md (AKS-117) and spec 4."""
    line = read_run("bottleneck_fires")[0]["scenarios"]["default"]["metrics"]
    assert round(line["weld.utilization"]["mean"], 3) == 0.901
    assert round(
        100 * line["weld.wait.mean"]["half_width"] / line["weld.wait.mean"]["mean"], 1
    ) == (13.3)
    shop = read_run("bottleneck_silent")[0]["scenarios"]["default"]["metrics"]
    assert round(shop["till.utilization"]["mean"], 3) == 0.748
    assert round(
        100 * shop["till.wait.mean"]["half_width"] / shop["till.wait.mean"]["mean"], 1
    ) == (3.4)


# --- thresholds ----------------------------------------------------------------------------


def test_the_default_thresholds_are_spec_4s() -> None:
    assert Thresholds() == DEFAULT_THRESHOLDS
    assert DEFAULT_THRESHOLDS.bottleneck_utilization == 0.85
    assert DEFAULT_THRESHOLDS.idle_utilization == 0.30
    assert DEFAULT_THRESHOLDS.relative_half_width == 0.10
    assert DEFAULT_THRESHOLDS.min_time_s == 60.0
    assert DEFAULT_THRESHOLDS.min_rate_per_s == 1 / 3600


@pytest.mark.parametrize(
    ("name", "thresholds", "rule", "fires"),
    [
        ("bottleneck_fires", Thresholds(bottleneck_utilization=0.95), "bottleneck", False),
        ("bottleneck_silent", Thresholds(bottleneck_utilization=0.70), "bottleneck", True),
        ("idle_capacity_fires", Thresholds(idle_utilization=0.20), "idle_capacity", False),
        ("idle_capacity_silent", Thresholds(idle_utilization=0.80), "idle_capacity", True),
        ("not_enough_runs_fires", Thresholds(relative_half_width=0.15), "not_enough_runs", False),
        ("not_enough_runs_fires", Thresholds(min_time_s=1000.0), "not_enough_runs", False),
        ("not_enough_runs_silent", Thresholds(relative_half_width=0.03), "not_enough_runs", True),
    ],
)
def test_changing_a_threshold_changes_the_outcome(
    name: str, thresholds: Thresholds, rule: str, fires: bool
) -> None:
    summary, model = read_run(name)
    assert (rule in rules_of(find(summary, model))) is not fires
    assert (rule in rules_of(find(summary, model, thresholds))) is fires


@pytest.mark.parametrize(
    "changes",
    [
        {"bottleneck_utilization": 1.5},
        {"bottleneck_utilization": -0.1},
        {"idle_utilization": 1.01},
        {"relative_half_width": 0.0},
        {"min_time_s": -1.0},
        {"min_rate_per_s": float("nan")},
        {"bottleneck_utilization": True},
    ],
)
def test_a_threshold_out_of_range_is_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="threshold"):
        Thresholds(**changes)


# --- bottleneck ----------------------------------------------------------------------------


def test_bottleneck_at_exactly_the_threshold_fires() -> None:
    summary, model = read_run("bottleneck_fires")
    utilization = summary["scenarios"]["default"]["metrics"]["weld.utilization"]["mean"]
    assert "bottleneck" in rules_of(find(summary, model, Thresholds(utilization)))
    above = Thresholds(bottleneck_utilization=min(1.0, utilization + 1e-9))
    assert "bottleneck" not in rules_of(find(summary, model, above))


def test_a_utilization_tie_goes_to_the_longest_mean_wait_then_the_first_server() -> None:
    summary, model = read_run("bottleneck_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    metrics["cut.utilization"]["mean"] = metrics["weld.utilization"]["mean"]
    metrics["cut.wait.mean"]["mean"] = 2000.0
    found = [item for item in find(summary, model) if item.rule == "bottleneck"]
    assert [item.component for item in found] == ["cut"]
    metrics["cut.wait.mean"]["mean"] = metrics["weld.wait.mean"]["mean"]
    found = [item for item in find(summary, model) if item.rule == "bottleneck"]
    assert [item.component for item in found] == ["cut"]
    metrics["cut.wait.mean"]["mean"] = None
    found = [item for item in find(summary, model) if item.rule == "bottleneck"]
    assert [item.component for item in found] == ["weld"]


def test_a_bottleneck_without_a_measured_wait_says_only_how_busy_it_is() -> None:
    summary, model = read_run("bottleneck_fires")
    summary["scenarios"]["default"]["metrics"]["weld.wait.mean"]["mean"] = None
    found = [item for item in find(summary, model) if item.rule == "bottleneck"]
    assert found[0].text == "weld is the bottleneck: busy 90% of the time."
    assert found[0].evidence == {
        "weld.utilization": summary["scenarios"]["default"]["metrics"]["weld.utilization"]["mean"],
        "weld.wait.mean": None,
    }


def without_a_queue(server: str) -> Any:
    def change(document: dict[str, Any]) -> None:
        component = next(item for item in document["components"] if item["id"] == server)
        component["params"]["queue_capacity"] = 0

    return change


def test_a_bottleneck_without_a_queue_of_its_own_says_only_how_busy_it_is() -> None:
    """Spec 4 (AKS-125): a server with ``queue_capacity`` 0 has no queue of its own, its
    items wait in the block before it, so the text gives no wait (the three-machine-line
    template said "with an average wait of 0 s"); the evidence still holds its wait."""
    summary, model = read_run("bottleneck_fires", without_a_queue("weld"))
    found = [item for item in find(summary, model) if item.rule == "bottleneck"]
    assert found[0].text == "weld is the bottleneck: busy 90% of the time."
    metrics = summary["scenarios"]["default"]["metrics"]
    assert found[0].evidence == {
        "weld.utilization": metrics["weld.utilization"]["mean"],
        "weld.wait.mean": metrics["weld.wait.mean"]["mean"],
    }
    summary, model = read_run("bottleneck_fires", without_a_queue("cut"))
    assert texts(find(summary, model), "bottleneck")[0].endswith(
        "with an average wait of 15.7 min."
    )


def test_a_server_without_a_utilization_is_not_judged() -> None:
    summary, model = read_run("bottleneck_fires")
    summary["scenarios"]["default"]["metrics"]["weld.utilization"]["mean"] = None
    del summary["scenarios"]["default"]["metrics"]["paint.utilization"]
    assert "bottleneck" not in rules_of(find(summary, model))
    assert key_metrics(summary["scenarios"]["default"]["metrics"], model)[-1] == "cut.wait.mean"


def add_failure(target: str) -> Any:
    def change(document: dict[str, Any]) -> None:
        document["components"].append(
            {
                "id": "breakdown",
                "type": "failure",
                "params": {
                    "target": target,
                    "time_to_failure": {"dist": "exponential", "mean": "100 h"},
                    "time_to_repair": {"dist": "exponential", "mean": "1 h"},
                },
            }
        )

    return change


def add_schedule(target: str) -> Any:
    def change(document: dict[str, Any]) -> None:
        document["components"].append(
            {
                "id": "shift",
                "type": "schedule",
                "params": {
                    "target": target,
                    "shifts": [{"start": "0 h", "end": "16 h", "capacity": 1}],
                },
            }
        )

    return change


def test_a_bottleneck_whose_capacity_varies_is_busy_of_the_time_it_was_available() -> None:
    summary, model = read_run("bottleneck_fires", add_failure("weld"))
    assert texts(find(summary, model), "bottleneck") == [
        "weld is the bottleneck: busy 90% of the time it was available, with an average wait "
        "of 15.7 min."
    ]
    summary, model = read_run("bottleneck_fires", add_schedule("weld"))
    assert texts(find(summary, model), "bottleneck")[0].startswith(
        "weld is the bottleneck: busy 90% of the time it was available,"
    )


# --- unstable ------------------------------------------------------------------------------


def tills_run(written: int, *options: int) -> tuple[dict[str, Any], Model]:
    """The coffee shop with 1.4 min between customers, so that one till cannot keep up and two
    can: ``written`` tills in the file, and a run of an option for each of ``options``."""

    def write(document: dict[str, Any]) -> None:
        document["parameters"]["tills"]["value"] = written

    summary, model = read_run("unstable_fires", write)
    results = summary["scenarios"]["default"]
    summary["scenarios"] = {f"t{n}": {**results, "set": {"tills": n}} for n in options}
    summary["warnings"] = [issue.as_dict() for issue in load_issues(model)]
    return summary, model


def unstable(summary: dict[str, Any], model: Model) -> list[tuple[str | None, str | None]]:
    found = [item for item in find(summary, model) if item.rule == "unstable"]
    return [(item.scenario, item.component) for item in found]


def test_unstable_says_what_w201_says_for_the_scenario_that_ran() -> None:
    summary, model = read_run("unstable_fires")
    found = [item for item in find(summary, model) if item.rule == "unstable"]
    w201 = next(issue for issue in summary["warnings"] if issue["code"] == "W201")
    assert [item.as_dict() for item in found] == [
        {
            "rule": "unstable",
            "severity": "warning",
            "component": "till",
            "scenario": "default",
            "text": "till cannot keep up. Work arrives faster than it can be done, so the "
            "queue will keep growing.",
            "evidence": {"warning": "W201", "path": w201["path"], "message": w201["message"]},
        }
    ]


def test_unstable_is_silent_when_only_the_written_value_is_overloaded() -> None:
    """#804: one till as written, options of 2 and 3; both keep up, though W201 is right to
    warn about the file."""
    summary, model = tills_run(1, 2, 3)
    assert [issue["code"] for issue in summary["warnings"]] == ["W201"]
    assert unstable(summary, model) == []


def test_unstable_names_the_overloaded_option_only() -> None:
    summary, model = tills_run(2, 1, 2)
    assert unstable(summary, model) == [("t1", "till")]
    (found,) = [item for item in find(summary, model) if item.rule == "unstable"]
    message = found.evidence["message"]
    assert isinstance(message, str) and message.endswith("without limit with the values that ran.")


def test_unstable_reads_a_time_an_option_set() -> None:
    """A summary holds a quantity as its SI number."""
    summary, model = read_run("not_enough_runs_scenarios")
    slower = summary["scenarios"]["slower"]
    assert unstable(summary, model) == []
    slower["set"]["service_mean"] = 150.0  # s, against a customer every 120 s
    slower["metrics"]["till.utilization"]["mean"] = 0.99
    assert unstable(summary, model) == [("slower", "till")]


def test_unstable_reads_how_long_the_run_was() -> None:
    """Review of #804: a till with one 8 h shift a day kept up in a run of 8 h, though another
    experiment of the file is ten days long, where it does not."""

    def write(document: dict[str, Any]) -> None:
        document["parameters"]["tills"]["value"] = 2
        shifts = [{"start": "0 h", "end": "8 h", "capacity": 2}]
        rota = {"id": "rota", "type": "schedule", "params": {"target": "till", "shifts": shifts}}
        document["components"].append(rota)
        base = document["experiments"][0]
        document["experiments"].append({**base, "id": "long", "length": "240 h", "warmup": "0 h"})

    summary, model = read_run("unstable_fires", write)
    summary["length"] = 8 * 3600
    assert unstable(summary, model) == []
    summary["length"] = 240 * 3600
    assert unstable(summary, model) == [("default", "till")]
    del summary["length"]
    assert unstable(summary, model) == [("default", "till")]


def test_unstable_passes_over_a_set_it_cannot_read() -> None:
    summary, model = tills_run(2, 2)
    summary["scenarios"]["t2"]["set"] = {"gone": 1, "tills": "many"}
    assert unstable(summary, model) == []


def finished(summary: dict[str, Any], unfinished: float) -> None:
    """The run ends with ``unfinished`` of the items it created still inside."""
    metrics = summary["scenarios"]["default"]["metrics"]
    [sink] = [name for name in metrics if name.endswith(".count")]
    [source] = [name for name in metrics if name.endswith(".created")]
    metrics[sink]["mean"] = metrics[source]["mean"] - unfinished


def test_unstable_is_silent_when_the_run_finished_its_work() -> None:
    """#1022: 20 orders and then none, or a job of 10 h finished after an 8 h shift: the check
    before the run finds an overload, and no queue grows."""
    summary, model = read_run("unstable_fires")
    finished(summary, 0)
    assert unstable(summary, model) == []
    finished(summary, 1)  # the one in service when the run ended
    assert unstable(summary, model) == []
    finished(summary, 2)
    assert unstable(summary, model) == [("default", "till")]


def test_unstable_counts_what_was_lost_as_gone() -> None:
    summary, model = read_run("unstable_fires")
    finished(summary, 500)
    entry = {"mean": 500 / 100, "half_width": 0.0, "unit": "1/s", "n": 30}
    summary["scenarios"]["default"]["metrics"]["till.reneged"] = entry
    # A run of an older version gives no length: what the check says stands.
    assert unstable(summary, model) == [("default", "till")]
    summary |= {"length": 756_100, "warmup": 756_000}
    assert unstable(summary, model) == []


def test_unstable_holds_as_many_as_the_station_has_units() -> None:
    """The units of the option that ran, not those written in the file."""
    summary, model = tills_run(2, 1)
    summary["scenarios"] = {"default": summary["scenarios"]["t1"]}
    finished(summary, 1.5)
    assert unstable(summary, model) == [("default", "till")]


def line(prefix: str, every: str, *service: str, **source: Any) -> dict[str, Any]:
    """A source with an item each ``every``, a server for each time in ``service``, and a sink,
    with nothing left to chance."""

    def fixed(time: str) -> dict[str, str]:
        return {"dist": "constant", "value": time}

    blocks = [("in", "source", {"interarrival": fixed(every), **source})]
    blocks += [
        (f"s{number}", "server", {"capacity": 1, "service": fixed(time)})
        for number, time in enumerate(service, 1)
    ]
    blocks.append(("out", "sink", {}))
    names = [f"{prefix}_{name}" for name, *_ in blocks]
    return {
        "components": [
            {"id": name, "type": kind, "params": params}
            for name, (_, kind, params) in zip(names, blocks, strict=True)
        ],
        "connections": [
            {"from": f"{first}.out", "to": f"{second}.in"} for first, second in pairwise(names)
        ],
    }


@pytest.mark.parametrize(
    ("lines", "length", "overloaded"),
    [
        pytest.param([line("a", "1 min", "2 min")], "90 min", ["a_s1"], id="a queue that grows"),
        pytest.param(
            # The second line is done with its 20 items; what is unfinished is in the first.
            [line("a", "1 min", "2 min"), line("b", "10 min", "12 min", max_items=20)],
            "10 h",
            ["a_s1"],
            id="two lines apart",
        ),
        pytest.param(
            # The second line has only the item in service left.
            [line("a", "1 min", "2 min"), line("b", "60 min", "61 min")],
            "62 min",
            ["a_s1"],
            id="unfinished in the other line",
        ),
        pytest.param(
            [line("a", "1 min", "2 min", "90 s")], "90 min", ["a_s1"], id="behind a slower one"
        ),
        pytest.param(
            # All three are busy nearly all the time, and only the first has a queue.
            [line("a", "1 min", "2 min", "2 min", "117 s")],
            "10 h",
            ["a_s1"],
            id="a line of equal stations",
        ),
        pytest.param(
            [line("a", "1 min", "2 min", first_arrival="1 h")], "8 h", ["a_s1"], id="a late start"
        ),
        pytest.param(
            [line("a", "1 min", "2 min", first_arrival="2 h", max_items=400)],
            "8 h",
            ["a_s1"],
            id="a late start, and more to come",
        ),
        pytest.param(
            [line("a", "1 min", "2 min", max_items=60)], "90 min", [], id="arrivals have ended"
        ),
        pytest.param(
            [line("a", "1 min", "2 min", max_items=60)], "50 min", ["a_s1"], id="not ended yet"
        ),
    ],
)
def test_unstable_reads_the_station_s_own_part_of_the_run(
    lines: list[dict[str, Any]], length: str, overloaded: list[str], tmp_path: Path
) -> None:
    """Second review of #1022: each of these was called overloaded for another station's work,
    or for a queue that was already emptying."""
    document = {
        "format_version": "0.17",
        "meta": {"name": "Lines"},
        "domain": "process",
        "components": [block for each in lines for block in each["components"]],
        "connections": [link for each in lines for link in each["connections"]],
        "experiments": [{"id": "base", "length": length, "replications": 2, "seed": 1}],
    }
    loaded = load_document(document)
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    outcome = run_experiment(ProcessAdapter(), loaded.model, "base", tmp_path)
    assert outcome.summary is not None, outcome
    assert [name for _, name in unstable(outcome.summary, loaded.model)] == overloaded


def random(mean: str) -> dict[str, str]:
    return {"dist": "exponential", "mean": mean}


@pytest.mark.parametrize(
    ("change", "overloaded"),
    [
        pytest.param({}, ["a_s1"], id="equal stations"),
        pytest.param({"a_s2": {"service": random("90 s")}}, ["a_s1"], id="a faster one behind"),
        pytest.param(
            # How long two repairs that stop the line last is not worked out before the run.
            {"a_s2": {"service": random("90 s")}, "broken": {}},
            [],
            id="behind one whose capacity is not known",
        ),
    ],
)
def test_unstable_with_times_left_to_chance(
    change: dict[str, dict[str, Any]], overloaded: list[str], tmp_path: Path
) -> None:
    """Third review of #1022: the second of two stations has a queue, and keeps up."""
    each = line("a", "1 min", "2 min", "2 min")
    for block in each["components"][1:3]:
        block["params"]["service"] = random("2 min")
        block["params"] |= change.get(block["id"], {})
    if "broken" in change:
        params = {
            "target": "a_s1",
            "time_to_failure": random("10 h"),
            "time_to_repair": random("5 min"),
            "stop_at_failed": 1,
        }
        each["components"].append({"id": "broken", "type": "failure", "params": params})
    document = {
        "format_version": "0.21",
        "meta": {"name": "Chance"},
        "domain": "process",
        **each,
        "experiments": [{"id": "base", "length": "40 h", "replications": 3, "seed": 1}],
    }
    loaded = load_document(document)
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    outcome = run_experiment(ProcessAdapter(), loaded.model, "base", tmp_path)
    assert outcome.summary is not None, outcome
    assert [name for _, name in unstable(outcome.summary, loaded.model)] == overloaded


def test_unstable_stands_where_items_are_packed_together() -> None:
    """Two make one, so created and finished cannot be compared."""

    def packed(document: dict[str, Any]) -> None:
        document["components"].append({"id": "pair", "type": "batch", "params": {"size": 2}})
        document["connections"][-1]["to"] = "pair.in"
        document["connections"].append({"from": "pair.out", "to": "exit.in"})

    summary, model = read_run("unstable_fires", packed)
    finished(summary, 0)
    assert unstable(summary, model) == [("default", "till")]


# --- lost_items ----------------------------------------------------------------------------


def test_lost_items_says_the_share_where_and_whom_the_wait_counts() -> None:
    summary, model = read_run("lost_items_fires")
    [found] = [item for item in find(summary, model) if item.rule == "lost_items"]
    assert (found.severity, found.component, found.scenario) == ("warning", "arrivals", "default")
    assert found.text == (
        "15% of the items were lost: turned away at arrivals. An average wait counts only the "
        "items that were served."
    )
    assert found.evidence["share"] == pytest.approx(0.1543, abs=0.01)


def test_lost_items_comes_before_the_bottleneck_and_names_each_way() -> None:
    summary, model = read_run("lost_items_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    metrics["till.utilization"]["mean"] = 0.95
    metrics["till.reneged"]["mean"] = metrics["arrivals.created"]["mean"] / (
        summary["length"] - summary["warmup"]
    )
    found = besides(find(summary, model))
    assert rules_of(found)[:2] == ["lost_items", "bottleneck"]
    assert found[0].text.startswith(
        "58% of the items were lost: turned away at arrivals or gave up waiting at till."
    )


def test_lost_items_is_a_share_of_what_left_after_a_warm_up(tmp_path: Path) -> None:
    """Few arrive after the warm-up and the queue it left empties: 19 give up and 71 are served,
    which was called 100%."""
    document = line("a", "1 min", "3 min", max_items=130)
    document["components"][1]["params"]["patience"] = {"dist": "constant", "value": "200 min"}
    experiment = {"id": "base", "length": "8 h", "warmup": "2 h", "replications": 2, "seed": 1}
    head = {"format_version": "0.17", "meta": {"name": "Late"}, "domain": "process"}
    loaded = load_document({**head, **document, "experiments": [experiment]})
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    outcome = run_experiment(ProcessAdapter(), loaded.model, "base", tmp_path)
    assert outcome.summary is not None, outcome
    [found] = [item for item in find(outcome.summary, loaded.model) if item.rule == "lost_items"]
    assert found.text.startswith("22% of the items were lost: gave up waiting at a_s1.")


def test_lost_items_says_nothing_without_counts() -> None:
    summary, model = read_run("lost_items_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    del metrics["arrivals.created"]
    assert "lost_items" not in rules_of(find(summary, model))


# --- idle_capacity -------------------------------------------------------------------------


def test_below_zero_names_the_stock_the_time_and_how_low_it_goes() -> None:
    summary, model = read_run("below_zero_fires")
    [found] = besides(find(summary, model))
    assert (found.severity, found.component, found.scenario) == ("warning", "warehouse", "default")
    assert found.text == (
        "warehouse falls below zero after 6.75 d and goes as low as -350. If that cannot "
        "happen, limit what flows out of it; if it can, set 'Can be negative' on it."
    )
    assert found.evidence == {
        "warehouse.below_zero_at": 583_200.0,
        "warehouse.value.min": -350.0,
    }
    summary["scenarios"]["default"]["below_zero"]["warehouse"] = 0.0
    assert besides(find(summary, model))[0].text.startswith(
        "warehouse is below zero from the start and"
    )


def test_idle_capacity_says_how_idle_the_server_is() -> None:
    summary, model = read_run("idle_capacity_fires")
    found = [item for item in find(summary, model) if item.rule == "idle_capacity"]
    assert [item.as_dict() for item in found] == [
        {
            "rule": "idle_capacity",
            "severity": "info",
            "component": "till",
            "scenario": "default",
            "text": "till is idle 75% of the time.",
            "evidence": {
                "till.utilization": summary["scenarios"]["default"]["metrics"]["till.utilization"][
                    "mean"
                ]
            },
        }
    ]


def test_a_server_with_a_schedule_is_never_idle_capacity() -> None:
    summary, model = read_run("idle_capacity_fires", add_schedule("till"))
    assert "idle_capacity" not in rules_of(find(summary, model))


def test_a_server_on_a_scheduled_pool_is_never_idle_capacity() -> None:
    def pooled(document: dict[str, Any]) -> None:
        document["components"].append(
            {"id": "staff", "type": "resource_pool", "params": {"capacity": 3}}
        )
        document["components"][1]["params"]["pool"] = "staff"
        add_schedule("staff")(document)

    summary, model = read_run("idle_capacity_fires", pooled)
    assert "idle_capacity" not in rules_of(find(summary, model))


def test_an_idle_server_with_a_failure_is_idle_of_the_time_it_was_available() -> None:
    summary, model = read_run("idle_capacity_fires", add_failure("till"))
    assert texts(find(summary, model), "idle_capacity") == [
        "till is idle 75% of the time it was available."
    ]


def test_idle_capacity_below_not_at_the_threshold() -> None:
    summary, model = read_run("idle_capacity_fires")
    utilization = summary["scenarios"]["default"]["metrics"]["till.utilization"]["mean"]
    assert "idle_capacity" not in rules_of(
        find(summary, model, Thresholds(idle_utilization=utilization))
    )


# --- not_enough_runs -----------------------------------------------------------------------


def test_the_key_metrics_are_spec_4s_in_order() -> None:
    summary, model = read_run("bottleneck_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    assert key_metrics(metrics, model) == [
        "exit.throughput",
        "exit.cycle_time.mean",
        "weld.wait.mean",
    ]
    summary, model = read_run("optimization_result_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    assert key_metrics(metrics, model) == [
        "till.wait.mean",
        "till.utilization",
        "exit.throughput",
        "exit.cycle_time.mean",
    ]


def test_not_enough_runs_lists_every_uncertain_metric_and_names_the_widest() -> None:
    summary, model = read_run("not_enough_runs_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    metrics["exit.cycle_time.mean"]["half_width"] = 0.12 * metrics["exit.cycle_time.mean"]["mean"]
    metrics["exit.throughput"]["half_width"] = 0.21 * metrics["exit.throughput"]["mean"]
    metrics["exit.throughput"]["n"] = 20
    found = [item for item in find(summary, model) if item.rule == "not_enough_runs"]
    assert len(found) == 1
    assert found[0].text == (
        "The estimate of the throughput at exit is still uncertain: 30 per hour plus or minus "
        "6.3 per hour. About 90 repeat runs would be needed for a 10% interval; 2 other "
        "measures are uncertain too."
    )
    assert found[0].evidence["n_required"] == 90
    assert list(found[0].evidence) == [
        "exit.throughput",
        "exit.cycle_time.mean",
        "weld.wait.mean",
        "n_required",
    ]


def test_the_largest_n_required_is_reported_even_when_the_widest_has_fewer_values() -> None:
    summary, model = read_run("not_enough_runs_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    metrics["exit.cycle_time.mean"]["half_width"] = 0.13 * metrics["exit.cycle_time.mean"]["mean"]
    metrics["exit.cycle_time.mean"]["n"] = 100
    found = [item for item in find(summary, model) if item.rule == "not_enough_runs"]
    assert "the average wait at weld is still uncertain: 15.7 min" in found[0].text
    assert found[0].evidence["n_required"] == n_required(
        100, metrics["exit.cycle_time.mean"]["half_width"], metrics["exit.cycle_time.mean"]["mean"]
    )
    assert "About 170 repeat runs" in found[0].text


def test_not_enough_runs_ignores_small_means_and_undefined_values() -> None:
    summary, model = read_run("not_enough_runs_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    # a wait below 60 s, a throughput below 1 per hour and an undefined half-width
    metrics["weld.wait.mean"]["mean"] = 59.9
    metrics["exit.throughput"]["mean"] = 0.9 / 3600
    metrics["exit.throughput"]["half_width"] = 0.5 / 3600
    metrics["exit.cycle_time.mean"]["half_width"] = None
    assert "not_enough_runs" not in rules_of(find(summary, model))
    metrics["exit.throughput"]["mean"] = 1 / 3600
    assert texts(find(summary, model), "not_enough_runs") == [
        "The estimate of the throughput at exit is still uncertain: 1 per hour plus or minus "
        "0.5 per hour. About 750 repeat runs would be needed for a 10% interval."
    ]


def test_a_key_metric_in_another_unit_has_no_floor() -> None:
    summary, model = read_run("optimization_result_fires")
    metrics = summary["scenarios"]["default"]["metrics"]
    metrics["till.utilization"]["half_width"] = 0.05
    assert texts(find(summary, model), "not_enough_runs") == [
        "The estimate of the busy share at till is still uncertain: 37.4% plus or minus 5%. "
        "About 60 repeat runs would be needed for a 10% interval."
    ]
    metrics["till.utilization"]["mean"] = 0.0
    assert "not_enough_runs" not in rules_of(find(summary, model))


def test_the_interval_named_follows_the_threshold() -> None:
    summary, model = read_run("not_enough_runs_silent")
    found = texts(find(summary, model, Thresholds(relative_half_width=0.025)), "not_enough_runs")
    assert found == [
        "The estimate of the average wait at till is still uncertain: 4.46 min plus or minus "
        "0.151 min. About 60 repeat runs would be needed for a 2.5% interval; 1 other measure is "
        "uncertain too."
    ]


def test_one_finding_per_scenario() -> None:
    summary, model = read_run("not_enough_runs_scenarios")
    found = [item for item in find(summary, model) if item.rule == "not_enough_runs"]
    assert [item.scenario for item in found] == ["now", "slower"]
    assert all("the average wait at till" in item.text for item in found)


def test_common_random_numbers_separate_the_close_scenarios_so_the_pair_is_silent() -> None:
    summary, model = read_run("not_enough_runs_scenarios")
    pair = summary["differences"][0]
    assert (pair["scenario"], pair["against"]) == ("slower", "now")
    assert pair["metrics"]["till.wait.mean"]["separated"] is True
    assert not [item for item in find(summary, model) if "cannot be told apart" in item.text]


def unseparated(summary: dict[str, Any], metric: str, half_width: float) -> None:
    pair = summary["differences"][0]["metrics"][metric]
    pair.update({"mean": 2.0, "half_width": half_width, "separated": False})


def test_two_scenarios_that_cannot_be_told_apart() -> None:
    """The real run's difference, edited to include zero with a half-width of 40 s, above 10%
    of the smaller of the two mean waits (25.1 s)."""
    summary, model = read_run("not_enough_runs_scenarios")
    unseparated(summary, "till.wait.mean", 40.0)
    found = [item for item in find(summary, model) if "cannot be told apart" in item.text]
    assert [item.as_dict() for item in found] == [
        {
            "rule": "not_enough_runs",
            "severity": "warning",
            "component": None,
            "scenario": "slower",
            "text": "now and slower cannot be told apart on the average wait at till yet.",
            "evidence": {
                "scenarios": ["now", "slower"],
                "till.wait.mean": summary["differences"][0]["metrics"]["till.wait.mean"],
            },
        }
    ]
    unseparated(summary, "exit.cycle_time.mean", 40.0)
    found = [item for item in find(summary, model) if "cannot be told apart" in item.text]
    assert found[0].text == (
        "now and slower cannot be told apart on the average time in the system at exit and the "
        "average wait at till yet."
    )


def test_a_pair_needs_a_half_width_above_the_share_of_the_smaller_mean() -> None:
    summary, model = read_run("not_enough_runs_scenarios")
    smaller = summary["scenarios"]["now"]["metrics"]["till.wait.mean"]["mean"]
    unseparated(summary, "till.wait.mean", 0.1 * smaller)
    assert not [item for item in find(summary, model) if "cannot be told apart" in item.text]
    unseparated(summary, "till.wait.mean", 0.1 * smaller * 1.001)
    assert [item for item in find(summary, model) if "cannot be told apart" in item.text]


def test_a_pair_is_not_judged_on_small_means_or_undefined_values() -> None:
    summary, model = read_run("not_enough_runs_scenarios")
    unseparated(summary, "till.wait.mean", 100.0)
    summary["scenarios"]["now"]["metrics"]["till.wait.mean"]["mean"] = 50.0
    assert not [item for item in find(summary, model) if "cannot be told apart" in item.text]
    summary["scenarios"]["now"]["metrics"]["till.wait.mean"]["mean"] = None
    assert not [item for item in find(summary, model) if "cannot be told apart" in item.text]
    summary, model = read_run("not_enough_runs_scenarios")
    unseparated(summary, "till.wait.mean", 100.0)
    summary["differences"][0]["metrics"]["till.wait.mean"]["half_width"] = None
    assert not [item for item in find(summary, model) if "cannot be told apart" in item.text]


@pytest.mark.parametrize(
    ("n", "half_width", "mean", "share", "required"),
    [
        (30, 125.5, 941.482, 0.1, 60),  # the three-machine line: 53.3 rounds up to 60
        (10, 20.0, 100.0, 0.1, 40),  # exactly 40 stays 40
        (10, 20.000001, 100.0, 0.1, 50),  # just above 40 goes to 50
        (10, 812.76, 2500.0, 0.1, 110),  # Kelton et al.: 105.7, run as 110
        (10, 11.0, 100.0, 0.1, 20),
        (30, 9.786, 267.631, 0.025, 70),
    ],
)
def test_n_required_rounds_up_to_the_next_10(
    n: int, half_width: float, mean: float, share: float, required: int
) -> None:
    assert n_required(n, half_width, mean, share) == required


def test_n_required_uses_the_share_as_written() -> None:
    """0.1 and 0.2 are not exact in binary; n_required reads them as the decimals written,
    so 10 x (0.2 / 0.1)^2 is 40, not just above it."""
    assert n_required(10, 0.2, 1.0, 0.1) == 40


# --- optimization_result -------------------------------------------------------------------


def search_finding(summary: dict[str, Any], run: Run) -> Finding:
    found = [item for item in find(summary, run[1]) if item.rule == "optimization_result"]
    assert len(found) == 1
    return found[0]


#: What a search adds where a limit alone kept a better setting from being the answer (#824).
RULED_OUT = (
    " A better value of the average wait at till, 0.0191 s, came from tills = 5, which breaks a "
    "limit: the busy share at till must be at least 35%, and there it was 14.9%."
)


def without_ruled_out(run: Run) -> Run:
    """The run with every trial that a limit ruled out as one that keeps the limits, not
    confirmed."""
    for item in run[0]["search"]["candidates"]:
        item["feasible"] = True
    return run


def test_a_search_whose_best_cannot_keep_up_is_no_answer() -> None:
    """Work for 5.98 tills, and 5 the most that the search may open (#1134)."""
    run = read_run("search_range_too_small")
    found = search_finding(run[0], run)
    assert found.severity == "warning"
    assert found.text == (
        "The best setting tried, tills = 5, is no answer: till cannot keep up and its "
        "queue keeps growing, so the numbers depend on how long the run is. tills = 5 "
        "is the highest allowed in this search (1 to 5), and a higher one may be better."
    )
    assert found.evidence["cannot_keep_up"] == ["till"]
    assert found.evidence["at_end"] == [
        {"parameter": "tills", "end": "max", "min": 1, "max": 5, "next": 10}
    ]


def test_a_search_whose_best_cannot_keep_up_within_its_range_names_no_end() -> None:
    def wider(model: dict[str, Any]) -> None:
        model["parameters"]["tills"]["max"] = 9

    run = read_run("search_range_too_small", wider)
    found = search_finding(run[0], run)
    assert "at_end" not in found.evidence
    assert found.text.endswith("or set a limit that rules such settings out.")


@pytest.mark.parametrize(
    ("bounds", "end", "beyond"),
    [
        ({"type": "integer", "min": 1, "max": 2}, "max", 4),
        ({"type": "integer", "min": 2, "max": 9}, "min", 1),
        ({"type": "integer", "min": 1, "max": 9}, None, None),
        ({"type": "number", "min": 0.5, "max": 2.0}, "max", 3.5),
        ({"type": "number", "min": 1.99, "max": 5.0}, "min", 0.995),
        ({"type": "number", "min": 1.5, "max": 5.0}, None, None),
        ({"type": "integer", "min": 2, "max": 2}, None, None),
        ({"type": "integer"}, None, None),
    ],
)
def test_a_search_names_the_end_of_the_range_its_best_is_at(
    bounds: dict[str, Any], end: str | None, beyond: float | None
) -> None:
    summary, model = read_run("optimization_result_fires")  # best: tills = 2
    given: dict[str, Any] = {"min": None, "max": None, **bounds}
    parameter = replace(model.parameters["tills"], **given)
    model = replace(model, parameters={"tills": parameter})
    found = search_finding(summary, (summary, model))
    if end is None:
        assert "at_end" not in found.evidence
        assert "may be better" not in found.text
        return
    [named] = cast(list[dict[str, Any]], found.evidence["at_end"])
    assert (named["parameter"], named["end"], named["next"]) == ("tills", end, beyond)
    word, more = ("highest", "a higher") if end == "max" else ("lowest", "a lower")
    assert f"tills = {bounds[end]:g} is the {word} allowed in this search" in found.text
    assert found.text.endswith(f"and {more} one may be better.")
    assert found.severity == "info"


def test_a_share_at_1_and_a_time_at_0_have_nothing_beyond() -> None:
    summary, model = read_run("optimization_result_fires")
    for value, low, high in ((1.0, 0.2, 1), (0.0, 0, 3)):
        for each in (summary["search"]["best"], *summary["search"]["candidates"]):
            each["set"] = {"tills": value}
        tills = replace(model.parameters["tills"], type="number", min=low, max=high)
        changed = replace(model, parameters={"tills": tills})
        assert "at_end" not in search_finding(summary, (summary, changed)).evidence


def test_an_end_the_model_may_not_go_past_is_not_named() -> None:
    """The button would make a model that does not run, or a number that no file can hold."""
    summary, model = read_run("optimization_result_fires")

    def named(kind: Any, low: float, high: float, model: Model = model) -> bool:
        for each in (summary["search"]["best"], *summary["search"]["candidates"]):
            each["set"] = {"tills": high}
        tills = replace(model.parameters["tills"], type=kind, value=high, min=low, max=high)
        changed = replace(model, parameters={"tills": tills})
        return "at_end" in search_finding(summary, (summary, changed)).evidence

    assert named("integer", 1, 3)
    assert not named("integer", 1, 10**308)
    assert not named("number", 1.0, 1.7e308)
    assert not named("number", -1.7e308, 1.7e308)


def test_an_end_that_would_make_the_model_wrong_is_not_named() -> None:
    """A usual service time of 9 min is above the longest one, 5 min (E160)."""

    def usual(document: dict[str, Any], longest: object) -> None:
        bounds = {"value": "4 min", "min": "1 min", "max": "4 min"}
        document["parameters"]["usual"] = {"type": "quantity", **bounds}
        [till] = [item for item in document["components"] if item["id"] == "till"]
        spread = {"dist": "triangular", "min": "0 min", "mode": {"$param": "usual"}}
        till["params"]["service"] = {**spread, "max": longest}

    for longest, ends in (("5 min", []), ("8 min", ["usual"])):
        summary, model = read_run("optimization_result_fires", partial(usual, longest=longest))
        for each in (summary["search"]["best"], *summary["search"]["candidates"]):
            each["set"] = {"tills": 2, "usual": 240.0}
        at_end = search_finding(summary, (summary, model)).evidence.get("at_end", [])
        assert [item["parameter"] for item in cast(list[dict[str, Any]], at_end)] == ends


def test_two_ends_that_would_make_the_model_wrong_together_are_not_both_named() -> None:
    """A usual time of up to 7 min and a longest one from 4 min on: each holds alone (E160)."""

    def linked(document: dict[str, Any]) -> None:
        for name, low, high in (("usual", "1 min", "4 min"), ("longest", "8 min", "12 min")):
            bounds = {"value": high, "min": low, "max": high}
            document["parameters"][name] = {"type": "quantity", **bounds}
        [till] = [item for item in document["components"] if item["id"] == "till"]
        spread = {"dist": "triangular", "min": "0 min", "mode": {"$param": "usual"}}
        till["params"]["service"] = {**spread, "max": {"$param": "longest"}}

    summary, model = read_run("optimization_result_fires", linked)
    for each in (summary["search"]["best"], *summary["search"]["candidates"]):
        each["set"] = {"tills": 2, "usual": 240.0, "longest": 480.0}
    [named] = cast(
        list[dict[str, Any]], search_finding(summary, (summary, model)).evidence["at_end"]
    )
    assert (named["parameter"], named["next"]) == ("usual", 420.0)


def test_a_front_keeps_its_text_where_its_first_setting_cannot_keep_up() -> None:
    summary, model = read_run("search_range_too_small")
    best = summary["search"]["best"]["set"]
    summary["search"]["front"] = [{"set": dict(best)}, {"set": {"tills": 4}}]
    summary["search"]["front_basis"] = "Decided by the averages."
    found = search_finding(summary, (summary, model))
    assert "The trade-off front holds 2 settings" in found.text
    assert found.text.endswith(
        "With tills = 5 till cannot keep up, so the numbers of that setting depend on how long the "
        "run is."
    )
    assert "cannot_keep_up" not in found.evidence


def test_a_run_whose_numbers_depend_on_its_step_has_no_other_finding() -> None:
    """The rule of the interface, for an assistant too (#1135)."""
    summary, model = read_run("no_answer_fires")
    [found] = find(summary, model)
    assert (found.rule, found.severity, found.component, found.scenario) == (
        *("no_answer", "warning"),
        *(None, None),
    )
    assert "gives no answer yet" in found.text
    assert found.evidence["message"] == summary["warnings"][0]["message"]
    summary["warnings"] = []
    assert "answer" in rules_of(find(summary, model))


def test_a_ruled_out_setting_better_by_chance_does_not_hide_one_that_is_clearly_better() -> None:
    """Review of #824: those within chance are left out before the best of the rest is taken."""
    run = read_run("optimization_result_fires")
    ruled_out = [item for item in run[0]["search"]["candidates"][1:] if not item["feasible"]]
    best = min(ruled_out, key=lambda item: item["metrics"]["till.wait.mean"]["mean"])
    best["metrics"]["till.wait.mean"]["half_width"] = 1000.0
    text = search_finding(run[0], run).text
    assert "came from tills = 5" not in text
    assert "A better value of" in text


def test_optimization_result_of_a_search() -> None:
    run = read_run("optimization_result_fires")
    summary = run[0]
    found = search_finding(summary, run)
    assert found.as_dict() == {
        "rule": "optimization_result",
        "severity": "info",
        "component": None,
        "scenario": "default",
        "text": "Best found: tills = 2. The average wait at till improved from 262 s to "
        "14.6 s. It is clearly better than the next best setting that keeps the limits."
        + RULED_OUT,
        "evidence": {
            "status": "feasible",
            "best": {"tills": 2},
            "metric": "till.wait.mean",
            "before": summary["search"]["objective"]["before"],
            "after": summary["search"]["objective"]["after"],
            "separated": True,
        },
    }


def test_a_search_whose_best_cannot_be_told_from_the_runner_up_says_so() -> None:
    run = without_ruled_out(read_run("optimization_result_fires"))
    run[0]["search"]["separated"] = False
    assert search_finding(run[0], run).text.endswith(
        "The next best setting tried cannot be told apart from it yet."
    )


def test_a_search_with_no_runner_up_says_nothing_of_one() -> None:
    run = without_ruled_out(read_run("optimization_result_fires"))
    run[0]["search"]["candidates"][0]["feasible"] = False
    run[0]["search"]["separated"] = False
    assert search_finding(run[0], run).text == (
        "Best found: tills = 2. The starting values break a limit; the average wait at till "
        "went from 262 s to 14.6 s."
    )


def test_a_search_whose_starting_values_are_best() -> None:
    run = without_ruled_out(read_run("optimization_result_fires"))
    search = run[0]["search"]
    search["best"]["set"] = dict(search["candidates"][0]["set"])
    search["objective"]["after"] = search["objective"]["before"]
    search["candidates"][1]["feasible"] = False
    search["separated"] = False
    assert search_finding(run[0], run).text == (
        "Best found: the starting values, tills = 1. No setting tried improved the average wait "
        "at till, which is 262 s."
    )


def test_a_search_names_the_limit_that_the_starting_values_break() -> None:
    """AJRN-3 (#824): the limit, its value and what was reached, not only that one is broken."""
    run = without_ruled_out(read_run("optimization_result_fires"))
    start = run[0]["search"]["candidates"][0]
    start["feasible"] = False
    start["metrics"]["till.utilization"]["mean"] = 0.3
    assert search_finding(run[0], run).text == (
        "Best found: tills = 2. The starting values break a limit; the average wait at till went "
        "from 262 s to 14.6 s. The busy share at till must be at least 35%, and the starting "
        "values gave 30%."
    )
    run[0]["search"]["status"] = "infeasible"
    # A limit missed by less than is shown never reads as kept, and one with no value says so.
    start["metrics"]["till.utilization"]["mean"] = 0.34999
    assert (
        "The busy share at till must be at least 35%, and the starting values gave just under that."
    ) in search_finding(run[0], run).text
    start["metrics"]["till.utilization"]["mean"] = None
    assert search_finding(run[0], run).text.count("the starting values gave no value.") == 1


def test_a_better_value_that_may_be_chance_is_not_called_better() -> None:
    """Review of #824: the ruled-out setting ran fewer replications than the best."""
    run = read_run("optimization_result_fires")
    for item in run[0]["search"]["candidates"][2:]:
        item["metrics"]["till.wait.mean"].update({"mean": 14.0, "half_width": 3.0})
    assert "better value" not in search_finding(run[0], run).text


def test_a_search_in_an_option_says_what_the_option_had() -> None:
    summary, model = read_run("optimization_result_fires")
    summary["searches"] = {"default": summary.pop("search")}
    text = next(i.text for i in find(summary, model) if i.rule == "optimization_result")
    assert text.startswith("Best found: tills = 2, from the option's tills = 1. The average wait")


def test_a_search_whose_start_only_a_limit_keeps_best_says_so() -> None:
    run = read_run("optimization_result_fires")
    search = run[0]["search"]
    search["best"]["set"] = dict(search["candidates"][0]["set"])
    search["objective"]["after"] = search["objective"]["before"]
    search["candidates"][1]["feasible"] = False
    assert search_finding(run[0], run).text == (
        "Best found: the starting values, tills = 1. No setting tried that keeps the limits "
        "improved the average wait at till, which is 262 s." + RULED_OUT
    )


def test_options_whose_values_the_search_replaced_are_named_as_best_found() -> None:
    """#824: "two" ran with the 4 its search found, so no sentence calls that option two."""
    summary, model = read_run("not_enough_runs_scenarios")
    unseparated(summary, "till.wait.mean", 40.0)
    pair = summary["differences"][0]
    earlier, later = pair["against"], pair["scenario"]
    replaced = {"best": {"set": {"tills": 4}}, "candidates": [{"set": {"tills": 2}}]}
    kept = {"best": {"set": {"tills": 2}}, "candidates": [{"set": {"tills": 2}}]}
    searched = {"searches": {earlier: kept, later: replaced}}
    (found,) = _cannot_tell_apart(searched, pair, summary["scenarios"], model, DEFAULT_THRESHOLDS)
    assert found.text.startswith(f"{earlier} and {later} (best found) cannot be told apart on ")


def test_an_infeasible_search() -> None:
    run = read_run("optimization_result_fires")
    search = run[0]["search"]
    search["status"] = "infeasible"
    search["best"]["set"] = dict(search["candidates"][0]["set"])
    found = search_finding(run[0], run)
    assert found.severity == "warning"
    assert found.text == (
        "No setting tried keeps every limit. With the starting values, tills = 1, "
        "the average wait at till is 262 s. The search allowed tills from 1 to 5."
    )


def test_a_search_whose_mean_is_undefined_or_worse() -> None:
    run = read_run("optimization_result_fires")
    search = run[0]["search"]
    search["objective"]["before"] = None
    assert (
        "The average wait at till went from not defined to 14.6 s."
        in search_finding(run[0], run).text
    )
    search["objective"]["before"] = 10.0
    assert "The average wait at till went from 10 s to 14.6 s." in search_finding(run[0], run).text


def test_a_maximizing_search_improves_upward() -> None:
    def maximize(document: dict[str, Any]) -> None:
        document["objectives"][0].update({"metric": "till.utilization", "sense": "maximize"})

    run = read_run("optimization_result_fires", maximize)
    search = run[0]["search"]
    search["objective"].update({"metric": "till.utilization", "before": 0.5, "after": 0.6})
    assert "The busy share at till improved from 50% to 60%." in search_finding(run[0], run).text


def test_the_sense_is_the_searched_objectives_not_another_on_the_same_metric() -> None:
    """Review of PR #42: two objectives may name one metric; the sense is that of the
    objective the experiment's search names, here the second."""

    def rival(document: dict[str, Any]) -> None:
        document["objectives"].insert(
            0, {"id": "long_wait", "metric": "till.wait.mean", "sense": "maximize"}
        )

    run = read_run("optimization_result_fires", rival)
    assert (
        "The average wait at till improved from 262 s to 14.6 s."
        in search_finding(run[0], run).text
    )


def test_a_search_over_a_quantity_shows_it_in_display_units() -> None:
    def quantity_variable(document: dict[str, Any]) -> None:
        document["parameters"]["service_mean"] = {
            "value": "1.5 min",
            "type": "quantity",
            "min": "1 min",
            "max": "2 min",
        }
        document["experiments"][0]["search"]["variables"] = ["tills", "service_mean"]

    run = read_run("optimization_result_fires", quantity_variable)
    run[0]["search"]["best"]["set"] = {"tills": 2, "service_mean": 72.0}
    assert search_finding(run[0], run).text.startswith(
        "Best found: tills = 2, service_mean = 1.2 min."
    )


@pytest.mark.parametrize("method", ["optuna", "pymoo"])
def test_a_sampled_search_says_its_best_is_of_the_settings_tried_not_proven(method: str) -> None:
    """#85 (M5-23): Optuna and pymoo's NSGA-II (#401) sample the settings, with no proof
    that a better one is not left untried, so the finding says its best is the best of
    those tried."""
    run = without_ruled_out(read_run("optimization_result_fires"))
    run[0]["search"].update({"method": method, "tried": 12})
    assert search_finding(run[0], run).text == (
        "Best found: tills = 2. The average wait at till improved from 262 s to "
        "14.6 s. It is clearly better than the next best setting tried. It is the best of 12 "
        "settings tried, not a proven optimum."
    )


def test_an_infeasible_optuna_search_says_how_many_were_tried() -> None:
    run = read_run("optimization_result_fires")
    search = run[0]["search"]
    search.update({"method": "optuna", "tried": 12, "status": "infeasible"})
    search["best"]["set"] = dict(search["candidates"][0]["set"])
    assert search_finding(run[0], run).text == (
        "No setting tried keeps every limit. With the starting values, tills = 1, "
        "the average wait at till is 262 s. The search allowed tills from 1 to 5. "
        "12 settings were tried, not every one."
    )


def test_an_exhaustive_search_needs_no_such_label() -> None:
    """Every combination was run, so nothing was left untried."""
    run = read_run("optimization_result_fires")
    assert run[0]["search"]["method"] == "exhaustive"
    assert "proven" not in search_finding(run[0], run).text


def program_finding(summary: dict[str, Any], run: Run) -> Finding:
    found = find(summary, run[1])
    assert rules_of(found) == ["optimization_result"]
    return found[0]


def test_optimization_result_of_a_mathematical_optimization() -> None:
    run = read_run("optimization_result_program")
    summary = run[0]
    assert program_finding(summary, run).as_dict() == {
        "rule": "optimization_result",
        "severity": "info",
        "component": None,
        "scenario": None,
        "text": "The best plan reaches a goal of 2,200; no other plan within "
        "these limits does better, for the rules as entered. It sets chairs to 24 and "
        "tables to 14. 2 of 2 limits are fully used.",
        "evidence": {
            "status": "optimal",
            "objective": 2200.0,
            "variables": summary["variables"],
            "tight": ["wood", "labour"],
            "goal": "the most 45 chairs + 80 tables",
        },
    }


TOTAL = {"variable": "ship", "coefficient": {"$table": "cost"}}


@pytest.mark.parametrize(
    ("objective", "words"),
    [
        ({"sense": "minimize", "linear": {"chairs": 1}}, "the least chairs"),
        (
            {"sense": "minimize", "linear": {"chairs": -1, "tables": -2.5}},
            "the least -chairs - 2.5 tables",
        ),
        ({"sense": "minimize", "terms": [TOTAL]}, "the least total of cost times ship"),
        (
            {"sense": "maximize", "linear": {"chairs": 1}, "terms": [{"variable": "ship"}]},
            "the most chairs + total of ship",
        ),
        ({"sense": "maximize", "linear": {}}, "the most of the objective in the model"),
        (
            {"sense": "maximize", "expression": {"power": [{"variable": "chairs"}, 2]}},
            "the most of the objective in the model",
        ),
    ],
)
def test_a_goal_is_told_in_words(objective: dict[str, Any], words: str) -> None:
    """#593: a plan's number says what it is the most or the least of."""

    def change(document: dict[str, Any]) -> None:
        document["format_version"] = "0.5"
        document["sets"] = {"towns": ["a", "b"]}
        document["tables"] = {"cost": {"over": ["towns"], "values": {"a": 1, "b": 2}}}
        document["variables"].append(
            {"id": "ship", "type": "continuous", "lower": 0, "over": ["towns"]}
        )
        document["objective"] = objective

    run = read_run("optimization_result_program", change)
    assert program_finding(run[0], run).evidence["goal"] == words


def test_a_long_goal_is_not_written_out() -> None:
    def change(document: dict[str, Any]) -> None:
        document["variables"] += [{"id": f"v{n}", "type": "continuous"} for n in range(3)]
        document["objective"]["linear"].update({f"v{n}": 1 for n in range(3)})

    run = read_run("optimization_result_program", change)
    assert program_finding(run[0], run).evidence["goal"] == "the most of the objective in the model"


def test_a_mathematical_optimization_with_alternate_optima_says_so() -> None:
    """Owner option B on #176: the adapter's W211 in `warnings` adds a sentence and
    `alternate` to the evidence; the rest of the finding is unchanged."""
    run = read_run("optimization_result_program")
    summary = run[0]
    plain = program_finding(summary, run)
    summary["warnings"].append(ALTERNATE_OPTIMA.as_dict())
    found = program_finding(summary, run)
    assert found.text == (
        "The best plan reaches a goal of 2,200; no other plan within "
        "these limits does better, for the rules as entered. It sets chairs to 24 and "
        "tables to 14. 2 of 2 limits are fully used. Other plans reach the same goal; this is one "
        "of them."
    )
    assert found.evidence == {**plain.evidence, "alternate": True}
    assert "alternate" not in plain.evidence


def test_another_warning_adds_no_alternate_sentence() -> None:
    run = read_run("optimization_result_program")
    run[0]["warnings"].append({**ALTERNATE_OPTIMA.as_dict(), "code": "W210"})
    assert program_finding(run[0], run).text.endswith("2 of 2 limits are fully used.")


def test_a_plans_text_counts_a_decision_that_is_noise_beside_the_others_as_0() -> None:
    """#693: a decision at 4.37e-12 (the large network's ``ship[w1,c656]``) or -0 is at 0; the
    evidence keeps every value as the run stored it."""
    run = read_run("optimization_result_program")
    run[0]["variables"].update({"chairs": 24.0, "tables": 4.37e-12})
    found = program_finding(run[0], run)
    assert " It sets chairs to 24 and tables to 0. " in found.text
    assert found.evidence["variables"] == {"chairs": 24.0, "tables": 4.37e-12}
    run[0]["variables"].update({"chairs": -0.0, "tables": 0.0})
    assert " It sets chairs to 0 and tables to 0. " in program_finding(run[0], run).text
    run[0]["variables"]["tables"] = 1e-7
    assert "tables to 0.0000001. " in program_finding(run[0], run).text


@pytest.mark.parametrize(
    ("sense", "costs", "rows", "headline"),
    [
        (
            "minimize",
            [5e9],
            [([1e9], ">=", 100)],
            "500; no other plan within these limits does better, for the rules as entered. It sets",
        ),
        (
            "maximize",
            [8e-7],
            [([1], "<=", 2e9)],
            "1,600; no other plan within "
            "these limits does better, for the rules as entered. It sets",
        ),
        (
            "minimize",
            [3, 4],
            [([1e6, 2e6], ">=", 0.2), ([3e6, 1e6], ">=", 0.3)],
            "0.00000048; no other plan within "
            "these limits does better, for the rules as entered. It sets",
        ),
    ],
)
def test_a_small_plan_in_large_units_is_not_said_to_be_0(
    sense: str,
    costs: list[float],
    rows: list[tuple[list[float], str, float]],
    headline: str,
    tmp_path: Path,
) -> None:
    """Review of #693: |value| <= 1e-6 read as 0 for decisions and the goal."""
    names = [f"x{at}" for at in range(len(costs))]
    document = {
        "format_version": "0.1",
        "meta": {"name": "Small"},
        "domain": "optimization",
        "variables": [{"id": name, "type": "continuous", "lower": 0} for name in names],
        "objective": {"sense": sense, "linear": dict(zip(names, costs, strict=True))},
        "constraints": [
            {"id": f"c{at}", "linear": dict(zip(names, row, strict=True)), "op": op, "rhs": rhs}
            for at, (row, op, rhs) in enumerate(rows)
        ],
    }
    model = load_document(document).model
    assert model is not None
    adapter = HighsAdapter()
    adapter.translate(model, None, tmp_path)
    adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None
    [found] = find({**solution, "warnings": []}, model)
    assert found.text.startswith(f"The best plan reaches a goal of {headline} ")


def test_a_plans_goal_has_the_figures_of_a_published_optimum() -> None:
    """#693: OR-Library's cap41 is 1,040,444.375, not 1,040,000."""
    run = read_run("optimization_result_program")
    run[0]["objective"] = 1040444.375
    found = program_finding(run[0], run)
    assert found.text.startswith(
        "The best plan reaches a goal of 1,040,444.375; no other plan within "
        "these limits does better, for the rules as entered. "
    )
    assert found.evidence["objective"] == 1040444.375


def test_a_mathematical_optimization_without_constraints() -> None:
    def no_constraints(document: dict[str, Any]) -> None:
        document["constraints"] = []

    run = read_run("optimization_result_program", no_constraints)
    run[0]["constraints"] = {}
    assert program_finding(run[0], run).text == (
        "The best plan reaches a goal of 2,200; no other plan within "
        "these limits does better, for the rules as entered. It sets chairs to 24 "
        "and tables to 14."
    )
    del run[0]["variables"]["tables"]
    assert program_finding(run[0], run).text.endswith(" It sets chairs to 24.")
    run[0]["variables"] = {}
    assert program_finding(run[0], run).text == (
        "The best plan reaches a goal of 2,200; no other plan within "
        "these limits does better, for the rules as entered."
    )


NO_PLAN: dict[str, Any] = {"objective": None, "variables": {}, "constraints": {}}


def test_a_mathematical_optimization_that_no_plan_meets() -> None:
    run = read_run("optimization_result_program")
    run[0].update({"status": "infeasible", **NO_PLAN})
    found = program_finding(run[0], run)
    assert (found.severity, found.text) == ("warning", "No plan keeps every limit.")
    assert found.evidence == {"status": "infeasible"}


def reason(**given: Any) -> dict[str, Any]:
    """What the engine says when it found nothing, with ``given`` (#826)."""
    nothing = {"conflict": None, "changes": None, "in_all": 0, "smallest": False}
    return {**nothing, "no_whole_number": [], **given}


CHANGES = [{"constraint": "order", "from": 50, "to": 45.0}]
TWO = [*CHANGES, {"constraint": "labour", "from": 450, "to": 1500}]
AWAY = [{"variable": "x", "direction": "up"}, {"variable": "y", "direction": "down"}]


@pytest.mark.parametrize(
    ("status", "why", "said"),
    [
        (
            "infeasible",
            reason(
                conflict={"constraints": ["labour", "order"], "bounds": []},
                changes=CHANGES,
                in_all=1,
                smallest=True,
            ),
            "No plan keeps every limit. These cannot all be kept: labour and order. "
            "The least change that allows a plan: lower order from 50 to 45.",
        ),
        (
            "infeasible",
            reason(
                conflict={
                    "constraints": ["order"],
                    "bounds": [{"variable": name, "bound": "upper"} for name in ("x", "y", "x")],
                }
            ),
            "No plan keeps every limit. The limit order cannot be kept within the bounds of "
            "x and y.",
        ),
        (
            "infeasible",
            reason(conflict={"constraints": ["order"], "bounds": None}),
            "No plan keeps every limit. The limit order cannot be kept within the bounds of "
            "the decisions.",
        ),
        (  # all of a number that is to be typed in
            "infeasible",
            reason(changes=[{"constraint": "need", "from": 700, "to": 571.428571428571}], in_all=1),
            "No plan keeps every limit. No small set of limits that rule each other out was "
            "found. A change that allows a plan: lower need from 700 to "
            "571.428571428571.",
        ),
        (
            "infeasible",
            reason(),
            "No plan keeps every limit. No small set of limits that rule each other out was found.",
        ),
        (
            "infeasible",
            reason(changes=TWO, in_all=2),
            "No plan keeps every limit. No small set of limits that rule each other out was "
            "found. A change that allows a plan: lower order from 50 to 45 and raise labour "
            "from 450 to 1,500.",
        ),
        (
            "infeasible",
            reason(changes=TWO, in_all=9, smallest=True),
            "No plan keeps every limit. No small set of limits that rule each other out was "
            "found. The least change that allows a plan: lower order from "
            "50 to 45, raise labour from 450 to 1,500 and change 7 more limits.",
        ),
        (
            "infeasible",
            reason(no_whole_number=["x"]),
            "No plan keeps every limit. No whole number is within its own bounds: x.",
        ),
        (
            "unbounded",
            {"runs_away": AWAY[:1], "in_all": 1},
            "The goal can be improved without limit: x can grow without end. "
            "A bound or a limit is missing.",
        ),
        (
            "unbounded",
            {"runs_away": AWAY, "in_all": 3},
            "The goal can be improved without limit: x can grow, y can fall and 1 more decision "
            "can change without end together. A bound or a limit is missing.",
        ),
    ],
)
def test_why_there_is_no_plan_is_said(status: str, why: dict[str, Any], said: str) -> None:
    run = read_run("optimization_result_program")
    run[0].update({"status": status, **NO_PLAN, "why": why})
    found = program_finding(run[0], run)
    assert (found.severity, found.text) == ("warning", said)
    assert found.evidence == {"status": status, "why": why}


@pytest.mark.parametrize(
    ("bounds", "said", "evidence"),
    [
        (
            [{"lower": 0}, {"lower": 0}],
            " x0 and x1 have no upper bound.",
            {"no_upper": ["x0", "x1"]},
        ),
        (
            [{}, {"lower": 0, "upper": 5}],
            " x0 has no upper bound. x0 has no lower bound.",
            {"no_upper": ["x0"], "no_lower": ["x0"]},
        ),
        ([{"lower": 0, "upper": 1}, {"type": "binary"}], "", {}),
        (
            [{"lower": 0}] * 7,
            " x0, x1, x2, x3, x4 and 2 more have no upper bound.",
            {"no_upper": [f"x{at}" for at in range(7)]},
        ),
    ],
)
def test_a_goal_without_limit_names_the_decisions_without_a_bound(
    bounds: list[dict[str, Any]], said: str, evidence: dict[str, Any]
) -> None:
    """#597: "unbounded" alone does not say which decision to give a bound."""

    def change(document: dict[str, Any]) -> None:
        document["variables"] = [
            {"id": f"x{at}", "type": "continuous", **bound} for at, bound in enumerate(bounds)
        ]
        document["objective"] = {"sense": "maximize", "linear": {"x0": 1}}
        document["constraints"] = []

    run = read_run("optimization_result_program", change)
    run[0].update({"status": "unbounded", **NO_PLAN})
    found = program_finding(run[0], run)
    opening = "The goal can be improved without limit: a bound or a limit is missing."
    assert (found.severity, found.text) == ("warning", opening + said)
    assert found.evidence == {"status": "unbounded", **evidence}


def test_no_conflict_is_spoken_of_in_a_whole_number_plan() -> None:
    """#826: none is ever looked for."""

    def change(document: dict[str, Any]) -> None:
        document["variables"][0]["type"] = "integer"

    run = read_run("optimization_result_program", change)
    why = reason(changes=CHANGES, in_all=1)
    run[0].update({"status": "infeasible", **NO_PLAN, "why": why})
    assert program_finding(run[0], run).text == (
        "No plan keeps every limit. A change that allows a plan: lower order from 50 to 45."
    )


def test_a_decision_below_0_without_a_lower_bound_is_said() -> None:
    """#597: a plan that makes -24 chairs is right by the model and wrong for its maker."""

    def change(document: dict[str, Any]) -> None:
        for item in document["variables"]:
            item.pop("lower", None)

    run = read_run("optimization_result_program", change)
    run[0]["variables"] = {"chairs": -24.0, "tables": 14.0}
    found = program_finding(run[0], run)
    assert found.text.endswith(" The plan puts chairs below 0: it has no lower bound.")
    assert found.evidence["below_zero"] == 1
    # Not where the file gives a bound below 0, nor for a value that is noise.
    given = read_run("optimization_result_program")
    given[0]["variables"] = {"chairs": -24.0, "tables": 14.0}
    assert "below_zero" not in program_finding(given[0], given).evidence
    run[0]["variables"] = {"chairs": -4e-12, "tables": 14.0}
    assert "below_zero" not in program_finding(run[0], run).evidence


def test_a_feasible_answer_says_it_stopped_within_its_gap() -> None:
    # #347: a solve stopped at its limit with a plan, and how far from the best possible.
    run = read_run("optimization_result_program")
    run[0].update({"status": "feasible", "gap": 0.0123})
    found = program_finding(run[0], run)
    assert found.severity == "info"
    assert found.text.startswith("The plan found reaches a goal of 2,200, not proven the best. ")
    assert found.text.endswith(
        " The solve stopped at its limit; the best possible goal may be better than this one "
        "by up to 1.23%."
    )
    assert found.evidence["status"] == "feasible" and found.evidence["gap"] == 0.0123


@pytest.mark.parametrize("gap", [0.51, 24.2, 1e307])
def test_a_plan_far_from_proven_gives_no_percentage(gap: float) -> None:
    # #596 (FRM-5): one recipe was "within 2,420% of the best possible".
    run = read_run("optimization_result_program")
    run[0].update({"status": "feasible", "gap": gap})
    found = program_finding(run[0], run)
    assert found.text.startswith("Good plan found, not proven: it reaches a goal of 2,200. ")
    assert found.text.endswith(
        " The solve stopped at its limit, too early to say how near the best plan is."
    )
    assert "%" not in found.text and found.evidence["gap"] == gap


def test_a_plan_with_several_goals_is_the_best_for_the_first_alone() -> None:
    # #596: its status and value are of the first goal, and the trade-off has better ones for
    # the others, so "no other plan does better" would be untrue.
    path = Path(__file__).parents[2] / "benchmarks" / "trade_off" / "model.json"
    model = load_document(json.loads(path.read_text("utf-8"))).model
    assert model is not None
    summary = read_run("optimization_result_program")[0]

    def said() -> list[str]:
        key = KeyMeasure("objective", f"It costs {BLANK}.")
        return [item.text for item in find(summary, model, key_measure=key)]

    answer, result = said()
    assert answer == "It costs 2,200. It is the best for the first goal alone."
    assert result.startswith(
        "The best plan for the first goal alone reaches a goal of 2,200; the trade-off shows "
        "what the other goals cost. "
    )
    summary.update({"status": "feasible", "gap": 0.01})
    assert said()[1].startswith(
        "The plan found for the first goal alone reaches a goal of 2,200, not proven the best. "
    )
    summary["gap"] = 24.2
    assert said()[1].startswith(
        "Good plan found for the first goal alone, not proven: it reaches a goal of 2,200. "
    )


def test_a_feasible_answer_without_a_gap_says_so() -> None:
    run = read_run("optimization_result_program")
    run[0].update({"status": "feasible", "gap": None})
    assert program_finding(run[0], run).text.endswith(
        " The solve stopped at its limit; how much better the best possible plan is, is not known."
    )


# --- the finding object and determinism ----------------------------------------------------


def test_same_input_same_findings_in_a_fixed_order() -> None:
    for name in ("unstable_fires", "not_enough_runs_scenarios", "optimization_result_fires"):
        summary, model = read_run(name)
        first = [item.as_dict() for item in find(summary, model)]
        second = [item.as_dict() for item in find(*read_run(name))]
        assert first == second
        assert json.loads(json.dumps(first)) == first


def test_the_order_is_optimization_then_unstable_then_each_scenario() -> None:
    summary, model = read_run("unstable_fires")
    assert rules_of(find(summary, model)) == ["answer", "unstable", "bottleneck"]
    summary, model = read_run("not_enough_runs_scenarios")
    unseparated(summary, "till.wait.mean", 40.0)
    found = find(summary, model)
    assert [(item.rule, item.scenario) for item in found] == [
        ("answer", "now"),
        ("answer", "slower"),
        ("busiest", "now"),
        ("not_enough_runs", "now"),
        ("busiest", "slower"),
        ("not_enough_runs", "slower"),
        ("not_enough_runs", "slower"),
    ]
    assert "cannot be told apart" in found[-1].text


def test_findings_do_not_change_their_input() -> None:
    summary, model = read_run("optimization_result_fires")
    before = json.dumps(summary, sort_keys=True)
    find(summary, model)
    assert json.dumps(summary, sort_keys=True) == before


def test_a_finding_is_frozen_and_its_dict_has_spec_4s_keys() -> None:
    summary, model = read_run("idle_capacity_fires")
    found = find(summary, model)[0]
    assert list(found.as_dict()) == [
        "rule",
        "severity",
        "component",
        "scenario",
        "text",
        "evidence",
    ]
    with pytest.raises(AttributeError):
        found.text = "changed"  # type: ignore[misc]


def test_an_18000_variable_optimization_gives_a_short_finding_without_ids() -> None:
    """#82's case (Reviewer A's 18,000-variable run gave a 10,763-character finding), and
    #693: the text counts the decisions and names none; the evidence holds every one."""

    def large(document: dict[str, Any]) -> None:
        document["variables"] += [
            {"id": f"v{n:05d}", "type": "continuous", "lower": 0} for n in range(18_000)
        ]

    run = read_run("optimization_result_program", large)
    run[0]["variables"].update({f"v{n:05d}": float(n % 7) for n in range(18_000)})
    found = program_finding(run[0], run)
    assert found.text == (
        "The best plan reaches a goal of 2,200; no other plan within "
        "these limits does better, for the rules as entered. 15,430 of 18,002 decisions are "
        "not at 0, and 2 of 2 limits are fully used."
    )
    variables = found.evidence["variables"]
    assert isinstance(variables, dict) and len(variables) == 18_002
    assert found.evidence["tight"] == ["wood", "labour"]


# --- pool_use (M19, #257; M8-5, M10-67) ----------------------------------------------------


def set_utilization(summary: dict[str, Any], metric: str, value: float) -> None:
    summary["scenarios"]["default"]["metrics"][metric]["mean"] = value


def test_a_busy_pool_names_the_servers_that_wait_for_it() -> None:
    summary, model = read_run("pool_use_fires")
    [finding] = [item for item in find(summary, model) if item.rule == "pool_use"]
    assert finding.text == (
        "nurses is busy 89% of the time: exam_rooms and treatment_rooms wait for its units."
    )
    assert (finding.severity, finding.component, finding.scenario) == ("info", "nurses", "default")
    assert finding.evidence == {"nurses.utilization": pytest.approx(0.889, abs=0.001)}


def test_a_busy_pool_used_by_one_server_says_it_waits() -> None:
    """#425: one server "waits", not "wait"."""

    def one_user(document: dict[str, Any]) -> None:
        for component in document["components"]:
            if component["id"] == "treatment_rooms":
                del component["params"]["pool"]

    summary, model = read_run("pool_use_fires", one_user)
    assert texts(find(summary, model), "pool_use") == [
        "nurses is busy 89% of the time: exam_rooms waits for its units."
    ]


def test_a_busy_pool_names_the_failure_whose_repairs_wait_for_it() -> None:
    """#922: a repair needs someone of the pool, as an item does."""

    def repaired(document: dict[str, Any]) -> None:
        time = {"dist": "constant", "value": "1 h"}
        params = {"target": "exam_rooms", "time_to_failure": time, "time_to_repair": time}
        params |= {"repair_pool": "nurses"}
        document["format_version"] = "0.23"
        document["components"].append({"id": "jam", "type": "failure", "params": params})

    summary, model = read_run("pool_use_fires", repaired)
    [text] = texts(find(summary, model), "pool_use")
    assert text.endswith(": exam_rooms, treatment_rooms and jam wait for its units.")


def test_a_pool_at_0_80_is_silent_and_the_threshold_moves_it() -> None:
    summary, model = read_run("pool_use_silent")
    assert "pool_use" not in rules_of(find(summary, model, Thresholds()))
    found = find(summary, model, Thresholds(bottleneck_utilization=0.80))
    assert texts(found, "pool_use") == [
        "nurses is busy 80% of the time: exam_rooms and treatment_rooms wait for its units."
    ]


def test_an_idle_pool_is_idle_capacity_of_its_own_and_not_when_scheduled() -> None:
    summary, model = read_run("pool_use_silent")
    set_utilization(summary, "nurses.utilization", 0.25)
    assert texts(find(summary, model), "pool_use") == ["nurses is idle 75% of the time."]
    summary, model = read_run("pool_use_silent", add_schedule("nurses"))
    set_utilization(summary, "nurses.utilization", 0.25)
    assert texts(find(summary, model), "pool_use") == []


def test_a_scheduled_busy_pool_is_busy_of_the_time_it_was_available() -> None:
    summary, model = read_run("pool_use_fires", add_schedule("nurses"))
    assert texts(find(summary, model), "pool_use") == [
        "nurses is busy 89% of the time it was available: exam_rooms and treatment_rooms "
        "wait for its units."
    ]


def test_a_pool_with_absenteeism_is_judged_over_the_units_that_came() -> None:
    def absent(document: dict[str, Any]) -> None:
        document["format_version"] = "0.20"
        (nurses,) = [item for item in document["components"] if item["id"] == "nurses"]
        nurses["params"]["absenteeism"] = {"probability": 0.1}

    summary, model = read_run("pool_use_fires", absent)
    assert texts(find(summary, model), "pool_use") == [
        "nurses is busy 89% of the time it was available: exam_rooms and treatment_rooms "
        "wait for its units."
    ]
    set_utilization(summary, "nurses.utilization", 0.25)
    assert texts(find(summary, model), "pool_use") == [
        "nurses is idle 75% of the time it was available."
    ]


def test_a_pool_without_a_utilization_is_not_judged() -> None:
    summary, model = read_run("pool_use_fires")
    del summary["scenarios"]["default"]["metrics"]["nurses.utilization"]
    assert "pool_use" not in rules_of(find(summary, model))


def test_pool_use_comes_after_idle_capacity() -> None:
    summary, model = read_run("pool_use_fires")
    assert rules_of(find(summary, model)) == [
        "answer",
        "idle_capacity",
        "pool_use",
        "not_enough_runs",
    ]


def test_the_bottleneck_is_the_station_that_works_most_not_a_blocked_one() -> None:
    """#820: in a blocked line the first machine holds an item all the time, but works 67% of
    it; the machine that it waits for is the bottleneck."""
    summary, model = read_run("bottleneck_fires")
    metrics = summary["scenarios"]["default"]["metrics"]

    def spent(server: str, utilization: float, working: float, blocked: float = 0.0) -> None:
        shares = {"utilization": utilization, "utilization.working": working}
        for state in ("working", "blocked", "down", "off_shift"):
            shares[f"state.{state}"] = blocked if state == "blocked" else 0.0
        for name, mean in shares.items():
            share = {"mean": mean, "half_width": 0.0, "unit": "1", "n": 30}
            metrics[f"{server}.{name}"] = share

    def bottlenecks() -> list[Finding]:
        return [item for item in find(summary, model) if item.rule == "bottleneck"]

    spent("cut", 1.0, working=0.67, blocked=0.33)
    [found] = bottlenecks()
    assert found.component == "weld" and "weld.state.blocked" not in found.evidence
    spent("cut", 1.0, working=0.92, blocked=0.04)
    [found] = bottlenecks()
    assert found.component == "cut" and found.text.startswith("cut is the bottleneck: busy 92%")
    assert found.evidence["cut.utilization"] == 1.0
    assert found.evidence["cut.utilization.working"] == 0.92
    assert found.evidence["cut.state.blocked"] == 0.04


def test_unfinished_says_when_the_number_inside_is_still_growing() -> None:
    """#819: a day's 96 arrivals of which 47 leave, evenly behind; the same number inside
    from the start is only told."""
    summary, model = read_run("unfinished_fires")
    [found] = [item for item in find(summary, model) if item.rule == "unfinished"]
    assert (found.severity, found.component, found.scenario) == ("warning", None, "default")
    assert found.text == (
        "49 of the 96 items that arrived were still inside at the end of the run, and their "
        "number was still growing. Average waits and times then depend on how long the run is."
    )
    metrics = summary["scenarios"]["default"]["metrics"]
    assert found.evidence == {
        name: metrics[name]["mean"]
        for name in ("arrivals.created", "model.wip.start", "model.wip.mean", "model.wip.end")
    }
    metrics["model.wip.start"]["mean"] = metrics["model.wip.mean"]["mean"] = 48.0
    [found] = [item for item in find(summary, model) if item.rule == "unfinished"]
    assert found.severity == "info"
    assert found.text == (
        "49 of the 144 items that arrived were still inside at the end of the run. The averages "
        "leave out the waits and times that they had not finished."
    )
    metrics["model.wip.end"]["mean"] = 4.0  # under 5% of 144
    assert "unfinished" not in rules_of(find(summary, model))
    del metrics["model.wip.end"]  # a run from before it was kept
    assert "unfinished" not in rules_of(find(summary, model))


def inside(change: Mapping[str, Mapping[str, float | None]], **run: float) -> str | None:
    """What ``unfinished`` says of the overloaded day with other numbers: a line of one desk."""
    summary, model = read_run("unfinished_fires")
    summary.update(run)
    metrics = summary["scenarios"]["default"]["metrics"]
    for metric, entry in change.items():
        metrics[metric].update(entry)
    found = [item for item in find(summary, model) if item.rule == "unfinished"]
    return found[0].severity + ": " + found[0].text if found else None


def test_unfinished_is_silent_about_what_is_only_in_service() -> None:
    """An item every 30 min to a desk of 20 min, for 8.1 h: nothing ever waits (review)."""
    ends = {"mean": 1.0, "half_width": 0.0}
    assert inside({"arrivals.created": {"mean": 17.0}, "model.wip.end": ends}) is None


def test_unfinished_calls_growing_only_what_is_more_than_chance() -> None:
    """A stable desk at 75% for 8 h: about 5 of 80 inside, plus or minus 4; one replication
    has no interval."""
    mean = {"model.wip.mean": {"mean": 2.6}, "arrivals.created": {"mean": 80.0}}
    for spread in (4.0, None):
        said = inside(mean | {"model.wip.end": {"mean": 5.0, "half_width": spread}})
        assert said is not None and said.startswith("info: 5 of the 80 items that arrived were")


def test_unfinished_counts_what_was_inside_after_the_warm_up() -> None:
    """The overloaded day observed from 12 h: 25 inside then, and 48 arrivals (review)."""
    change = {
        "arrivals.created": {"mean": 48.0},
        "model.wip.start": {"mean": 25.0},
        "model.wip.mean": {"mean": 37.0},
    }
    said = inside(change, warmup=43200.0)
    assert said is not None and said.startswith(
        "warning: 49 of the 73 items that were inside after the warm-up or arrived were still "
        "inside at the end of the run, and their number was still growing."
    )


@pytest.mark.parametrize("pool", [None, "staff"])
def test_unfinished_is_not_hidden_by_units_that_stand_idle(
    tmp_path: Path, pool: str | None
) -> None:
    """The overloaded day before 60 beds that are hardly used, and with 60 desks for the one
    clerk who works at them (review): the units there are say nothing of who waits."""
    path = Path(__file__).resolve().parents[2] / "benchmarks" / "overloaded_day" / "model.json"
    document = json.loads(path.read_text("utf-8"))
    desk = next(item for item in document["components"] if item["id"] == "desk")
    if pool is None:
        beds = {"capacity": 60, "service": {"dist": "constant", "value": "1 h"}}
        document["components"].append({"id": "beds", "type": "server", "params": beds})
        out = next(link for link in document["connections"] if link["from"] == "desk.out")
        out["to"] = "beds.in"
        document["connections"].append({"from": "beds.out", "to": "exit.in"})
    else:
        desk["params"] |= {"capacity": 60, "pool": pool}
        clerk = {"id": pool, "type": "resource_pool", "params": {"capacity": 1}}
        document["components"].append(clerk)
    model = load_document(document).model
    assert model is not None
    summary = run_experiment(ProcessAdapter(), model, model.experiments[0].id, tmp_path).summary
    assert summary is not None
    [found] = [item for item in find(summary, model) if item.rule == "unfinished"]
    assert found.severity == "warning" and " of the 96 items that arrived were" in found.text


def one_desk(tmp_path: Path, length: str, service: str, *extra: dict[str, Any]) -> str | None:
    """How ``unfinished`` is told of an item every 30 min to one desk."""
    each = line("a", "30 min", service)
    each["components"] += extra
    document = {
        "format_version": "0.23",
        "meta": {"name": "One desk"},
        "domain": "process",
        **each,
        "experiments": [{"id": "base", "length": length, "replications": 2, "seed": 1}],
    }
    for item in extra:
        if item["type"] == "batch":  # before the desk
            document["connections"].append(
                {"from": f"{item['id']}.out", "to": document["connections"][0]["to"]}
            )
            document["connections"][0]["to"] = f"{item['id']}.in"
        if item["type"] == "branch":  # after the desk: half go back
            document["connections"][1]["to"] = f"{item['id']}.in"
            document["connections"] += [
                {"from": f"{item['id']}.good", "to": "a_out.in"},
                {"from": f"{item['id']}.again", "to": "a_s1.in"},
            ]
    loaded = load_document(document)
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    summary = run_experiment(ProcessAdapter(), loaded.model, "base", tmp_path).summary
    assert summary is not None
    found = [item for item in find(summary, loaded.model) if item.rule == "unfinished"]
    return found[0].severity if found else None


SHIFT = {
    "id": "shift",
    "type": "schedule",
    "params": {"target": "a_s1", "shifts": [{"start": "0 h", "end": "8 h", "capacity": 1}]},
}
AGAIN = {
    "id": "check",
    "type": "branch",
    "params": {
        "routes": ["good", "again"],
        "rule": "probability",
        "weights": {"good": 1, "again": 1},
    },
}


def test_unfinished_does_not_take_a_nights_queue_for_growth(tmp_path: Path) -> None:
    """A desk on shift for 8 h a day, items day and night (reviews): at 7.5 min it clears the
    queue every day, and 32 are inside at every midnight; at 20 min it can't. Nor can it at
    9 min with half done again, which the check for overload does not see."""
    assert one_desk(tmp_path / "a", "48 h", "7.5 min", SHIFT) == "info"
    assert one_desk(tmp_path / "b", "48 h", "20 min", SHIFT) == "warning"
    assert one_desk(tmp_path / "c", "480 h", "9 min", SHIFT, AGAIN) == "warning"


def test_opening_hours_are_read_as_a_schedule_is(tmp_path: Path) -> None:
    """The same day of 8 h as opening hours of the desk (#823): the queue of the night is no
    growth, and the capacity is the time that the desk was open."""
    params = {"targets": ["a_s1"], "hours": [{"start": "0 h", "end": "8 h"}]}
    day = {"id": "day", "type": "opening_hours", "params": params}
    assert one_desk(tmp_path / "a", "48 h", "7.5 min", day) == "info"
    assert one_desk(tmp_path / "b", "48 h", "20 min", day) == "warning"

    def change(document: dict[str, Any]) -> None:
        document["format_version"] = "0.23"
        document["components"].append({**day, "params": {**params, "targets": ["weld"]}})

    assert texts(find(*read_run("bottleneck_fires", change)), "bottleneck")[0].startswith(
        "weld is the bottleneck: busy 90% of the time it was available,"
    )


def test_unfinished_does_not_count_a_batch_that_fills(tmp_path: Path) -> None:
    """Batches of 48, an item every 30 min: 46 or so are inside as the day ends (review)."""
    batch = {"id": "tray", "type": "batch", "params": {"size": 48}}
    assert one_desk(tmp_path / "a", "47 h", "10 min", batch) is None


def test_unfinished_counts_the_items_of_the_trays_on_a_pallet(tmp_path: Path) -> None:
    """Trays of 6 on pallets of 8, an item every 30 min: 47 are inside as the pallet fills, far
    more than the 14 that the two sizes add up to (#1061)."""
    pallet = {"id": "pallet", "type": "batch", "params": {"size": 8}}
    tray = {"id": "tray", "type": "batch", "params": {"size": 6}}
    assert one_desk(tmp_path / "a", "23 h", "10 min", pallet, tray) is None
    # A desk that cannot keep up with the trays is told of all the same.
    assert one_desk(tmp_path / "b", "240 h", "10 h", tray) == "warning"


def test_unfinished_follows_what_a_unit_holds_through_the_blocks() -> None:
    """A pallet of 4 trays of 10 is 40 items, and a tray of 10 once it is taken apart; a loop
    that puts batches into batches has no largest unit (#1061)."""

    def reaching(components: list[dict[str, Any]], links: list[str]) -> Any:
        loaded = load_document(
            {
                "format_version": "0.23",
                "meta": {"name": "Trays"},
                "domain": "process",
                "components": components,
                "connections": [
                    dict(zip(("from", "to"), link.split(" "), strict=True)) for link in links
                ],
                "experiments": [{"id": "base", "length": "1 h", "replications": 2, "seed": 1}],
            }
        )
        assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
        return _reaching(loaded.model, {})

    start = {
        "id": "start",
        "type": "source",
        "params": {"interarrival": {"dist": "constant", "value": "1 min"}},
    }
    tray = {"id": "tray", "type": "batch", "params": {"size": 10}}
    kit = {"id": "kit", "type": "assemble", "params": {"parts": {"a": 3, "b": 1}}}
    other = {**start, "id": "other"}
    apart = {"id": "apart", "type": "unbatch", "params": {}}
    end = {"id": "end", "type": "sink", "params": {}}
    found = reaching(
        [start, other, tray, kit, apart, end],
        [
            "start.out tray.in",
            "tray.out kit.a",
            "other.out kit.b",
            "kit.out apart.in",
            "apart.out end.in",
        ],
    )
    assert (found["tray"], found["kit"], found["apart"], found["end"]) == (
        (1.0,),
        (10.0, 1.0),
        (40.0, 10.0, 1.0),
        (10.0, 1.0),
    )
    again = {
        "id": "again",
        "type": "branch",
        "params": {"routes": ["back", "on"], "rule": "shortest_queue"},
    }
    links = ["start.out tray.in", "tray.out again.in", "again.back tray.in", "again.on end.in"]
    assert reaching([start, tray, again, end], links) is None
    # Boxes of 50 and pallets of 4 trays of 10 taken apart at one block: trays of 10 leave it.
    box = {**tray, "id": "box", "params": {"size": 50}}
    pallet = {**tray, "id": "pallet", "params": {"size": 4}}
    links = ["start.out box.in", "other.out tray.in", "tray.out pallet.in"]
    links += ["box.out apart.in", "pallet.out apart.in", "apart.out end.in"]
    found = reaching([start, other, box, tray, pallet, apart, end], links)
    assert (found["apart"], found["end"]) == ((50.0, 10.0, 1.0), (10.0, 1.0))


def test_unfinished_reads_many_ways_through_batches_in_time() -> None:
    """Forty stages, each of two batches side by side: 2**40 ways through (review of #1163)."""
    components, links, before = [], [], "start.out"
    for stage in range(40):
        fork = {"routes": ["a", "b"], "rule": "shortest_queue"}
        components.append({"id": f"f{stage}", "type": "branch", "params": fork})
        for way in "ab":
            size = 10**9 + (2**stage if way == "a" else 0)
            components.append({"id": f"{way}{stage}", "type": "batch", "params": {"size": size}})
            links.append({"from": f"f{stage}.{way}", "to": f"{way}{stage}.in"})
        links += [{"from": each, "to": f"f{stage}.in"} for each in before.split()]
        before = f"a{stage}.out b{stage}.out"
    links += [{"from": each, "to": "end.in"} for each in before.split()]
    hour = {"dist": "constant", "value": "1 h"}
    components.append({"id": "start", "type": "source", "params": {"interarrival": hour}})
    components.append({"id": "end", "type": "sink", "params": {}})
    loaded = load_document(
        {
            "format_version": "0.23",
            "meta": {"name": "Ways"},
            "domain": "process",
            "components": components,
            "connections": links,
            "experiments": [{"id": "base", "length": "1 h", "replications": 2, "seed": 1}],
        }
    )
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    found = _reaching(loaded.model, {})
    assert found is not None and len(found["end"]) == 41


def test_unfinished_reads_batches_too_large_to_add_up(tmp_path: Path) -> None:
    """Two sizes whose sum is past the largest number (review): no finding, and no error."""
    batches = [{"id": i, "type": "batch", "params": {"size": 10**308}} for i in ("b", "c")]
    assert one_desk(tmp_path / "a", "47 h", "10 min", *batches) is None


def test_the_findings_give_a_measure_one_unit_across_the_options() -> None:
    """As the table of the options does (#593): no option's wait is in minutes beside hours, and
    none is too small to read in the unit."""
    metric = "till.wait.mean"

    def texts(*means: float) -> list[str]:
        held = {str(at): {"metrics": {metric: {"mean": mean}}} for at, mean in enumerate(means)}
        units = _Units.of({"scenarios": held})
        return [units.text(metric, mean, "s") for mean in means]

    assert texts(3000, 4200) == ["0.833 h", "1.17 h"]
    assert texts(4540, 0, 40) == ["1.26 h", "0 h", "0.0111 h"]
    assert texts(4540, 0.111) == ["4,540 s", "0.111 s"]
    assert _Units.of({}).text(metric, None, "s") == "not defined"
    # A wait's percentiles go with its average (review).
    spread = {"till.wait.mean": 2400.0, "till.wait.p50": 0.0, "till.wait.max": 260_000.0}
    held = {"today": {"metrics": {name: {"mean": mean} for name, mean in spread.items()}}}
    units = _Units.of({"scenarios": held})
    shown = [units.text(name, mean, "s") for name, mean in spread.items()]
    assert shown == ["40 min", "0 min", "4,330 min"]
