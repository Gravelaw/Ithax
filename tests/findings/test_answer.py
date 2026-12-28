"""The rules ``answer`` and ``busiest`` (spec 4 "Finding rules"; #595): every run says what it
answers, first, and names what is busiest where no stronger rule does."""

import copy
from dataclasses import replace

import pytest
from findings_support import FIXTURES, read_run

from ithax.findings import BLANK, Finding, KeyMeasure, Thresholds, find
from ithax.templates import inputs

WAIT = KeyMeasure("till.wait.mean", f"Customers wait {BLANK} on average.")


def said(found: list[Finding], rule: str) -> list[str]:
    return [item.text for item in found if item.rule == rule]


def test_a_key_measure_has_one_mark_for_its_value() -> None:
    assert inputs.BLANK == BLANK


@pytest.mark.parametrize("name", sorted(path.stem for path in FIXTURES.glob("*.json")))
def test_every_run_says_what_it_answers_first(name: str) -> None:
    """Spec 4's row: by ``answer``, or by the result of a search or a plan; and what is still
    uncertain is never the first finding."""
    summary, model = read_run(name)
    rules = [item.rule for item in find(summary, model) if item.rule != "sketch_preview"]
    if name == "no_answer_fires":  # its numbers are no answer, and that comes first (#1135)
        assert rules == ["no_answer"]
        return
    is_solved = "search" in summary or "status" in summary
    assert rules[0] == ("optimization_result" if is_solved else "answer")
    assert rules.count("answer") == (0 if is_solved else len(summary["scenarios"]))


def test_the_template_s_words_lead() -> None:
    summary, model = read_run("bottleneck_silent")
    [answer] = [item for item in find(summary, model, key_measure=WAIT) if item.rule == "answer"]
    mean = summary["scenarios"]["default"]["metrics"]["till.wait.mean"]["mean"]
    assert answer.as_dict() == {
        "rule": "answer",
        "severity": "info",
        "component": "till",
        "scenario": "default",
        "text": "Customers wait 4.46 min on average.",
        "evidence": {"till.wait.mean": mean},
    }


def test_a_measure_the_run_has_not_gives_way_to_the_time_in_the_system() -> None:
    gone = KeyMeasure("desk.wait.mean", f"Customers wait {BLANK} on average.")
    summary, model = read_run("bottleneck_silent")
    expected = ["An item spends 5.96 min in the system on average."]
    assert said(find(summary, model, key_measure=gone), "answer") == expected
    summary["scenarios"]["default"]["metrics"]["till.wait.mean"]["mean"] = None
    assert said(find(summary, model, key_measure=WAIT), "answer") == expected


def test_the_first_objective_comes_before_the_time_in_the_system() -> None:
    summary, model = read_run("optimization_result_fires")
    del summary["search"]
    assert said(find(summary, model), "answer") == ["Average wait at till: 14.6 s."]


def test_with_two_exits_the_one_most_leave_through_is_named_by_its_label() -> None:
    summary, model = read_run("bottleneck_silent")
    [leaving] = [item for item in model.components if item.type == "sink"]
    side = replace(leaving, id="side", label="the side door")
    model = replace(model, components=(*model.components, side))
    metrics = summary["scenarios"]["default"]["metrics"]
    metrics["side.throughput"] = copy.deepcopy(metrics["exit.throughput"])
    metrics["side.throughput"]["mean"] *= 2
    metrics["side.cycle_time.mean"] = {**metrics["exit.cycle_time.mean"], "mean": 120.0}
    assert said(find(summary, model), "answer") == [
        "An item that leaves at the side door spends 2 min in the system on average."
    ]


def test_a_run_that_finished_nothing_says_so() -> None:
    summary, model = read_run("bottleneck_silent")
    metrics = summary["scenarios"]["default"]["metrics"]
    metrics["exit.cycle_time.mean"]["mean"] = None
    assert said(find(summary, model), "answer") == ["No item was finished in the time measured."]


