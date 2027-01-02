"""Minimal test adapters for the local run target (AKS-103).

They implement the spec 1 adapter interface without an engine. The run target creates
the adapter's class with no arguments in its spawned worker process, so this module must
be importable there: pytest puts ``tests/runs`` on ``sys.path``, and ``spawn`` passes
``sys.path`` to the child.

It imports no engine: every process of a test's "host" imports this module, and a solver
takes longer to import than the rest of the process to start (#574). An adapter built on an
engine is in a module of its own (``highs_adapters.py``).

Each method records where it ran: an instance keeps ``calls`` (method name and process id).
The worker's instance is a different object than the test's, so ``run`` writes ``run.json``
in its workdir too, and ``PidAdapter`` a file for each of ``translate`` and ``collect``.
"""

from __future__ import annotations

import errno
import gc
import json
import math
import os
import signal
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

import pyarrow as pa

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results, RunIssue
from ithax.engines.pool import Cancelled, KeepsWorkers, Task
from ithax.files import atomic_write
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.issues import Issue
from ithax.model.model import Model
from ithax.model.units import Quantity

RUN_RECORD = "run.json"
INPUT_FILE = "dummy_input.json"
OUTPUT_FILE = "dummy_output.json"


class DummyAdapter:
    """Passes through all five methods; reports two progress values."""

    name = "dummy"
    version = "9.9.9"

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []
        self.issues: list[Issue] = []
        self.on_translate: Callable[[], object] | None = None
        self.on_collect: Callable[[], object] | None = None

    def capabilities(self) -> Capabilities:
        self.calls.append(("capabilities", os.getpid()))
        return Capabilities(
            domains=("process",),
            component_types=PROCESS_TYPES,
            hardware=(),
            parallel_modes=("replications",),
            licence="MIT",
            invocation="in-process",
            fidelities=("standard", "sketch"),  # as the process adapter (#253)
        )

    def validate(self, model: Model) -> list[Issue]:
        self.calls.append(("validate", os.getpid()))
        return list(self.issues)

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        self.calls.append(("translate", os.getpid()))
        atomic_write(
            workdir / INPUT_FILE,
            json.dumps({"experiment": experiment_id, "model": model.meta.name}).encode("utf-8"),
        )
        if self.on_translate is not None:
            self.on_translate()

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        engine_input = json.loads((workdir / INPUT_FILE).read_text(encoding="utf-8"))
        record = {"pid": os.getpid(), "workers": workers, "input": engine_input}
        atomic_write(workdir / RUN_RECORD, json.dumps(record).encode("utf-8"))
        self.work(workdir, on_progress, cancel)

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        on_progress(Progress(0.5, "Replication 1 of 2"))
        on_progress(Progress(1.0, "Replication 2 of 2"))
        atomic_write(workdir / OUTPUT_FILE, b"[0.5, 0.7]")

    def collect(self, workdir: Path) -> Results:
        self.calls.append(("collect", os.getpid()))
        if self.on_collect is not None:
            self.on_collect()
        values = json.loads((workdir / OUTPUT_FILE).read_text(encoding="utf-8"))
        table = pa.table(
            {
                "scenario": ["default"] * len(values),
                "replication": list(range(len(values))),
                "metric": ["till.utilization"] * len(values),
                "value": [float(value) for value in values],
                "unit": ["1"] * len(values),
            }
        )
        return Results(tables={"replications": table}, warnings=[])


class TimedAdapter(DummyAdapter):
    """Reports 0 as its first replication starts, as the engines do (#739)."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        on_progress(Progress(0.0, "Replication 0 of 2"))
        super().work(workdir, on_progress, cancel)


class AtMostTwoAdapter(TimedAdapter):
    """Runs at most two replications at once, whatever the workers."""

    def at_most(self, model: Model) -> int:
        return 2


class SerialAdapter(TimedAdapter):
    """Runs its replications one after another, whatever the workers."""

    def capabilities(self) -> Capabilities:
        return replace(super().capabilities(), parallel_modes=())


class SlowAdapter(DummyAdapter):
    """Reports progress every 0.05 s until cancelled (at most 30 s)."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        deadline = time.monotonic() + 30
        while not cancel.is_set() and time.monotonic() < deadline:
            on_progress(Progress(0.25, "Working"))
            time.sleep(0.05)


class SlowTables(dict[str, pa.Table]):
    """Tables that take 2 s to read."""

    def get(self, name: str, default: object = None) -> Any:
        time.sleep(2)  # sleep: what is slow in ``SlowKeepingAdapter``
        return super().get(name, default)


