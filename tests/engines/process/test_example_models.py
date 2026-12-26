"""The three example models run end to end through the process adapter (spec 2 acceptance
row "The three example models run end to end", M2; AKS-99 and AKS-101).

Two parts:

- A smoke test (AKS-99): each example's own experiment, shortened to 5 h with 30 min of
  warm-up and 2 replications, through ``translate``, ``run`` and ``collect``, checking the
  shape of both tables.
- The M2 gate (AKS-101): each example's own experiment, unchanged (seed 12345, 30
  replications), measured against the spec 2 targets of "Reference values from the
  prototype": the three-machine line's weld utilization from 0.85 to 0.92 with the other
  stations below 0.70; the warehouse's throughput within 1% of 60 per hour with pack
  utilization from 0.75 to 0.85; and the coffee shop against M/M/1 theory. Each run takes
  about 1.5 to 3 s with 4 workers, so the gate stays in ``bash scripts/check.sh``.
- The theory gate (#75, M13): the three-machine line and the warehouse, each at its own
  experiment with 300 replications in place of 30, against the closed-form values in its
  ``meta.description``, at the spec 2 benchmark pass rule (3 standard errors). Marked
  ``benchmark``: the two runs take about 40 s with 4 workers.

Each example runs through the experiment manager (``ithax.runs.manager.run_experiment``,
AKS-102), and the across-replication mean and 95% half-width are the manager's
(``ithax.runs.statistics.estimate``): t(0.975, n - 1) x sample sd / sqrt(n), with t from
``scipy.stats.t.ppf`` (spec 2 "Statistic definitions"). ``MEASURED`` pins the values written
in spec 2's table, so the spec and the adapter cannot drift apart silently. The warm-up
check is silent on all three (spec 2; the coffee shop is the AKS-102 acceptance case).
"""

import hashlib
import json
import math
import os
import statistics
import threading
from collections.abc import Callable, Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Protocol

import pytest

from ithax.engines.process.adapter import ProcessAdapter
from ithax.files import atomic_write
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.loading import load_document
from ithax.runs.manager import run_experiment
from ithax.runs.statistics import estimate as across
from ithax.strict_json import encode_json, is_number, read_json_file
from platforms import posix_only

EXAMPLES = Path(__file__).resolve().parents[3] / "examples"
NAMES = ["coffee_shop.json", "three_machine_line.json", "warehouse.json"]
# Results do not depend on the number of workers (tests/engines/process/test_runner.py).
WORKERS = min(4, os.cpu_count() or 1)
CONFIDENCE = 0.95
SE_LIMIT = 3.0  # the spec 2 benchmark pass rule, used for the coffee shop's theory check

MINUTE = 60.0
PER_HOUR = 1 / 3600


def shortened(name: str) -> dict[str, Any]:
    document: dict[str, Any] = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    document["experiments"][0].update({"length": "5 h", "warmup": "30 min", "replications": 2})
    return document


@pytest.mark.parametrize("name", NAMES)
def test_each_example_runs_end_to_end(name: str, tmp_path: Path) -> None:
    document = shortened(name)
    model = load_document(document).model
    assert model is not None
    adapter = ProcessAdapter()
    adapter.translate(model, document["experiments"][0]["id"], tmp_path)
    adapter.run(tmp_path, lambda progress: None, threading.Event(), 1)
    results = adapter.collect(tmp_path)
    assert list(results.tables) == ["replications", "timeseries"]

    replications = results.tables["replications"].to_pylist()
    expected = [
        f"{component.id}.{measure}"
        for component in model.components
        for measure in PROCESS_TYPES[component.type].metrics
    ] + ["model.wip.mean", "model.wip.start", "model.wip.end"]
    assert [row["metric"] for row in replications] == expected * 2
    assert all(math.isfinite(row["value"]) for row in replications)
    sinks = [row for row in replications if row["metric"].endswith(".count")]
    assert all(row["value"] > 0 for row in sinks)

    servers = [component.id for component in model.components if component.type == "server"]
    series = results.tables["timeseries"].to_pylist()
    metrics = [
        f"{server}.{measure}" for server in servers for measure in ("queue_length", "utilization")
    ]
    expected_series = [metric for metric in [*metrics, "model.wip"] for _ in range(200)]
    assert [row["metric"] for row in series] == expected_series * 2


# ---------------------------------------------------------------------------------------
# The M2 gate: each example's own experiment, measured against the spec 2 targets


