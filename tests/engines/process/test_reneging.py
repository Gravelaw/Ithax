"""Reneging: a ``patience`` on a server or a queue (spec 2 "Reneging"; #353, D11; judge
decision on #359, ``docs/decisions/2026-12-04-m19-format-shapes.md``).

An item draws its patience from the block's stream only when it joins the waiting line;
one still waiting when it runs out leaves the model, counted in ``<block>.reneged`` (a
rate), left out of ``wait.mean`` and of work in progress. An item in service, or one that
passes straight through a queue, never reneges.
"""

from typing import Any

import pytest
from conftest import ModelMaker, constant, metrics_of_model

from ithax.engines.process import blocks
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.migration import FORMAT_VERSION


def arrivals(every: str, count: int) -> dict[str, Any]:
    params = {"interarrival": constant(every), "max_items": count}
    return {"id": "arrivals", "type": "source", "params": params}


def till(service: str, **settings: Any) -> dict[str, Any]:
    params = {"capacity": 1, "service": constant(service), **settings}
    return {"id": "till", "type": "server", "params": params}


SINK = {"id": "exit", "type": "sink", "params": {}}
LINE = [("arrivals.out", "till.in"), ("till.out", "exit.in")]


def test_reneged_is_a_metric_of_servers_and_queues() -> None:
    assert PROCESS_TYPES["server"].metrics[-1] == "reneged"
    assert PROCESS_TYPES["queue"].metrics[-1] == "reneged"


def test_a_waiting_item_leaves_when_its_patience_runs_out(make_model: ModelMaker) -> None:
    """Items at 0, 1, 2 and 3 s; service 10 s; patience 5 s. Item 0 is served over [0, 10)
    and never reneges, though in service past its patience. Items 1, 2 and 3 wait from 1, 2
    and 3 s and leave at 6, 7 and 8 s, before the unit frees."""
    model = make_model(
        [arrivals("1 s", 4), till("10 s", patience=constant("5 s")), SINK],
        LINE,
        length="100 s",
        format_version=FORMAT_VERSION,
    )
    metrics = metrics_of_model(model)
    assert metrics["till.reneged"] == 3 / 100
    assert metrics["exit.count"] == 1.0
    assert metrics["till.wait.mean"] == 0.0  # only item 0's wait, 0 s
    assert metrics["till.queue_length.mean"] == (5 + 5 + 5) / 100
    assert metrics["model.wip.mean"] == (10 + 5 + 5 + 5) / 100


def test_an_item_served_before_its_patience_runs_out_stays(make_model: ModelMaker) -> None:
    """Patience 15 s: item 1 starts at 10 s (waited 9 s), item 2 waits 18 s and leaves at
    17 s, item 3 leaves at 18 s."""
    model = make_model(
        [arrivals("1 s", 4), till("10 s", patience=constant("15 s")), SINK],
        LINE,
        length="100 s",
        format_version=FORMAT_VERSION,
    )
    metrics = metrics_of_model(model)
    assert metrics["till.reneged"] == 2 / 100
    assert metrics["exit.count"] == 2.0
    assert metrics["till.wait.mean"] == (0 + 9) / 2


def test_a_server_without_patience_reports_no_reneging(make_model: ModelMaker) -> None:
    model = make_model([arrivals("1 s", 4), till("10 s"), SINK], LINE, length="100 s")
    assert metrics_of_model(model)["till.reneged"] == 0.0


