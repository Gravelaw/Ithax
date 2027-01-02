"""The guard against zero-time loops (spec 2 "Zero-time loops"; #74, M2-5 and M4-14).

Items that circle blocks taking no time keep the clock at one instant forever. A
replication counts the events it runs and the same-instant transfer steps at each
instant, from 0 whenever the clock moves, and stops with E196 past ``INSTANT_STEP_LIMIT``.
"""

import pickle
from typing import Any

import pytest
import simpy
from conftest import model_document

from ithax.engines.adapter import RunIssue
from ithax.engines.process import blocks
from ithax.engines.process.blocks import InstantCounter, ZeroTimeLoop
from ithax.engines.process.replication import run_replication, zero_time_issue
from ithax.engines.process.translate import engine_input
from ithax.model.loading import load_document
from ithax.model.migration import FORMAT_VERSION


def one_item() -> dict[str, Any]:
    return {
        "id": "arrivals",
        "type": "source",
        "params": {"interarrival": {"dist": "constant", "value": "60 s"}, "max_items": 1},
    }


def branch_loop() -> dict[str, Any]:
    """One item into a branch whose only weighted route leads back to itself: it circles
    inside one SimPy event, as same-instant transfer steps."""
    return model_document(
        [
            one_item(),
            {
                "id": "loop",
                "type": "branch",
                "params": {
                    "routes": ["again", "done"],
                    "rule": "probability",
                    "weights": {"again": 1, "done": 0},
                },
            },
            {"id": "exit", "type": "sink", "params": {}},
        ],
        [("arrivals.out", "loop.in"), ("loop.again", "loop.in"), ("loop.done", "exit.in")],
        length="10 s",
    )


def server_loop() -> dict[str, Any]:
    """One item into a server of 0 s service routed back to itself: each service ends in a
    new SimPy event at the same instant."""
    till = {
        "id": "till",
        "type": "server",
        "params": {"capacity": 1, "service": {"dist": "constant", "value": "0 s"}},
    }
    return model_document(
        [one_item(), till], [("arrivals.out", "till.in"), ("till.out", "till.in")], length="10 s"
    )


def run(document: dict[str, Any]) -> Any:
    result = load_document(document)
    assert result.model is not None
    return run_replication(engine_input(result.model, "e"), 0, 0, lambda: False)


def test_the_limit_is_a_million_steps_at_one_instant() -> None:
    assert blocks.INSTANT_STEP_LIMIT == 1_000_000