def mean_and_half_width(
    values: Sequence[float], confidence: float = CONFIDENCE
) -> tuple[float, float]:
    """The manager's mean of the replication values and its half-width (spec 2
    "Statistic definitions", across replications); every value here is finite."""
    found = across(values, confidence)
    assert found.mean is not None and found.half_width is not None and found.n == len(values)
    return found.mean, found.half_width


def standard_error(values: Sequence[float]) -> float:
    return statistics.stdev(values) / math.sqrt(len(values))


def run_example(name: str, workdir: Path) -> tuple[dict[str, list[float]], dict[str, Any]]:
    """Runs the example's own first experiment, unchanged, through the experiment manager,
    and returns each metric's replication values in replication order and the summary."""
    document = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    result = load_document(document)
    assert result.issues == ()
    model = result.model
    assert model is not None
    outcome = run_experiment(
        ProcessAdapter(), model, model.experiments[0].id, workdir, workers=WORKERS
    )
    assert outcome.state == "done"
    assert outcome.results is not None and outcome.summary is not None
    values: dict[str, list[float]] = {}
    for row in outcome.results.tables["replications"].to_pylist():
        values.setdefault(row["metric"], []).append(row["value"])
    return values, outcome.summary


@pytest.fixture(scope="module")
def runs(
    tmp_path_factory: pytest.TempPathFactory,
) -> dict[str, tuple[dict[str, list[float]], dict[str, Any]]]:
    """The three examples, each run once for the whole module."""
    return {name: run_example(name, tmp_path_factory.mktemp(name)) for name in NAMES}


@pytest.fixture(scope="module")
def measured(
    runs: Mapping[str, tuple[dict[str, list[float]], dict[str, Any]]],
) -> dict[str, dict[str, list[float]]]:
    """Each example's replication values by metric."""
    return {name: values for name, (values, _) in runs.items()}


@pytest.mark.parametrize("name", NAMES)
def test_the_warmup_check_is_silent_on_each_example(
    name: str, runs: Mapping[str, tuple[dict[str, list[float]], dict[str, Any]]]
) -> None:
    """No W210 (spec 2 warm-up check; the research note found all three silent at seed
    12345); for the coffee shop this is an AKS-102 acceptance check."""
    assert runs[name][1]["warnings"] == []


@pytest.mark.parametrize("name", NAMES)
def test_the_summary_holds_the_manager_statistics(
    name: str, runs: Mapping[str, tuple[dict[str, list[float]], dict[str, Any]]]
) -> None:
    values, summary = runs[name]
    assert summary["fidelity_label"].startswith("Standard: 30 replications of ")
    metrics = summary["scenarios"]["default"]["metrics"]
    assert list(metrics) == list(values)
    for metric, sample in values.items():
        mean, half_width = mean_and_half_width(sample)
        assert metrics[metric]["mean"] == mean and metrics[metric]["half_width"] == half_width
        assert metrics[metric]["n"] == 30


def estimate(values: Mapping[str, Sequence[float]], metric: str) -> float:
    return mean_and_half_width(values[metric])[0]


@pytest.mark.parametrize("name", NAMES)
def test_each_example_runs_its_own_experiment_of_30_replications(
    name: str, measured: Mapping[str, Mapping[str, Sequence[float]]]
) -> None:
    document = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    experiment = document["experiments"][0]
    assert (experiment["seed"], experiment["replications"]) == (12345, 30)
    values = measured[name]
    assert all(len(sample) == 30 for sample in values.values())
    assert all(math.isfinite(value) for sample in values.values() for value in sample)


def test_three_machine_line_meets_its_spec_2_targets(
    measured: Mapping[str, Mapping[str, Sequence[float]]],
) -> None:
    """Weld utilization from 0.85 to 0.92; cut and paint below 0.70."""
    values = measured["three_machine_line.json"]
    assert 0.85 <= estimate(values, "weld.utilization") <= 0.92
    assert estimate(values, "cut.utilization") < 0.70
    assert estimate(values, "paint.utilization") < 0.70


def test_warehouse_meets_its_spec_2_targets(
    measured: Mapping[str, Mapping[str, Sequence[float]]],
) -> None:
    """Throughput within 1% of 60 per hour; pack utilization from 0.75 to 0.85."""
    values = measured["warehouse.json"]
    target = 60 * PER_HOUR
    assert abs(estimate(values, "dispatch.throughput") - target) <= 0.01 * target
    assert 0.75 <= estimate(values, "pack.utilization") <= 0.85


