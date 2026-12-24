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


@pytest.fixture
def recorded() -> dict[str, Any]:
    data = read_json(run_estimates.FIXTURE.read_bytes())
    assert isinstance(data, dict)
    return data


def test_the_estimate_against_hand_worked_cases() -> None:
    # 30 runs on 4 workers in 60 s: 8 s a run; 60 runs take 120 s, and 2 at once take 8 s.
    assert run_estimates.estimate(60, 30, 60, 4) == 120
    assert run_estimates.estimate(60, 30, 2, 4) == 8
    # Two runs on 4 workers ran at once: 60 s a run.
    assert run_estimates.estimate(60, 2, 8, 4) == 120


def test_a_run_is_never_compared_with_itself() -> None:
    assert list(run_estimates.ratios({"4": [2.0]}, 4, 4, 4)) == []
    assert list(run_estimates.ratios({"4": [2.0, 1.0]}, 4, 4, 4)) == [2.0, 0.5]


def test_the_recorded_bands_are_those_of_the_recorded_times(recorded: dict[str, Any]) -> None:
    assert recorded["bands"] == run_estimates.bands(recorded)
    assert len(recorded["searches"]) == 1
    for search in recorded["searches"]:
        assert search["band"] == run_estimates.search_band(search, recorded["workers"])


def test_every_template_with_an_experiment_is_recorded(recorded: dict[str, Any]) -> None:
    names = [name for name, _ in run_estimates.documents()]
    assert [item["id"] for item in recorded["templates"]] == names
    for item in recorded["templates"]:
        assert all(len(each) == run_estimates.REPEATS for each in item["seconds"].values())
