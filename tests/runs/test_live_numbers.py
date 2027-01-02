"""What a run tells of itself before it ends (spec 3 "Progress events"; #116): key numbers from
its finished replications, and a search's candidates."""

import re
import sys
from pathlib import Path
from typing import Any

import pytest
from dummy_adapters import SearchAdapter
from test_local_search import file_bytes
from test_local_target import coffee_shop
from test_remote_target import remote_target
from test_search import searching

from ithax.engines.adapter import FinishedReplication, Progress
from ithax.engines.process.adapter import ProcessAdapter
from ithax.runs import live
from ithax.runs.live import (
    EVERY_S,
    MAX_LIVE_METRICS,
    Candidate,
    CandidateProgress,
    LiveNumbers,
    Replication,
    as_measured,
    live_of,
    read_live,
)
from ithax.runs.targets import LocalRun, LocalTarget
from ithax.strict_json import json_text, read_json, read_json_object_file
from platforms import posix_only


def one(value: float | None, scenario: str = "default") -> Replication:
    return Replication(scenario, {"till.wait.mean": (value, "s")}, 13)


def two_options() -> dict[str, Any]:
    document = coffee_shop(length="2 h", warmup="0 s", replications=4)
    document["experiments"][0]["scenarios"] = [
        {"id": "today", "set": {}},
        {"id": "more", "set": {"tills": 2}},
    ]
    return document


# --- The numbers ----------------------------------------------------------------------------


def test_the_numbers_are_averages_of_those_that_finished_with_their_ranges() -> None:
    numbers = LiveNumbers(3, 0.95, clock=lambda: 0.0)
    for value in (1.0, 3.0, 2.0):
        numbers.add(one(value))
    [event] = numbers.due()
    assert (event["type"], event["scenario"]) == ("metrics", "default")
    assert (event["finished"], event["planned"], event["measures"]) == (3, 3, 13)
    found = event["values"]["till.wait.mean"]
    # 4.303 is t(0.975, 2) in the tables of the NIST/SEMATECH handbook, 1.3.6.7.2.
    assert found["mean"] == 2.0 and found["half_width"] == pytest.approx(4.303 / 3**0.5, abs=1e-3)
    assert (found["unit"], found["n"]) == ("s", 3)


def test_a_value_that_is_not_defined_is_left_out() -> None:
    numbers = LiveNumbers(2, 0.95)
    numbers.add(one(None))
    [first] = numbers.due()
    assert first["values"]["till.wait.mean"] == {
        "mean": None,
        "half_width": None,
        "unit": "s",
        "n": 0,
    }
    numbers.add(one(4.0))
    [last] = numbers.due()
    assert last["values"]["till.wait.mean"]["mean"] == 4.0 and last["finished"] == 2


def test_each_scenario_is_told_at_most_every_two_seconds_and_at_once_after_its_last() -> None:
    clock = [100.0]
    numbers = LiveNumbers(4, 0.95, clock=lambda: clock[0])
    numbers.add(one(1.0))
    assert len(list(numbers.due())) == 1 and not list(numbers.due())
    numbers.add(one(2.0))
    numbers.add(one(2.0, "other"))
    assert [event["scenario"] for event in numbers.due()] == ["other"]
    clock[0] += EVERY_S - 0.01
    assert not list(numbers.due())
    clock[0] += 0.02
    [event] = numbers.due()  # with no replication since: nothing waits for the next one
    assert event["finished"] == 2
    numbers.add(one(2.0))
    assert not list(numbers.due())
    numbers.add(one(2.0))
    [event] = numbers.due()
    assert event["finished"] == event["planned"] == 4
    assert not list(numbers.due())