# The coffee shop against M/M/1 theory (arrivals mean 2 min, service mean 1.5 min), in SI
# units, with the spec 2 benchmark pass rule: |estimate - theory| <= 3 standard errors.
# The other two files are gated on their theory at 300 replications, below (#75): at 30, of
# their 14 such checks at least one falls beyond 3 standard errors in 7% of runs of a
# correct engine (the line's paint wait does at seed 12345, -3.32; at 300 it is -1.19).
COFFEE_SHOP_THEORY: dict[str, Fraction] = {
    "till.wait.mean": Fraction(270),
    "till.utilization": Fraction(3, 4),
    "till.queue_length.mean": Fraction(9, 4),
    "exit.cycle_time.mean": Fraction(360),
    "exit.throughput": Fraction(1, 120),
    "model.wip.mean": Fraction(3),
}


@pytest.mark.parametrize("metric", list(COFFEE_SHOP_THEORY))
def test_coffee_shop_agrees_with_m_m_1_theory(
    metric: str, measured: Mapping[str, Mapping[str, Sequence[float]]]
) -> None:
    sample = measured["coffee_shop.json"][metric]
    deviation = abs(statistics.fmean(sample) - float(COFFEE_SHOP_THEORY[metric]))
    assert deviation <= SE_LIMIT * standard_error(sample), (metric, statistics.fmean(sample))


# The values written in spec 2 "Reference values from the prototype" (AKS-101): metric,
# display scale (the SI value is divided by it), decimals, mean and half-width as written.
MEASURED: dict[str, list[tuple[str, float, int, float, float]]] = {
    "three_machine_line.json": [
        ("weld.utilization", 1.0, 3, 0.901, 0.011),
        ("cut.utilization", 1.0, 3, 0.600, 0.007),
        ("paint.utilization", 1.0, 3, 0.495, 0.006),
        ("weld.wait.mean", MINUTE, 2, 15.69, 2.09),
        ("paint.wait.mean", MINUTE, 3, 0.951, 0.030),
        ("exit.cycle_time.mean", MINUTE, 2, 24.48, 2.11),
        ("exit.throughput", PER_HOUR, 2, 30.01, 0.25),
    ],
    "warehouse.json": [
        ("dispatch.throughput", PER_HOUR, 2, 59.99, 0.20),
        ("pack.utilization", 1.0, 3, 0.799, 0.004),
        ("pick.utilization", 1.0, 3, 0.666, 0.003),
        ("pack.wait.mean", MINUTE, 2, 3.17, 0.15),
        ("pick.wait.mean", MINUTE, 3, 0.875, 0.026),
        ("dispatch.cycle_time.mean", MINUTE, 2, 7.84, 0.16),
    ],
}


@pytest.mark.parametrize(
    ("name", "row"), [(name, row) for name, rows in MEASURED.items() for row in rows]
)
def test_the_values_in_spec_2_are_the_measured_ones(
    name: str,
    row: tuple[str, float, int, float, float],
    measured: Mapping[str, Mapping[str, Sequence[float]]],
) -> None:
    metric, scale, decimals, mean, half_width = row
    found_mean, found_half_width = mean_and_half_width(measured[name][metric])
    assert round(found_mean / scale, decimals) == mean
    assert round(found_half_width / scale, decimals) == half_width


def test_the_weld_wait_half_width_is_13_percent_of_its_mean(
    measured: Mapping[str, Mapping[str, Sequence[float]]],
) -> None:
    """Spec 2 records it for spec 4's ``not_enough_runs`` (10% threshold), checked at M8."""
    mean, half_width = mean_and_half_width(measured["three_machine_line.json"]["weld.wait.mean"])
    assert round(100 * half_width / mean, 1) == 13.3


# ---------------------------------------------------------------------------------------
# The theory gate (#75): the line and the warehouse at 300 replications

THEORY_REPLICATIONS = 300

# Each file's meta.description, in SI units. Every station sees Poisson arrivals (Burke's
# theorem; a constant transfer or inspection shifts a Poisson stream and keeps it Poisson,
# and the warehouse's two Bernoulli-split streams are independent before they merge at
# pack), so each server is M/M/c: utilization lambda E(S) / c, and mean wait
# rho / (1 - rho) x E(S) for one server; Erlang C 4/9 x E(S) / (c - a) = 8/9 min for pick.
THEORY: dict[str, dict[str, Fraction]] = {
    "three_machine_line.json": {
        "cut.utilization": Fraction(3, 5),
        "weld.utilization": Fraction(9, 10),
        "paint.utilization": Fraction(1, 2),
        "cut.wait.mean": Fraction(108),  # 1.8 min
        "weld.wait.mean": Fraction(972),  # 16.2 min
        "paint.wait.mean": Fraction(60),  # 1.0 min
        "exit.cycle_time.mean": Fraction(1500),  # 3.0 + 18.0 + 2 + 2.0 min
        "exit.throughput": Fraction(1, 120),  # 30 per hour
    },
    "warehouse.json": {
        "pick.utilization": Fraction(2, 3),
        "pack.utilization": Fraction(4, 5),
        "pick.wait.mean": Fraction(160, 3),  # 8/9 min
        "pack.wait.mean": Fraction(192),  # 3.2 min
        "dispatch.cycle_time.mean": Fraction(120) + Fraction(160, 3) + 60 + 240,  # 7.889 min
        "dispatch.throughput": Fraction(1, 60),  # 60 per hour
    },
}


