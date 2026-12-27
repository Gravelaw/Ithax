"""The engine adapter interface (spec 1 "Engine contract" and "Engine adapter interface").

Every engine is driven through one adapter class that implements ``EngineAdapter``; the
core finds adapters as plugins (``ithax.engines.registry``). The values that cross the
interface are defined here:

- ``Capabilities``: what an adapter runs and how (spec 1 "Engine adapter interface"): its
  domains, its component types with their settings and ports, its hardware needs, its
  parallel modes, the engine's licence identifier and how the engine is invoked (spec 1
  "Engine licence rule");
- ``Progress``: ``fraction`` from 0 to 1, a ``message``, and optionally the ``metrics`` of a
  replication that finished (``FinishedReplication``);
- ``Results``: the tables an adapter collects, its warnings, and the ``solution``
  of a model solved once (spec 1 "Division of labour").

``CancelToken`` is supplied by the run target, never by the adapter: a
``multiprocessing.Event`` on the local target.

``RunIssue`` is what an adapter raises from ``run`` when the model itself makes the run
impossible, such as items circling blocks that take no time (E196, #74): it carries a
spec 1 issue, which the run fails with instead of E190 (spec 1 "Engine adapter
interface").

A component type is described by the model layer's ``BlockType`` (settings and ports),
the same description the ``process`` catalogue uses, so that an adapter's
``capabilities()`` can be compared with that catalogue (spec 1 "Validation").
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, Protocol, TypeAlias, get_args, runtime_checkable

import pyarrow as pa

from ithax.model.catalogue import BlockType
from ithax.model.issues import Issue
from ithax.model.model import Model

__all__ = [
    "INVOCATIONS",
    "PARALLEL_MODES",
    "CancelToken",
    "Capabilities",
    "EngineAdapter",
    "FewerAtOnce",
    "Invocation",
    "ParallelMode",
    "Progress",
    "Results",
    "RunIssue",
    "Table",
]


class RunIssue(Exception):
    """A run that the model itself stops, with the spec 1 ``issue`` it fails with (#74).
    Picklable, so it crosses from a replication's worker process to the run target."""

    def __init__(self, issue: Issue) -> None:
        super().__init__(issue)
        self.issue = issue

    def __str__(self) -> str:
        return f"{self.issue.code}: {self.issue.message}"


# Spec 1 "Division of labour": a pyarrow Arrow table.
Table: TypeAlias = pa.Table

# Spec 1 "Division of labour": ``Capabilities.parallel_modes`` is drawn from these.
ParallelMode = Literal["replications", "threads", "processes", "gpu"]
PARALLEL_MODES: tuple[ParallelMode, ...] = get_args(ParallelMode)

# Spec 1 "Engine licence rule": the engine runs as a separate process through its own
# files, or is imported into the service process.
Invocation = Literal["process", "in-process"]
INVOCATIONS: tuple[Invocation, ...] = get_args(Invocation)


@runtime_checkable
class CancelToken(Protocol):
    """Set when the run is to stop; ``run`` checks it at least once a second."""

    def is_set(self) -> bool: ...


@dataclass(frozen=True)
class Capabilities:
    """What an adapter declares about its engine (spec 1 "Engine adapter interface").

    ``domains`` are the ``domain`` values it runs. ``component_types`` maps each component
    type it runs to that type's settings and ports. ``hardware`` names what the engine needs
    beyond a CPU and memory, such as ``gpu``; empty for none. ``parallel_modes`` is drawn
    from ``PARALLEL_MODES``. ``licence`` is the engine's SPDX licence identifier, and
    ``invocation`` is ``process`` or ``in-process`` (spec 1 "Engine licence rule").
    ``distribution`` names the installed Python distribution that provides the engine, whose
    authors the licences page names (#89); empty when the engine is not one.

    ``component_types`` is kept as a read-only copy. A field of another kind, a word outside
    its list, or an empty licence, raises ``ValueError``: the adapter is wrong, not the user's
    model.
    """

    domains: tuple[str, ...]
    component_types: Mapping[str, BlockType]
    hardware: tuple[str, ...]
    parallel_modes: tuple[ParallelMode, ...]
    licence: str
    invocation: Invocation
    distribution: str = ""
    #: The ``run.fidelity`` values it runs (spec 2 "Fidelity for process models", #253).
    fidelities: tuple[str, ...] = ("standard",)

    def __post_init__(self) -> None:
        self._read_kinds()
        unknown = [mode for mode in self.parallel_modes if mode not in PARALLEL_MODES]
        if unknown:
            raise ValueError(
                f"parallel mode {unknown[0]!r} is not one of {', '.join(PARALLEL_MODES)}"
            )
        if self.invocation not in INVOCATIONS:
            raise ValueError(
                f"invocation {self.invocation!r} is not one of {', '.join(INVOCATIONS)}"
            )
        if not self.licence:
            raise ValueError("an engine's capabilities need its licence identifier")
        object.__setattr__(self, "component_types", MappingProxyType(dict(self.component_types)))

    def _read_kinds(self) -> None:
        """An extension is not type checked: ``("process")`` is one text, which reads as the
        domains "p", "r", "o" and so on (#816). A list is taken as a tuple."""
        for name in ("domains", "hardware", "parallel_modes", "fidelities"):
            given: object = getattr(self, name)
            if not (
                isinstance(given, tuple | list) and all(isinstance(item, str) for item in given)
            ):
                raise ValueError(f"an engine's {name} are a tuple of texts, not {given!r}")
            object.__setattr__(self, name, tuple(given))
        for name in ("licence", "distribution"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"an engine's {name} is a text, not {getattr(self, name)!r}")


@dataclass(frozen=True)
class FinishedReplication:
    """The ``replications`` rows of one finished replication of ``scenario``: each metric's name,
    its value (NaN where not defined) and its unit."""

    scenario: str
    rows: Sequence[tuple[str, float, str]]


@dataclass(frozen=True)
class Progress:
    """A progress report from ``run``: ``fraction`` from 0 to 1, a ``message`` such as
    "Scenario 1 of 2, replication 12 of 30", and, with the report of a replication that
    finished, its ``metrics``, from which the runs layer shows key numbers so far (#116).

    ``run`` reports 0 when an experiment's first replication starts and 1 when the last one
    ends, so that the run's start is timed apart from its replications (#739).

    A ``fraction`` outside 0 to 1, or not a number, raises ``ValueError``.
    """

    fraction: float
    message: str
    metrics: FinishedReplication | None = None

    def __post_init__(self) -> None:
        if not 0 <= self.fraction <= 1 or math.isnan(self.fraction):
            raise ValueError(f"progress fraction {self.fraction!r} is not from 0 to 1")


@dataclass(frozen=True)
class Results:
    """What ``collect`` returns (spec 1 "Division of labour").

    ``tables`` are named as spec 1 "Run folder and results" names them (``replications``,
    ``timeseries``), in memory or read when asked for (``run_tables.RunTables``); ``warnings``
    are issue objects; ``solution`` is set for a model solved once: an
    optimization's in the ``summary.json`` layout of spec 2 "Optimization model layout", and
    another domain's as its spec says.
    """

    tables: Mapping[str, Table]
    warnings: list[Issue]
    solution: dict[str, Any] | None = None
    #: How the engine integrated, for the label after the fidelity (spec 5 "The method in
    #: the label", #234 item 5): "Euler, step 1/64 d". ``None`` says nothing.
    method: str | None = None
    #: By scenario, each stock that fell below zero without being marked as allowed to, and
    #: the time of the first step at which it was, in seconds (spec 5 "System dynamics", #818).
    below_zero: Mapping[str, Mapping[str, float]] = field(default_factory=dict)


@runtime_checkable
class KeepsFinished(Protocol):
    """What an adapter adds whose ``run`` keeps the replications that had finished when
    ``cancel`` was set (spec 1 "Cancel"; #813)."""

    def collect_finished(self, workdir: Path) -> Results | None:
        """Those replications, in the tables of ``collect``; ``None`` when there is none."""
        ...


@runtime_checkable
class FewerAtOnce(Protocol):
    """What an adapter adds that may run fewer replications at once than its workers (#821)."""

    def at_most(self, model: Model) -> int:
        """The most replications of ``model`` that ``run`` runs at once, however many workers."""
        ...


@runtime_checkable
class EngineAdapter(Protocol):
    """One engine's adapter (spec 1 "Engine contract").

    ``name`` is the adapter name that ``run.engine`` refers to, equal to its entry-point
    name; ``version`` is the adapter's version. ``translate`` is given the id of the
    experiment to run for a model that has experiments and ``None`` for one solved once,
    which has no experiments (AKS-108).
    """

    name: str
    version: str

    def capabilities(self) -> Capabilities: ...
    def validate(self, model: Model) -> list[Issue]: ...
    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None: ...
    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None: ...
    def collect(self, workdir: Path) -> Results: ...
