"""Per-replication bookkeeping (spec 2 "Statistic definitions"; AKS-98).

The observed period runs from the end of warm-up to the end of the run; an event at the
warm-up instant belongs to it; time-weighted values count only the part of the period
after warm-up; ``max`` takes the value held at the end of warm-up and every value taken
during the period, one held for no time included; a mean over nothing is NaN.
"""

import math

import numpy as np
import pytest
from conftest import ModelMaker, constant, metrics_of_model

from ithax.engines.process.statistics import KEPT, PERCENTILES, Tally, TimeWeighted, Window
from ithax.model.schema import FORMAT_VERSION


def test_a_window_is_the_period_from_warm_up_to_the_end() -> None:
    window = Window(warmup=300.0, end=1200.0)
    assert window.period == 900.0
    assert not window.observes(299.999)
    assert window.observes(300.0)
    assert window.observes(1199.0)


@pytest.mark.parametrize(("warmup", "end"), [(-1.0, 10.0), (10.0, 10.0), (11.0, 10.0)])
def test_a_window_needs_warm_up_from_zero_and_below_the_end(warmup: float, end: float) -> None:
    with pytest.raises(ValueError, match="warm-up"):
        Window(warmup=warmup, end=end)


def test_a_time_weighted_value_without_warm_up() -> None:
    stat = TimeWeighted(Window(0.0, 10.0))
    stat.set(2.0, 1.0)  # 0 over [0, 2)
    stat.add(5.0, 2.0)  # 1 over [2, 5)
    stat.add(6.0, -3.0)  # 3 over [5, 6), then 0
    assert stat.value == 0.0
    assert stat.mean() == pytest.approx((3 * 1 + 1 * 3) / 10)
    assert stat.maximum() == 3.0


def test_a_time_weighted_value_counts_only_the_period_after_warm_up() -> None:
    stat = TimeWeighted(Window(4.0, 10.0))
    stat.set(2.0, 5.0)  # 5 over [2, 6): only [4, 6) is observed
    stat.set(6.0, 1.0)  # 1 over [6, 10)
    assert stat.mean() == (5.0 * 2 + 1.0 * 4) / 6
    assert stat.maximum() == 5.0  # held at the end of warm-up


def test_the_maximum_ignores_values_held_only_before_warm_up() -> None:
    stat = TimeWeighted(Window(4.0, 10.0))
    stat.set(1.0, 9.0)
    stat.set(3.0, 2.0)
    assert stat.maximum() == 2.0
    assert stat.mean() == 2.0


def test_a_value_replaced_at_the_warm_up_instant_was_not_held_in_the_period() -> None:
    stat = TimeWeighted(Window(4.0, 10.0))
    stat.set(1.0, 9.0)
    stat.set(4.0, 1.0)
    assert stat.maximum() == 1.0
    assert stat.mean() == 1.0


def test_a_value_held_for_no_time_counts_in_the_maximum_only() -> None:
    stat = TimeWeighted(Window(0.0, 10.0))
    stat.set(5.0, 7.0)
    stat.set(5.0, 1.0)
    assert stat.maximum() == 7.0
    assert stat.mean() == 0.5


def test_a_value_never_changed_is_its_initial_value() -> None:
    stat = TimeWeighted(Window(3.0, 10.0), value=2.0)
    assert stat.mean() == 2.0
    assert stat.maximum() == 2.0


def test_the_mean_can_be_read_more_than_once() -> None:
    stat = TimeWeighted(Window(0.0, 4.0))
    stat.set(1.0, 4.0)
    assert stat.mean() == 3.0
    assert stat.mean() == 3.0


def test_time_never_runs_backwards() -> None:
    stat = TimeWeighted(Window(0.0, 10.0))
    stat.set(5.0, 1.0)
    with pytest.raises(ValueError, match="before"):
        stat.set(4.0, 2.0)


def test_a_tally_is_the_mean_of_its_observations() -> None:
    tally = Tally()
    for value in (1.0, 2.0, 6.0):
        tally.observe(value)
    assert tally.count == 3
    assert tally.mean() == 3.0


