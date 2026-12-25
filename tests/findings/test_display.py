"""How findings show numbers (spec 4 "Finding rules": evidence in SI units, the text in display
units; research note ``docs/research/spec-4-findings-wording.md``, decision 6; AKS-117)."""

import math
import re
from pathlib import Path

import pytest

from ithax.findings.display import (
    STATISTICS,
    figures,
    metric_phrase,
    percent,
    plan_number,
    quantity,
    scaled,
    value_text,
)
from ithax.model.zero import TIGHT_TOLERANCE

UI_DISPLAY = Path(__file__).resolve().parents[2] / "ui" / "src" / "results" / "display.ts"


@pytest.mark.parametrize(
    ("value", "digits", "shown"),
    [
        (0.0, 3, "0"),
        (-0.0, 3, "0"),
        (15.6914, 3, "15.7"),
        (2.0917, 3, "2.09"),
        (2200.0, 4, "2,200"),
        (24.000000000000004, 4, "24"),
        (13.999999999999998, 4, "14"),
        (9.996, 3, "10"),
        (0.000123456, 3, "0.000123"),
        (123456.0, 3, "123,000"),
        (-1.5, 3, "-1.5"),
        (5.684341886080802e-14, 3, "0.0000000000000568"),
    ],
)
def test_figures_rounds_to_significant_figures_without_an_exponent(
    value: float, digits: int, shown: str
) -> None:
    assert figures(value, digits) == shown


@pytest.mark.parametrize(
    ("fraction", "shown"),
    [(0.900985, "90%"), (0.995, "100%"), (0.745, "75%"), (0.0, "0%"), (0.25, "25%")],
)
def test_percent_is_a_whole_percentage_with_a_half_rounding_up(fraction: float, shown: str) -> None:
    assert percent(fraction) == shown


@pytest.mark.parametrize(
    ("seconds", "shown"),
    [
        (14.5718, "14.6 s"),
        (59.9, "59.9 s"),
        (60.0, "1 min"),
        (941.482, "15.7 min"),
        (25138.7, "6.98 h"),
        (172800.0, "2 d"),
        (0.0, "0 s"),
    ],
)
def test_a_time_is_shown_in_the_largest_unit_it_reaches(seconds: float, shown: str) -> None:
    assert quantity(seconds, "s") == shown


def test_a_half_width_is_shown_in_the_unit_of_its_mean() -> None:
    assert quantity(125.5, "s", like=941.482) == "2.09 min"
    assert quantity(30.0, "s", like=7200.0) == "0.00833 h"


def test_a_rate_is_shown_per_hour() -> None:
    assert quantity(0.00833495, "1/s") == "30 per hour"
    assert quantity(6.83e-05, "1/s") == "0.246 per hour"


def test_a_fraction_metric_is_a_percentage_and_another_plain_number_is_a_number() -> None:
    assert value_text("weld.utilization", 0.900985, "1") == "90.1%"
    assert value_text("server.availability", 0.8, "1") == "80%"
    assert value_text("server.scheduled_fraction", 1 / 3, "1") == "33.3%"
    assert value_text("till.queue_length.mean", 2.25, "1") == "2.25"
    assert value_text("till.wait.mean", 941.482, "s") == "15.7 min"
    assert value_text("till.wait.mean", 125.5, "s", like=941.482) == "2.09 min"
    assert value_text("exit.throughput", 0.00833495, "1/s") == "30 per hour"


@pytest.mark.parametrize("value", [1e308, 1.7976931348623157e308, -1e308])
def test_a_rate_beyond_a_float_per_hour_is_shown_per_second(value: float) -> None:
    """Review of PR #165: 1e308 per second is beyond a float per hour, so it is shown per
    second, never as "inf per hour"."""
    shown = quantity(value, "1/s")
    assert shown.endswith(" per second") and "inf" not in shown


@pytest.mark.parametrize("value", [1.7976931348623157e308, 5e-324, math.inf, math.nan])
def test_a_time_at_the_ends_of_the_float_range_is_shown_without_raising(value: float) -> None:
    assert quantity(value, "s")


@pytest.mark.parametrize(
    ("value", "shown"),
    [(math.inf, "beyond any number"), (-math.inf, "beyond any number"), (math.nan, "not a number")],
)
def test_figures_names_a_value_that_is_not_finite(value: float, shown: str) -> None:
    assert figures(value) == shown


