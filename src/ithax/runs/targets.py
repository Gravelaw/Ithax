"""The ``local`` run target (spec 1 "Run targets" and "Run folder and results"; AKS-103).

``LocalTarget(runs_root).create(model_file, experiment_id)`` checks a run and, when nothing
refuses it, creates ``runs_root/<run_id>/`` in state ``queued`` (an ``optimization`` model
has no experiments and is created with ``experiment_id`` ``None``; AKS-108); ``LocalRun.execute()``
then runs it to a final state, and ``LocalRun.cancel()`` (from any thread) cancels it.

Before a run exists: the file is loaded; a ``run.target`` other than ``local`` is E172;
the adapter is chosen (E102); the adapter's ``validate`` and the fidelity check (E173)
run. Any error raises ``RunRefused`` with the issues, and nothing is created.

The run folder: ``model.json`` (the file's bytes, unchanged), ``manifest.json``
(``ithax.runs.manifest``), ``log.txt``, ``engine/`` (the adapter's ``workdir``), and when
done ``summary.json`` and ``tables/``. ``worker.lock`` is held while the run is unfinished
(``ithax.runs.lock``), so that ``recover_interrupted`` can apply E191 after a restart.

Where each method runs: ``validate`` in the process that calls ``create`` and ``execute``;
``translate``, ``run`` and ``collect`` in one worker process started with ``spawn``
(``ithax.runs.run_child``; #565), whose token is a ``multiprocessing.Event``; its results are
moved into place here. A remote run has a driver, a child process that does all but ``run``
(``ithax.runs.drive_child``) and asks this process for each ``run`` on the host. While a
worker runs, this process reads its reports, writes progress to the manifest at most once
a second, and enforces the limits (``ithax.runs.limits``): E192 sets the token, gives the
worker ``limit_grace_s`` to stop and then terminates it. A cancelled worker that has not
stopped after ``cancel_grace_s`` is terminated too. Either way a worker that is keeping the
replications that had finished is given ``saving_grace_s`` more, and what it kept is put in
place as the run's partial results (#813). An exception from ``translate``,
``run`` or ``collect``, or a worker that ends without reporting, is E190, with the details
in ``log.txt``.

A search experiment (spec 2 "Simulation-based optimization"; AKS-109) runs the same way once
per candidate evaluation, each in its own subfolder of ``engine/`` (``search-<n>``,
``confirm-<n>``; ``ithax.runs.search``), all in the run's one worker, which keeps the processes
its replications run in (#821), and with one time limit for the whole run.
The run folder's ``summary.json`` and ``tables/`` are the best candidate's
confirmation with the ``search`` object, and the manifest names the search method and the
Optuna version in ``optimizer``.

For the service (AKS-112): ``on_state`` is told of every state change after the manifest is
written, or could not be (``is_written``), and ``on_progress`` of every progress report with its
message; ``create`` takes a
``target`` that overrides the file's ``run.target`` and is recorded in the manifest;
``cancel`` says whether it was accepted; ``interrupt`` stops a run as a cancel does but ends
it ``failed`` with E191, for a service that stops while the run is unfinished.

``empirical`` ``data`` (AKS-113): ``LocalTarget`` takes the project's column index
(``data``). ``create`` loads the file against it and, once every other check has passed,
reads each ``data`` reference's column from the bytes of its file (``ithax.runs.snapshots``:
E162 when the file is missing or changed since its import, and nothing is created); the run
writes the columns to ``data/<component id>.<setting>.parquet``, records each reference in
the manifest's ``data_files``, and gives the adapter the model with the columns' values.
"""

from __future__ import annotations

import contextlib
import logging
import multiprocessing
import os
import signal
import socket
import sys
import threading
import time
import traceback
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from multiprocessing.connection import Connection
from multiprocessing.context import SpawnContext
from multiprocessing.process import BaseProcess
from multiprocessing.synchronize import Event as ProcessEvent
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from ithax.engines.adapter import EngineAdapter, FewerAtOnce
from ithax.engines.registry import installed_engines, select_adapter
from ithax.files import remove, remove_tree
from ithax.model.data import EMPTY_DATA_INDEX, DataIndex
from ithax.model.domain import domains
from ithax.model.issues import Issue, pointer
from ithax.model.loading import SeedSource, load_text
from ithax.model.model import Model
from ithax.model.units import in_unit
from ithax.runs.cancel import RunCancel
from ithax.runs.channel import ChildLink
from ithax.runs.column_reads import ColumnReads
from ithax.runs.disk import abandon, issue_of, no_room, refusal
from ithax.runs.drive_child import DONE, STOPPED, Relay, drive_main, search_main
from ithax.runs.fidelity import sketched
from ithax.runs.groups import adopt_group, end_group
from ithax.runs.ids import new_run_id
from ithax.runs.limits import Limits, descendant_ids, limit_exceeded, process_tree_memory
from ithax.runs.live import Candidate, Live, LiveNumbers, Replication
from ithax.runs.lock import LOCK_FILE, RunLock, is_held, take_lock
from ithax.runs.manager import check_experiment
from ithax.runs.manifest import (
    ManifestWriter,
    new_manifest,
    read_run_manifest,
    result_record,
    utc_text,
    write_manifest,
)
from ithax.runs.reports import Report, UnreadableReport
from ithax.runs.run_child import (
    HELD_PARTIAL,
    RunTask,
    discard_leftovers,
    discard_results,
    place_results,
    run_main,
)
from ithax.runs.run_log import RunLog
from ithax.runs.search import optimizer_record, search_method
from ithax.runs.snapshots import ColumnSnapshot, read_columns, with_columns, write_snapshots
from ithax.runs.states import FINAL_STATES, JobState, check_move
from ithax.runs.tables import SUMMARY_FILE, TABLES_FOLDER
from ithax.runs.worker import interrupts_held
from ithax.strict_json import read_json_object_file

if TYPE_CHECKING:
    from ithax.runs.remote import RemoteTarget

__all__ = [
    "CANCEL_GRACE_S",
    "KILL_GRACE_S",
    "LIMIT_GRACE_S",
    "MODEL_FILE",
    "SAVING_GRACE_S",
    "LiveHook",
    "LocalRun",
    "LocalRunArguments",
    "LocalTarget",
    "Prepared",
    "ProgressHook",
    "RunRefused",
    "StateHook",
    "describe_bytes",
    "describe_seconds",
    "engine_error",
    "limit_issue",
    "making",
    "now",
    "recover_interrupted",
]

