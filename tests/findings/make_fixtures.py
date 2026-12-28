"""Writes the finding-rule fixtures in ``tests/findings/fixtures/`` (spec 4 "Finding rules";
AKS-117).

A fixture is a finished run, not a model: findings read results, so each file holds the
run folder's ``model.json`` (the exact model that ran) under ``model`` and its
``summary.json`` under ``summary``, with ``about`` saying how it was made. The tests read
the files and run nothing.

Every fixture is a real run on the ``local`` run target (spec 1 "How the ``local`` target
runs a run"), so its ``summary.json`` is exactly what the experiment manager writes,
load-time warnings (W201) included. Each starts from an example or a benchmark file and
keeps its seed (12345 for the examples and the machine-count benchmark); a change from the
file is named in ``about``.

Regenerate with ``python tests/findings/make_fixtures.py`` from the repository root, after
``pip install -e ".[dev]"``. Runs use the ``spawn`` start method, so the work is under the
``__main__`` guard. Results do not depend on the number of workers (spec 1 "Identical
runs"), so a regeneration on the same Python and library versions writes the same files.
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ithax.runs.targets import LocalTarget
from ithax.strict_json import read_json_file

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
WORKERS = min(4, os.cpu_count() or 1)

Document = dict[str, Any]


def _read(relative: str) -> Document:
    document = read_json_file(ROOT / relative)
    assert isinstance(document, dict)
    return document


def _unchanged(document: Document) -> Document:
    return document


def _overloaded(document: Document) -> Document:
    """The coffee shop with customers every 1.4 min: 1.5 / 1.4 = 1.07 of the till's
    capacity, so W201."""
    changed = copy.deepcopy(document)
    changed["components"][0]["params"]["interarrival"]["mean"] = "1.4 min"
    return changed


def _places(places: int) -> Callable[[Document], Document]:
    """The coffee shop whose till has ``places`` waiting places (M/M/1/K, K one more)."""

    def change(document: Document) -> Document:
        changed = copy.deepcopy(document)
        changed["components"][1]["params"]["queue_capacity"] = places
        return changed

    return change


def _three_tills(document: Document) -> Document:
    """The coffee shop with ``tills`` 3: utilization 0.75 / 3 = 0.25."""
    changed = copy.deepcopy(document)
    changed["parameters"]["tills"]["value"] = 3
    return changed


def _close_scenarios(document: Document) -> Document:
    """The coffee shop with the service mean as a parameter and two scenarios, 1.5 min and
    1.51 min, run for 21 h with 1 h of warm-up and 10 replications: each scenario's wait
    interval is wide (about 26% of the mean), while the waits differ by about 3% in theory
    (270 s and 279 s). Common random numbers scale every service time of the same
    replication alike, so the paired difference is separated all the same."""
    changed = copy.deepcopy(document)
    changed["parameters"]["service_mean"] = {"value": "1.5 min", "type": "quantity"}
    changed["components"][1]["params"]["service"]["mean"] = {"$param": "service_mean"}
    changed["experiments"][0].update(
        {
            "length": "21 h",
            "warmup": "1 h",
            "replications": 10,
            "scenarios": [
                {"id": "now", "set": {}},
                {"id": "slower", "set": {"service_mean": "1.51 min"}},
            ],
        }
    )
    return changed


def _sketch(document: Document) -> Document:
    """The coffee shop run at ``sketch`` fidelity (#253)."""
    document = copy.deepcopy(document)
    document["run"]["fidelity"] = "sketch"
    return document


def _busy_nurses(document: Document) -> Document:
    """The clinic with patients every 4.5 min in place of 5 min: the nurses, an M/M/2 queue,
    are busy 8 / 4.5 / 2 = 0.889 of the time, at least 0.85, and the clinic stays stable."""
    changed = copy.deepcopy(document)
    changed["components"][0]["params"]["interarrival"]["mean"] = "4.5 min"
    return changed


def _sales_within_stock(document: Document) -> Document:
    """The warehouse selling 3 a day, so that 10 are left after 30 days."""
    changed = copy.deepcopy(document)
    changed["components"][2]["params"]["rate"] = "3"
    return changed


def _busy_day(document: Document) -> Document:
    """The machine-count search with 5.98 tills' work, customers every 50 s and 299 s at a till:
    more than the 5 tills it may try, over 20 h, 10 replications."""
    changed = copy.deepcopy(document)
    changed["components"][0]["params"]["interarrival"]["mean"] = "50 s"
    changed["components"][1]["params"]["service"]["mean"] = "299 s"
    changed["experiments"][0].update({"length": "20 h", "warmup": "1 h", "replications": 10})
    return changed


def _oscillator(document: Document) -> Document:
    """Two stocks that drive each other around, once in 10 days, by Euler steps of 1/4 day: each
    turn grows, where the true x stays between -1 and 1 (#1135)."""
    changed = copy.deepcopy(document)
    up, down = "0.6283185 * y", "0.6283185 * x"
    changed["components"] = [
        {"id": "x", "type": "stock", "params": {"initial": "1", "can_be_negative": True}},
        {"id": "y", "type": "stock", "params": {"initial": "0", "can_be_negative": True}},
        {"id": "up", "type": "flow", "params": {"from": None, "to": "x", "rate": up}},
        {"id": "down", "type": "flow", "params": {"from": "y", "to": None, "rate": down}},
    ]
    return changed


@dataclass(frozen=True)
class Case:
    """One run: the file it starts from, the change made, and the fixtures it writes."""

    source: str
    change: Callable[[Document], Document]
    about: str
    names: tuple[str, ...]

    def experiment(self, document: Document) -> str | None:
        if document["domain"] == "optimization":
            return None
        experiment_id = document["experiments"][0]["id"]
        assert isinstance(experiment_id, str)
        return experiment_id


COFFEE = "examples/coffee_shop.json"
LINE = "examples/three_machine_line.json"
CLINIC = "templates/clinic_patient_flow/model.json"
STOCKS = "tests/compat/models/0.22/stock_below_zero.json"

CASES = (
    Case(
        LINE,
        _unchanged,
        "examples/three_machine_line.json unchanged (experiment base: 30 replications of "
        "100 h with 20 h of warm-up, seed 12345). The M1 three-machine line is the firing "
        "model for bottleneck and not_enough_runs (spec 4).",
        ("bottleneck_fires", "not_enough_runs_fires"),
    ),
    Case(
        COFFEE,
        _unchanged,
        "examples/coffee_shop.json unchanged (experiment base: 30 replications of 200 h "
        "with 10 h of warm-up, seed 12345). The coffee shop is the silent model for "
        "bottleneck and not_enough_runs (spec 4); it has no W201, no idle till and no "
        "optimization.",
        (
            "bottleneck_silent",
            "not_enough_runs_silent",
            "unstable_silent",
            "idle_capacity_silent",
            "optimization_result_silent",
            "sketch_preview_silent",
            "unfinished_silent",
        ),
    ),
    Case(
        COFFEE,
        _overloaded,
        "examples/coffee_shop.json with the interarrival mean 1.4 min in place of 2 min, "
        "so the till's load is 1.5 / 1.4 = 1.07 of its capacity and loading raises W201; "
        "otherwise unchanged (seed 12345).",
        ("unstable_fires",),
    ),
    Case(
        "benchmarks/overloaded_day/model.json",
        _unchanged,
        "benchmarks/overloaded_day/model.json unchanged: an item every 15 min to a server of "
        "30 min for a day, so 96 arrive, 47 leave and 49 are still inside (#819).",
        ("unfinished_fires",),
    ),
    Case(
        COFFEE,
        _places(2),
        "examples/coffee_shop.json with 2 waiting places at the till, so 15.4% of the customers "
        "are turned away in theory (M/M/1/3 at 0.75); otherwise unchanged (seed 12345).",
        ("lost_items_fires",),
    ),
    Case(
        COFFEE,
        _places(8),
        "examples/coffee_shop.json with 8 waiting places at the till, so 2.0% of the customers "
        "are turned away in theory (M/M/1/9 at 0.75); otherwise unchanged (seed 12345).",
        ("lost_items_silent",),
    ),
    Case(
        COFFEE,
        _three_tills,
        "examples/coffee_shop.json with parameter tills at 3 in place of 1, so the till's "
        "utilization is 0.75 / 3 = 0.25, below 0.30; otherwise unchanged (seed 12345).",
        ("idle_capacity_fires",),
    ),
    Case(
        "benchmarks/machine_count/model.json",
        _unchanged,
        "benchmarks/machine_count/model.json unchanged: the coffee shop searched over tills "
        "1 to 5 (exhaustive path, budget 10, seed 12345); a search run's summary.json with "
        "its search block (spec 2 'Simulation-based optimization').",
        ("optimization_result_fires",),
    ),
    Case(
        "benchmarks/product_mix/model.json",
        _unchanged,
        "benchmarks/product_mix/model.json unchanged: a mathematical optimization run, "
        "solved once by the HiGHS adapter (no seed); its summary.json is the solution.",
        ("optimization_result_program",),
    ),
    Case(
        COFFEE,
        _close_scenarios,
        "examples/coffee_shop.json with the service mean as a quantity parameter "
        "service_mean and two scenarios, now (1.5 min) and slower (1.51 min), run for 21 h "
        "with 1 h of warm-up and 10 replications (seed 12345). Each scenario's wait is "
        "uncertain, but common random numbers separate the paired difference.",
        ("not_enough_runs_scenarios",),
    ),
    Case(
        CLINIC,
        _unchanged,
        "templates/clinic_patient_flow/model.json unchanged (experiment base: 30 "
        "replications of 200 h with 10 h of warm-up, seed 12345): two nurses, a resource "
        "pool, busy 0.80 of the time in theory (M/M/2), between the pool thresholds.",
        ("pool_use_silent",),
    ),
    Case(
        CLINIC,
        _busy_nurses,
        "templates/clinic_patient_flow/model.json with patients every 4.5 min in place of "
        "5 min, so the nurses are busy 8 / 4.5 / 2 = 0.889 of the time in theory, at least "
        "0.85; otherwise unchanged (seed 12345).",
        ("pool_use_fires",),
    ),
    Case(
        COFFEE,
        _sketch,
        "examples/coffee_shop.json with run.fidelity sketch: 5 of its 30 replications, "
        "replications 0 to 4 of the standard run (#253); otherwise unchanged (seed 12345).",
        ("sketch_preview_fires",),
    ),
    Case(
        STOCKS,
        _unchanged,
        "tests/compat/models/0.22/stock_below_zero.json unchanged: a warehouse of 100 that "
        "sells 15 a day for 30 days, so it is empty after 6.67 days and ends at -350 (#818), "
        "beside an account of the same numbers marked can_be_negative.",
        ("below_zero_fires",),
    ),
    Case(
        STOCKS,
        _sales_within_stock,
        "tests/compat/models/0.22/stock_below_zero.json with sales of 3 a day in place of 15, "
        "so 10 are left; the account, marked can_be_negative, still ends at -350.",
        ("below_zero_silent",),
    ),
    Case(
        "benchmarks/machine_count/model.json",
        _busy_day,
        "benchmarks/machine_count/model.json with customers every 50 s and 299 s at a till, so "
        "5.98 tills' work for the 5 it may try; 10 replications of 20 h with 1 h of warm-up "
        "(#1134).",
        ("search_range_too_small",),
    ),
    Case(
        STOCKS,
        _oscillator,
        "Two stocks that drive each other around, by Euler steps that are too long: W212 (#1135).",
        ("no_answer_fires",),
    ),
)


def run_case(case: Case, runs_root: Path) -> tuple[Document, Document]:
    """Runs the case on the local target and returns the run folder's model and summary."""
    document = case.change(_read(case.source))
    target = LocalTarget(runs_root, workers=WORKERS)
    run = target.create(json.dumps(document, indent=2).encode("utf-8"), case.experiment(document))
    state = run.execute()
    if state != "done":
        raise SystemExit(f"{case.source}: the run ended {state}; see {run.folder / 'log.txt'}")
    model = read_json_file(run.folder / "model.json")
    summary = read_json_file(run.folder / "summary.json")
    assert isinstance(model, dict) and isinstance(summary, dict)
    return model, summary


def main(names: list[str]) -> None:
    """Writes every fixture, or only those named."""
    FIXTURES.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        for case in CASES:
            wanted = [name for name in case.names if not names or name in names]
            if not wanted:
                continue
            model, summary = run_case(case, Path(folder) / "runs")
            for name in wanted:
                fixture = {"about": case.about, "model": model, "summary": summary}
                text = json.dumps(fixture, indent=1, ensure_ascii=False) + "\n"
                (FIXTURES / f"{name}.json").write_text(text, encoding="utf-8")
                print(f"wrote {name}.json")


if __name__ == "__main__":
    main(sys.argv[1:])
