"""Item attributes, the ``attribute`` branch rule and the ``priority`` discipline (#358; C5,
D11; spec 2 "Attributes"). A source draws each attribute when it makes an item; a batch and
an assembled item carry their first unit's; an item without an attribute reads it as 0.
Every case is computed by hand with constant times."""

from typing import Any

import pytest
from conftest import ContextMaker, recorder

from ithax.engines.process.blocks import (
    Assemble,
    Batch,
    Branch,
    Context,
    Item,
    Queue,
    Server,
    Source,
    _Line,
    attribute_of,
)
from ithax.model.streams import generator_for


def item(**attributes: float) -> Item:
    return Item(0.0, 0.0, attributes=attributes)


def server(context: Context, **settings: Any) -> Server:
    params = {"capacity": 1, "service": {"dist": "constant", "value": 10.0}, **settings}
    return Server("till", params, context, generator_for(1, 0, "till"))


def test_a_source_draws_each_attribute_for_each_item(make_context: ContextMaker) -> None:
    """Two items 60 s apart, each with ``kind`` 2 and a ``size`` of 1 or 2."""
    context = make_context(0.0, 100.0)
    params = {
        "interarrival": {"dist": "constant", "value": 60.0},
        "attributes": {
            "kind": {"dist": "constant", "value": 2.0},
            "size": {"dist": "empirical", "values": [1.0, 2.0]},
        },
    }
    source = Source("arrivals", params, context, generator_for(1, 0, "arrivals"))
    out = recorder(context)
    source.connect("out", out)
    source.start()
    context.env.run(until=100.0)
    assert [made.attributes["kind"] for made in out.items] == [2.0, 2.0]
    assert {made.attributes["size"] for made in out.items} <= {1.0, 2.0}


def test_an_item_without_an_attribute_reads_it_as_0() -> None:
    assert attribute_of(item(kind=3.0), "kind") == 3.0
    assert attribute_of(item(kind=3.0), "size") == 0.0


def test_a_priority_server_serves_the_smallest_value_first(make_context: ContextMaker) -> None:
    """One unit, 10 s a service: the item at 0 is served at once; of the four waiting, rank
    1 (the first of two), rank 1, rank 2 and rank 3 follow, first in first out on a tie."""
    context = make_context(0.0, 100.0)
    till = server(context, discipline="priority", priority_attribute="rank")
    out = recorder(context)
    till.connect("out", out)
    for rank in (5.0, 3.0, 1.0, 2.0):
        till.receive(item(rank=rank, order=rank))
    first_one, second_one = item(rank=1.0, order=1.5), item(rank=1.0, order=1.75)
    till.receive(first_one)
    till.receive(second_one)
    context.env.run(until=100.0)
    assert [done.attributes["order"] for done in out.items] == [5.0, 1.0, 1.5, 1.75, 2.0, 3.0]
    assert out.times == [10.0, 20.0, 30.0, 40.0, 50.0, 60.0]


def test_a_priority_queue_releases_the_smallest_value_first(make_context: ContextMaker) -> None:
    """A queue in front of one unit of 10 s: rank 5 passes straight through; ranks 3, 1 and
    2 wait in the queue and leave in the order 1, 2, 3."""
    context = make_context(0.0, 100.0)
    params = {"capacity": 10, "discipline": "priority", "priority_attribute": "rank"}
    line = Queue("line", params, context, generator_for(1, 0, "line"))
    till = server(context, queue_capacity=0)
    out = recorder(context)
    line.connect("out", till)
    till.connect("out", out)
    for rank in (5.0, 3.0, 1.0, 2.0):
        line.receive(item(rank=rank))
        context.env.run(until=context.env.now + 0.5)
    context.env.run(until=100.0)
    assert [done.attributes["rank"] for done in out.items] == [5.0, 1.0, 2.0, 3.0]


