"""Every comparison between a stepped experiment's times is exact (spec 5 "Experiments":
"every check below is exact, on the written decimals"; review of PR #456, the fourth
finding of the exact-time class).

Each row compares two times whose floats tie while their decimals differ, so a float
comparison anywhere on the path gives the wrong answer. A process model keeps spec 1's
float comparisons.
"""

import re
from pathlib import Path
from typing import Any

import pytest

from ithax.model.loading import load_document
from ithax.model.validation import InstalledEngine

ENGINES = (
    InstalledEngine("mesa", ("agent",)),
    InstalledEngine("pysd", ("system_dynamics",)),
    InstalledEngine("simpy", ("process",)),
)
EXPERIMENTS = Path(__file__).resolve().parents[2] / "src/ithax/model/validation/experiments.py"
ONE = "1 s"
ONE_AND_A_BIT = "1.000000000000000001 s"  # the float is 1.0, as ONE's is


def stepped(domain: str, **experiment: str) -> dict[str, Any]:
    times = {"length": ONE_AND_A_BIT, "time_step": "1e-18 s", "record_interval": "1e-18 s"}
    document: dict[str, Any] = {
        "format_version": "0.17",
        "meta": {"name": "Exact times"},
        "domain": domain,
        "components": [],
        "experiments": [{"id": "base", **times, **experiment}],
    }
    if domain == "system_dynamics":
        document["time_unit"] = "s"
    return document


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(i.code, i.path) for i in load_document(document, engines=ENGINES).issues]


CASES = [
    # warmup against length: below by 1e-18 s, then equal.
    ("agent", {"warmup": ONE}, []),
    ("agent", {"warmup": ONE_AND_A_BIT}, [("E170", "/experiments/0/warmup")]),
    # record_interval against length: it must divide it.
    (
        "agent",
        {"length": ONE, "record_interval": ONE_AND_A_BIT},
        [("E401", "/experiments/0/record_interval")],
    ),
    (
        "system_dynamics",
        {"length": ONE, "record_interval": ONE_AND_A_BIT},
        [("E401", "/experiments/0/record_interval")],
    ),
    # time_step against length: length a whole number of steps.
    (
        "agent",
        {"length": ONE, "time_step": ONE_AND_A_BIT, "record_interval": ONE_AND_A_BIT},
        [("E407", "/experiments/0/length")],
    ),
    (
        "system_dynamics",
        {"time_step": ONE, "record_interval": ONE},
        [("E407", "/experiments/0/length")],
    ),
    # warmup against record_interval: a whole number of intervals.
    (
        "agent",
        {
            "warmup": ONE,
            "record_interval": ONE_AND_A_BIT,
            "length": "2.000000000000000002 s",
            "time_step": ONE_AND_A_BIT,
        },
        [("E401", "/experiments/0/warmup")],
    ),
]


@pytest.mark.parametrize(("domain", "experiment", "expected"), CASES)
def test_stepped_times_compare_as_written(
    domain: str, experiment: dict[str, str], expected: list[tuple[str, str]]
) -> None:
    assert codes(stepped(domain, **experiment)) == expected


def test_a_process_experiment_keeps_spec_1s_float_comparison() -> None:
    document: dict[str, Any] = {
        "format_version": "0.17",
        "meta": {"name": "Floats"},
        "domain": "process",
        "components": [],
        "connections": [],
        "experiments": [{"id": "base", "length": ONE_AND_A_BIT, "warmup": ONE}],
    }
    assert ("E170", "/experiments/0/warmup") in codes(document)


def test_no_experiment_check_compares_a_float_magnitude() -> None:
    """The next comparison goes through ``compared_times``: no ``.magnitude`` is compared
    in ``validation/experiments.py``."""
    source = EXPERIMENTS.read_text(encoding="utf-8")
    compared = re.compile(r"\.magnitude\s*(<|>|<=|>=|==)|(<|>|<=|>=|==)\s*[\w.]+\.magnitude\b")
    found = [line.strip() for line in source.splitlines() if compared.search(line)]
    assert found == []