def test_figures_of_the_largest_float_does_not_overflow_when_it_rounds() -> None:
    """Review of PR #165: three figures of 1.797e308 round up past the largest float."""
    assert figures(1.7976931348623157e308).startswith("179,769,313")


def test_a_scaled_value_beyond_a_float_keeps_its_magnitude() -> None:
    # Review of PR #375: a gap of 1e307 as a percentage is about 1e309, beyond a float.
    text = scaled(1e307, 100)
    assert text.startswith("1,000,000,") and text.count(",") == 103
    assert scaled(0.25, 100) == "25"
    assert scaled(math.inf, 100) == "beyond any number"
    assert value_text("till.utilization", 1e307, "1").endswith("000%")
    assert percent(1e307) == f"{int(1e307) * 100}%"
    assert percent(math.inf) == "beyond any number%"


def test_a_stopped_solve_states_a_huge_gap_in_full() -> None:
    from ithax.findings.rules import _stopped_text

    assert _stopped_text(1e307).endswith(",000%.")
    assert "beyond any number" not in _stopped_text(1e307)
    assert "by up to 0.065%." in _stopped_text(0.00065)


# --- a plan's numbers (#693) ---------------------------------------------------------------

#: The same cases are in ``ui/src/results/display.test.ts`` ("a plan's numbers").
PLAN_NUMBERS = [
    (1040444.375, "1,040,444.375"),
    (19240822.449, "19,240,822.449"),
    (107842.5925925926, "107,842.593"),
    (2200.0, "2,200"),
    (13.999999999999998, "14"),
    (16.666666666666668, "16.6667"),
    (0.0123456789, "0.0123457"),
    (999.99996, "1,000"),
    (0.0625, "0.0625"),
    (1000.0625, "1,000.063"),
    (-1000.0625, "-1,000.063"),
    (4.37e-12, "0"),
    (-0.0, "0"),
    (1e-6, "0"),
    (-1e-6, "0"),
    (1.5e-6, "0.0000015"),
    (123456789012345680.0, "123,456,789,012,346,000"),
]


@pytest.mark.parametrize(("value", "shown"), PLAN_NUMBERS)
def test_a_plans_number_has_enough_figures_and_no_solver_noise(value: float, shown: str) -> None:
    assert plan_number(value) == shown


def test_a_plans_number_that_is_not_finite_is_said_in_words() -> None:
    assert plan_number(math.inf) == "beyond any number"
    assert plan_number(1.7976931348623157e308).startswith("179,769,313,486,232,000")


def test_the_interface_shows_a_plans_numbers_alike() -> None:
    """The interface's tolerance is the engines', and its test holds the same cases."""
    assert f"AT_ZERO = {TIGHT_TOLERANCE:.0e}".replace("e-06", "e-6") in UI_DISPLAY.read_text(
        "utf-8"
    )
    cases = UI_DISPLAY.with_name("display.test.ts").read_text("utf-8")
    block = cases[cases.index("PLAN_NUMBERS") :]
    found = re.findall(r'\[(-?[\d_.e-]+), "([^"]+)"\],', block[: block.index("];")])
    assert [(float(value), shown) for value, shown in found] == PLAN_NUMBERS


# --- metrics in words (#419) ---------------------------------------------------------------


def ui_statistics() -> dict[str, str]:
    """The interface's ``STATISTICS`` table, read from ``ui/src/results/display.ts``."""
    text = UI_DISPLAY.read_text("utf-8")
    block = text[text.index("const STATISTICS") : text.index("};", text.index("const STATISTICS"))]
    pairs = re.findall(r'^\s*"?([a-z_.]+)"?: "([^"]+)",', block, re.MULTILINE)
    return dict(pairs)


def test_the_statistics_in_words_are_the_interfaces() -> None:
    """The findings name a metric as Results does, so the two tables stay equal."""
    assert len(ui_statistics()) > 10
    assert STATISTICS == ui_statistics()


@pytest.mark.parametrize(
    ("metric", "phrase"),
    [
        ("till.wait.mean", "the average wait at till"),
        ("till.utilization", "the busy share at till"),
        ("model.wip.mean", "the average items in the system"),
        ("exit.count", "the items finished at exit"),
        ("weld.odd_thing", "the odd thing at weld"),
        ("plain", "plain"),
    ],
)
def test_a_metric_in_a_sentence(metric: str, phrase: str) -> None:
    assert metric_phrase(metric) == phrase
