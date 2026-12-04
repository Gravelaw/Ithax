"""The ``source`` block (spec 2 "Block reference"; AKS-98).

Creates one item, waits one interarrival time, repeats; the first item at
``first_arrival`` (0 s when absent); stops after ``max_items``; discards an item the next
block cannot accept and counts it; ``created`` and ``discarded`` count after warm-up, and
``discarded`` is a rate.
"""

import itertools
from typing import Any

import pytest
from conftest import ContextMaker, recorder

from ithax.engines.process.arrivals import RateSchedule
from ithax.engines.process.blocks import Context, Item, Source
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.streams import generator_for


def source(context: Context, settings: dict[str, Any], component_id: str = "arrivals") -> Source:
    return Source(component_id, settings, context, generator_for(7, 0, component_id))


def constant(seconds: float) -> dict[str, object]:
    return {"dist": "constant", "value": seconds}


def test_the_first_item_is_created_at_time_zero(make_context: ContextMaker) -> None:
    context = make_context(0.0, 35.0)
    block, sink = source(context, {"interarrival": constant(10.0)}), recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=35.0)
    assert sink.times == [0.0, 10.0, 20.0, 30.0]
    assert [item.created for item in sink.items] == sink.times
    assert block.created == 4


def test_first_arrival_delays_the_first_item(make_context: ContextMaker) -> None:
    context = make_context(0.0, 30.0)
    block = source(context, {"interarrival": constant(10.0), "first_arrival": 5.0})
    sink = recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=30.0)
    assert sink.times == [5.0, 15.0, 25.0]


def test_max_items_stops_the_source(make_context: ContextMaker) -> None:
    context = make_context(0.0, 100.0)
    block = source(context, {"interarrival": constant(10.0), "max_items": 2})
    sink = recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=100.0)
    assert sink.times == [0.0, 10.0]


def test_interarrival_times_come_from_the_source_s_own_stream_in_order(
    make_context: ContextMaker,
) -> None:
    context = make_context(0.0, 10_000.0)
    exponential = {"dist": "exponential", "mean": 60.0}
    block = source(context, {"interarrival": exponential, "max_items": 20})
    sink = recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=10_000.0)
    stream = generator_for(7, 0, "arrivals")
    # One draw after each item but the last: max_items items need max_items - 1 draws.
    expected = list(itertools.accumulate((stream.exponential(60.0) for _ in range(19)), initial=0))
    assert sink.times == pytest.approx(expected, rel=0, abs=1e-9)


def test_created_counts_items_made_from_the_end_of_warm_up(make_context: ContextMaker) -> None:
    context = make_context(20.0, 40.0)
    block, sink = source(context, {"interarrival": constant(10.0)}), recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=40.0)
    assert sink.times == [0.0, 10.0, 20.0, 30.0]
    assert block.metrics() == {"created": 2.0, "discarded": 0.0}
    assert context.wip.value == 4  # every item made is in the system


def test_an_item_the_next_block_refuses_is_discarded_and_never_counts_as_wip(
    make_context: ContextMaker,
) -> None:
    context = make_context(15.0, 55.0)
    block, closed = source(context, {"interarrival": constant(10.0)}), recorder(context, open=False)
    block.connect("out", closed)
    block.start()
    context.env.run(until=55.0)
    assert closed.items == []
    # Items at 0, 10, 20, 30, 40, 50; those from 20 on are observed: four, over 40 s.
    assert block.metrics() == {"created": 4.0, "discarded": 4 / 40}
    assert context.wip.value == 0
    assert context.wip.mean() == 0.0


def test_the_source_reports_its_type_s_metrics(make_context: ContextMaker) -> None:
    block = source(make_context(0.0, 1.0), {"interarrival": constant(1.0)})
    assert tuple(block.metrics()) == PROCESS_TYPES["source"].metrics


def test_a_source_has_no_input(make_context: ContextMaker) -> None:
    context = make_context(0.0, 1.0)
    block = source(context, {"interarrival": constant(1.0)})
    with pytest.raises(NotImplementedError, match="'arrivals' has no input port"):
        block.receive(Item(created=0.0, arrived=0.0))