class KeepingAdapter(SlowAdapter):
    """Runs until cancelled, and keeps the one replication it says had finished (#813)."""

    def collect_finished(self, workdir: Path) -> Results | None:
        atomic_write(workdir / OUTPUT_FILE, b"[0.5]")
        return self.collect(workdir)


class SlowKeepingAdapter(KeepingAdapter):
    """Takes 2 s to keep it."""

    def collect_finished(self, workdir: Path) -> Results | None:
        kept = super().collect_finished(workdir)
        assert kept is not None
        return Results(tables=SlowTables(kept.tables), warnings=[])


class SlowResultsAdapter(KeepingAdapter):
    """Finishes both replications, and takes 4 s to work out its results."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        DummyAdapter.work(self, workdir, on_progress, cancel)

    def collect(self, workdir: Path) -> Results:
        return Results(tables=SlowTables(super().collect(workdir).tables), warnings=[])

    def collect_finished(self, workdir: Path) -> Results | None:
        return self.collect(workdir)


class SlowToStopAdapter(DummyAdapter):
    """Half way at once, and takes 4 s to stop once told to."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        on_progress(Progress(0.5, "Half way"))
        deadline = time.monotonic() + 30
        while not cancel.is_set() and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(4)  # sleep: an engine that is slow to stop


class LargeKeepingAdapter(KeepingAdapter):
    """Takes 300 MB and 5 s to keep it."""

    def collect_finished(self, workdir: Path) -> Results | None:
        held = bytearray(b"x") * 300_000_000
        time.sleep(5)  # sleep: while it holds the memory
        assert held
        return super().collect_finished(workdir)


class KeepingNothingAdapter(KeepingAdapter):
    """Had finished none."""

    def collect_finished(self, workdir: Path) -> Results | None:
        return None


class KeepingFailsAdapter(KeepingAdapter):
    """Keeps a table no Parquet file can hold."""

    def collect_finished(self, workdir: Path) -> Results | None:
        kept = super().collect_finished(workdir)
        assert kept is not None
        return Results(tables={**kept.tables, "timeseries": "not a table"}, warnings=[])


class OneLookAdapter(DummyAdapter):
    """Looks at ``cancel`` once, when the test has written ``GO_ON`` in the workdir (at most
    30 s), and fails if it is not set by then."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        on_progress(Progress(0.25, "Working"))
        deadline = time.monotonic() + 30
        while not (workdir / GO_ON).exists():
            assert time.monotonic() < deadline
            time.sleep(0.02)
        assert cancel.is_set(), "the cancel had not reached the worker"


class StubbornAdapter(DummyAdapter):
    """Ignores cancel and sleeps for 30 s."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        on_progress(Progress(0.1, "Ignoring cancel"))
        time.sleep(30)  # sleep: simulated work that hangs until stopped


class FailingAdapter(DummyAdapter):
    """``run`` raises with a detail that must stay out of the issue's message."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        raise RuntimeError("secret engine detail 4711")


class IssueAdapter(DummyAdapter):
    """``run`` stops with the model's own issue, E196, as a ``RunIssue`` (#74)."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        on_progress(Progress(0.5, "Half way"))
        raise RunIssue(
            Issue(
                code="E196",
                component="loop",
                path="/components/1",
                message="Items circle blocks that take no time.",
                hint="Give a block on the loop a time.",
            )
        )


class CrashingAdapter(DummyAdapter):
    """``run`` ends its process without reporting."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        os._exit(7)


#: What a step of a ``StepWaitingAdapter`` writes in its workdir when it has begun, and what
#: a test writes there to let it go on.
STEP_RECORD = "step-{}.json"
GO_ON = "go_on"


class PidAdapter(DummyAdapter):
    """Records the process each of ``translate`` and ``collect`` runs in, in its workdir: the
    worker's instance is another object than the test's."""

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        super().translate(model, experiment_id, workdir)
        self.began("translate", workdir)

    def collect(self, workdir: Path) -> Results:
        self.began("collect", workdir)
        return super().collect(workdir)

    def began(self, step: str, workdir: Path) -> None:
        record = workdir / STEP_RECORD.format(step)
        assert not record.exists(), f"{step} was called twice"
        atomic_write(record, json.dumps(os.getpid()).encode("utf-8"))


class TranslateWaitingAdapter(PidAdapter):
    """Waits in ``translate`` until the test writes ``GO_ON`` in the workdir (at most 30 s)."""

    waits_in = "translate"

    def began(self, step: str, workdir: Path) -> None:
        super().began(step, workdir)
        deadline = time.monotonic() + 30
        while step == self.waits_in and not (workdir / GO_ON).exists():
            assert time.monotonic() < deadline
            time.sleep(0.02)


class CollectWaitingAdapter(TranslateWaitingAdapter):
    """Waits in ``collect`` instead."""

    waits_in = "collect"


class CollectAbortingAdapter(DummyAdapter):
    """``collect`` ends its process as a decoder's abort in C++ does (#565)."""

    def collect(self, workdir: Path) -> Results:
        os.abort()