MODEL_FILE = "model.json"
ENGINE_FOLDER = "engine"

_log = logging.getLogger(__name__)

#: How long a cancelled worker may take to stop before it is terminated.
CANCEL_GRACE_S = 5.0
#: How long a worker over a limit may take to stop before it is terminated.
LIMIT_GRACE_S = 2.0
#: How much longer a stopped worker is given while it keeps the replications that had finished
#: (#813): after a cancel or the time limit, never over the memory limit.
SAVING_GRACE_S = 30.0
#: How long a terminated worker may take to end before it is killed (``terminate`` is
#: SIGTERM on POSIX, which a worker can ignore; ``kill`` is SIGKILL).
KILL_GRACE_S = 2.0
#: How often this process looks at the worker, its reports and the time limit.
POLL_S = 0.1
#: How often the worker's memory is read.
MEMORY_POLL_S = 1.0
#: The signal that ends a forcibly stopped worker's own processes (SIGKILL where it
#: exists; Windows has none, and has no /proc to find them either).
_KILL = getattr(signal, "SIGKILL", signal.SIGTERM)


#: Told of every state change of a run, after its manifest is written (AKS-112).
StateHook = Callable[["LocalRun", JobState], None]
#: Told of every progress report of a run: its fraction and message (AKS-112).
ProgressHook = Callable[["LocalRun", float, str], None]
#: Told of a run's key numbers so far and of a search's candidates, as events (#116).
LiveHook = Callable[["LocalRun", Mapping[str, Any]], None]
#: What a child of the service is called in ``log.txt``.
Role = Literal["worker", "driver"]
#: What a worker runs, given its cancel event and its end of the pipe: a function a
#: spawned process can import, and its arguments.
WorkerBody = Callable[[ProcessEvent, Connection], tuple[Callable[..., None], tuple[Any, ...]]]
#: What a ``LocalRun`` is created from: its target, the model file's bytes, the model, the
#: experiment, the adapter, the warnings, the ``data`` columns and, for a chain's member, the
#: values the members before it passed (spec 5 "Combining engines"; #444).
LocalRunArguments = tuple[
    "LocalTarget",
    bytes,
    Model,
    str | None,
    EngineAdapter,
    tuple[Issue, ...],
    tuple[ColumnSnapshot, ...],
    Sequence[Mapping[str, Any]] | None,
]


@dataclass(frozen=True)
class Prepared:
    """A run ``LocalTarget.prepare`` checked and ``start`` creates: its arguments, the remote
    target when it is ``remote``, and whether the request chose the target."""

    local: LocalRunArguments
    remote: RemoteTarget | None
    requested: bool


def now() -> datetime:
    """The current time in UTC."""
    return datetime.now(UTC)


class RunRefused(Exception):
    """A run refused before it was created; ``issues`` say why (spec 1 issue objects)."""

    def __init__(self, issues: tuple[Issue, ...]) -> None:
        self.issues = issues
        codes = ", ".join(issue.code for issue in issues)
        super().__init__(f"the run was refused: {codes}")


@contextlib.contextmanager
def making(runs_root: Path) -> Iterator[None]:
    """Where a run is made in ``runs_root``: ``RunRefused`` (E560, E186) when its disk has no
    room for one or its folder cannot be written (#812)."""
    full = no_room(runs_root)
    if full is not None:
        raise RunRefused((full,))
    try:
        yield
    except OSError as error:
        raise RunRefused((refusal(runs_root, error),)) from error


def describe_seconds(seconds: float) -> str:
    """A time limit in words: whole minutes as "10 min", otherwise seconds."""
    minutes = in_unit(seconds, "min")
    if minutes is not None and minutes >= 1 and minutes.is_integer():
        return f"{int(minutes)} min"
    return f"{seconds:g} s"


def describe_bytes(size: int) -> str:
    """A memory limit in binary units: "8 GiB", "1.5 GiB", "5 MiB", "1 B"."""
    for unit, scale in (("GiB", 2**30), ("MiB", 2**20), ("KiB", 2**10)):
        if size >= scale:
            return f"{size / scale:.3g} {unit}"
    return f"{size} B"


def _target_issue(target: object, *, requested: bool = False) -> Issue | None:
    """E172 for a run target this build cannot run (spec 1 "Run targets"): the file's
    ``run.target``, or with ``requested`` the ``target`` of the request (AKS-112)."""
    if target == "local":
        return None
    shown = f"'{target}'" if isinstance(target, str) else str(target)
    if target == "remote":  # no remote host is configured (M22, #434)
        return Issue(
            code="E172",
            component=None,
            path="/target" if requested else pointer("run", "target"),
            message="The run target 'remote' is not configured: no remote host is set.",
            hint="Set the remote host ('remote' in the settings) and restart the engine "
            "service, which reads it when it starts; or run on 'local'.",
        )
    if requested:
        return Issue(
            code="E172",
            component=None,
            path="/target",
            message=f"The run target {shown} named in the request is not available on this build.",
            hint="Send 'target' as 'local', or leave it out.",
        )
    return Issue(
        code="E172",
        component=None,
        path=pointer("run", "target"),
        message=f"The run target {shown} is not available on this build.",
        hint="Set 'target' in 'run' to 'local'.",
    )


def engine_error(engine: str) -> Issue:
    return Issue(
        code="E190",
        component=None,
        path="",
        message=f"The engine '{engine}' stopped with an error, so the run failed.",
        hint="The details are in log.txt in the run folder; check the model, then run again.",
    )


def _interrupted() -> Issue:
    return Issue(
        code="E191",
        component=None,
        path="",
        message="The run was interrupted by a service restart.",
        hint="Run it again.",
    )


def limit_issue(which: str, limits: Limits) -> Issue:
    if which == "time":
        limit = describe_seconds(limits.time_s)
        message = f"The run exceeded its time limit of {limit}."
        hint = "Shorten the run (fewer replications or a shorter length) or raise the time "
    else:
        assert limits.memory_bytes is not None  # only an enforced limit is exceeded
        limit = describe_bytes(limits.memory_bytes)
        message = f"The run exceeded its memory limit of {limit}."
        hint = "Make the run smaller (fewer workers or a shorter length) or raise the memory "
    return Issue(
        code="E192", component=None, path="", message=message, hint=hint + "limit in Settings."
    )