def run_long(name: str, workdir: Path) -> dict[str, list[float]]:
    """The example's own first experiment with 300 replications; each metric's values."""
    document = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    document["experiments"][0]["replications"] = THEORY_REPLICATIONS
    model = load_document(document).model
    assert model is not None
    outcome = run_experiment(
        ProcessAdapter(), model, model.experiments[0].id, workdir, workers=WORKERS
    )
    assert outcome.state == "done" and outcome.results is not None
    values: dict[str, list[float]] = {}
    for row in outcome.results.tables["replications"].to_pylist():
        values.setdefault(row["metric"], []).append(row["value"])
    return values


#: The 300-replication samples: example, then metric, then one value per replication.
Samples = dict[str, dict[str, list[float]]]


class TempFolders(Protocol):
    """What the samples need of ``tmp_path_factory``."""

    def getbasetemp(self) -> Path: ...

    def mktemp(self, basename: str, numbered: bool = True) -> Path: ...


def build_long_runs(tmp_path_factory: TempFolders) -> Samples:
    """The line and the warehouse at 300 replications."""
    return {name: run_long(name, tmp_path_factory.mktemp(name)) for name in THEORY}


def samples_key() -> str:
    """What the samples depend on within one session: each example file (its experiment and
    seed included) and the replication count."""
    digest = hashlib.sha256(str(THEORY_REPLICATIONS).encode("ascii"))
    for name in sorted(THEORY):
        digest.update(name.encode("utf-8") + b"\0" + (EXAMPLES / name).read_bytes())
    return digest.hexdigest()[:16]


def as_samples(found: object) -> Samples:
    """The samples read back, checked to be what ``build_long_runs`` gives."""
    assert isinstance(found, dict) and set(found) == set(THEORY), found
    samples: Samples = {}
    for name, metrics in found.items():
        assert isinstance(metrics, dict)
        samples[name] = {}
        for metric, values in metrics.items():
            assert isinstance(values, list) and all(is_number(value) for value in values)
            samples[name][metric] = [float(value) for value in values]
    return samples


def shared_long_runs(
    tmp_path_factory: TempFolders,
    worker: bool,
    build: Callable[[TempFolders], Samples] = build_long_runs,
) -> Samples:
    """The samples, built once per session even under pytest-xdist (#497;
    ``docs/decisions/2026-12-14-example-samples-shared-between-workers.md``).

    A module fixture is built in every worker that gets one of its tests, and each build runs
    a pool of ``WORKERS`` processes. So under xdist the first worker to take the lock builds
    the samples and writes them, keyed by ``samples_key``, beside the workers' own temporary
    folders (the session's, never another session's); the others wait for the lock and read
    them. The file is written whole (``atomic_write``) while the lock is held, so a reader
    finds it complete or not at all. A serial run builds them itself.

    ``worker`` is whether this session is an xdist worker, from its config's
    ``workerinput`` (as ``tests/xdist_routes.py`` tells), not from ``PYTEST_XDIST_WORKER``:
    a pytest started inside a worker inherits that variable, and its temporary root's parent
    is shared by every session and never cleaned (review of #510)."""
    if not worker:
        return build(tmp_path_factory)
    import fcntl  # POSIX (owner decision B4: Linux first)

    root = tmp_path_factory.getbasetemp().parent  # this session's, shared by its workers
    key = samples_key()
    cache = root / f"long-runs-{key}.json"
    with (root / f"long-runs-{key}.lock").open("a") as lock:
        # wait: ends when the builder releases the lock, on finishing or on its process's end
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not cache.exists():
            atomic_write(cache, encode_json(build(tmp_path_factory)))
        return as_samples(read_json_file(cache))


def is_xdist_worker(config: object) -> bool:
    """Whether this session is a pytest-xdist worker: only a worker's config has
    ``workerinput`` (as ``tests/xdist_routes.py`` tells). Not ``PYTEST_XDIST_WORKER``, which
    a pytest started inside a worker inherits (review of #510)."""
    return getattr(config, "workerinput", None) is not None