class CutMessageAdapter(PidAdapter):
    """In ``collect``, writes the first bytes of a message to the service and hangs."""

    cut = b""

    def collect(self, workdir: Path) -> Results:
        [pipe] = [item for item in gc.get_objects() if isinstance(item, Connection)]
        os.write(pipe.fileno(), self.cut)
        self.began("collect", workdir)
        time.sleep(60)  # sleep: simulated work that hangs until stopped
        return super().collect(workdir)


class CutHeaderAdapter(CutMessageAdapter):
    cut = b"\0\0"


class CutBodyAdapter(CutMessageAdapter):
    cut = struct.pack("!i", 1000) + b"{"


class DiskFullAdapter(DummyAdapter):
    """The disk fills while ``run`` writes, which the engine reports in words of its own."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        try:
            raise OSError(errno.ENOSPC, "No space left on device")
        except OSError as full:
            raise RuntimeError("the output was not written") from full


class TranslateFailingAdapter(DummyAdapter):
    """``translate`` raises."""

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        raise OSError("translate detail 815")


class CollectFailingAdapter(DummyAdapter):
    """``collect`` raises."""

    def collect(self, workdir: Path) -> Results:
        raise KeyError("collect detail 42")


GRANDCHILD_RECORD = "grandchild.json"


class SpawningStubbornAdapter(DummyAdapter):
    """Starts a child process of its own (recorded in ``grandchild.json``), then ignores
    cancel and sleeps for 30 s."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        atomic_write(workdir / GRANDCHILD_RECORD, json.dumps(child.pid).encode("utf-8"))
        on_progress(Progress(0.1, "Ignoring cancel"))
        time.sleep(30)  # sleep: simulated work that hangs until stopped


