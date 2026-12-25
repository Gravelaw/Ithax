"""The process adapter: the ``process`` domain on SimPy (spec 2).

Registered in ``pyproject.toml`` as entry point ``simpy`` in group ``ithax.engines``
(spec 1 "Engine contract"). Its ``capabilities()`` reports the model layer's ``process``
catalogue (``ithax.model.catalogue.PROCESS_TYPES``), which spec 1 "Validation" requires it
to equal, and SimPy's licence (MIT) and invocation (imported, ``in-process``; spec 1
"Engine licence rule").

``translate`` writes ``workdir/input.json`` (``ithax.engines.process.translate``); ``run``
runs every scenario and replication from it (``ithax.engines.process.runner``) and writes
``workdir/output/replications.parquet`` and ``workdir/output/timeseries.parquet`` once all
have finished, nothing when cancelled; ``collect`` reads both tables into ``Results``.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib import metadata
from pathlib import Path

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results
from ithax.engines.process.translate import read_input, write_input
from ithax.engines.run_tables import read_run_table
from ithax.files import remove
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.issues import Issue
from ithax.model.model import Model

__all__ = ["REPLICATIONS_FILE", "TIMESERIES_FILE", "ProcessAdapter"]

#: Where ``run`` writes the ``replications`` table, relative to ``workdir``.
REPLICATIONS_FILE = Path("output") / "replications.parquet"
#: Where ``run`` writes the ``timeseries`` table, relative to ``workdir``.
TIMESERIES_FILE = Path("output") / "timeseries.parquet"


class ProcessAdapter:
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
        """Runs every scenario and replication with up to ``workers`` processes, then
        writes the ``replications`` and ``timeseries`` tables; writes nothing when
        ``cancel`` is set."""
        # The engine is imported where it runs, not with the adapter at every service start (#658).
        from ithax.engines.process import runner

        engine_input = read_input(workdir)
        for output in (REPLICATIONS_FILE, TIMESERIES_FILE):
            remove(workdir / output)
        done = runner.run_all(workdir, engine_input, on_progress, cancel, workers)
        if done is not None:
            timeseries = runner.timeseries_table(engine_input, done)
            runner.write_table(timeseries, workdir / TIMESERIES_FILE)
            replications = runner.replications_table(engine_input, done)
            runner.write_table(replications, workdir / REPLICATIONS_FILE)

    def collect(self, workdir: Path) -> Results:
        """The ``replications`` and ``timeseries`` tables ``run`` wrote;
        ``FileNotFoundError`` when ``run`` did not finish."""
        from ithax.engines.process.runner import REPLICATIONS_SCHEMA, TIMESERIES_SCHEMA

        replications = read_run_table(workdir / REPLICATIONS_FILE, REPLICATIONS_SCHEMA)
        timeseries = read_run_table(workdir / TIMESERIES_FILE, TIMESERIES_SCHEMA)
        return Results(tables={"replications": replications, "timeseries": timeseries}, warnings=[])