class LocalTarget:
    """Creates runs in ``runs_root`` on this machine.

    ``workers`` is passed to the adapter's ``run`` (spec 3: the cores of the active tier).
    ``client`` (``ui``, ``mcp`` or ``script``) and ``project_id`` go into the manifest; the
    service sets them from M6. ``adapters`` defaults to the installed adapters.
    ``on_state``, ``on_progress`` and ``on_live`` are told of each run's state changes, progress
    reports (AKS-112) and live numbers (``ithax.runs.live``); they are called while the run's
    lock is held, so they must be quick and must not call back into the run. ``data`` is the column
    index of the project's ``data/`` folder (AKS-113; default: nothing imported, so every ``data``
    reference is E162). ``reads``, for a caller that creates runs in a hold, holds the data columns
    read for this run: one not there is ``ColumnsUnread``, raised by every method that checks a run
    before anything is created, for the caller to have read outside the hold (#655).
    """

    def __init__(
        self,
        runs_root: Path,
        *,
        workers: int = 1,
        limits: Limits | None = None,
        client: str = "script",
        project_id: str | None = None,
        adapters: Mapping[str, EngineAdapter] | None = None,
        cancel_grace_s: float = CANCEL_GRACE_S,
        limit_grace_s: float = LIMIT_GRACE_S,
        saving_grace_s: float = SAVING_GRACE_S,
        kill_grace_s: float = KILL_GRACE_S,
        on_state: StateHook | None = None,
        on_progress: ProgressHook | None = None,
        on_live: LiveHook | None = None,
        data: DataIndex = EMPTY_DATA_INDEX,
        remote: RemoteTarget | None = None,
        reads: ColumnReads | None = None,
    ) -> None:
        self.runs_root = runs_root
        self.reads = reads
        self.remote = remote
        self.data = data
        self.workers = workers
        self.limits = Limits() if limits is None else limits
        self.client = client
        self.project_id = project_id
        self.adapters = adapters
        self.cancel_grace_s = cancel_grace_s
        self.limit_grace_s = limit_grace_s
        self.saving_grace_s = saving_grace_s
        self.kill_grace_s = kill_grace_s
        self.on_state = on_state
        self.on_progress = on_progress
        self.on_live = on_live

    def remote_adapter(
        self, model_file: bytes, experiment_id: str | None = None, target: str | None = None
    ) -> EngineAdapter | None:
        """The adapter whose runs a run of ``model_file`` would check the remote host for,
        after every check ``create`` makes before the host's, so a caller can check the host
        before it takes any hold and only for a run nothing else refuses (reviews of #493):
        ``None`` when the run is not ``remote``, no remote host is set, or another check
        refuses it (``create`` then refuses it the same way, without reaching the host)."""
        if self.remote is None:
            return None
        engines = installed_engines(self.adapters)
        model = load_text(model_file, data=self.data, engines=engines).model
        if model is None or (model.run.target if target is None else target) != "remote":
            return None  # a local run's columns are read once, by create (review of #493)
        try:
            local, remote = self._checked(model_file, experiment_id, target, None, None)
        except (RunRefused, ValueError):  # ExperimentChoiceError is a ValueError
            return None
        return None if remote is None else local[4]

    def result_record(self, model_file: bytes, experiment_id: str | None) -> dict[str, Any] | None:
        """``manifest.result_record`` of the manifest ``create`` would write for a run of
        ``model_file``, without creating it, or ``None`` when ``create`` would refuse it: a
        chain reuses a finished run only when this and its record agree (review of #519)."""
        try:
            local, _ = self._checked(model_file, experiment_id, None, None, None)
        except (RunRefused, ValueError):  # ExperimentChoiceError is a ValueError
            return None
        _, _, model, _, adapter, _, columns, _ = local
        manifest = new_manifest(
            run_id="",
            project_id=None,
            experiment_id=experiment_id,
            scenario_ids=[],
            created=now(),
            host="",
            client="",
            seed=None,
            **_result_fields(model, experiment_id, adapter, columns),
        )
        return result_record(manifest)

    def create(
        self,
        model_file: bytes,
        experiment_id: str | None = None,
        *,
        target: str | None = None,
        seed_source: SeedSource | None = None,
        chain_inputs: Sequence[Mapping[str, Any]] | None = None,
    ) -> LocalRun:
        """Checks a run of experiment ``experiment_id`` of the model file ``model_file``
        (``None`` for an optimization model, which has no experiments) and creates it,
        ``queued``.

        Raises ``RunRefused`` when any check finds an error (nothing is created) and
        ``ExperimentChoiceError`` (a ``ValueError``) for an experiment the model does not
        have, an experiment id for an optimization model or none for a process model.
        ``target``, when given, replaces the file's ``run.target`` (spec 3 ``POST .../runs``;
        E172 at ``/target`` unless it is ``local``). ``seed_source`` gives the seed of an
        experiment the file leaves without one.
        """
        return self.start(
            self.prepare(
                model_file,
                experiment_id,
                target=target,
                seed_source=seed_source,
                chain_inputs=chain_inputs,
            )
        )

    def prepare(
        self,
        model_file: bytes,
        experiment_id: str | None = None,
        *,
        target: str | None = None,
        seed_source: SeedSource | None = None,
        chain_inputs: Sequence[Mapping[str, Any]] | None = None,
    ) -> Prepared:
        """The first part of ``create``: every check but the remote host's, with the
        ``data`` columns read, so a caller can do it in the project's hold and leave the
        host's check, which reaches another machine, to ``start`` outside it (review of
        #525). Raises as ``create`` does."""
        local, remote = self._checked(model_file, experiment_id, target, seed_source, chain_inputs)
        return Prepared(local, remote, requested=target is not None)

    def start(self, prepared: Prepared) -> LocalRun:
        """The rest of ``create``: the remote host's check, then the run, ``queued``. E560 or
        E186 when its folder cannot be made, and nothing of it stays."""
        if prepared.remote is None:
            with making(self.runs_root):
                return LocalRun(*prepared.local)
        # Last: it reaches another machine.
        unusable, workers = prepared.remote.check(prepared.local[4], requested=prepared.requested)
        if unusable is not None:
            raise RunRefused((unusable,))
        with making(self.runs_root):
            return prepared.remote.new_run(workers, local=prepared.local)

    def _checked(
        self,
        model_file: bytes,
        experiment_id: str | None,
        target: str | None,
        seed_source: SeedSource | None,
        chain_inputs: Sequence[Mapping[str, Any]] | None,
    ) -> tuple[LocalRunArguments, RemoteTarget | None]:
        """Every check of ``create`` but the remote host's: the run's arguments, and the
        remote target when the run is ``remote``. Raises as ``create`` does."""
        engines = installed_engines(self.adapters)
        loaded = load_text(model_file, seed_source=seed_source, data=self.data, engines=engines)
        if loaded.model is None:
            raise RunRefused(loaded.issues)
        model = loaded.model
        if model.chain is not None:
            raise RunRefused((CHAIN_NOT_RUN,))
        chosen = model.run.target if target is None else target
        remote = self.remote if chosen == "remote" else None
        target_issue = None if remote else _target_issue(chosen, requested=target is not None)
        if target_issue is not None:
            raise RunRefused((target_issue,))
        selection = select_adapter(model.domain, model.run.engine, self.adapters)
        # Loading checked run.engine against the same engines (E102), so the choice holds.
        adapter = selection.adapter
        assert adapter is not None and not selection.issues
        checked = check_experiment(adapter, model, experiment_id)
        if any(issue.severity == "error" for issue in checked):
            raise RunRefused(checked)
        warnings = (*loaded.warnings, *checked)
        columns, refused = read_columns(model, self.data, self.reads)
        if refused:
            raise RunRefused(refused)
        arguments = (
            self,
            model_file,
            model,
            experiment_id,
            adapter,
            warnings,
            columns,
            chain_inputs,
        )
        return arguments, remote