@pytest.mark.parametrize("document", [branch_loop, server_loop], ids=["transfers", "events"])
def test_a_zero_time_loop_stops_the_replication_with_e196(
    document: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(blocks, "INSTANT_STEP_LIMIT", 5_000)
    with pytest.raises(RunIssue) as raised:
        run(document())
    issue = raised.value.issue
    assert issue.code == "E196" and issue.severity == "error"
    assert issue.path == "" and issue.component is None
    assert "at 0 s of replication 1 of scenario 'default' without time passing" in issue.message
    assert str(raised.value).startswith("E196: The run was stopped")


def test_a_real_loop_is_stopped_at_the_real_limit() -> None:
    """The transfer loop at the true limit: about a second."""
    with pytest.raises(RunIssue) as raised:
        run(branch_loop())
    assert "more than 1,000,000 events" in raised.value.issue.message


def test_the_count_starts_again_when_the_clock_moves(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(blocks, "INSTANT_STEP_LIMIT", 3)
    env = simpy.Environment()
    counter = InstantCounter(env)
    for _ in range(3):
        counter.tick()
    env.run(until=1.0)
    for _ in range(3):
        counter.tick()  # three at 1 s: at the limit, not past it
    with pytest.raises(ZeroTimeLoop) as raised:
        counter.tick()
    assert raised.value.at == 1.0


def test_a_model_whose_items_take_time_is_not_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same server loop with 1 s of service: one event a second, never many at once."""
    monkeypatch.setattr(blocks, "INSTANT_STEP_LIMIT", 50)
    document = server_loop()
    document["components"][1]["params"]["service"]["value"] = "1 s"
    assert run(document) is not None


def test_the_issue_crosses_a_process_boundary() -> None:
    """A replication runs in a worker process; its ``RunIssue`` is pickled to the parent."""
    issue = zero_time_issue(12.5, "base", 3)
    copy = pickle.loads(pickle.dumps(RunIssue(issue)))
    assert copy.issue == issue
    assert "at 12.5 s of replication 4 of scenario 'base'" in issue.message


def newest(document: dict[str, Any]) -> dict[str, Any]:
    """The document at the format version that has every setting."""
    return {**document, "format_version": FORMAT_VERSION}


def rota(half: str, period: str) -> dict[str, Any]:
    """One item, and a till that is open for the first half of each period."""
    till = {
        "id": "till",
        "type": "server",
        "params": {"capacity": 1, "service": {"dist": "constant", "value": "0.001 s"}},
    }
    schedule = {
        "id": "rota",
        "type": "schedule",
        "params": {
            "target": "till",
            "shifts": [{"start": "0 s", "end": half, "capacity": 1}],
            "period": period,
        },
    }
    return model_document(
        [one_item(), till, schedule, {"id": "exit", "type": "sink", "params": {}}],
        [("arrivals.out", "till.in"), ("till.out", "exit.in")],
        length="10 s",
    )


def test_a_period_too_short_for_the_clock_ends_the_run_and_names_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A period of 1e-300 s moves the clock on, never by enough to reach the end (#1057)."""
    monkeypatch.setattr(blocks, "INSTANT_STEP_LIMIT", 5_000)
    with pytest.raises(RunIssue) as raised:
        run(rota("5e-301 s", "1e-300 s"))
    issue = raised.value.issue
    assert issue.code == "E196"
    assert "too short for the clock of this run: the 'period' of 'rota' is." in issue.message
    assert issue.hint.startswith("Make the 'period' of 'rota' longer. Give a block on the loop")


TINY = {"dist": "constant", "value": "1e-300 s"}


@pytest.mark.parametrize(
    ("change", "component", "setting"),
    [
        ({"arrivals": {"interarrival": TINY}}, "arrivals", "interarrival"),
        (
            {"arrivals": {"interarrival": {"dist": "empirical", "values": ["1e-300 s"]}}},
            "arrivals",
            "interarrival",
        ),
        ({"fault": {"time_to_failure": TINY, "time_to_repair": TINY}}, "fault", "time_to_failure"),
        ({"store": {"review_period": "1e-300 s"}}, "store", "review_period"),
        (
            {"staff": {"capacity": 1, "absenteeism": {"probability": 0.5, "shift": "1e-300 s"}}},
            "staff",
            "absenteeism.shift",
        ),
    ],
)
def test_every_block_that_waits_in_a_loop_is_stopped(
    change: dict[str, Any], component: str, setting: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(blocks, "INSTANT_STEP_LIMIT", 5_000)
    hour = {"dist": "constant", "value": "1 h"}
    given: dict[str, tuple[str, dict[str, Any]]] = {
        "arrivals": ("source", {"interarrival": hour}),
        "till": ("server", {"capacity": 1, "service": {"dist": "constant", "value": "1 s"}}),
        "store": (
            "store",
            {"initial": 5, "reorder_point": 1, "order_quantity": 5, "lead_time": hour},
        ),
        "staff": ("resource_pool", {"capacity": 1}),
        "fault": ("failure", {"target": "till", "time_to_failure": hour, "time_to_repair": hour}),
        "exit": ("sink", {}),
    }
    components = [
        {"id": ident, "type": kind, "params": {**params, **change.get(ident, {})}}
        for ident, (kind, params) in given.items()
    ]
    links = [("arrivals.out", "till.in"), ("till.out", "store.in"), ("store.out", "exit.in")]
    with pytest.raises(RunIssue) as raised:
        run(newest(model_document(components, links, length="10 s")))
    issue = raised.value.issue
    assert f"'{setting}' of '{component}'" in issue.message


def test_a_short_time_that_the_clock_can_tell_is_left_to_run() -> None:
    """A till that opens and closes every ms ends its run as it did."""
    assert run(rota("0.0005 s", "0.001 s")) is not None


def test_many_items_early_in_a_very_long_run_are_not_a_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In 1e20 s two readings of the clock are 16,384 s apart at the end, not at the start
    (review of #1163)."""
    monkeypatch.setattr(blocks, "INSTANT_STEP_LIMIT", 100)
    document = rota("0.5 s", "1 s")
    del document["components"][2]
    document["components"][0]["params"] = {
        "interarrival": {"dist": "constant", "value": "0.01 s"},
        "max_items": 1000,
    }
    document["experiments"][0]["length"] = "100000000000000000000 s"
    assert run(document) is not None


def test_a_time_lost_late_in_a_long_run_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    """3 ns moves the clock at the start of a run of three years, not after 1,000 days (second
    review of #1163)."""
    monkeypatch.setattr(blocks, "INSTANT_STEP_LIMIT", 100)
    document = rota("0.5 s", "1 s")
    del document["components"][2]
    document["components"][0]["params"] = {
        "interarrival": {"dist": "constant", "value": "0.000000003 s"},
        "first_arrival": "90000000 s",
    }
    document["experiments"][0]["length"] = "100000000 s"
    with pytest.raises(RunIssue) as raised:
        run(document)
    assert "the 'interarrival' of 'arrivals'" in raised.value.issue.message