def test_a_run_without_exits_has_its_first_measure_and_one_without_values_none() -> None:
    summary, model = read_run("bottleneck_silent")
    metrics = summary["scenarios"]["default"]["metrics"]
    for name in [name for name in metrics if name.startswith("exit.")]:
        del metrics[name]
    assert said(find(summary, model), "answer") == ["Items created at arrivals: 5,980."]
    for entry in metrics.values():
        entry["mean"] = None
    assert find(summary, model) == []


def test_a_stock_and_a_population_say_where_they_end() -> None:
    summary, model = read_run("below_zero_silent")
    assert said(find(summary, model), "answer") == ["warehouse ends at 10."]
    metrics = summary["scenarios"]["default"]["metrics"]
    summary["scenarios"]["default"]["metrics"] = {
        "people.infected.final": metrics["warehouse.value.final"]
    }
    assert said(find(summary, model), "answer") == ["people ends with 10 infected."]


@pytest.mark.parametrize(("metric", "shown"), [("objective", "2,200"), ("variables.chairs", "24")])
def test_a_plan_has_its_template_s_words_before_its_result(metric: str, shown: str) -> None:
    summary, model = read_run("optimization_result_program")
    key = KeyMeasure(metric, f"The plan gives {BLANK}.")
    found = find(summary, model, key_measure=key)
    assert [item.rule for item in found] == ["answer", "optimization_result"]
    assert found[0].text == (
        f"The plan gives {shown}. No other plan within these limits does better, for the rules "
        "as entered."
    )
    summary["status"] = "feasible"
    assert find(summary, model, key_measure=key)[0].text == (
        f"The plan gives {shown}. It is not proven the best."
    )
    lost = {**summary, "objective": -50.0}  # the words are for a gain or a cost
    if metric == "objective":
        found = find(lost, model, key_measure=key)
        assert [item.rule for item in found] == ["optimization_result"]
    gone = KeyMeasure("variables.gone", key.words)
    assert [item.rule for item in find(summary, model, key_measure=gone)] == ["optimization_result"]
    summary["status"] = "infeasible"
    assert [item.rule for item in find(summary, model, key_measure=key)] == ["optimization_result"]


def test_the_clinic_s_nurses_are_named_the_busiest() -> None:
    summary, model = read_run("pool_use_silent")
    assert said(find(summary, model), "busiest") == ["nurses is the busiest: busy 80% of the time."]


def test_one_station_is_not_called_the_busiest() -> None:
    summary, model = read_run("bottleneck_silent")
    assert said(find(summary, model), "busiest") == ["till is busy 75% of the time."]


def test_stations_equally_busy_are_all_named_with_the_shares_read() -> None:
    summary, model = read_run("bottleneck_silent")
    [till] = [item for item in model.components if item.id == "till"]
    model = replace(model, components=(*model.components, replace(till, id="oven")))
    metrics = summary["scenarios"]["default"]["metrics"]
    metrics["till.utilization"]["mean"] = 0.5
    metrics["oven.utilization"] = {**metrics["till.utilization"], "mean": 0.7}
    metrics["oven.utilization.working"] = {**metrics["till.utilization"]}
    [busiest] = [item for item in find(summary, model) if item.rule == "busiest"]
    assert busiest.text == "till and oven are the busiest: each busy 50% of the time."
    assert busiest.evidence == {
        "till.utilization": 0.5,
        "oven.utilization": 0.7,
        "oven.utilization.working": 0.5,
    }


def test_busiest_keeps_to_its_thresholds_and_gives_way_to_a_stronger_rule() -> None:
    summary, model = read_run("bottleneck_silent")
    assert said(find(summary, model, Thresholds(idle_utilization=0.8)), "busiest") == []
    assert said(find(summary, model, Thresholds(bottleneck_utilization=0.7)), "busiest") == []
    summary, model = read_run("unstable_fires")
    summary["scenarios"]["default"]["metrics"]["till.utilization"]["mean"] = 0.8
    assert "unstable" in [item.rule for item in find(summary, model)]
    assert said(find(summary, model), "busiest") == []
