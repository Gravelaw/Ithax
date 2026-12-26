"""The process adapter: the ``process`` domain on SimPy (spec 2).

Registered in ``pyproject.toml`` as entry point ``simpy`` in group ``ithax.engines``
(spec 1 "Engine contract"). Its ``capabilities()`` reports the model layer's ``process``
catalogue (``ithax.model.catalogue.PROCESS_TYPES``), which spec 1 "Validation" requires it
to equal, and SimPy's licence (MIT) and invocation (imported, ``in-process``; spec 1
"Engine licence rule").

``translate`` writes ``workdir/input.json`` (``ithax.engines.process.translate``); ``run``
runs every scenario and replication from it (``ithax.engines.process.runner``) and writes
``workdir/output/replications.parquet`` and ``workdir/output/timeseries.parquet``, each
replication as it finishes, in place once all have; ``collect`` gives both tables, each read
when it is asked for (``RunTables``). A cancelled ``run`` leaves neither there, and what had
finished in ``FINISHED_FOLDER``, for ``collect_finished`` (#813).
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from functools import partial
from importlib import metadata
from pathlib import Path

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results
from ithax.engines.pool import KeepsWorkers
from ithax.engines.process.translate import read_input, write_input
from ithax.engines.run_tables import RunTables
from ithax.files import remove_tree
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.issues import Issue
from ithax.model.model import Model

__all__ = ["FINISHED_FOLDER", "REPLICATIONS_FILE", "TIMESERIES_FILE", "ProcessAdapter"]

#: Where ``run`` writes the ``replications`` table, relative to ``workdir``.
REPLICATIONS_FILE = Path("output") / "replications.parquet"
#: Where ``run`` writes the ``timeseries`` table, relative to ``workdir``.
TIMESERIES_FILE = Path("output") / "timeseries.parquet"
#: Where a cancelled ``run`` leaves both tables of the replications that had finished.
FINISHED_FOLDER = Path("output") / "finished"


class ProcessAdapter(KeepsWorkers):
    """The SimPy adapter for the ``process`` domain."""

    name: str = "simpy"
    # The engine's own version, which decides the results a repeat must reproduce; the
    # product's is the manifest's ``product_version`` (#78, spec 1 "Engine contract").
    version: str = metadata.version("simpy")

    def capabilities(self) -> Capabilities:
        """The ``process`` domain, the twelve types of the model layer's catalogue, no
        special hardware, parallel replications, MIT, imported into the process."""
        return Capabilities(
            domains=("process",),
            component_types=PROCESS_TYPES,
            hardware=(),
            parallel_modes=("replications",),
            licence="MIT",
            invocation="in-process",
            distribution="simpy",
            fidelities=("standard", "sketch"),
        )

    def validate(self, model: Model) -> list[Issue]:
        """Checks beyond the common ones (codes E300 to E399): none so far."""
        return []

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        """Writes the engine input of experiment ``experiment_id`` to
        ``workdir/input.json``; no experiment id (``None``) raises ``ValueError``."""
        if experiment_id is None:
            raise ValueError("a process model runs one of its experiments; none was given")
        write_input(model, experiment_id, workdir)

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        """Runs every scenario and replication with up to ``workers`` processes and writes
        the ``replications`` and ``timeseries`` tables; when ``cancel`` is set, those of the
        replications that had finished, in ``FINISHED_FOLDER``."""
        # The engine is imported where it runs, not with the adapter at every service start (#658).
        from ithax.engines.process.runner import run_all
        from ithax.engines.process.writer import RunWriter

        engine_input = read_input(workdir)
        replications, timeseries = workdir / REPLICATIONS_FILE, workdir / TIMESERIES_FILE
        remove_tree(workdir / FINISHED_FOLDER)
        processes = partial(self.replication_workers, workers, modules=(run_all.__module__,))
        with RunWriter(engine_input, replications, timeseries) as writer:
            if run_all(workdir, engine_input, writer.keep, on_progress, cancel, workers, processes):
                writer.finish()
            elif writer.kept > 0:
                writer.finish(workdir / FINISHED_FOLDER)

    def collect(self, workdir: Path) -> Results:
        """The ``replications`` and ``timeseries`` tables ``run`` wrote;
        ``FileNotFoundError`` when ``run`` did not finish."""
        return self._results(workdir / REPLICATIONS_FILE.parent)

    def collect_finished(self, workdir: Path) -> Results | None:
        """The tables of the replications that had finished when ``cancel`` was set: all of
        them when it came after the last."""
        for folder in (workdir / REPLICATIONS_FILE.parent, workdir / FINISHED_FOLDER):
            with contextlib.suppress(FileNotFoundError):
                return self._results(folder)
        return None

    def _results(self, folder: Path) -> Results:
        from ithax.engines.process.writer import REPLICATIONS_SCHEMA, TIMESERIES_SCHEMA

        tables = RunTables(
            replications=(folder / REPLICATIONS_FILE.name, REPLICATIONS_SCHEMA),
            timeseries=(folder / TIMESERIES_FILE.name, TIMESERIES_SCHEMA),
        )
        return Results(tables=tables, warnings=[])
