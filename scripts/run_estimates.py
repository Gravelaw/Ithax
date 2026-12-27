"""Compares the Experiment screen's estimated time with real runs, over the templates (#652).

The screen says "About 4 min, at the pace of the last run" (spec 3 "Experiment";
``ui/src/experiment/runCount.ts``): the last run's start and end, and its time for one
replication times the rounds the runs asked for take on the workers (#739). This script runs
each template that has an experiment at each of ``COUNTS`` replications, ``REPEATS`` times,
through the local target as the service does, and takes each run's time, and that of its
replications, from its manifest's ``started``, ``ended`` and ``replicating``, as the screen
does. For every pair of counts it then gives the estimate made from a run of the first over the
real time of a run of the second: above 1 the screen says too long, below 1 too short. A pair's
band is the smallest and the largest of these over the templates and the repeats.

A ratio of two times on one machine does not depend on how fast the machine is, only on how it
divides its time between starting a run and doing its replications. The times and the bands are
written to ``tests/fixtures/run_estimates.json``; ``ui/src/experiment/runEstimates.test.ts``
holds the screen's own functions to those bands on those times.

Usage: ``python scripts/run_estimates.py [--write]`` prints the bands, and with ``--write``
records them. It takes about ten minutes and wants an otherwise idle machine.
"""

from __future__ import annotations

import argparse
import copy
import itertools
import math
import os
import platform
import statistics
import sys
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from ithax.files import atomic_write
from ithax.model.domain import domains
from ithax.model.loading import load_document
from ithax.runs.search import planned_replications
from ithax.runs.targets import LocalTarget
from ithax.strict_json import encode_json, read_json
from ithax.templates import package_folders

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"
FIXTURE = ROOT / "tests" / "fixtures" / "run_estimates.json"

#: The replications each template is run at: the least the format takes, about one for each
#: worker, the format's default and a user's "more runs".
COUNTS = (2, 5, 30, 100)
REPEATS = 3
#: The low tier's workers (spec 0 "Platform and hardware").
WORKERS = 4


@dataclass(frozen=True)
class Timed:
    """One finished run: its seconds, those from its first replication's start to the last
    one's end, its runs and how many could run at once (``None``: one after another)."""

    seconds: float
    replicating: float
    runs: int
    at_once: int | None


def estimate(last: Timed, starts: int, asked: int, workers: int) -> float:
    """``paceOf`` then ``estimateSeconds`` of ``runCount.ts``: the time of ``starts`` batches of
    ``asked`` runs on this machine, from the run ``last`` here."""
    per_run = last.replicating / math.ceil(last.runs / (last.at_once or 1))
    rounds = math.ceil(asked / (1 if last.at_once is None else workers))
    return starts * (last.seconds - last.replicating + per_run * rounds)


def timed(item: Mapping[str, Any], runs: int) -> list[Timed]:
    """The recorded runs of a template at ``runs`` replications."""
    count = str(runs)
    pairs = zip(item["seconds"][count], item["replicating"][count], strict=True)
    return [Timed(*pair, runs, item["at_once"][count]) for pair in pairs]


def ratios(item: Mapping[str, Any], pace: int, asked: int, workers: int) -> Iterator[float]:
    """Estimate over real time for each run at ``pace`` and each other run at ``asked``."""
    for (i, last), (j, real) in itertools.product(
        enumerate(timed(item, pace)), enumerate(timed(item, asked))
    ):
        if pace != asked or i != j:
            yield estimate(last, 1, asked, workers) / real.seconds


def band(found: Sequence[float]) -> list[float]:
    return [round(min(found), 3), round(max(found), 3)]


def bands(data: Mapping[str, Any]) -> dict[str, list[float]]:
    """The band of each pair of counts, ``"30 to 100"``, over the recorded templates."""
    found: dict[str, list[float]] = {}
    for item in data["templates"]:
        counts = [int(count) for count in item["seconds"]]
        for pace, asked in itertools.product(counts, counts):
            each = ratios(item, pace, asked, data["workers"])
            found.setdefault(f"{pace} to {asked}", []).extend(each)
    return {pair: band(each) for pair, each in found.items()}


def search_band(search: Mapping[str, Any], workers: int) -> list[float]:
    """The same for a search's planned runs, from a plain run of its experiment."""
    return band(
        [
            sum(estimate(last, starts, runs, workers) for starts, runs in search["batches"]) / real
            for last, real in itertools.product(
                timed(search["pace"], search["pace_runs"]), search["seconds"]
            )
        ]
    )


