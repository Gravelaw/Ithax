"""The recorded comparison of the estimated time with real runs (#652) is whole and is what
``scripts/run_estimates.py`` makes of its own times. That the screen's functions give the same
bands is ``ui/src/experiment/runEstimates.test.ts``."""

import sys
from pathlib import Path
from typing import Any

import pytest

from ithax.strict_json import read_json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_estimates
from run_estimates import Timed


@pytest.fixture
def recorded() -> dict[str, Any]:
    data = read_json(run_estimates.FIXTURE.read_bytes())
    assert isinstance(data, dict)
    return data


def test_the_estimate_against_hand_worked_cases() -> None:
    # 20 s to start and end, then 30 runs, 4 at once, in 40 s: 8 rounds of 5 s.
    last = Timed(60, 40, 30, 4)
    assert run_estimates.estimate(last, 1, 30, 4) == 60
    assert run_estimates.estimate(last, 1, 60, 4) == 20 + 15 * 5
    assert run_estimates.estimate(last, 1, 2, 4) == 25
    assert run_estimates.estimate(last, 1, 5, 4) == 30  # two rounds, not 1.25
    # A search starts for each candidate.
    assert run_estimates.estimate(last, 3, 60, 4) == 3 * 95
    # Two runs, both at once though 4 could: 40 s each.
    assert run_estimates.estimate(Timed(60, 40, 2, 4), 1, 8, 4) == 100
    # An engine that runs one at a time, whatever the workers.
    assert run_estimates.estimate(Timed(60, 40, 30, None), 1, 60, 4) == pytest.approx(100)
    # A run made with one worker, now with four: 40 runs of 1 s in 10 rounds.
    assert run_estimates.estimate(Timed(60, 40, 40, 1), 1, 40, 4) == 30


def test_a_run_is_never_compared_with_itself() -> None:
    one = {"seconds": {"4": [2.0]}, "replicating": {"4": [1.0]}, "at_once": {"4": 4}}
    assert list(run_estimates.ratios(one, 4, 4, 4)) == []
    two = {"seconds": {"4": [2.0, 1.0]}, "replicating": {"4": [1.0, 0.5]}, "at_once": {"4": 4}}
    assert list(run_estimates.ratios(two, 4, 4, 4)) == [2.0, 0.5]


def test_the_recorded_bands_are_those_of_the_recorded_times(recorded: dict[str, Any]) -> None:
    assert recorded["bands"] == run_estimates.bands(recorded)
    assert len(recorded["searches"]) == 1
    for search in recorded["searches"]:
        assert search["band"] == run_estimates.search_band(search, recorded["workers"])


def test_every_estimate_is_within_a_factor_of_two(recorded: dict[str, Any]) -> None:
    """#739; before it, an estimate for 100 runs was up to 17.57 times the real time."""
    found = [*recorded["bands"].values(), *(search["band"] for search in recorded["searches"])]
    assert all(0.5 <= low <= high <= 2 for low, high in found), found


def test_every_template_with_an_experiment_is_recorded(recorded: dict[str, Any]) -> None:
    names = [name for name, _ in run_estimates.documents()]
    assert [item["id"] for item in recorded["templates"]] == names
    for item in recorded["templates"]:
        assert all(len(each) == run_estimates.REPEATS for each in item["seconds"].values())
