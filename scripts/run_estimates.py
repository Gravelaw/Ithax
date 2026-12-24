"""Compares the Experiment screen's estimated time with real runs, over the templates (#652).

The screen says "About 4 min, at the pace of the last run" (spec 3 "Experiment";
``ui/src/experiment/runCount.ts``): the last run's time for one replication, times the runs
asked for, over the workers. This script runs each template that has an experiment
at each of ``COUNTS`` replications, ``REPEATS`` times, through the local target as the service
does, and takes each run's time from its manifest's ``started`` and ``ended``, as the screen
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
import os
import platform
import statistics
import sys
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from ithax.files import atomic_write
from ithax.model.catalogue import DETERMINISTIC_DOMAINS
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


def estimate(seconds: float, runs: int, asked: int, workers: int) -> float:
    """``secondsPerRun`` then ``estimateSeconds`` of ``runCount.ts``: the time of ``asked``
    runs, from a run of ``runs`` that took ``seconds``."""
    per_run = seconds * min(workers, runs) / runs
    return per_run * asked / min(workers, asked)


def ratios(
    times: Mapping[str, Sequence[float]], pace: int, asked: int, workers: int
) -> Iterator[float]:
    """Estimate over real time for each run at ``pace`` and each other run at ``asked``."""
    for i, j in itertools.product(range(len(times[str(pace)])), range(len(times[str(asked)]))):
        if pace != asked or i != j:
            made = estimate(times[str(pace)][i], pace, asked, workers)
            yield made / times[str(asked)][j]


def band(found: Sequence[float]) -> list[float]:
    return [round(min(found), 3), round(max(found), 3)]


def bands(data: Mapping[str, Any]) -> dict[str, list[float]]:
    """The band of each pair of counts, ``"30 to 100"``, over the recorded templates."""
    found: dict[str, list[float]] = {}
    for item in data["templates"]:
        counts = [int(count) for count in item["seconds"]]
        for pace, asked in itertools.product(counts, counts):
            each = ratios(item["seconds"], pace, asked, data["workers"])
            found.setdefault(f"{pace} to {asked}", []).extend(each)
    return {pair: band(each) for pair, each in found.items()}


def search_band(search: Mapping[str, Any], workers: int) -> list[float]:
    """The same for a search's planned runs, from a plain run of its experiment."""
    return band(
        [
            estimate(pace, search["pace_runs"], search["planned_runs"], workers) / real
            for pace, real in itertools.product(search["pace_seconds"], search["seconds"])
        ]
    )


def measure(document: Mapping[str, Any], experiment: str, workers: int) -> float:
    """The seconds one run of ``experiment`` takes, as its manifest records them."""
    with tempfile.TemporaryDirectory() as folder:
        target = LocalTarget(Path(folder) / "runs", workers=workers)
        run = target.create(encode_json(document), experiment)
        state = run.execute()
        if state != "done":
            raise RuntimeError(f"the run ended {state}: {run.manifest['error']}")
        ended = datetime.fromisoformat(run.manifest["ended"])
        return round((ended - datetime.fromisoformat(run.manifest["started"])).total_seconds(), 3)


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


def measure_template(name: str, document: Mapping[str, Any], workers: int) -> dict[str, Any]:
    experiment = document["experiments"][0]["id"]
    one = document.get("domain") in DETERMINISTIC_DOMAINS
    counts = (1,) if one else COUNTS
    seconds: dict[str, list[float]] = {str(count): [] for count in counts}
    # The counts in turn, so a slow minute of the machine falls on all of them.
    for _, count in itertools.product(range(REPEATS), counts):
        changed = plain(document, None if one else count)
        seconds[str(count)].append(measure(changed, experiment, workers))
    print(f"{name}: {seconds}", flush=True)
    return {"id": name, "domain": document.get("domain", "process"), "seconds": seconds}


def measure_search(name: str, document: dict[str, Any], workers: int) -> dict[str, Any]:
    """A template's search, beside a plain run at its own replications."""
    experiment = document["experiments"][0]
    model = load_document(document).model
    assert model is not None
    found = {
        "id": name,
        "pace_runs": experiment["replications"],
        "planned_runs": planned_replications(model, experiment["id"]).total,
        "pace_seconds": [
            measure(plain(document, None), experiment["id"], workers) for _ in range(REPEATS)
        ],
        "seconds": [measure(document, experiment["id"], workers) for _ in range(REPEATS)],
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