def measure(document: Mapping[str, Any], experiment: str, workers: int) -> Timed:
    """One run of ``experiment``, timed as its manifest records it; a search, which has no one
    start, as all replications."""
    with tempfile.TemporaryDirectory() as folder:
        target = LocalTarget(Path(folder) / "runs", workers=workers)
        run = target.create(encode_json(document), experiment)
        state = run.execute()
        if state != "done":
            raise RuntimeError(f"the run ended {state}: {run.manifest['error']}")
        manifest = run.manifest
        found = next(item for item in run.model.experiments if item.id == experiment)
    replicating = manifest.get("replicating") or {**manifest, "at_once": 1}
    seconds, replicated = (
        round(
            (
                datetime.fromisoformat(times["ended"]) - datetime.fromisoformat(times["started"])
            ).total_seconds(),
            3,
        )
        for times in (manifest, replicating)
    )
    runs = max(1, len(found.scenarios)) * found.replications
    return Timed(seconds, replicated, runs, replicating["at_once"])


def plain(document: Mapping[str, Any], replications: int | None) -> dict[str, Any]:
    """The document with its first experiment without a search, at ``replications``."""
    changed = copy.deepcopy(dict(document))
    experiment = changed["experiments"][0]
    experiment.pop("search", None)
    if replications is not None:
        experiment["replications"] = replications
    return changed


def documents() -> Iterator[tuple[str, dict[str, Any]]]:
    """Each template that has an experiment, by its folder's name."""
    for folder in package_folders(TEMPLATES):
        document = read_json((folder / "model.json").read_bytes())
        if isinstance(document, dict) and document.get("experiments"):
            yield folder.name, document


def recorded(runs: Mapping[int, Sequence[Timed]]) -> dict[str, dict[str, Any]]:
    """What the fixture holds of runs, by their count of replications."""
    return {
        "seconds": {str(count): [run.seconds for run in each] for count, each in runs.items()},
        "replicating": {
            str(count): [run.replicating for run in each] for count, each in runs.items()
        },
        "at_once": {str(count): each[0].at_once for count, each in runs.items()},
    }


def measure_template(name: str, document: Mapping[str, Any], workers: int) -> dict[str, Any]:
    experiment = document["experiments"][0]["id"]
    domain = domains().get(document.get("domain", ""))
    one = domain is not None and domain.deterministic
    counts = (1,) if one else COUNTS
    runs: dict[int, list[Timed]] = {count: [] for count in counts}
    # The counts in turn, so a slow minute of the machine falls on all of them.
    for _, count in itertools.product(range(REPEATS), counts):
        runs[count].append(measure(plain(document, None if one else count), experiment, workers))
    found = recorded(runs)
    print(f"{name}: {found}", flush=True)
    return {"id": name, "domain": document.get("domain", "process"), **found}


def batches(document: Mapping[str, Any]) -> list[list[int]]:
    """What the document's search plans, as ``batchesOf`` of ``runCount.ts`` gives it: how many
    times each stage starts a run, and of how many replications."""
    model = load_document(document).model
    assert model is not None
    experiment = model.experiments[0]
    assert experiment.search is not None
    plan = planned_replications(model, experiment.id)
    each = experiment.search.replications
    stages = (
        (plan.search, each),
        (plan.selection, each),
        (plan.confirmation, experiment.replications),
    )
    return [[total // runs, runs] for total, runs in stages if total]


def measure_search(name: str, document: dict[str, Any], workers: int) -> dict[str, Any]:
    """A template's search, beside a plain run at its own replications."""
    experiment = document["experiments"][0]["id"]
    pace = [measure(plain(document, None), experiment, workers) for _ in range(REPEATS)]
    found = {
        "id": name,
        "pace_runs": pace[0].runs,
        "batches": batches(document),
        "pace": recorded({pace[0].runs: pace}),
        "seconds": [measure(document, experiment, workers).seconds for _ in range(REPEATS)],
    }
    print(f"{name}, its search: {found}", flush=True)
    return found


def record(workers: int = WORKERS) -> dict[str, Any]:
    found = list(documents())
    data: dict[str, Any] = {
        "machine": {"cpu_count": os.cpu_count(), "python": platform.python_version()},
        "workers": workers,
        "templates": [measure_template(name, document, workers) for name, document in found],
        "searches": [
            measure_search(name, document, workers)
            for name, document in found
            if "search" in document["experiments"][0]
        ],
    }
    data["bands"] = bands(data)
    for search in data["searches"]:
        search["band"] = search_band(search, workers)
    return data


def report(data: Mapping[str, Any]) -> str:
    lines = [f"{'pace to asked':<14} estimate / real time"]
    lines += [f"{pair:<14} {low:.2f} to {high:.2f}" for pair, (low, high) in data["bands"].items()]
    for search in data["searches"]:
        low, high = search["band"]
        lines.append(f"{search['id']}, its search: {low:.2f} to {high:.2f}")
    for item in data["templates"]:
        medians = {count: statistics.median(each) for count, each in item["seconds"].items()}
        lines.append(f"{item['id']}: median seconds by runs {medians}")
    return "\n".join(lines)


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--write", action="store_true", help=f"record in {FIXTURE.name}")
    write: bool = parser.parse_args(arguments).write
    data = record()
    if write:
        atomic_write(FIXTURE, encode_json(data))
    print(report(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