def test_a_tally_of_nothing_is_nan() -> None:
    tally = Tally()
    assert tally.count == 0
    assert math.isnan(tally.mean())


def test_the_value_held_as_the_period_began() -> None:
    late = TimeWeighted(Window(4.0, 10.0))
    late.set(1.0, 9.0)
    late.set(4.0, 1.0)  # at the end of warm-up: a change in the period
    assert late.start() == 9.0
    assert TimeWeighted(Window(4.0, 10.0), 2.0).start() == 2.0
    whole = TimeWeighted(Window(0.0, 10.0))
    whole.set(0.0, 3.0)
    assert whole.start() == 0.0


def test_the_percentiles_are_read_between_the_two_nearest_observations() -> None:
    """Of 0, 10, ..., 90 (ten), p90 is a tenth of the way from the ninth to the tenth."""
    tally = Tally()
    for value in (90.0, 0.0, 30.0, 10.0, 20.0, 50.0, 40.0, 80.0, 60.0, 70.0):
        tally.observe(value)
    assert tally.metrics("wait") == {
        "wait.mean": 45.0,
        "wait.p50": 45.0,
        "wait.p90": pytest.approx(81.0),
        "wait.p95": pytest.approx(85.5),
        "wait.max": 90.0,
    }


def test_percentiles_of_nothing_are_undefined_and_of_one_it() -> None:
    tally = Tally()
    assert all(math.isnan(value) for value in tally.metrics("wait").values())
    tally.observe(7.0)
    assert set(tally.metrics("wait").values()) == {7.0}


def test_a_very_long_run_counts_its_observations_in_classes() -> None:
    """Beyond ``KEPT`` a percentile is within 0.05% of the exact one, and memory is bounded."""
    values = np.random.default_rng(5).exponential(270.0, 3 * KEPT + 17)
    values[::4] = 0.0  # a quarter did not wait
    tally = Tally()
    for value in values:
        tally.observe(float(value))
    found = tally.metrics("wait")
    assert found["wait.max"] == values.max()
    for name, share in PERCENTILES.items():
        assert found[f"wait.{name}"] == pytest.approx(np.quantile(values, share), rel=0.0006)
    assert len(tally._latest) <= KEPT and len(tally._classes) < 20_000
    assert tally.metrics("wait") == found  # reading them changes nothing


def test_the_share_within_a_target_counts_one_that_is_just_met() -> None:
    tally = Tally(20.0)
    for value in (0.0, 20.0, 20.1, 45.0):
        tally.observe(value)
    assert tally.metrics("wait")["wait.within_target"] == 0.5
    assert math.isnan(Tally(20.0).metrics("wait")["wait.within_target"])


@pytest.mark.parametrize(
    ("every", "units", "service", "target", "met"),
    [
        ("10 s", 1, "8.4 s", "8.4 s", 1.0),
        ("10 s", 1, "8.4001 s", "8.4 s", 0.0),
        # At just full load the servers' clocks and the source's drift apart all day.
        ("4.2 s", 2, "8.4 s", "8.4 s", 1.0),
        ("0.7 s", 3, "2.1 s", "2.1 s", 1.0),
    ],
)
def test_an_item_that_takes_just_its_target_meets_it(
    make_model: ModelMaker, every: str, units: int, service: str, target: str, met: float
) -> None:
    """Nobody waits for a day, but a time is a difference of two rounded clock times, more
    than half of them above the target (reviews)."""
    desk = {"capacity": units, "service": constant(service)}
    components = [
        {"id": "arrivals", "type": "source", "params": {"interarrival": constant(every)}},
        {"id": "desk", "type": "server", "params": desk},
        {"id": "exit", "type": "sink", "params": {"time_target": target}},
    ]
    links = [("arrivals.out", "desk.in"), ("desk.out", "exit.in")]
    model = make_model(components, links, length="24 h", format_version=FORMAT_VERSION)
    assert metrics_of_model(model)["exit.cycle_time.within_target"] == met