def test_an_unconnected_or_unknown_port_is_refused(make_context: ContextMaker) -> None:
    context = make_context(0.0, 1.0)
    block = source(context, {"interarrival": constant(1.0)})
    with pytest.raises(ValueError, match=r"'arrivals\.out' is not connected"):
        block.target("out")
    with pytest.raises(ValueError, match="'arrivals' has no output port 'in'"):
        block.connect("in", recorder(context))


# --- arrival_rate (#352, D10; judge decision on #359) --------------------------------------

HOUR = 3600.0


def rates(*pieces: tuple[float, float, float], period: float | None = None) -> dict[str, Any]:
    """An engine-input ``arrival_rate``: pieces of (start h, end h, rate per hour)."""
    table: dict[str, Any] = {
        "pieces": [
            {"start": start * HOUR, "end": end * HOUR, "rate": rate / HOUR}
            for start, end, rate in pieces
        ]
    }
    if period is not None:
        table["period"] = period * HOUR
    return table


def test_arrival_times_invert_the_cumulative_rate(make_context: ContextMaker) -> None:
    """Inversion: arrival i is at the time the cumulative rate reaches the sum of the first
    i exponential(1) draws of the source's stream. With 2 per hour from 1 h to 2 h and 1
    per hour from 3 h to 4 h, repeating every 4 h, a cumulative y in [0, 2) lands at
    1 h + y/2 h, in [2, 3) at 3 h + (y - 2) h, and the next period adds 3 per 4 h."""
    context = make_context(0.0, 40 * HOUR)
    block = source(context, {"arrival_rate": rates((1, 2, 2), (3, 4, 1), period=4)})
    sink = recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=40 * HOUR)

    def inverse(y: float) -> float:
        cycles, rest = divmod(y, 3.0)
        inside = 1 + rest / 2 if rest < 2 else 3 + (rest - 2)
        return (4 * cycles + inside) * HOUR

    stream = generator_for(7, 0, "arrivals")
    cumulative = list(itertools.accumulate(stream.exponential(1.0) for _ in range(len(sink.times))))
    assert sink.times == pytest.approx([inverse(y) for y in cumulative], rel=1e-12)
    assert len(sink.times) > 20
    assert all(1 <= (time / HOUR) % 4 < 2 or 3 <= (time / HOUR) % 4 < 4 for time in sink.times)


def test_no_item_at_time_zero_and_the_period_defaults_to_24_hours(
    make_context: ContextMaker,
) -> None:
    context = make_context(0.0, 72 * HOUR)
    block = source(context, {"arrival_rate": rates((0, 1, 30))})
    sink = recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=72 * HOUR)
    assert sink.times and sink.times[0] > 0.0
    assert {int(time // (24 * HOUR)) for time in sink.times} == {0, 1, 2}
    assert all((time / HOUR) % 24 < 1 for time in sink.times)


def test_max_items_stops_a_rate_schedule(make_context: ContextMaker) -> None:
    context = make_context(0.0, 24 * HOUR)
    block = source(context, {"arrival_rate": rates((0, 24, 60)), "max_items": 3})
    sink = recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=24 * HOUR)
    assert len(sink.times) == 3


def test_all_rates_zero_creates_nothing_and_draws_nothing(make_context: ContextMaker) -> None:
    context = make_context(0.0, 48 * HOUR)
    block = source(context, {"arrival_rate": rates((0, 8, 0), (9, 10, 0))})
    sink = recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=48 * HOUR)
    assert sink.times == []
    assert block.rng.random() == generator_for(7, 0, "arrivals").random()


def test_a_rate_too_small_for_a_float_to_invert_creates_nothing(
    make_context: ContextMaker,
) -> None:
    """Review of PR #373: with 1e-310 per second over 1 s the cumulative value over the
    expected arrivals per period overflows; the next arrival is beyond any run, so the
    source stops instead of raising."""
    context = make_context(0.0, 1e6)
    table = {"period": 1.0, "pieces": [{"start": 0.0, "end": 1.0, "rate": 1e-310}]}
    block = source(context, {"arrival_rate": table})
    sink = recorder(context)
    block.connect("out", sink)
    block.start()
    context.env.run(until=1e6)
    assert sink.times == []