class LingeringAdapter(DummyAdapter):
    """Returns at once but leaves a non-daemon thread sleeping for 30 s, so its process
    reports, closes its pipe and then does not end."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        threading.Thread(target=time.sleep, args=(30,), daemon=False).start()


class BadTablesAdapter(DummyAdapter):
    """``collect`` returns a table spec 1 does not name, which writing refuses."""

    def collect(self, workdir: Path) -> Results:
        results = super().collect(workdir)
        return Results(tables={"bad_table": results.tables["replications"]}, warnings=[])


class TermIgnoringAdapter(DummyAdapter):
    """Ignores SIGTERM and cancel, and sleeps for 30 s (POSIX)."""

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        on_progress(Progress(0.1, "Ignoring cancel and SIGTERM"))
        time.sleep(30)  # sleep: simulated work that hangs until stopped


SEARCH_INPUT = "search_input.json"
SEARCH_OUTPUT = "search_output.json"


def search_metrics(recipe: str, values: dict[str, float], replication: int) -> dict[str, float]:
    """The metrics ``SearchAdapter`` reports for one replication: ``till.wait.mean`` (the
    objective) and ``till.utilization`` (the constraint), chosen by the model's name.

    - ``bowl``: wait (tills - 4)² plus a little noise, utilization 1/tills, so with
      utilization >= 0.2 the feasible tills are 1 to 5 and the best is 4; with a second
      parameter ``staff``, wait adds (staff - 2)².
    - ``late``: utilization is 1 at replications 0 to 9 for tills 2 or more and 0 after, and
      the reverse for tills 1, so every candidate but tills 1 is feasible at a search stage
      of 10 replications (0 to 9) and infeasible confirmed at 30 (replications 10 to 39,
      #79: mean 0), while tills 1 is the reverse (mean 1); tills 6 stays feasible
      (utilization 1) when ``rescue`` is in the recipe. Wait is tills, so the larger tills
      look worse.
    - ``flat``: wait 10 + (r mod 3 - 1) x tills, utilization 1: every candidate has mean
      wait 10 over 30 replications, and two differ by a spread around 0.
    - ``nan``: wait NaN for tills 2, otherwise tills; utilization 1.
    - ``huge``: wait 0 before replication 12 and 1e308 from it, utilization 1: KN's
      rounds reach values whose sum is beyond a float (review of #367).
    - ``swap``: wait -tills before replication 20 and 10 x tills from it, utilization 1: on
      replications 10 to 19 (KN's first stage after a search stage of 10) tills 5 is best
      with no spread, while over 10 to 39 (the confirmation) the baseline, tills 1, is.
    - ``stale``: as ``nan`` from replication 10 on (after a search stage of 10), so tills 2
      has a defined search-stage mean and an undefined objective in KN's runs (#108).
    - ``mixed``: wait (rate - 1)² + (delay / 60 - 2)² + (tills - 2)², utilization 1.
    - ``pareto``: wait 10 / tills + (staff - 2)², utilization 1 / tills (#350): with
      objectives "minimize wait" and "maximize utilization" every tills is on the front, and
      only at staff 2. With ``late`` in the name, tills 3 waits 100 at utilization 0 from
      replication 10 on, so it is on the front at a search stage of 10 replications and
      dominated once confirmed.
    """
    tills = values.get("tills", 1.0)
    r = replication
    if recipe == "bowl":
        wait = (tills - 4) ** 2 + 0.01 * (r % 2) + (values.get("staff", 2.0) - 2) ** 2
        return {"till.wait.mean": wait, "till.utilization": 1 / tills}
    if recipe.startswith("late"):
        early = r < 10
        if tills == 1:
            utilization = 0.0 if early else 1.0
        elif tills == 6 and "rescue" in recipe:
            utilization = 1.0
        else:
            utilization = 1.0 if early else 0.0
        return {"till.wait.mean": tills, "till.utilization": utilization}
    if recipe == "flat":
        return {"till.wait.mean": 10 + (r % 3 - 1) * tills, "till.utilization": 1.0}
    if recipe == "huge":
        return {"till.wait.mean": 0.0 if r < 12 else 1e308, "till.utilization": 1.0}
    if recipe == "swap":
        return {"till.wait.mean": -tills if r < 20 else 10 * tills, "till.utilization": 1.0}
    if recipe == "stale":
        undefined = tills == 2 and r >= 10
        return {"till.wait.mean": math.nan if undefined else tills, "till.utilization": 1.0}
    if recipe == "nan":
        return {"till.wait.mean": math.nan if tills == 2 else tills, "till.utilization": 1.0}
    if recipe.startswith("pareto"):
        if "late" in recipe and tills == 3 and r >= 10:
            return {"till.wait.mean": 100.0, "till.utilization": 0.0}
        wait = 10 / tills + (values.get("staff", 2.0) - 2) ** 2
        return {"till.wait.mean": wait, "till.utilization": 1 / tills}
    if recipe == "mixed":
        wait = (values["rate"] - 1) ** 2 + (values["delay"] / 60 - 2) ** 2 + (tills - 2) ** 2
        return {"till.wait.mean": wait, "till.utilization": 1.0}
    raise ValueError(f"no recipe {recipe!r}")


class SearchAdapter(DummyAdapter):
    """A process adapter whose metrics are a function of the candidate's parameter values
    and the replication number (``search_metrics``, by the model's name), so that a search
    can be followed exactly. ``translate`` writes the experiment's replications and the
    values of every parameter in its one scenario; ``run`` writes the metrics; ``collect``
    returns the ``replications`` table and, for a recipe ending in ``drift``, a
    ``timeseries`` table whose ``till.queue_length`` doubles after warm-up."""

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        self.calls.append(("translate", os.getpid()))
        [experiment] = [item for item in model.experiments if item.id == experiment_id]
        [scenario] = experiment.scenarios
        values = {
            name: float(value.magnitude if isinstance(value, Quantity) else value)
            for name, value in {
                **{name: parameter.value for name, parameter in model.parameters.items()},
                **scenario.set,
            }.items()
        }
        document = {
            "recipe": model.meta.name,
            "replications": experiment.replications,
            "first_replication": experiment.first_replication,
            "warmup": experiment.warmup.magnitude,
            "values": values,
        }
        atomic_write(workdir / SEARCH_INPUT, json.dumps(document).encode("utf-8"))
        if self.on_translate is not None:
            self.on_translate()

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        document = json.loads((workdir / SEARCH_INPUT).read_text(encoding="utf-8"))
        recipe = document["recipe"].removesuffix(" drift")
        rows = []
        count, first = document["replications"], document["first_replication"]
        for done, replication in enumerate(range(first, first + count), start=1):
            for metric, value in search_metrics(recipe, document["values"], replication).items():
                rows.append([replication, metric, value])
            on_progress(Progress(done / count, f"Replication {done}"))
        atomic_write(workdir / SEARCH_OUTPUT, json.dumps(rows).encode("utf-8"))

    def collect(self, workdir: Path) -> Results:
        self.calls.append(("collect", os.getpid()))
        if self.on_collect is not None:
            self.on_collect()
        rows = json.loads((workdir / SEARCH_OUTPUT).read_text(encoding="utf-8"))
        table = pa.table(
            {
                "scenario": ["default"] * len(rows),
                "replication": [row[0] for row in rows],
                "metric": [row[1] for row in rows],
                "value": [float(row[2]) for row in rows],
                "unit": ["s" if row[1].endswith("wait.mean") else "1" for row in rows],
            }
        )
        tables = {"replications": table}
        document = json.loads((workdir / SEARCH_INPUT).read_text(encoding="utf-8"))
        if document["recipe"].endswith("drift"):
            count = document["replications"]
            times = [document["warmup"] + 60.0 * k for k in range(4)]
            tables["timeseries"] = pa.table(
                {
                    "scenario": ["default"] * 4 * count,
                    "replication": [rep for rep in range(count) for _ in times],
                    "metric": ["till.queue_length"] * 4 * count,
                    "time_s": times * count,
                    "value": [value + rep % 2 for rep in range(count) for value in (1, 1, 2, 2)],
                    "unit": ["1"] * 4 * count,
                }
            )
        return Results(tables=tables, warnings=[])


class SearchTranslateWaitingAdapter(TranslateWaitingAdapter, SearchAdapter):
    """Records each candidate's processes as ``PidAdapter`` and waits in its ``translate``."""


class SearchCollectWaitingAdapter(CollectWaitingAdapter, SearchAdapter):
    """The same, waiting in ``collect``."""


class SearchPidAdapter(PidAdapter, SearchAdapter):
    """Records the processes each candidate's ``translate`` and ``collect`` run in."""


class _NoTables(dict[str, pa.Table]):
    def get(self, *_: object) -> pa.Table:
        raise RuntimeError("search detail 77")


class SearchBreakingAdapter(SearchAdapter):
    """``collect`` returns tables that raise when the search itself reads them."""

    def collect(self, workdir: Path) -> Results:
        return Results(tables=_NoTables(), warnings=[])


class SearchCollectAbortingAdapter(SearchAdapter):
    """``collect`` ends its process at the second candidate, as a decoder's abort does."""

    def collect(self, workdir: Path) -> Results:
        if workdir.name == "search-001":
            os.abort()
        return super().collect(workdir)


class SearchCollectStubbornAdapter(SearchPidAdapter):
    """``collect`` ignores cancel and SIGTERM and, 30 s later, writes in its workdir."""

    def collect(self, workdir: Path) -> Results:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        self.began("collect", workdir)
        time.sleep(30)  # sleep: simulated work that hangs until stopped
        (workdir / "late").touch()
        return super().collect(workdir)


class SearchFailingAdapter(SearchAdapter):
    """``run`` raises at the third evaluation of a search (its folder ``search-002``)."""

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        if workdir.name == "search-002":
            raise RuntimeError("candidate detail 2024")
        super().run(workdir, on_progress, cancel, workers)


class SearchDiskFullAdapter(SearchAdapter):
    """The disk is full when a search's first evaluation is collected."""

    def collect(self, workdir: Path) -> Results:
        raise OSError(errno.ENOSPC, "No space left on device")


class SearchIssueAdapter(SearchAdapter):
    """``run`` stops at ``search-002`` with the model's own issue, E196."""

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        if workdir.name == "search-002":
            IssueAdapter().work(workdir, on_progress, cancel)
        super().run(workdir, on_progress, cancel, workers)


#: The processes ``SearchKeepingAdapter``'s replications ran in.
PROCESSES = "processes.json"


def process_of(workdir: Path, task: Task, cancelled: Cancelled) -> int:
    return os.getpid()


class SearchKeepingAdapter(KeepsWorkers, SearchAdapter):
    """Runs two pairs of each candidate in processes and records them in ``PROCESSES``."""

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        found: dict[Task, int] = {}
        tasks = [(0, 0), (0, 1)]
        with self.replication_workers(2, len(tasks), ()) as processes:
            processes.run(process_of, workdir, tasks, lambda: None, found.__setitem__, cancel)
        super().run(workdir, on_progress, cancel, workers)
        atomic_write(workdir / PROCESSES, json.dumps(sorted(set(found.values()))).encode())


class SearchSlowAdapter(SearchAdapter):
    """Waits until cancelled (at most 30 s) at the second evaluation of a search."""

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        if workdir.name == "search-001":
            deadline = time.monotonic() + 30
            while not cancel.is_set() and time.monotonic() < deadline:
                on_progress(Progress(0.5, "Working"))
                time.sleep(0.05)
            return
        super().run(workdir, on_progress, cancel, workers)


GROUP_RECORD = "group.json"

# A leader that exits on SIGTERM, with a child that ignores SIGTERM and writes its pid only
# once SIGTERM is ignored; the leader records both pids, then waits (#316).
_STUBBORN_CHILD = (
    "import os, signal, sys, time\n"
    "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "open(sys.argv[1], 'w').write(str(os.getpid()))\n"
    "time.sleep(60)  # sleep: simulated work that hangs until stopped\n"
)
_LEADER = (
    "import json, os, subprocess, sys, time\n"
    "ready = sys.argv[1] + '.child'\n"
    "subprocess.Popen([sys.executable, '-c', sys.argv[2], ready])\n"
    "deadline = time.monotonic() + 20\n"
    "while not os.path.exists(ready) or not open(ready).read():\n"
    "    assert time.monotonic() < deadline\n"
    "    time.sleep(0.02)\n"
    "child = int(open(ready).read())\n"
    "open(sys.argv[1] + '.tmp', 'w').write(json.dumps([os.getpid(), child]))\n"
    "os.replace(sys.argv[1] + '.tmp', sys.argv[1])\n"
    "time.sleep(60)  # sleep: simulated work that hangs until stopped\n"
)


class GroupLeavingAdapter(DummyAdapter):
    """Starts an engine program (a leader that exits on SIGTERM and its child that ignores
    it), records both pids in ``group.json``, and then, by ``ending``: returns at once
    (``done``), waits for cancel (``cancelled``) or hangs past a limit (``limit``)."""

    ending = "done"

    def work(
        self, workdir: Path, on_progress: Callable[[Progress], None], cancel: CancelToken
    ) -> None:
        record = workdir / GROUP_RECORD
        subprocess.Popen([sys.executable, "-c", _LEADER, str(record), _STUBBORN_CHILD])
        deadline = time.monotonic() + 20
        while not record.exists():
            assert time.monotonic() < deadline
            time.sleep(0.02)
        on_progress(Progress(0.1, "engine started"))
        if self.ending == "cancelled":
            while not cancel.is_set():
                assert time.monotonic() < deadline
                time.sleep(0.02)
        elif self.ending == "limit":
            time.sleep(30)  # sleep: simulated work that hangs until stopped
        else:
            super().work(workdir, on_progress, cancel)  # the outputs of a normal end


class GroupLeavingCancelledAdapter(GroupLeavingAdapter):
    ending = "cancelled"


class GroupLeavingLimitAdapter(GroupLeavingAdapter):
    ending = "limit"


#: The file ``SearchTermIgnoringAdapter`` writes in ``search-001`` once SIGTERM is ignored.
TERM_IGNORED = "term_ignored"


class SearchTermIgnoringAdapter(SearchAdapter):
    """At the second evaluation of a search (``search-001``), ignores SIGTERM and cancel,
    writes ``TERM_IGNORED``, and sleeps for 30 s (POSIX; #246)."""

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        if workdir.name == "search-001":
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            atomic_write(workdir / TERM_IGNORED, b"")
            time.sleep(30)  # sleep: simulated work that hangs until stopped
            return
        super().run(workdir, on_progress, cancel, workers)


#: What ``SearchGrowingAdapter`` takes and keeps.
GROWN_BYTES = 500 * 2**20


class SearchGrowingAdapter(SearchTermIgnoringAdapter):
    """Takes ``GROWN_BYTES`` and keeps them once ``search-001``, which reports nothing, runs:
    in a thread, since the candidate sleeps."""

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        super().translate(model, experiment_id, workdir)
        if workdir.name == "search-001":
            threading.Thread(target=self.grow, args=(workdir,), daemon=True).start()

    def grow(self, workdir: Path) -> None:
        deadline = time.monotonic() + 60
        while not (workdir / TERM_IGNORED).exists():
            assert time.monotonic() < deadline
            time.sleep(0.02)
        self.kept = b"x" * GROWN_BYTES