def test_long_sums_leave_the_service_most_of_its_time(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [0.0]

    def slow() -> float:
        clock[0] += 1.0  # each look at the clock is a second later: the sums took one
        return clock[0]

    numbers = LiveNumbers(100, 0.95, clock=slow)
    monkeypatch.setattr(live, "_ROUND_S", 100.0)
    numbers.add(one(1.0))
    assert list(numbers.due())
    numbers.add(one(1.0))
    clock[0] = 40.0
    assert not list(numbers.due())
    clock[0] = 100.0
    assert list(numbers.due())


def test_long_sums_let_the_run_be_watched_and_are_all_of_the_same_replications() -> None:
    """Review of pull request 1045: a call ends after a while, and the next one goes on."""
    clock = [0.0]

    def slow() -> float:
        clock[0] += live._ROUND_S * 0.4
        return clock[0]

    numbers = LiveNumbers(3, 0.95, clock=slow)
    metrics = {f"m{n}": (1.0, "s") for n in range(5)}
    numbers.add(Replication("default", metrics, 5))
    calls = 0
    while not (events := list(numbers.due())):  # bound: the assertion
        calls += 1
        assert calls < 10
        numbers.add(Replication("default", {name: (9.0, "s") for name in metrics}, 5))
        numbers.add(Replication("other", {}, 5))
        numbers.add(Replication("default", {f"new {calls}": (9.0, "s")}, 5))
    assert calls > 1
    [event, *_] = events
    assert list(event["values"]) == list(metrics) and event["finished"] == 1
    assert {(found["mean"], found["n"]) for found in event["values"].values()} == {(1.0, 1)}


@pytest.mark.parametrize("count", [0, 8])
def test_numbers_no_float_holds_are_not_defined(count: int) -> None:
    """Review of pull request 1045: the sums can overflow part way through a run."""
    numbers = LiveNumbers(1000, 0.95)
    for value in (1.7e308, -1.7e308, *[0.0] * count):
        numbers.add(one(value))
    [event] = numbers.due()
    found = event["values"]["till.wait.mean"]
    assert found == {"mean": 0.0, "half_width": None, "unit": "s", "n": count + 2}
    assert read_json(json_text(event).encode()) == event


def test_an_average_no_float_holds_is_not_defined() -> None:
    numbers = LiveNumbers(3, 0.95)
    for _ in range(2):
        numbers.add(one(sys.float_info.max))
    [event] = numbers.due()
    assert event["values"]["till.wait.mean"]["mean"] is None


def test_a_scenario_told_of_in_full_keeps_no_values() -> None:
    numbers = LiveNumbers(1, 0.95)
    numbers.add(one(1.0))
    assert list(numbers.due()) and not numbers._scenarios["default"].values


# --- What a worker sends --------------------------------------------------------------------


def test_a_replication_is_sent_with_its_first_metrics_and_how_many_it_has() -> None:
    rows = [
        (f"m{n}", float("nan") if n == 0 else 0.1 * n, "s") for n in range(MAX_LIVE_METRICS + 5)
    ]
    sent = live_of(Progress(0.5, "", FinishedReplication("a", rows)))
    assert isinstance(sent, Replication)
    assert len(sent.metrics) == MAX_LIVE_METRICS and sent.measures == MAX_LIVE_METRICS + 5
    assert sent.metrics["m0"] == (None, "s") and sent.metrics["m3"] == (0.1 * 3, "s")
    assert read_live(read_json(json_text(sent.as_dict()).encode())) == sent
    assert live_of(Progress(0.5, "")) is None


def test_a_value_that_no_float_holds_is_sent_as_none() -> None:
    """Review of pull request 1045: an integer parameter can be larger."""
    rows = [("huge", 10**309, "1"), ("inf", float("inf"), "s"), ("tills", 2, "1")]
    sent = Candidate(0, as_measured(rows), {}, True)
    assert dict(sent.values) == {"huge": (None, "1"), "inf": (None, "s"), "tills": (2, "1")}
    assert read_live(read_json(json_text(sent.as_dict()).encode())) == sent


def test_the_metrics_with_a_table_of_their_own_are_not_sent() -> None:
    """The shares of time (#820) and percentiles (#819) are read together, on Results."""
    rows = [("cut.state.idle", 0.5, "1"), ("cut.wait.p90", 90.0, "s")]
    rows += [("cut.utilization.working", 0.4, "1"), ("cut.wait.mean", 60.0, "s")]
    rows += [("cut.state.wait.mean", 30.0, "s")]  # of an item type called "state" (#1164)
    live = live_of(Progress(0.5, "", FinishedReplication("a", rows)))
    waits = {"cut.wait.mean": (60.0, "s"), "cut.state.wait.mean": (30.0, "s")}
    assert live == Replication("a", waits, 2)


def test_a_candidate_arrives_as_it_was_sent() -> None:
    sent = Candidate(3, {"tills": (2, "1")}, {"till.wait.mean": (None, "s")}, False, "busy")
    assert live_of(CandidateProgress(0.5, "", candidate=sent)) == sent
    assert read_live(read_json(json_text(sent.as_dict()).encode())) == sent


REPLICATION = one(1.0).as_dict()
CANDIDATE = Candidate(0, {"tills": (2, "1")}, {}, True).as_dict()


@pytest.mark.parametrize(
    "found",
    [
        3,
        {},
        {**REPLICATION, "scenario": None},
        {**REPLICATION, "measures": -1},
        {**REPLICATION, "metrics": []},
        {**REPLICATION, "metrics": {"a": 1}},
        {**REPLICATION, "metrics": {"a": [1]}},
        {**REPLICATION, "metrics": {"a": [1, None]}},
        {**REPLICATION, "metrics": {"a": [True, "s"]}},
        {**REPLICATION, "metrics": {"a": [10**400, "s"]}},
        {**REPLICATION, "metrics": {f"m{n}": [1, "s"] for n in range(MAX_LIVE_METRICS + 1)}},
        {**CANDIDATE, "candidate": 1.5},
        {**CANDIDATE, "feasible": 1},
        {**CANDIDATE, "scenario": 3},
        {**CANDIDATE, "values": None},
        {**CANDIDATE, "objectives": None},
    ],
    ids=lambda found: str(found)[:60],
)
def test_live_numbers_of_another_shape_are_not_read(found: object) -> None:
    assert read_live(found) is None


# --- Runs -----------------------------------------------------------------------------------


def told(target: LocalTarget) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    target.on_live = lambda run, event: events.append(dict(event))
    return events


@pytest.mark.parametrize("workers", [1, 2])
@pytest.mark.parametrize(
    "remote",
    [
        pytest.param(False, id="local"),
        pytest.param(True, id="remote", marks=posix_only("the stand-in ssh is a shell script")),
    ],
)
def test_the_last_numbers_of_each_scenario_are_the_summarys(
    tmp_path: Path, remote: bool, workers: int
) -> None:
    if remote:
        target = remote_target(tmp_path, ProcessAdapter())
    else:
        target = LocalTarget(tmp_path / "runs", workers=workers)
    events = told(target)
    run = target.create(file_bytes(two_options()), "base", target="remote" if remote else None)
    assert run.execute() == "done", (run.folder / "log.txt").read_text("utf-8")
    summary = read_json_object_file(run.folder / "summary.json")
    for name in ("today", "more"):
        last = [event for event in events if event["scenario"] == name][-1]
        assert last["finished"] == last["planned"] == 4
        metrics = summary["scenarios"][name]["metrics"]
        assert last["values"] == {
            metric: found
            for metric, found in metrics.items()
            if not re.search(r"\.state\.|\.working$|\.p\d\d$|(wait|time)\.max$|wip\.start$", metric)
        }
        assert last["measures"] == len(last["values"])


def test_a_cancelled_run_tells_nothing_more(tmp_path: Path) -> None:
    target = LocalTarget(tmp_path / "runs")
    events: list[dict[str, Any]] = []

    def once(run: LocalRun, event: Any) -> None:
        events.append(dict(event))
        run.cancel()

    target.on_live = once
    run = target.create(file_bytes(two_options()), "base")
    assert run.execute() == "cancelled"
    assert len(events) == 1


def test_a_search_tells_each_candidate_once_in_order_and_no_replication(tmp_path: Path) -> None:
    adapter = SearchAdapter()
    target = LocalTarget(tmp_path / "runs", adapters={adapter.name: adapter})
    events = told(target)
    run = target.create(file_bytes(searching("bowl", value=1, high=3)), "base")
    assert run.execute() == "done"
    assert {event["type"] for event in events} == {"candidate"}
    summary = read_json_object_file(run.folder / "summary.json")
    assert [event["candidate"] for event in events] == [0, 1, 2]
    for event, candidate in zip(events, summary["search"]["candidates"], strict=True):
        assert {name: item["value"] for name, item in event["values"].items()} == candidate["set"]
        assert event["scenario"] is None and isinstance(event["feasible"], bool)
        [(metric, found)] = event["objectives"].items()
        assert metric == "till.wait.mean" and isinstance(found["value"], float)


def test_a_search_of_settings_past_what_is_sent_is_done(tmp_path: Path) -> None:
    """Review of pull request 1045: 301 variables, of which the first 300 are sent."""
    adapter = SearchAdapter()
    target = LocalTarget(tmp_path / "runs", adapters={adapter.name: adapter})
    events = told(target)
    document = searching("bowl", value=1, high=3)
    names = [f"extra_{n}" for n in range(300)]
    for name in names:
        document["parameters"][name] = {"value": 1, "type": "integer", "min": 1, "max": 1}
    search = document["experiments"][0]["search"]
    search["variables"] = [*names, "tills"]
    search["budget"] = 2
    run = target.create(file_bytes(document), "base")
    assert run.execute() == "done", (run.folder / "log.txt").read_text("utf-8")
    assert len(events[0]["values"]) == MAX_LIVE_METRICS


def test_a_search_within_each_scenario_names_it(tmp_path: Path) -> None:
    adapter = SearchAdapter()
    target = LocalTarget(tmp_path / "runs", adapters={adapter.name: adapter})
    events = told(target)
    document = searching("bowl", value=1, high=2)
    document["experiments"][0]["scenarios"] = [{"id": "a", "set": {}}, {"id": "b", "set": {}}]
    assert target.create(file_bytes(document), "base").execute() == "done"
    assert [(event["scenario"], event["candidate"]) for event in events] == [
        ("a", 0),
        ("a", 1),
        ("b", 0),
        ("b", 1),
    ]


def test_the_largest_value_a_float_holds_is_read() -> None:
    assert read_live(one(sys.float_info.max).as_dict()) == one(sys.float_info.max)