def test_a_tiny_period_at_an_ordinary_rate_still_reaches_its_arrivals() -> None:
    """Review of PR #373: a period of 1e-310 s fully covered at 1 per second gives 1e-310
    expected arrivals per period, so the cycle count overflows, but the time does not:
    the cumulative value 1 is reached at 1 s."""
    schedule = RateSchedule(
        {"period": 1e-310, "pieces": [{"start": 0.0, "end": 1e-310, "rate": 1.0}]}
    )
    assert schedule.time_of(1.0) == pytest.approx(1.0)
    assert schedule.time_of(2.5) == pytest.approx(2.5)


def test_a_mass_that_underflows_a_float_is_kept_exactly() -> None:
    """Review of PR #373: 1e-14 per second over a period of 1e-310 s is 1e-324 expected
    arrivals per period, which is 0.0 in floats; the source is not silent, and the
    cumulative value 1 is reached at 1e14 s."""
    table = {"period": 1e-310, "pieces": [{"start": 0.0, "end": 1e-310, "rate": 1e-14}]}
    schedule = RateSchedule(table)
    assert not schedule.silent
    assert schedule.time_of(1.0) == pytest.approx(1e14)


def test_an_intermediate_mean_interarrival_that_overflows_is_not_used() -> None:
    """Review of PR #373: a period of 1e290 s at 1e-310 per second; the time of the
    cumulative value 0.001 is about 1e307 s, which a float holds."""
    table = {"period": 1e290, "pieces": [{"start": 0.0, "end": 1e290, "rate": 1e-310}]}
    assert RateSchedule(table).time_of(0.001) == pytest.approx(1e307)


def test_a_whole_number_of_periods_is_reached_at_the_last_piece_s_end() -> None:
    """Property test, review of PR #373: 0.01 per second over [0, 0.5) s of each 1 s; the
    cumulative value 1 is about 200 periods' worth, reached at the end of the busy half of
    the 200th period, 199.5 s, not at 200 s, where the next period starts."""
    table = {"period": 1.0, "pieces": [{"start": 0.0, "end": 0.5, "rate": 0.01}]}
    assert RateSchedule(table).time_of(1.0) == pytest.approx(199.5)
    exact = {"period": 4.0, "pieces": [{"start": 0.0, "end": 2.0, "rate": 0.5}]}
    assert RateSchedule(exact).time_of(3.0) == 10.0  # 3 periods' worth: end of the third's piece


def test_a_value_reached_at_a_piece_s_end_stays_before_the_gap() -> None:
    """Review of PR #373: unit-rate pieces over [0, 1) and [5, 6) of each 10 s; the value 1
    is reached at 1 s, not at 5 s; and 0.1 per second over [0, 9) with 1 per second over
    [50, 60) reaches 0.9 at 9 s."""
    gap = {
        "period": 10.0,
        "pieces": [
            {"start": 0.0, "end": 1.0, "rate": 1.0},
            {"start": 5.0, "end": 6.0, "rate": 1.0},
        ],
    }
    assert RateSchedule(gap).time_of(1.0) == 1.0
    slow = {
        "period": 60.0,
        "pieces": [
            {"start": 0.0, "end": 9.0, "rate": 0.1},
            {"start": 50.0, "end": 60.0, "rate": 1.0},
        ],
    }
    assert RateSchedule(slow).time_of(0.9) == pytest.approx(9.0)


def test_an_arrival_time_beyond_the_floats_is_infinity() -> None:
    """``engines.exact.reported`` gives ``None`` beyond the largest float; the schedule reads
    that as never (PR #375's helper)."""
    import math
    from fractions import Fraction

    from ithax.engines.process import arrivals

    assert arrivals._floated(Fraction(10) ** 400) == math.inf
    assert arrivals._floated(Fraction(1, 4)) == 0.25