@pytest.mark.parametrize(
    ("attributes", "route"),
    [({"kind": 1.0}, "a"), ({"kind": 2.0}, "b"), ({"kind": 7.0}, "c"), ({}, "c")],
)
def test_the_attribute_rule_takes_the_first_matching_route_else_the_last(
    make_context: ContextMaker, attributes: dict[str, float], route: str
) -> None:
    """Routes a (1), b (2) and c (no match): 7 matches none and takes c; an item without the
    attribute reads 0, which matches none, and takes c too."""
    context = make_context(0.0, 100.0)
    params = {
        "routes": ["a", "b", "c"],
        "rule": "attribute",
        "attribute": "kind",
        "matches": {"a": 1, "b": 2},
    }
    fork = Branch("fork", params, context, generator_for(1, 0, "fork"))
    outs = {name: recorder(context, name=name) for name in ("a", "b", "c")}
    for name, block in outs.items():
        fork.connect(name, block)
    fork.receive(Item(0.0, 0.0, attributes=attributes))
    assert {name: len(block.items) for name, block in outs.items()} == {
        name: int(name == route) for name in outs
    }


def test_a_batch_carries_its_first_unit_s_attributes(make_context: ContextMaker) -> None:
    context = make_context(0.0, 100.0)
    group = Batch("group", {"size": 2}, context, generator_for(1, 0, "group"))
    out = recorder(context)
    group.connect("out", out)
    group.receive(item(kind=4.0))
    group.receive(item(kind=9.0))
    context.env.run(until=1.0)
    [batch] = out.items
    assert batch.attributes == {"kind": 4.0}


def test_an_assembled_item_carries_its_first_part_s_attributes(
    make_context: ContextMaker,
) -> None:
    """Parts are taken in port order, a then b: the item carries the first a's attributes."""
    context = make_context(0.0, 100.0)
    joint = Assemble("joint", {"parts": {"a": 1, "b": 1}}, context, generator_for(1, 0, "joint"))
    out = recorder(context)
    joint.connect("out", out)
    joint.inlet("b").receive(item(kind=2.0))
    joint.inlet("a").receive(item(kind=1.0))
    context.env.run(until=1.0)
    [made] = out.items
    assert made.attributes == {"kind": 1.0}


def test_an_item_that_reneges_leaves_a_priority_line(make_context: ContextMaker) -> None:
    """Review of PR #402: a priority line is a heap; an item whose patience runs out is
    marked and never served, and the line's length counts it out at once."""
    context = make_context(0.0, 100.0)
    patience = {"dist": "constant", "value": 5.0}
    till = server(context, discipline="priority", priority_attribute="rank", patience=patience)
    out = recorder(context)
    till.connect("out", out)
    till.receive(item(rank=9.0))  # served 0 to 10 s
    till.receive(item(rank=1.0))  # waits; its patience ends at 5 s
    context.env.run(until=1.0)
    till.receive(item(rank=2.0))  # waits; its patience ends at 6 s
    context.env.run(until=5.5)
    assert len(till.waiting) == 1
    assert till.patience.reneged == 1
    context.env.run(until=100.0)
    assert (len(till.waiting), till.patience.reneged) == (0, 2)
    assert [done.attributes["rank"] for done in out.items] == [9.0]


def test_a_priority_line_drops_the_items_that_left() -> None:
    """Review of PR #402: items that renege are marked in the heap; once they outnumber the
    waiting ones the heap is rebuilt, so 100,000 arrivals and departures with one waiting
    keep it small, and the order, smallest first and first in on a tie, is unchanged."""
    line = _Line("till", {"discipline": "priority", "priority_attribute": "rank"})
    keep = [item(rank=2.0, order=1.0), item(rank=1.0, order=2.0), item(rank=2.0, order=3.0)]
    for kept in keep:
        line.append(kept)
    for _ in range(100_000):
        passing = item(rank=0.0)
        line.append(passing)
        line.remove(passing)
        assert len(line._heap) <= 2 * len(line) + 2
    assert len(line) == 3
    assert [line.take().attributes["order"] for _ in range(3)] == [2.0, 1.0, 3.0]
    line.append(item(rank=5.0))
    only = line.take()
    assert only.attributes["rank"] == 5.0 and len(line) == 0