def test_a_reneging_item_frees_a_place_in_a_limited_queue(make_model: ModelMaker) -> None:
    """``queue_capacity`` 1, patience 3 s, items every 1 s: item 0 serves [0, 10); item 1
    waits from 1 s, so item 2 (2 s) is discarded by the source; item 1 leaves at 4 s; item
    3 (3 s) is discarded; item 4 (4 s) waits and leaves at 7 s, a tie with item 7's
    arrival, which the expiry (scheduled at 4 s) precedes (spec 2 "Simultaneous events"),
    so item 7 waits from 7 s; at 10 s the end of item 0's service (scheduled at 0 s) runs
    before item 7's expiry (scheduled at 7 s), so item 7 is served."""
    model = make_model(
        [arrivals("1 s", 8), till("10 s", queue_capacity=1, patience=constant("3 s")), SINK],
        LINE,
        length="100 s",
        format_version=FORMAT_VERSION,
    )
    metrics = metrics_of_model(model)
    assert metrics["till.reneged"] == 2 / 100  # items 1 and 4
    assert metrics["exit.count"] == 2.0  # items 0 and 7
    assert metrics["arrivals.discarded"] == 4 / 100  # items 2, 3, 5 and 6


def test_an_item_passing_straight_through_a_queue_never_reneges(make_model: ModelMaker) -> None:
    """A queue (capacity 5, patience 4 s) before a server of ``queue_capacity`` 0 serving
    10 s: item 0 (0 s) passes straight through and draws nothing; items 1, 2 and 3 (1, 2
    and 3 s) wait in the queue and leave at 5, 6 and 7 s."""
    model = make_model(
        [
            arrivals("1 s", 4),
            {
                "id": "line",
                "type": "queue",
                "params": {"capacity": 5, "patience": constant("4 s")},
            },
            till("10 s", queue_capacity=0),
            SINK,
        ],
        [("arrivals.out", "line.in"), ("line.out", "till.in"), ("till.out", "exit.in")],
        length="100 s",
        format_version=FORMAT_VERSION,
    )
    metrics = metrics_of_model(model)
    assert metrics["line.reneged"] == 3 / 100
    assert metrics["line.wait.mean"] == 0.0  # only item 0, which passed straight through
    assert metrics["exit.count"] == 1.0


def test_a_backlog_starts_each_patience_once(
    make_model: ModelMaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of PR #386: 200 items at 0 s fill a queue before a server of ``queue_capacity``
    0; each service end offers the queue's backlog again, and only items not yet in the
    line start a patience, so 200 starts, not one per waiting item per offer."""
    starts: list[int] = []
    original = blocks._Patience.start

    def counted(self: blocks._Patience, item: Any) -> None:
        starts.append(id(item))
        original(self, item)

    monkeypatch.setattr(blocks._Patience, "start", counted)
    model = make_model(
        [
            {
                "id": "arrivals",
                "type": "source",
                "params": {"interarrival": constant("0 s"), "max_items": 200},
            },
            {
                "id": "line",
                "type": "queue",
                "params": {"capacity": 500, "patience": constant("1 h")},
            },
            till("1 s", queue_capacity=0),
            SINK,
        ],
        [("arrivals.out", "line.in"), ("line.out", "till.in"), ("till.out", "exit.in")],
        length="1000 s",
        format_version=FORMAT_VERSION,
    )
    metrics = metrics_of_model(model)
    assert metrics["exit.count"] == 200.0
    assert len(starts) <= 200


def test_without_patience_a_backlog_starts_nothing(
    make_model: ModelMaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A queue without ``patience`` calls ``start`` at most once per item (it returns at
    once), not once per waiting item per offer."""
    starts: list[int] = []
    monkeypatch.setattr(blocks._Patience, "start", lambda _self, item: starts.append(id(item)))
    model = make_model(
        [
            {
                "id": "arrivals",
                "type": "source",
                "params": {"interarrival": constant("0 s"), "max_items": 50},
            },
            {"id": "line", "type": "queue", "params": {"capacity": 100}},
            till("1 s", queue_capacity=0),
            SINK,
        ],
        [("arrivals.out", "line.in"), ("line.out", "till.in"), ("till.out", "exit.in")],
        length="1000 s",
        format_version=FORMAT_VERSION,
    )
    assert metrics_of_model(model)["exit.count"] == 50.0
    assert len(starts) <= 50