#: A chain is run by ``ithax.runs.chain.ChainRun``, which the service starts (#444), never as
#: one model on a target: no engine runs it (spec 5 "Combining engines"; review of PR #495:
#: it reached the engine choice and failed there).
CHAIN_NOT_RUN = Issue(
    code="E102",
    component=None,
    path=pointer("domain"),
    message="A chain is not one model a run target runs: no engine runs the domain 'chain'; "
    "its members run one by one as a chain run.",
    hint="Start it as a project's run (POST /v1/projects/{pid}/runs), which runs a chain's "
    "members in order (ithax.runs.chain).",
)


def _result_fields(
    model: Model,
    experiment_id: str | None,
    adapter: EngineAdapter,
    columns: tuple[ColumnSnapshot, ...],
) -> dict[str, Any]:
    """The arguments of ``new_manifest`` that, with the model file, decide a run's results
    (``manifest.RESULT_KEYS``): one place, so a chain's reuse check and a run's manifest
    agree (review of #519)."""
    experiment = next((item for item in model.experiments if item.id == experiment_id), None)
    return {
        "engine_name": adapter.name,
        "engine_version": adapter.version,
        "format_version": model.format_version,
        "data_files": [column.record() for column in columns],
        "fidelity": model.run.fidelity if isinstance(model.run.fidelity, str) else "",
        "optimizer": None
        if experiment is None or experiment.search is None
        else optimizer_record(search_method(model, experiment.search)),
    }