@pytest.fixture(scope="module")
def long_runs(tmp_path_factory: pytest.TempPathFactory, pytestconfig: pytest.Config) -> Samples:
    """The line and the warehouse at 300 replications, built once for the session."""
    return shared_long_runs(tmp_path_factory, is_xdist_worker(pytestconfig))


def test_the_theory_is_the_one_each_file_states() -> None:
    """The gate's values are the ones in each file's ``meta.description``, at the decimals
    written there (minutes, utilizations and per-hour throughput)."""
    for name, theory in THEORY.items():
        text = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))["meta"]["description"]
        for metric, value in theory.items():
            if metric.endswith(".utilization"):
                written = f"{float(value):.3f}".rstrip("0").rstrip(".")
            elif metric.endswith(".throughput"):
                written = f"{float(value) * 3600:g} per hour"
            else:
                written = f"{float(value) / MINUTE:.3f}".rstrip("0") + " min"
                written = written.replace(". min", ".0 min")
            assert written in text, (name, metric, written)


@pytest.mark.benchmark
@pytest.mark.parametrize(
    ("name", "metric"), [(name, metric) for name, theory in THEORY.items() for metric in theory]
)
def test_each_example_agrees_with_its_theory_at_300_replications(
    name: str, metric: str, long_runs: Mapping[str, Mapping[str, Sequence[float]]]
) -> None:
    """Spec 2 benchmark pass rule: |mean - theory| <= 3 standard errors (#75; at seed 12345
    every one of the 14 lies within 2, the largest the line's cut wait at +1.70)."""
    sample = long_runs[name][metric]
    assert len(sample) == THEORY_REPLICATIONS
    mean = statistics.fmean(sample)
    deviation = (mean - float(THEORY[name][metric])) / standard_error(sample)
    assert abs(deviation) <= SE_LIMIT, (metric, mean, deviation)


class Factory:
    """A stand-in for ``tmp_path_factory`` with the base folder of one xdist worker."""

    def __init__(self, root: Path, worker: str) -> None:
        self.base = root / f"popen-{worker}"
        self.base.mkdir(parents=True, exist_ok=True)

    def getbasetemp(self) -> Path:
        return self.base

    def mktemp(self, basename: str, numbered: bool = True) -> Path:
        folder = self.base / basename
        folder.mkdir()
        return folder


@posix_only("the test workers share a file by fcntl")
def test_under_xdist_the_samples_are_built_once_and_read_by_the_other_workers(
    tmp_path: Path,
) -> None:
    """#497: the first worker builds and writes them; the next reads them, equal."""
    built: list[str] = []
    one = {name: {"m": [0.1, 2.0, 1e-300]} for name in THEORY}

    def build(factory: TempFolders) -> Samples:
        built.append(str(factory.getbasetemp()))
        return one

    first = shared_long_runs(Factory(tmp_path, "gw0"), True, build)
    second = shared_long_runs(Factory(tmp_path, "gw1"), True, build)
    assert first == second == one
    assert built == [str(tmp_path / "popen-gw0")]
    assert [path.name for path in tmp_path.glob("long-runs-*.json")] == [
        f"long-runs-{samples_key()}.json"
    ]


def test_a_serial_run_builds_the_samples_itself_even_with_a_worker_s_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The review of #510: a pytest started inside an xdist worker inherits
    ``PYTEST_XDIST_WORKER`` but is not a worker; it builds its own samples and writes
    nothing, so no later session can read them."""
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    for value in (1.5, 2.5):
        one: Samples = {name: {"m": [value]} for name in THEORY}

        def build(_: TempFolders, samples: Samples = one) -> Samples:
            return samples

        assert shared_long_runs(Factory(tmp_path, "gw0"), False, build) == one
    assert list(tmp_path.glob("long-runs-*")) == []


def test_samples_read_back_must_have_the_built_shape() -> None:
    good = {name: {"m": [1, 2.5]} for name in THEORY}
    assert as_samples(good) == {name: {"m": [1.0, 2.5]} for name in THEORY}
    bad_shapes: list[object] = [[], {"other.json": {}}, {name: {"m": ["x"]} for name in THEORY}]
    for bad in bad_shapes:
        with pytest.raises(AssertionError):
            as_samples(bad)
    assert len(samples_key()) == 16 and samples_key() == samples_key()


def test_a_worker_is_told_by_its_config_not_by_an_inherited_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The second review of #510: with ``PYTEST_XDIST_WORKER`` set, a config without
    ``workerinput`` is no worker, and one with it is."""
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    assert not is_xdist_worker(SimpleNamespace())
    assert is_xdist_worker(SimpleNamespace(workerinput={}))
