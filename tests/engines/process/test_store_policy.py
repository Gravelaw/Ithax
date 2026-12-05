"""A store's ordering policy (#355; D11, M4-15; spec 2 "Store"): periodic review with
``review_period``, an order that lifts the position to ``order_up_to``, and orders in
multiples of ``order_quantity`` with ``multiples``. Every case is computed by hand, event
by event, with constant times; the position is on hand plus on order minus the items
waiting for stock (#72)."""

from typing import Any

import pytest
from conftest import ContextMaker, ModelMaker, constant, metrics_of_model, recorder

from ithax.engines.process.blocks import Item, Store
from ithax.model.migration import FORMAT_VERSION
from ithax.model.streams import generator_for


def shelf(make_context: ContextMaker, **settings: Any) -> Store:
    """A store fed by hand, its lead time 100 s; ``settings`` are the policy's."""
    context = make_context(0.0, 1e9)
    block = Store(
        "shelf",
        {"lead_time": {"dist": "constant", "value": 100.0}, **settings},
        context,
        generator_for(1, 0, "shelf"),
    )
    block.connect("out", recorder(context))
    return block


def demand(block: Store, count: int) -> None:
    for _ in range(count):
        block.receive(Item(block.now, block.now))


def test_multiples_order_the_least_multiple_above_the_reorder_point(
    make_context: ContextMaker,
) -> None:
    """(s, nQ) with s 25 and Q 10, from no stock: the review at 0 finds the position 0 and
    orders 30, the least multiple of 10 that lifts it above 25; a demand then finds it 29,
    above 25, and orders nothing. One order of 30."""
    block = shelf(make_context, initial=0, reorder_point=25, order_quantity=10, multiples=True)
    block.start()
    assert (block.on_order, block.orders) == (30, 1)
    demand(block, 1)
    assert (block.on_order, block.orders, block.position()) == (30, 1, 29)


def test_without_multiples_one_order_of_the_quantity_per_review(
    make_context: ContextMaker,
) -> None:
    """The same store without ``multiples`` orders 10 at each review at or below 25, as
    before #355: 10 at 0 (position 10), then after each demand 9 and 18 order 10 more, and
    27 orders nothing. Three orders of 10."""
    block = shelf(make_context, initial=0, reorder_point=25, order_quantity=10)
    block.start()
    demand(block, 3)
    assert (block.on_order, block.orders, block.position()) == (30, 3, 27)


def test_order_up_to_lifts_the_position_to_its_level(make_context: ContextMaker) -> None:
    """(s, S) with s 3 and S 10 from 5 on hand: at 0 the position 5 is above 3; the second
    demand leaves it at 3, and the store orders 7, lifting it to 10."""
    block = shelf(make_context, initial=5, reorder_point=3, order_up_to=10)
    block.start()
    demand(block, 1)
    assert block.orders == 0
    demand(block, 1)
    assert (block.on_order, block.orders, block.position()) == (7, 1, 10)


def test_order_up_to_without_a_reorder_point_orders_below_the_level(
    make_context: ContextMaker,
) -> None:
    """Without ``reorder_point``, ``order_up_to`` S orders whenever the position is below S
    (s is S - 1): from 10 on hand with S 10, each demand orders the one unit it took."""
    block = shelf(make_context, initial=10, order_up_to=10)
    block.start()
    assert block.orders == 0
    demand(block, 2)
    assert (block.on_order, block.orders, block.position()) == (2, 2, 10)


def test_periodic_review_orders_only_at_the_reviews(make_context: ContextMaker) -> None:
    """(R, S) with R 1,000 s and S 10 from 10 on hand, lead time 100 s: three demands at
    10 s order nothing; the review at 1,000 s finds 7 and orders 3, delivered at 1,100 s;
    the review at 2,000 s finds 10 and orders nothing."""
    block = shelf(make_context, initial=10, order_up_to=10, review_period=1000.0)
    env = block.context.env
    block.start()
    env.run(until=10.0)
    demand(block, 3)
    assert (block.orders, block.position()) == (0, 7)
    env.run(until=1000.5)
    assert (block.on_order, block.orders) == (3, 1)
    env.run(until=2000.5)
    assert (block.on_hand, block.on_order, block.orders) == (10, 0, 1)


def test_periodic_review_with_multiples(make_context: ContextMaker) -> None:
    """(R, s, nQ) with R 1,000 s, s 20 and Q 4 from 30 on hand: ten demands leave 20 at the
    review at 1,000 s, which orders 4 (position 24); ten more leave 14 at 2,000 s, which
    orders 8 (22); ten more leave 12 at 3,000 s, which orders 12 (24)."""
    block = shelf(
        make_context,
        initial=30,
        reorder_point=20,
        order_quantity=4,
        multiples=True,
        review_period=1000.0,
    )
    env = block.context.env
    block.start()
    ordered = []
    for review in (1000.0, 2000.0, 3000.0):
        env.run(until=review - 500.0)
        demand(block, 10)
        before = block.on_order + block.on_hand
        env.run(until=review + 0.5)
        ordered.append(block.on_order + block.on_hand - before)
    assert ordered == [4, 8, 12]
    assert block.orders == 3


SINK = {"id": "exit", "type": "sink", "params": {}}
LINE = [("arrivals.out", "shelf.in"), ("shelf.out", "exit.in")]


def test_a_periodic_store_runs_in_a_model(make_model: ModelMaker) -> None:
    """(R, S) in a model: demand every 6 min from 3 min, R 1 h, S 20 (so s 19), lead time
    30 min, 20 on hand. The review at 0 finds 20 and orders nothing; each later review
    finds 10 (ten demands an hour) and orders 10, which arrives with 5 on hand, so the stock
    never reaches 0. Reviews at 1 h to 9 h order; the one at 10 h, the end, does not run:
    nine orders in 10 h and no stock-outs."""
    arrivals = {
        "id": "arrivals",
        "type": "source",
        "params": {"interarrival": constant("6 min"), "first_arrival": "3 min"},
    }
    params = {
        "initial": 20,
        "order_up_to": 20,
        "review_period": "1 h",
        "lead_time": constant("30 min"),
    }
    store = {"id": "shelf", "type": "store", "params": params}
    model = make_model([arrivals, store, SINK], LINE, length="10 h", format_version=FORMAT_VERSION)
    metrics = metrics_of_model(model)
    assert metrics["shelf.stockouts"] == 0
    assert metrics["shelf.orders"] == pytest.approx(9 / 36000)  # reviews at 1 h ... 9 h