class LocalRun:
    """One run on the local target: created ``queued``; ``execute`` runs it."""

    #: Whether ``run`` runs on this machine, so that one worker can do every step.
    _runs_here = True

    def __init__(
        self,
        target: LocalTarget,
        model_file: bytes,
        model: Model,
        experiment_id: str | None,
        adapter: EngineAdapter,
        warnings: tuple[Issue, ...],
        columns: tuple[ColumnSnapshot, ...] = (),
        chain_inputs: Sequence[Mapping[str, Any]] | None = None,
    ) -> None:
        self._target = target
        # The model with its `data` columns read (AKS-113), cut to a sketch's replications
        # when it runs at `sketch` (#253): what the adapter is given.
        self._model = sketched(with_columns(model, columns), experiment_id)
        self._experiment_id = experiment_id
        self._adapter = adapter
        self._warnings = warnings
        self._mutex = threading.RLock()
        self._cancel = RunCancel()
        self._cancelled_at: float | None = None
        self._interrupted = False
        self._evaluation = ""  # the folder of the candidate a search started last
        self._started_at = 0.0
        self._memory_noted = False
        # While a driver's ``run`` runs, its progress goes through the driver. Held only then:
        # it refers back to the run, and that cycle would leave the run, and its spawn Event,
        # for the cycle collector, which on Python 3.12 can finalize the Event inside the
        # multiprocessing resource tracker and raise ReentrantCallError (#298).
        self._relay: Relay | None = None
        #: The driver, why it was lost while a ``run`` went on, and when its memory is next read.
        self._driver: BaseProcess | None = None
        self._driver_failure: tuple[Issue, str] | None = None
        self._next_driver_look = 0.0
        experiment = next((item for item in model.experiments if item.id == experiment_id), None)
        self._search = experiment is not None and experiment.search is not None
        ran = next((item for item in self._model.experiments if item.id == experiment_id), None)
        self._live = LiveNumbers(ran.replications, ran.confidence) if ran else LiveNumbers(0, 0.95)
        # A remote run has a driver (``ithax.runs.drive_child``), and why the last ``run`` it
        # asked for failed.
        self._driven = not self._runs_here
        self._run_failure: tuple[Issue, str] | None = None
        target.runs_root.mkdir(parents=True, exist_ok=True)
        while True:  # bound: a fresh run id each pass; ids repeat rarely
            created = now()
            run_id = new_run_id(created)
            folder = target.runs_root / run_id
            try:
                folder.mkdir()
            except FileExistsError:
                continue
            break
        self.run_id = run_id
        self.folder = folder
        self._log = RunLog(folder)
        self.engine_folder = folder / ENGINE_FOLDER
        self._lock: RunLock | None = None
        try:
            manifest = self._first_manifest(model, columns, created, chain_inputs)
            self._write_start(model_file, columns, manifest)
        except BaseException:
            abandon(folder, self._lock)
            raise
        self.log("state queued")

    def _first_manifest(
        self,
        model: Model,
        columns: tuple[ColumnSnapshot, ...],
        created: datetime,
        chain_inputs: Sequence[Mapping[str, Any]] | None,
    ) -> dict[str, Any]:
        """The manifest of the run as it is made, of ``model`` as the file gives it."""
        target, chosen = self._target, self._experiment_id
        experiment = next((item for item in model.experiments if item.id == chosen), None)
        ran = next((item for item in self._model.experiments if item.id == chosen), None)
        return new_manifest(
            run_id=self.run_id,
            project_id=target.project_id,
            experiment_id=chosen,
            scenario_ids=[]
            if experiment is None
            else [scenario.id for scenario in experiment.scenarios],
            created=created,
            host=self.manifest_host(),
            client=target.client,
            target=self.manifest_target(),
            seed=None if experiment is None else experiment.seed,
            chain_inputs=chain_inputs,
            replications=None
            if ran is None or domains()[model.domain].deterministic
            else ran.replications,
            **_result_fields(model, chosen, self._adapter, columns),
        )

    def _write_start(
        self, model_file: bytes, columns: tuple[ColumnSnapshot, ...], manifest: dict[str, Any]
    ) -> None:
        """Takes the lock and writes what a ``queued`` run has in its new folder."""
        folder = self.folder
        self._lock = take_lock(folder / LOCK_FILE)
        (folder / MODEL_FILE).write_bytes(model_file)
        write_snapshots(folder, columns)
        self.engine_folder.mkdir()
        self._manifest = ManifestWriter(folder, manifest)

    def manifest_target(self) -> str:
        """The manifest's ``target``."""
        return "local"

    def manifest_host(self) -> str:
        """The manifest's ``host``: the machine that runs ``run``."""
        return socket.gethostname()

    def run_workers(self) -> int:
        """The processes ``run`` may use."""
        return self._target.workers

    @property
    def state(self) -> JobState:
        """The run's job state."""
        state: JobState = self._manifest.data["state"]
        return state

    @property
    def manifest(self) -> dict[str, Any]:
        """A copy of the run's manifest."""
        return self._manifest.data

    @property
    def is_written(self) -> bool:
        """Whether ``manifest.json`` says what ``manifest`` does; not after a write that the
        folder did not take (#812)."""
        return self._manifest.is_written

    @property
    def error(self) -> object:
        """The issue a failed run ended with."""
        return self._manifest.data.get("error")

    @property
    def model(self) -> Model:
        """The model the adapter is given: the file's, with the columns of its ``data``
        references read (AKS-113)."""
        return self._model

    def log(self, text: str) -> None:
        """Appends a line, stamped with the UTC time, to ``log.txt`` (``RunLog``)."""
        self._log.write(now(), text)

    def move(self, state: JobState, **fields: object) -> None:
        """Moves the run to ``state`` and writes the manifest; a move spec 1 does not allow
        raises ``StateError``. A final state also sets ``ended`` and releases the lock; one that
        cannot be written is the run's all the same (``is_written``)."""
        with self._mutex:
            check_move(self.state, state)
            if state == "running":
                fields["started"] = utc_text(now())
            if state in FINAL_STATES:
                fields["ended"] = utc_text(now())
            self._manifest.update(state=state, **fields)
            self.log(f"state {state}")
            if state in FINAL_STATES and self._lock is not None:
                self._lock.release(remove=True)
                self._lock = None
            if self._target.on_state is not None:
                self._target.on_state(self, state)

    def cancel(self) -> bool:
        """Cancels the run: a queued run is ``cancelled`` at once; a running run's token is
        set and the run ends ``cancelled``. Returns whether the cancel was accepted: a
        finished run is left as it is and gives ``False``; a running run gives ``True``,
        also for a repeat."""
        with self._mutex:
            if self.state == "queued":
                self._cancel.set()
                self._end_cancelled()
                return True
            if self.state != "running":
                return False
            if self._cancelled_at is None:
                # Only the first cancel starts the grace: a repeat must not postpone it.
                self._cancelled_at = time.monotonic()
                self._cancel.set()
                self.log("cancel requested")
            return True

    def interrupt(self) -> None:
        """Stops the run because the service is stopping: as ``cancel``, but the run ends
        ``failed`` with E191 instead of ``cancelled`` (spec 3 "Runs outlive the interface";
        AKS-112). A finished run is left as it is."""
        with self._mutex:
            if self.state in FINAL_STATES:
                return
            self._interrupted = True
            self.log("the service is stopping")
            self.cancel()

    def refuse(self, issue: Issue, details: str) -> None:
        """Ends a run that could not start (the run queue had no thread for it, #729):
        ``failed`` with ``issue``. A run that is not ``queued`` is left as it is."""
        with self._mutex:
            if self.state == "queued":
                self._fail(issue, details)

    def _fail(self, issue: Issue, details: str, **fields: object) -> JobState:
        self.log(details.rstrip("\n"))
        self.move("failed", error=issue.as_dict(), **fields)
        return "failed"

    def _error(self) -> Issue:
        """What the exception being handled ends the run with: E190, or E560 for a full disk."""
        return issue_of(sys.exception()) or engine_error(self._adapter.name)

    def execute(self) -> JobState:
        """Runs the run to a final state and returns it; a run that is not ``queued`` is
        left as it is."""
        with self._mutex:
            if self.state != "queued":
                return self.state
            self.move("running")
            self._started_at = time.monotonic()
        try:
            return self._drive()
        except Exception:
            # Not the adapter's error (those are handled where they arise) but this process's,
            # such as a hook that raised: the run must still end, or it would stay
            # ``running`` and hold the service (AKS-112). The worker is told to stop.
            self._cancel.set()
            details = "driving the run raised:\n" + traceback.format_exc()
            with self._mutex:
                if self.state in FINAL_STATES:
                    raise
                return self._fail(self._error(), details)

    def _drive(self) -> JobState:
        """``execute`` once the run is ``running``."""
        full = no_room(self.folder)  # it may have waited in the queue since it was made
        if full is not None:
            return self._fail(full, "the disk has too little room to start")
        task = RunTask(
            type(self._adapter),
            self._model,
            self._experiment_id,
            tuple(self._warnings),
            self.folder,
            self.engine_folder,
            self._target.workers,
            self._started_at + self._target.limits.time_s,
        )
        try:
            if self._driven:
                failure = self._in_driver(task)
            else:
                body = search_main if self._search else run_main
                failure = self._in_worker(lambda cancel, link: (body, (cancel, link)), task)
            if failure is not None:
                kept = self._place_partial() if failure[0].code == "E192" else {}
                discard_results(self.folder)  # before the run is final: a kill may come between
                return self._fail(*failure, **kept)
            return self._end_done()
        finally:
            discard_results(self.folder)

    def _in_driver(self, task: RunTask) -> tuple[Issue, str] | None:
        """Runs the driver of a remote run; what ``_in_worker`` returns. A
        ``run`` it asked for that failed says why, not the driver."""
        failure = self._in_worker(
            lambda cancel, link: (drive_main, (self._search, cancel, link)), task, "driver"
        )
        self._driver = None
        return self._run_failure or self._driver_failure or failure

    def _serve(self, name: str, driver: ChildLink) -> None:
        """Runs ``run`` in the folder ``name`` of ``engine/`` for the driver at the other end
        of ``driver``, passes its progress on and answers how it ended."""
        folder = self.engine_folder / name
        known = folder in self.engine_folder.iterdir() if self._search else not name
        if not self._driven or self._relay is not None or not known or folder.is_symlink():
            raise UnreadableReport(f"a child asked for a run in {name!r}")
        failure = None
        if not self._cancel.is_set():
            if self._search:
                self.log(f"evaluation {name}")
            self._relay = Relay(driver, self._record_progress)
            try:
                failure = self._run_worker(folder)
            finally:
                self._relay = None
        self._run_failure = failure
        driver.give((STOPPED if failure or self._cancel.is_set() else DONE,))

    def _end_done(self) -> JobState:
        """Puts the tables and ``summary.json`` the child wrote in place and moves the run to
        ``done``, unless a cancel came first."""
        # Holding the mutex, a cancel() either came before this check or finds the run
        # final: a cancel accepted while collecting is never lost.
        with self._mutex:
            if self._cancel.is_set():
                kept = {} if self._interrupted else self._place_partial()
                discard_results(self.folder)
                return self._end_cancelled(**kept)
            try:
                place_results(self.folder)
            except Exception:
                discard_results(self.folder)
                return self._fail(
                    self._error(),
                    "writing the results raised:\n" + traceback.format_exc(),
                )
            self.move("done", fraction=1.0)
        return "done"

    def _place_partial(self) -> dict[str, Any]:
        """Puts what a stopped run's worker kept of its finished replications in place and
        returns the manifest's ``partial`` for it; nothing when it kept none, or not whole
        (#813). A failure here changes nothing of how the run ended."""
        held = self.folder / HELD_PARTIAL / SUMMARY_FILE
        if not held.is_file():  # written last
            return {}
        try:
            summary = read_json_object_file(held)
            finished = summary["partial"]["finished"]
            partial = {
                "finished": sum(finished.values()),
                "planned": summary["replications"] * len(finished),
            }
            place_results(self.folder, HELD_PARTIAL)
        except Exception:
            self.log("keeping the finished replications raised:\n" + traceback.format_exc())
            remove_tree(self.folder / TABLES_FOLDER)
            return {}
        self.log(f"kept {partial['finished']:,} of {partial['planned']:,} replications")
        return {"partial": partial}

    def _report_progress(self, fraction: float, message: str, live: Live | None) -> None:
        """A ``run``'s own progress: recorded, or passed to the driver that asked for it, which
        needs only how far it is: ``live`` is of a run's own replications, not a candidate's."""
        if isinstance(live, Replication) and not self._search:
            self._live.add(live)
        if self._relay is None:
            self._record_progress(fraction, message)
            if isinstance(live, Candidate):
                self._tell(live.event())
        else:
            self._relay.forward(fraction, message)
            self._read_relay()

    def _each_round(self) -> None:
        """What whatever follows a ``run`` does each time round, so that nothing waits for the
        next report: the driver's reports, and ``on_live`` told the numbers so far that are due
        (#116)."""
        self._read_relay()
        if self._cancel.is_set():
            return
        for event in self._live.due():
            self._tell(event)

    def _tell(self, event: Mapping[str, Any]) -> None:
        """Tells ``on_live``, unless the run is being stopped."""
        with self._mutex:
            if self._target.on_live is not None and not self._cancel.is_set():
                self._target.on_live(self, event)

    def _read_relay(self) -> None:
        """Records what the driver made of the progress passed to it. ``_each_round``
        calls this, so no report waits for the next one."""
        if self._relay is None:
            return
        try:
            self._relay.read()
        except UnreadableReport:
            if not self._cancel.is_set() and not self._driver_lost():
                raise  # otherwise the run is being stopped, its driver included

    def _driver_lost(self) -> bool:
        """Whether the driver ended (E190) or passed the memory limit (E192) while a ``run``
        it asked for goes on: whatever follows that ``run`` asks this each time round, since
        ``_watch`` of the driver waits for it. A lost driver is ended at once, having nothing
        to finish, and the run's token is set, so the ``run`` is stopped as by a cancel."""
        driver = self._driver
        if self._driver_failure is not None or self._relay is None or driver is None:
            return self._driver_failure is not None
        if not driver.is_alive():
            if self._cancel.is_set():
                return False  # it ended as it was told to
            self._driver_failure = self._failure("driver", None, None, driver.exitcode)
        else:
            clock = time.monotonic()
            if clock < self._next_driver_look:
                return False
            self._next_driver_look = clock + MEMORY_POLL_S
            limits, memory = self._target.limits, self._read_memory(driver)
            if limit_exceeded(limits, elapsed_s=0.0, memory_bytes=memory) != "memory":
                return False
            self.log("memory limit exceeded by the driver; stopping the run")
            self._driver_failure = limit_issue("memory", limits), "memory limit exceeded"
        self._cancel.set()
        assert driver.pid is not None  # it was started
        self._stop(driver, driver.pid, 0.0)
        return True

    def _record_progress(self, fraction: float, message: str) -> None:
        """Writes a progress fraction to the manifest (at most once a second) and tells
        ``on_progress``."""
        with self._mutex:  # cancel() may write from another thread
            if fraction in (0, 1):
                self._time_replications(fraction)
            self._manifest.progress(fraction)
            if self._target.on_progress is not None:
                self._target.on_progress(self, fraction, message)

    def _time_replications(self, fraction: float) -> None:
        """Records when a plain experiment's first replication started (the engine's report of
        0) and the last ended (1), so that an estimate made from this run scales its replications
        only and not its start and end (spec 1 "Manifest values"; #739). ``at_once`` is the
        workers, or the fewer the engine uses, however few the runs, so that it says how a
        larger count would run there too; ``None`` for an engine that runs them one after another.
        A search has many candidates and an optimization has no replications, so neither
        has these times."""
        experiment = next((e for e in self._model.experiments if e.id == self._experiment_id), None)
        if self._search or experiment is None:
            return
        found = self._manifest.data.get("replicating")
        if fraction == 0 and found is None:
            parallel = "replications" in self._adapter.capabilities().parallel_modes
            at_once = self.run_workers() if parallel else None
            found = {"started": utc_text(now()), "ended": None, "at_once": at_once}
            if at_once is not None and isinstance(self._adapter, FewerAtOnce):
                most = self._adapter.at_most(self._model)
                found |= {"at_once": min(at_once, most), "at_most": most}
        elif fraction == 1 and found is not None and found["ended"] is None:
            found = {**found, "ended": utc_text(now())}
        else:
            return
        self._manifest.update(replicating=found)

    def _end_cancelled(self, **fields: object) -> JobState:
        """Ends a run whose token was set: ``cancelled``, with the manifest's ``fields``, or
        ``failed`` with E191 when the service stopped it."""
        if self._interrupted:
            self.move("failed", error=_interrupted().as_dict())
            return "failed"
        self.move("cancelled", **fields)
        return "cancelled"

    def _run_worker(self, workdir: Path) -> tuple[Issue, str] | None:
        """Runs ``run`` in ``workdir`` for a driver, as ``ithax.runs.remote`` does on the host;
        what ``_in_worker`` returns."""
        raise NotImplementedError  # pragma: no cover - only a remote run has a driver

    def _in_worker(
        self, body: WorkerBody, task: RunTask, role: Role = "worker"
    ) -> tuple[Issue, str] | None:
        """Runs ``body`` in a spawned worker, under the run's limits, to its end, and gives it
        ``task`` once it has started; the issue (E190, E192, or the one a ``RunIssue`` carries,
        #74) and the details for ``log.txt`` when it failed, otherwise ``None`` (finished or
        cancelled)."""
        context = multiprocessing.get_context("spawn")
        link = ChildLink(context)
        try:
            link.give(task)
            with self._cancel.for_worker() as shared:
                return self._in_worker_with(context, body(shared, link.theirs), link, role)
        finally:
            link.close(self._target.kill_grace_s)

    def _in_worker_with(
        self,
        context: SpawnContext,
        body: tuple[Callable[..., None], tuple[Any, ...]],
        link: ChildLink,
        role: Role,
    ) -> tuple[Issue, str] | None:
        """``_in_worker`` with the function to run and its arguments. ``start`` waits until
        the worker has read those, so they hold nothing large (``RunTask`` goes by ``link``)."""
        function, arguments = body
        worker = context.Process(target=function, args=arguments, name=f"ithax-run-{self.run_id}")
        try:
            with interrupts_held():  # a SIGINT ends the worker, never as an exception (#459)
                worker.start()
        except Exception:  # no process, file or memory left to start one
            return (
                self._error(),
                f"the {role} could not be started:\n" + traceback.format_exc(),
            )
        pid = worker.pid
        assert pid is not None  # set by start()
        if role == "driver":
            self._driver = worker
        try:
            report, exceeded = self._watched(worker, pid, link, role)
        finally:
            # Whatever ended the worker, nothing its engine started outlives it (#316).
            end_group(pid, self._target.limit_grace_s, self._target.kill_grace_s, self.log)
        exit_code = worker.exitcode
        # Before the log says that it ended: a cancel from then on is too late to turn a
        # failure into ``cancelled``.
        failure = self._failure(role, report, exceeded, exit_code)
        if report is not None and report.kind == "finished" and report.text:
            self.log(report.text.rstrip("\n"))
        self.log(f"{role} ended, exit status {exit_code}")
        return failure

    def _watched(
        self, worker: BaseProcess, pid: int, link: ChildLink, role: Role
    ) -> tuple[Report | None, str | None]:
        """``_watch`` of a worker that has just started; on any failure from its start on, the
        worker stopped first."""
        try:
            adopt_group(pid)
            self.log(f"{role} started, process {pid}")
            link.started()
            return self._watch(worker, pid, link)
        except BaseException:
            # Watching failed (a hook raised): the worker must not outlive the run, so it is
            # told to stop, given the limit grace, then ended with what it started (review
            # of PR #36).
            self._cancel.set()
            self._stop(worker, pid, self._target.limit_grace_s)
            raise

    def _failure(
        self, role: Role, report: Report | None, exceeded: str | None, exit_code: int | None
    ) -> tuple[Issue, str] | None:
        """What the ended worker's last report and the exceeded limit mean: the issue and the
        details for ``log.txt``, or ``None`` when it finished or was cancelled."""
        if self._driver_failure is not None:
            return self._driver_failure  # why the run was stopped, whatever this process said
        last = f"; the last evaluation was {self._evaluation}" if self._evaluation else ""
        if exceeded is not None:
            return limit_issue(exceeded, self._target.limits), f"{exceeded} limit exceeded{last}"
        where = f" in {report.place}" if report is not None and report.place else ""
        if report is not None and report.kind == "error":
            details = f"{report.step} raised{where}:\n" + report.text
            return engine_error(self._adapter.name), details
        if report is not None and report.issue is not None:
            # The model (#74) or a full disk stopped the run: its own issue, not E190.
            details = f"{report.step} stopped{where} with {report.issue.code}:\n" + report.text
            return report.issue, details
        if report is None and not self._cancel.is_set():
            return (
                engine_error(self._adapter.name),
                f"the {role} ended without reporting, exit status {exit_code}{last}",
            )
        return None

    def _watch(
        self, worker: BaseProcess, pid: int, link: ChildLink
    ) -> tuple[Report | None, str | None]:
        """Reads the worker's reports until it ends; returns its last report
        (``finished``, ``error`` or ``issue``) and the limit it exceeded, if any."""
        limits = self._target.limits
        report: Report | None = None
        memory: int | None = None
        next_memory = 0.0
        reporting = True
        while True:  # bound: worker end; limits and cancel grace stop it
            # The pipe closing does not mean the worker has ended (its interpreter may still
            # wait for threads or children), so it is watched until it has.
            if not reporting:
                worker.join(POLL_S)
                if not worker.is_alive():
                    break
            else:
                try:
                    message = link.take(POLL_S)
                except EOFError:
                    reporting = False
                    continue
                except UnreadableReport:
                    if not self._cancel.is_set():
                        raise
                    reporting = False  # a worker being stopped may end within a message
                    continue
                if message is not None and not self._answered(message, link):
                    report = message
            self._each_round()
            clock = time.monotonic()
            if clock >= next_memory:
                next_memory = clock + MEMORY_POLL_S
                memory = self._read_memory(worker)
            # A stopped run that is keeping its results has the saving grace, not the run's time;
            # one the service stops has a grace of its own, and ends E191 whatever its time.
            held = (self.folder / HELD_PARTIAL).is_dir()
            keeping = self._cancelled_at is not None and held
            elapsed = 0.0 if keeping or self._interrupted else clock - self._started_at
            exceeded = limit_exceeded(limits, elapsed_s=elapsed, memory_bytes=memory)
            if exceeded is not None or self._driver_lost():
                if exceeded is not None:
                    self.log(f"{exceeded} limit exceeded; stopping the worker")
                self._cancel.set()
                worker.join(self._target.limit_grace_s)
                if exceeded == "time":
                    self._let_save(worker)
                self._stop(worker, pid, 0.0)
                return self._last_report(link) or report, exceeded
            if (
                self._cancelled_at is not None
                and clock - self._cancelled_at > self._cancel_grace_s()
            ):
                self._stop(worker, pid, 0.0)
        return report, None

    def _answered(self, message: Report, link: ChildLink) -> bool:
        """Acts on a report that a worker sends as it goes on; ``False`` for its last."""
        if message.kind == "progress":
            self._report_progress(message.fraction, message.text, message.live)
        elif message.kind == "run":
            self._serve(message.text, link)
        elif message.kind == "evaluation":
            self._evaluation = message.place
        else:
            return False
        return True

    def _saving(self) -> bool:
        """Whether the worker is working out results of which it may keep some (#813)."""
        return not self._interrupted and (self.folder / HELD_PARTIAL).is_dir()

    def _cancel_grace_s(self) -> float:
        """How long after a cancel the worker is ended."""
        saving = self._target.saving_grace_s if self._saving() else 0.0
        return self._target.cancel_grace_s + saving

    def _let_save(self, worker: BaseProcess) -> None:
        """Waits for a worker that is keeping what had finished, for the saving grace, while it
        is within the memory limit."""
        limits = self._target.limits
        ends = time.monotonic() + self._target.saving_grace_s
        while worker.is_alive() and self._saving() and time.monotonic() < ends:
            if limit_exceeded(limits, elapsed_s=0.0, memory_bytes=self._read_memory(worker)):
                self.log("memory limit exceeded while keeping the finished replications")
                return
            worker.join(MEMORY_POLL_S)

    @staticmethod
    def _last_report(link: ChildLink) -> Report | None:
        """What a worker that has ended reported last, of what was not read yet: how keeping
        its finished replications went, for ``log.txt``."""
        report = None
        with contextlib.suppress(EOFError, OSError, UnreadableReport):
            while (message := link.take(POLL_S)) is not None:
                report = message
        return report

    def _read_memory(self, process: BaseProcess) -> int | None:
        if self._target.limits.memory_bytes is None:
            reading = None
        else:
            assert process.pid is not None  # it was started
            reading = process_tree_memory(process.pid)
        if reading is None and process.is_alive() and not self._memory_noted:
            self._memory_noted = True
            self.log("the memory limit is not enforced: memory cannot be read here")
        return reading

    def _stop(self, worker: BaseProcess, pid: int, grace_s: float) -> None:
        """Waits ``grace_s`` for the worker to end, then ends it and every process it
        started (found through ``/proc``; on Windows its job; on macOS only the worker itself)."""
        worker.join(grace_s)
        if worker.is_alive():
            started = self._started_by(worker, pid)  # read first: they lose their parent below
            worker.terminate()
            worker.join(self._target.kill_grace_s)
            if worker.is_alive():
                worker.kill()
                # Bounded too (P22): a process in uninterruptible sleep can outlive SIGKILL.
                worker.join(self._target.kill_grace_s)
                self.log(
                    "worker killed: it did not end when terminated"
                    if not worker.is_alive()
                    else "the worker did not end even when killed; it is left to the system"
                )
            for child in started:
                with contextlib.suppress(OSError):  # it may have ended already
                    os.kill(child, _KILL)
            self.log(f"worker terminated, with {len(started)} process(es) it started")

    def _started_by(self, worker: BaseProcess, pid: int) -> set[int]:
        """Every process ``worker`` started. While not all can be read (no descriptor left)
        it looks again, for the kill grace, and then the log says so."""
        ends = time.monotonic() + self._target.kill_grace_s
        started: set[int] = set()
        while True:  # bound: ends, the kill grace
            found, whole = descendant_ids(pid)
            started.update(found)
            if whole:
                return started
            if time.monotonic() >= ends or not worker.is_alive():
                self.log("not every process the worker started could be read; some may be left")
                return started
            worker.join(POLL_S)


