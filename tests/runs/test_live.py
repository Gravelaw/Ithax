"""A run's key numbers so far (#116, judge decision on #545): finished replications only,
paced to one event every 2 s per scenario plus one after its last replication, equal to the
summary at the end, and none after a cancel."""

import json
from pathlib import Path
from typing import Any

from ithax.engines.adapter import Progress
from ithax.runs.live import INTERVAL_S, LiveNumbers
from ithax.runs.statistics import estimate
from ithax.runs.targets import LocalRun, LocalTarget
from ithax.strict_json import read_json_file

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def report(scenario: str, **values: float) -> Progress:
    return Progress(0.5, "x", metrics=values, scenario=scenario, units=dict.fromkeys(values, "s"))


def test_numbers_are_paced_per_scenario_and_sent_after_the_last_replication() -> None:
    now = [0.0]
    numbers = LiveNumbers(0.95, 4, clock=lambda: now[0])
    sent = []
    for at, scenario, value in [
        (0.0, "a", 1.0),  # the first of a: sent
        (0.5, "b", 5.0),  # the first of b: sent
        (1.9, "a", 2.0),  # 1.9 s after a's last: held
        (2.0, "a", 3.0),  # 2 s after: sent
        (2.1, "b", 6.0),  # 1.6 s after b's last: held
        (2.2, "a", 4.0),  # a's last replication: sent, however soon
    ]:
        now[0] = at
        event = numbers.add(report(scenario, wait=value))
        sent.append(None if event is None else (event["scenario"], event["replications"]))
    assert sent == [("a", 1), ("b", 1), None, ("a", 3), None, ("a", 4)]
    assert INTERVAL_S == 2.0
    # A report without live metrics is not a replication.
    assert numbers.add(Progress(0.9, "Finishing")) is None


def test_the_numbers_are_the_summary_s_estimates_with_one_value_s_range_left_out() -> None:
    numbers = LiveNumbers(0.95, 3, clock=lambda: 0.0, interval=0.0)
    first = numbers.add(report("a", wait=1.0))
    assert first == {
        "type": "metrics",
        "scenario": "a",
        "replications": 1,
        "of": 3,
        "values": {"wait": {"mean": 1.0, "half_width": None, "n": 1, "unit": "s"}},
    }
    numbers.add(report("a", wait=2.0))
    last = numbers.add(report("a", wait=4.0))
    assert last is not None
    found = estimate([4.0, 1.0, 2.0], 0.95)
    assert last["values"] == {
        "wait": {"mean": found.mean, "half_width": found.half_width, "n": 3, "unit": "s"}
    }


def coffee_shop_file(**changes: Any) -> bytes:
    document: dict[str, Any] = json.loads((EXAMPLES / "coffee_shop.json").read_text("utf-8"))
    experiment = document["experiments"][0]
    experiment.update({"length": "5 h", "warmup": "30 min", "replications": 5, **changes})
    experiment["scenarios"] = [
        {"id": "one", "set": {"tills": 1}},
        {"id": "two", "set": {"tills": 2}},
    ]
    return json.dumps(document).encode()


def test_the_last_numbers_of_a_seeded_run_equal_its_summary(tmp_path: Path) -> None:
    reports: list[Progress] = []

    def collect(_run: LocalRun, progress: Progress) -> None:
        reports.append(progress)

    target = LocalTarget(tmp_path / "runs", workers=2, on_metrics=collect)
    run = target.create(coffee_shop_file(), "base")
    assert str(run.execute()) == "done"
    numbers = LiveNumbers(0.95, 5, clock=lambda: 0.0)
    last: dict[str, Any] = {}
    for progress in reports:
        event = numbers.add(progress)
        if event is not None:
            last[str(event["scenario"])] = event
    summary = read_json_file(run.folder / "summary.json")
    assert isinstance(summary, dict)
    assert sorted(last) == ["one", "two"]
    for scenario, event in last.items():
        assert event["replications"] == event["of"] == 5
        assert event["values"] == summary["scenarios"][scenario]["metrics"]


def test_a_cancelled_run_reports_no_more_numbers(tmp_path: Path) -> None:
    reports: list[Progress] = []

    def cancel_at_first(run: LocalRun, progress: Progress) -> None:
        reports.append(progress)
        run.cancel()

    target = LocalTarget(tmp_path / "runs", workers=1, on_metrics=cancel_at_first)
    run = target.create(coffee_shop_file(replications=20), "base")
    assert str(run.execute()) == "cancelled"
    assert len(reports) == 1