#: Given the folder and the manifest of an ended run whose end its folder does not take.
Keep = Callable[[Path, dict[str, Any]], None]


def recover_interrupted(runs_root: Path, keep: Keep | None = None) -> list[str]:
    """E191: marks ``failed`` every run in ``runs_root`` whose manifest says ``queued`` or
    ``running`` and whose process is gone (its ``worker.lock`` can be taken, or is
    missing); returns their ``run_id`` values in order. The service calls this on start.
    A folder that is not a run (``read_run_manifest``) is left as it is (AKS-112). An end that
    cannot be written is given to ``keep``; without it that run is left as it is (#812).
    """
    if not runs_root.is_dir():
        return []
    marked: list[str] = []
    for folder in sorted(runs_root.iterdir()):
        try:
            if _interrupted_run(folder, keep):
                marked.append(folder.name)
        except OSError:  # a folder that may only be read, or a full disk (#1028)
            _log.warning("The end of the run %s cannot be written.", folder, exc_info=True)
    return marked


def _interrupted_run(folder: Path, keep: Keep | None) -> bool:
    """Whether ``folder`` holds a run whose process is gone, now marked ``failed`` (E191)."""
    manifest = read_run_manifest(folder)
    if manifest is None:
        return False
    if manifest["state"] not in ("queued", "running"):
        # What was left as the service ended, after the run was made final.
        discard_leftovers(folder)
        return False
    # The service runs this before it starts any run of the project, and is the only one
    # (spec 3 "One service per user"), so no live run finishes between these reads.
    lock_path = folder / LOCK_FILE
    if is_held(lock_path):
        return False
    discard_leftovers(folder)  # never put in place
    check_move(manifest["state"], "failed")
    manifest.update(state="failed", ended=utc_text(now()), error=_interrupted().as_dict())
    try:
        write_manifest(folder, manifest)
    except OSError:
        if keep is None:
            raise
        keep(folder, manifest)
    RunLog(folder).write(now(), "state failed: E191, the run's process is gone")
    with contextlib.suppress(OSError):  # what cannot be removed never stops the start
        remove(lock_path)
    return True
