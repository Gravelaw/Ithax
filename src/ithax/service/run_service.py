"""Starting, finding, cancelling and reading runs for the API (spec 3 "Service rules",
"Endpoints", "Progress events"; spec 1 "Run folder and results"; AKS-112).

``RunService`` is what the run routes call:

- **Starting.** ``submit`` reads the project's ``model.json`` bytes and its column index and
  creates the run with the ``local`` target (``ithax.runs.targets``), which copies the
  columns of its ``data`` references, all while it holds the model store's per-project
  write lock, so it never meets a half-made model write or data import (AKS-113). The data
  files are decoded outside that hold, and the checks are then made again in a new one
  (``_settled``; #655), so another project's slow read holds up nothing of this one; the
  manifest carries the project's id and the request's client. Submissions are taken one
  at a time, so the order in which runs are created is the order in which they enter the
  run queue (``ithax.runs.queue``) and the project's index (``ithax.runs.index``). A
  refused run creates nothing: 422 with the issues (E172 for a target), or 400 with E184
  for the experiment.
- **Driving.** The queue executes each run in a thread of the service; the run's worker is
  a child process of the service. Each state change is published to the project's events
  (``run`` events) and to the run's feed (``ithax.service.run_feed``), each progress report
  to the feed. A run holds the service's lifetime from its acceptance to its final state.
- **Finishing** (CI on PR #36). On disk a run finishes in one order: tables and
  ``summary.json``, the manifest with the final state, then ``worker.lock`` removed (E191
  reads the manifest first). A final state becomes visible (the run endpoints, the run's
  events, the project's events) only after that and, for a run the queue executed, after
  its queue place is free (``RunQueue.on_finished``); then its lifetime hold is released.
  Until then the run endpoints show the run as the service last published it, from the
  feed, even though its manifest already says final.
  An end that the run's folder does not take (a full disk) is kept and shown from memory, and
  written at a later use of the run or when the service stops (``ithax.service.run_ends``; #812).
- **Finding.** A run used before is found in the project that had it (``_where``), so no other
  project's folder is looked at. Another ``run_id`` is looked up in the index of each
  registered project, in ``projects.json`` order; the run's manifest is the source of truth
  for its state.
- **Recovering.** The first time the service uses a project's runs (soon after its start for
  every registered project, one after another beside the requests, or at a first use that
  comes earlier), it fails with E191 every run whose process is gone and makes the index
  match the run folders. A project where that fails, or whose folder does not answer, holds
  up no other one (#844, #1028).
- **Stopping.** ``stop`` starts no more runs and interrupts every unfinished one (E191),
  then waits for them to end.
- **Findings** (AKS-135). ``summary`` reads a done run's ``summary.json`` and the run
  folder's ``model.json`` (the model that ran, never the project's current one), and adds
  the findings of ``ithax.findings.find`` at the thresholds of ``settings.json``, read at
  each call (``ithax.service.finding_settings``), with the W220 issues of reading them.
  Nothing is stored: the same files and thresholds give the same findings.

Errors are spec 3 bodies: 404 with E185 (no such project, run or table, or a run file that
cannot be read: a ``summary.json`` or ``model.json`` changed outside the product), 400 with E186 (a
project that cannot be read, or whose folder takes no run), E560 (its disk is full) or E184, 409
with E188 (not allowed in the run's state).
"""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import IO, Any

from ithax.engines.adapter import EngineAdapter
from ithax.engines.registry import installed_engines
from ithax.files import remove_tree
from ithax.findings import KeyMeasure, Thresholds, find
from ithax.model.data import read_data_index
from ithax.model.issues import Issue
from ithax.model.loading import build_document, load_text
from ithax.model.model import Model
from ithax.model.model_file import read_model_file
from ithax.model.validation import meaning_pass
from ithax.runs.chain import INPUT_KEYS, ChainRun
from ithax.runs.column_reads import CHANGING, ColumnReads, ColumnsUnread
from ithax.runs.disk import DISK_FULL, refusal
from ithax.runs.host_folders import HostFolders
from ithax.runs.ids import RUN_ID_PATTERN
from ithax.runs.index import RUNS_FOLDER, RunIndex
from ithax.runs.manager import ExperimentChoiceError
from ithax.runs.queue import RunQueue
from ithax.runs.remote import KILL_WAIT_S, HostChecks, RemoteHost, RemoteTarget, Ssh
from ithax.runs.snapshots import DATA_FOLDER
from ithax.runs.states import FINAL_STATES, JobState
from ithax.runs.tables import MAX_SUMMARY_BYTES, SUMMARY_FILE, TABLE_NAMES, TABLES_FOLDER
from ithax.runs.targets import (
    MODEL_FILE,
    LocalRun,
    LocalTarget,
    RunRefused,
    making,
    now,
    recover_interrupted,
)
from ithax.service.errors import (
    MALFORMED,
    NOT_ALLOWED,
    NOT_FOUND,
    PROJECT_FOLDER,
    ServiceError,
    malformed,
)
from ithax.service.events import Event, ProjectEvents
from ithax.service.finding_settings import read_finding_settings
from ithax.service.folder_checks import ANSWERED_S, LIMIT_S, FolderSilent
from ithax.service.lifetime import Lifetime
from ithax.service.made_by import made_by
from ithax.service.model_changed import model_changed
from ithax.service.model_store import ModelStore
from ithax.service.projects_store import ProjectRegistry, silent
from ithax.service.recent_findings import RecentFindings
from ithax.service.run_ends import RunEnds
from ithax.service.run_feed import RunFeed
from ithax.service.run_settings import RunSettings
from ithax.service.run_table import CONVERGENCE, UnreadableTable, read_run_table, write_run_csv
from ithax.service.table_query import asked_part
from ithax.strict_json import MAX_WHOLE, is_number, read_json, read_json_file, whole_in
from ithax.templates import key_measure

__all__ = ["STOP_WAIT_S", "RunService"]

_log = logging.getLogger(__name__)

#: How long ``stop`` waits for interrupted runs to end: the cancel grace, the kill grace
#: and room to spare (spec 1 "Cancel").
STOP_WAIT_S = 30.0
#: The folder in the configuration folder that holds the records of ``HostFolders``.
HOST_FOLDERS = "remote-folders"

#: The most runs whose project is remembered (``RunService._where``), far more than are used
#: at once; one forgotten is looked up again.
MOST_PLACES = 10_000

#: How often a run's start reads data files, in all its steps, before it is refused: again only
#: when a file, or the model, was changed while they were read (#655).
MOST_READS = 3

#: A run the service drives: an ordinary run, or a chain run (spec 5 "Combining engines").
ServiceRun = LocalRun | ChainRun


@dataclass
class _Active:
    """An unfinished run of this service: its project, the run and its lifetime hold."""

    pid: str
    run: ServiceRun
    hold: contextlib.ExitStack
    started: bool = False


def _not_found(message: str) -> ServiceError:
    return ServiceError(404, NOT_FOUND, message)


def _not_allowed(message: str) -> ServiceError:
    return ServiceError(409, NOT_ALLOWED, message)


def _experiment_issue(error: ExperimentChoiceError, experiment_id: str | None) -> ServiceError:
    if error.reason == "missing":
        message = "The request has no 'experiment_id'; this model runs one of its experiments."
        hint = 'Send the id of one of the model\'s experiments, such as {"experiment_id": "base"}.'
    elif error.reason == "unwanted":
        message = (
            f"The request names the experiment '{experiment_id}', but this model "
            "has no experiments."
        )
        hint = "Leave 'experiment_id' out."
    else:
        message = f"The model has no experiment '{experiment_id}'."
        hint = "Send the id of one of the model's experiments."
    issue = Issue(code=MALFORMED, component=None, path="/experiment_id", message=message, hint=hint)
    return malformed([issue])


def _refused(issues: tuple[Issue, ...]) -> ServiceError:
    errors = [issue for issue in issues if issue.severity == "error"]
    count = sum(issue.errors for issue in errors)  # the last one may stand for several (#702)
    if count == 1:
        message = errors[0].message
    else:
        listed = "each is" if count == len(errors) else "not all are"
        message = f"The model has {count:,} errors, so it cannot run; {listed} listed in 'issues'."
    status = 400 if errors[0].code in (PROJECT_FOLDER, DISK_FULL) else 422
    return ServiceError(status, errors[0].code, message, issues)


def _engine(value: object) -> dict[str, Any] | None:
    """The manifest's ``engine`` as the run endpoints show it: ``{name, version}`` with a
    text name and a text or ``null`` version, else ``None`` (a manifest changed outside the
    product; AKS-138)."""
    if isinstance(value, dict):
        name, version = value.get("name"), value.get("version")
        if isinstance(name, str) and (version is None or isinstance(version, str)):
            return {"name": name, "version": version}
    return None


def _replicating(value: object) -> dict[str, Any] | None:
    """The manifest's ``replicating`` as the run endpoints show it, ``{started, ended,
    at_once, at_most}``; ``None`` for a run without it (one from before #739, a search, an
    optimization) or for a record changed outside the product."""
    if not isinstance(value, dict):
        return None
    started, ended, at_once = value.get("started"), value.get("ended"), value.get("at_once", 0)
    if not isinstance(started, str) or not (ended is None or isinstance(ended, str)):
        return None
    at_most = value.get("at_most")
    if any(n is not None and whole_in(n, 1, MAX_WHOLE) is None for n in (at_once, at_most)):
        return None
    return {"started": started, "ended": ended, "at_once": at_once, "at_most": at_most}


def _size(manifest: Mapping[str, Any]) -> dict[str, Any] | None:
    """How much a run of an experiment is, as the run endpoints show it (#592): ``{scenarios,
    replications, search}``, the replications each scenario is to have, ``None`` for a
    deterministic run; ``None`` for a run without an experiment, one from before #592, or a
    record changed outside the product."""
    told = manifest.get("replications", 0)
    replications = whole_in(told, 1, MAX_WHOLE)
    scenarios = manifest.get("scenario_ids")
    if (told is not None and replications is None) or not isinstance(scenarios, list):
        return None
    if not scenarios:
        return None
    search = manifest.get("optimizer") is not None
    return {"scenarios": len(scenarios), "replications": replications, "search": search}


def _partial(value: object) -> dict[str, int] | None:
    """The manifest's ``partial`` as the run endpoints show it, ``{finished, planned}``;
    ``None`` for a run that kept nothing (#813) or a record changed outside the product."""
    if not isinstance(value, dict):
        return None
    planned = whole_in(value.get("planned"), 1, MAX_WHOLE)
    finished = None if planned is None else whole_in(value.get("finished"), 1, planned)
    if planned is None or finished is None:
        return None
    return {"finished": finished, "planned": planned}


def _text(value: object) -> str | None:
    """A text field of the manifest, ``None`` for a record changed outside the product."""
    return value if isinstance(value, str) else None


def _chain(value: object) -> dict[str, Any] | None:
    """A chain run's ``chain`` record as the run endpoints show it, ``{members}``, each
    member ``{id, experiment_id, run_id, reused, inputs}``; ``None`` for a run that is not a
    chain's or a record changed outside the product (spec 5 "Combining engines"; #444). A
    member that is solved once has no experiment (#1159)."""
    if not isinstance(value, dict) or not isinstance(value.get("members"), list):
        return None
    members = []
    for item in value["members"]:
        if not isinstance(item, dict):
            return None
        fields = {key: item.get(key) for key in ("id", "experiment_id", "run_id", "reused")}
        if not (
            isinstance(fields["id"], str)
            and (fields["experiment_id"] is None or isinstance(fields["experiment_id"], str))
            and (fields["run_id"] is None or isinstance(fields["run_id"], str))
            and isinstance(fields["reused"], bool)
        ):
            return None
        members.append({**fields, "inputs": _given(item.get("inputs"))})
    return {"members": members}


def _given(value: object) -> list[dict[str, Any]] | None:
    """What a chain's member was given by its links (#1159): each ``{parameter, member, metric,
    variable, value, unit}``; ``None`` for a record that does not say, as an older one."""
    if not isinstance(value, list):
        return None
    given = []
    for item in value:
        fields = {key: item.get(key) for key in INPUT_KEYS} if isinstance(item, dict) else {}
        names = (fields.get("metric"), fields.get("variable"), fields.get("unit"))
        if not (
            isinstance(fields.get("parameter"), str)
            and isinstance(fields.get("member"), str)
            and is_number(fields.get("value"))
            and all(name is None or isinstance(name, str) for name in names)
        ):
            return None
        given.append(fields)
    return given


def _is_chain(model_file: bytes) -> bool:
    """Whether the project's model file is a chain file (``domain: "chain"``)."""
    try:
        document = read_json(model_file, unique_keys=True)
    except ValueError:
        return False  # ``create`` refuses it and says why
    return isinstance(document, dict) and document.get("domain") == "chain"


def _chain_request_issue(key: str) -> Issue:
    return Issue(
        code=MALFORMED,
        component=None,
        path=f"/{key}",
        message=f"The request names '{key}', but a chain runs each member's own experiment "
        "on the member's own run target.",
        hint=f"Leave '{key}' out to run the chain.",
    )


class _MemberTarget:
    """The project's run target as a chain sees it. ``create`` and ``record`` make a member,
    or check a reuse, in the project's ``settled`` hold with the project's data read then,
    as a run's start is (review of #525: a data import during the chain otherwise failed a
    later member with E162). Each member run made is recorded by ``created``."""

    def __init__(
        self,
        runs_root: Path,
        create: Callable[[bytes, str | None, Sequence[Mapping[str, Any]] | None], LocalRun],
        record: Callable[[bytes, str | None], dict[str, Any] | None],
        created: Callable[[LocalRun], None],
    ) -> None:
        self.runs_root = runs_root
        self._create = create
        self._reuse_record = record
        self._created = created

    def create(
        self,
        model_file: bytes,
        experiment_id: str | None = None,
        *,
        chain_inputs: Sequence[Mapping[str, Any]] | None = None,
    ) -> LocalRun:
        run = self._create(model_file, experiment_id, chain_inputs)
        self._created(run)
        return run

    def result_record(self, model_file: bytes, experiment_id: str | None) -> dict[str, Any] | None:
        return self._reuse_record(model_file, experiment_id)


#: What a plan's summary and its finding hold for each decision or limit.
_OF_EACH_PART = ("variables", "constraints", "tight")


def _without_values(held: Mapping[str, Any]) -> dict[str, Any]:
    """``held``, a plan's summary or its finding's evidence, with what it holds for each
    decision and limit empty, in each plan of a trade-off and each scenario too. Its fields
    stay, as a reader of ``/v1`` may count on them."""
    short = {
        name: type(value)() if name in _OF_EACH_PART and isinstance(value, dict | list) else value
        for name, value in held.items()
    }
    if isinstance(trade_off := short.get("trade_off"), dict):
        short["trade_off"] = _without_values(trade_off)
    if isinstance(front := short.get("front"), list):
        short["front"] = [_without_values(at) if isinstance(at, dict) else at for at in front]
    if isinstance(plans := short.get("scenario_plans"), dict):
        short["scenario_plans"] = {name: _without_values(plan) for name, plan in plans.items()}
    return short


class RunService:
    """The runs of the registered projects."""

    def __init__(
        self,
        *,
        projects: ProjectRegistry,
        models: ModelStore,
        events: ProjectEvents,
        adapters: Mapping[str, EngineAdapter],
        lifetime: Lifetime,
        settings: RunSettings,
        workers: int,
        config_dir: Path,
        templates_dir: Path | None = None,
    ) -> None:
        self.projects = projects
        self.models = models
        self.events = events
        self.adapters = adapters
        self.lifetime = lifetime
        self.settings = settings
        self.workers = workers
        self.config_dir = config_dir
        self.templates_dir = templates_dir
        #: The service's own, not a project's: a project folder may come from someone else.
        self.host_folders = HostFolders(config_dir / HOST_FOLDERS)
        self.host_checks = HostChecks()
        self.feed = RunFeed()
        self.ends = RunEnds()
        self._recent = RecentFindings()
        self.queue = RunQueue(settings.max_concurrent_runs, on_finished=self._finished)
        self._lock = threading.Lock()
        self._submitting = threading.Lock()
        self._active: dict[str, _Active] = {}
        # An unfinished chain member's run id -> its project, its chain run's id and itself.
        self._members: dict[str, tuple[str, str, LocalRun]] = {}
        self._indexes: dict[str, RunIndex] = {}
        self._prepared: set[str] = set()
        # The preparations under way by their project folders, each set when it ends.
        self._preparing: dict[str, threading.Event] = {}
        # A run id used before -> its project and that project's folder.
        self._where: OrderedDict[str, tuple[str, Path]] = OrderedDict()
        self._stopping = threading.Event()
        self._starting: threading.Thread | None = None

    # --- projects ----------------------------------------------------------------------

    def _index(self, folder: Path) -> RunIndex:
        with self._lock:
            return self._indexes.setdefault(str(folder), RunIndex(folder))

    def _prepare(self, pid: str, folder: Path) -> None:
        """E191 for the project's orphaned runs and an index that matches its run
        folders, the first time the service uses the project's runs. Uses that come
        meanwhile wait for the same preparation, however long its runs take to read, while the
        folder answers: ``FolderSilent``."""
        with self._lock:
            if str(folder) in self._prepared:
                return
            ready = self._preparing.get(str(folder))
            is_first = ready is None
            if ready is None:
                ready = self._preparing[str(folder)] = threading.Event()
        if is_first:
            step = threading.Thread(
                target=self._prepare_now, args=(pid, folder), name="prepare", daemon=True
            )
            try:
                step.start()
            except RuntimeError:  # no thread to be had: nobody may wait for what none will do
                self._prepare_now(pid, folder)
        while not ready.wait(ANSWERED_S):  # bound: until it ends, or the folder is silent
            self.projects.checks.ask(folder)

    def _prepare_now(self, pid: str, folder: Path) -> None:
        try:
            for rid in recover_interrupted(folder / RUNS_FOLDER, self.ends.keep):
                _log.warning("The run %s was interrupted by a service restart (E191).", rid)
                self.events.run_changed(pid, rid, "failed")
            self._index(folder).sync()
        except OSError:
            # What cannot be read now is read at its use, which says what is wrong with it.
            _log.warning("The runs in %s could not be made ready.", folder, exc_info=True)
        finally:
            # Not tried again: once the service starts runs there, one that is queued would be
            # taken for a run whose process is gone.
            with self._lock:
                self._prepared.add(str(folder))
                self._preparing.pop(str(folder)).set()

    def _project(self, pid: str) -> Path:
        """The folder of project ``pid``, prepared; 404 with E185 for an unknown project,
        400 with E186 for one that cannot be read."""
        # Settled and its project.json read in one hold of the lock (fifth review of PR #182).
        folder = self.models.project_folder(pid)
        try:
            self._prepare(pid, folder)
        except FolderSilent:
            raise silent(folder) from None
        return folder

    def start(self) -> None:
        """Begins to prepare every registered project that can be read (on service start),
        beside the requests, so that no project's folder holds up the start (#844)."""
        self._stopping.clear()
        self._starting = threading.Thread(target=self._prepare_all, name="prepare", daemon=True)
        self._starting.start()

    def _prepare_all(self) -> None:
        try:
            entries = self.projects.entries()
        except ServiceError:  # the list cannot be read now; each project's first use prepares it
            return
        for entry in entries:
            if self._stopping.is_set():
                return
            if entry["available"]:
                with contextlib.suppress(FolderSilent):
                    self._prepare(entry["id"], Path(entry["path"]))

    def stop(self, timeout_s: float = STOP_WAIT_S) -> None:
        """Starts no more runs, interrupts every unfinished run (E191), ends the checks of
        remote hosts and waits up to ``timeout_s`` for all of them to end."""
        ends = time.monotonic() + timeout_s
        self._stopping.set()
        if self._starting is not None:
            self._starting.join(LIMIT_S)  # a folder that does not answer ends with the process
        self.queue.close()
        with self._lock:
            active = list(self._active.values())
        for item in active:
            item.run.interrupt()
        # After the interrupts, so that a chain whose check ends here is interrupted, not failed.
        if not self.host_checks.end(min(KILL_WAIT_S, timeout_s)):
            _log.warning("A check of the remote host was still ending when the service stopped.")
        if not self.queue.join(max(ends - time.monotonic(), 0.0)):
            _log.warning("Runs were still ending when the service stopped.")
        self.ends.write_kept(max(ends - time.monotonic(), 0.0))

    # --- the run target's hooks ----------------------------------------------------------

    def _on_state(self, run: ServiceRun, state: JobState) -> None:
        """Publishes a state change; a final state of a run the queue started waits for
        the queue to report it (``_finished``), so that its place is free first. A chain's
        member, which its chain executes in the chain's queue place, reaches the project's
        events only. An end that is not on the disk is kept first, so that it is what is shown."""
        if state in FINAL_STATES and not run.is_written:
            self.ends.keep(run.folder, run.manifest)
        with self._lock:
            active = self._active.get(run.run_id)
            member = self._members.get(run.run_id) if active is None else None
            if member is not None and state in FINAL_STATES:
                del self._members[run.run_id]
            if active is None:
                if member is not None:
                    self.events.run_changed(member[0], run.run_id, state)
                return
            if state == "running":
                active.started = True
            deferred = state in FINAL_STATES and active.started
        if state in FINAL_STATES:
            if not deferred:  # a queued run that ended without starting holds no place
                self._publish_final(run.run_id, state)
            return
        self.feed.state(run.run_id, state)
        self.events.run_changed(active.pid, run.run_id, state)

    def _finished(self, job: object) -> None:
        """The queue's report that a run it executed has returned and freed its place."""
        assert isinstance(job, LocalRun | ChainRun)
        state = job.state
        if state in FINAL_STATES:
            self._publish_final(job.run_id, state)
        else:
            _log.error("The run %s returned without reaching a final state.", job.run_id)

    def _publish_final(self, rid: str, state: JobState) -> None:
        """Makes a final state visible: the feed, the project's events, then the lifetime
        hold is released."""
        with self._lock:
            active = self._active.pop(rid, None)
        if active is None:
            return
        try:
            self.feed.state(rid, state)
            self.events.run_changed(active.pid, rid, state)
        finally:
            active.hold.close()

    def _on_progress(self, run: ServiceRun, fraction: float, message: str) -> None:
        self.feed.progress(run.run_id, fraction, message)

    def _on_live(self, run: LocalRun, event: Event) -> None:
        self.feed.live_event(run.run_id, event)

    # --- starting ----------------------------------------------------------------------

    def submit(self, pid: str, experiment_id: str | None, target: str | None, client: str) -> str:
        """Creates a run of the project's model and puts it in the run queue; its
        ``run_id``."""
        folder = self._project(pid)
        reads = ColumnReads()
        remote = self._checked_remote(pid, folder, experiment_id, target, client, reads)
        # The model and the column index are read in one hold (PR #182).
        return self._settled(
            pid,
            folder,
            reads,
            lambda: self._submit(pid, folder, experiment_id, target, client, remote, reads),
        )

    @contextlib.contextmanager
    def _held(self, pid: str, folder: Path) -> Iterator[None]:
        """The project's hold while its folder is still ``folder``, where a run is being
        started; 409 with E188 when a copy has taken its place since (#825)."""
        with self.models.settled(pid) as (now_in, _record):
            if now_in != folder:
                raise _not_allowed(
                    f"The project '{pid}' was replaced by a copy while the run was being "
                    "started, so it was not started. Start it again."
                )
            yield

    def _settled[T](self, pid: str, folder: Path, reads: ColumnReads, step: Callable[[], T]) -> T:
        """``step``, which checks or creates a run with ``reads``, in the project's hold. The
        data files it finds unread are read outside the hold, and it is then made again from
        the start in a new one, so it sees one state of the project (#655)."""
        for _ in range(MOST_READS - reads.times):
            try:
                with self._held(pid, folder):
                    return step()
            except ColumnsUnread as unread:
                files = unread.files
            reads.read(files)
            del files  # their bytes, before the hold is waited for
        reads.end(CHANGING)
        with self._held(pid, folder):
            return step()

    def _checked_remote(
        self,
        pid: str,
        folder: Path,
        experiment_id: str | None,
        target: str | None,
        client: str,
        reads: ColumnReads,
    ) -> RemoteTarget | None:
        """The remote host for this run, its check (``ssh``, up to ``CHECK_TIMEOUT_S``)
        already made outside every hold, so a host that does not answer holds up neither
        other runs' starts nor this project's model, and made only for a run that every
        other check passes, as spec 1 orders them (reviews of #493). ``None`` when no host
        is set."""
        if self.settings.remote is None:
            return None
        remote = _Checked(self.settings.remote, self.host_folders, self.host_checks)
        adapter = self._settled(
            pid,
            folder,
            reads,
            lambda: self._local_target(pid, folder, client, remote, reads).remote_adapter(
                self.models.model_file(pid), experiment_id, target
            ),
        )
        if adapter is not None:
            remote.check(adapter, requested=target is not None)
        return remote

    def _chain_remote(self) -> RemoteTarget | None:
        """The remote host for a chain's member, not checked yet; ``None`` when none is set."""
        if self.settings.remote is None:
            return None
        return _Checked(self.settings.remote, self.host_folders, self.host_checks)

    def _local_target(
        self,
        pid: str,
        folder: Path,
        client: str,
        remote: RemoteTarget | None,
        reads: ColumnReads,
    ) -> LocalTarget:
        return LocalTarget(
            folder / RUNS_FOLDER,
            workers=self.workers,
            limits=self.settings.limits,
            client=client,
            project_id=pid,
            adapters=self.adapters,
            on_state=self._on_state,
            on_progress=self._on_progress,
            on_live=self._on_live,
            data=read_data_index(folder / DATA_FOLDER),
            remote=remote,
            reads=reads,
        )

    def _submit(
        self,
        pid: str,
        folder: Path,
        experiment_id: str | None,
        target: str | None,
        client: str,
        remote: RemoteTarget | None,
        reads: ColumnReads,
    ) -> str:
        model_file = self.models.model_file(pid)
        local = self._local_target(pid, folder, client, remote, reads)
        with self._submitting:
            run: ServiceRun
            try:
                if _is_chain(model_file):
                    run = self._chain(pid, folder, local, model_file, experiment_id, target)
                else:
                    run = local.create(model_file, experiment_id, target=target)
                self._accept(pid, folder, run, experiment_id)
            except RunRefused as refused:
                raise _refused(refused.issues) from None
            except ExperimentChoiceError as error:
                raise _experiment_issue(error, experiment_id) from None
        return run.run_id

    def _accept(self, pid: str, folder: Path, run: ServiceRun, experiment_id: str | None) -> None:
        """Records a run just made and queues it. One that cannot be is cancelled, forgotten and
        its folder removed, so nothing of it holds the project or the service (#812)."""
        hold = contextlib.ExitStack()
        hold.enter_context(self.lifetime.hold("run"))
        with self._lock:
            self._active[run.run_id] = _Active(pid, run, hold)
        try:
            self._remember(run.run_id, pid, folder)
            self.feed.begin(run.run_id)
            self._index(folder).add(run.run_id, run.manifest["created"], experiment_id)
            self.events.run_changed(pid, run.run_id, "queued")
            self.queue.submit(run)
        except BaseException as error:
            with contextlib.suppress(Exception):  # what failed may fail again as it is told
                run.cancel()  # its state hook forgets it
            with self._lock:
                self._where.pop(run.run_id, None)
            self.ends.forget(run.folder)
            remove_tree(run.folder)
            if isinstance(error, OSError):
                raise RunRefused((refusal(run.folder.parent, error),)) from error
            raise

    def _chain(
        self,
        pid: str,
        folder: Path,
        local: LocalTarget,
        model_file: bytes,
        experiment_id: str | None,
        target: str | None,
    ) -> ChainRun:
        """A chain run of the project's chain file (spec 5 "Combining engines"; #444): it
        names no experiment and no target, since each member runs its own experiment on
        its own ``run.target``; a chain with errors is refused like a model (422)."""
        for key, value in (("experiment_id", experiment_id), ("target", target)):
            if value is not None:
                raise malformed([_chain_request_issue(key)])
        loaded = load_text(model_file, data=local.data, engines=installed_engines(self.adapters))
        if loaded.model is None:
            raise RunRefused(loaded.issues)
        chain_id: list[str] = []  # the chain run's id, once it is made
        index = self._index(folder)

        def created(member: LocalRun) -> None:
            self._member_created(pid, chain_id[0], index, member)

        with making(local.runs_root):
            run = ChainRun(
                self._member_target(pid, folder, local, created),
                model_file,
                loaded.model,
                project_id=pid,
                client=local.client,
                now=now,
                on_state=self._on_state,
                on_progress=self._on_progress,
            )
        chain_id.append(run.run_id)
        return run

    def _member_created(self, pid: str, chain: str, index: RunIndex, member: LocalRun) -> None:
        """Records a chain's new member: in the project's runs and events, and as a member
        of ``chain`` (for its cancel). A record that fails cancels and forgets the member,
        which the chain, ending E190, never got (review of #525)."""
        with self._lock:
            self._members[member.run_id] = (pid, chain, member)
        try:
            manifest = member.manifest
            index.add(member.run_id, manifest["created"], manifest["experiment_id"])
            self.events.run_changed(pid, member.run_id, "queued")
        except BaseException:
            with self._lock:
                self._members.pop(member.run_id, None)
            member.cancel()
            raise

    def _member_target(
        self, pid: str, folder: Path, local: LocalTarget, created: Callable[[LocalRun], None]
    ) -> _MemberTarget:
        """The project's target as a chain's members see it: each made, and a reuse checked,
        with the project's data read in its hold, the files decoded (#655) and the host
        checked (#493) outside it."""
        # What the last reuse check read, under its member's model file: that member's
        # ``create``, which follows it, neither reads the files nor waits for a turn again. A
        # reused member has no ``create``, and the next member's must not take its reads.
        checked: dict[bytes, ColumnReads] = {}

        def create(
            member_file: bytes,
            experiment: str | None,
            inputs: Sequence[Mapping[str, Any]] | None,
        ) -> LocalRun:
            # Each member's own host check (review of #525): ``_Checked`` keeps one answer
            # for one request, so the submit's would stand in for a later member's.
            remote = self._chain_remote()
            reads = checked.get(member_file) or ColumnReads()
            checked.clear()
            prepared = self._settled(  # the project's data as it is now (PR #182)
                pid,
                folder,
                reads,
                lambda: self._local_target(pid, folder, local.client, remote, reads).prepare(
                    member_file, experiment, chain_inputs=inputs
                ),
            )
            return local.start(prepared)  # the host's check reaches another machine

        def record(member_file: bytes, experiment: str | None) -> dict[str, Any] | None:
            # A remote member needs a remote target to be checked as one, or its reuse check
            # refuses it (E172) and it is never reused; ``result_record`` reaches no host.
            remote = self._chain_remote()
            reads = ColumnReads()
            checked.clear()
            checked[member_file] = reads
            return self._settled(
                pid,
                folder,
                reads,
                lambda: self._local_target(pid, folder, local.client, remote, reads).result_record(
                    member_file, experiment
                ),
            )

        return _MemberTarget(local.runs_root, create, record, created)

    # --- reading -----------------------------------------------------------------------

    def _view(self, manifest: Mapping[str, Any]) -> dict[str, Any]:
        """The run as the API shows it. A run still live in the feed is shown as the
        service last published it, even when its manifest is already final (it is
        finishing): its state and fraction from the feed, no end time and no error.

        ``time_limit_s`` is the limit in force for an unfinished run, which this start of the
        service read and ``settings.json`` may no longer hold (#799); ``None`` once it has
        ended, and for a chain, whose members each have it."""
        snapshot = self.feed.snapshot(manifest["run_id"])
        view = {
            "run_id": manifest["run_id"],
            "project_id": manifest.get("project_id"),
            "experiment_id": manifest.get("experiment_id"),
            "engine": _engine(manifest.get("engine")),
            "target": _text(manifest.get("target")),
            "host": _text(manifest.get("host")),
            "state": manifest["state"],
            "fraction": manifest.get("fraction"),
            "message": "",
            "created": manifest["created"],
            "started": manifest.get("started"),
            "ended": manifest.get("ended"),
            "replicating": _replicating(manifest.get("replicating")),
            "partial": _partial(manifest.get("partial")),
            "size": _size(manifest),
            "error": manifest.get("error"),
            "chain": _chain(manifest.get("chain")),
            "time_limit_s": None,
            "note": _text(manifest.get("note")),
        }
        if snapshot is not None:
            view.update(
                state=snapshot.state,
                fraction=snapshot.fraction,
                message=snapshot.message,
                ended=None,
                partial=None,
                error=None,
            )
            if snapshot.state == "queued":
                view["started"] = None
        # A chain's member is not in the feed; its manifest says that it has not ended.
        if view["state"] not in FINAL_STATES and manifest.get("chain") is None:
            view["time_limit_s"] = self.settings.limits.time_s
        return view

    def unfinished(self, pid: str) -> list[str]:
        """The ids of project ``pid``'s runs that are queued or running, in the order
        accepted (review of PR #200: a project with one is not taken off the list)."""
        with self._lock:
            return [rid for rid, active in self._active.items() if active.pid == pid]

    def runs(self, pid: str) -> list[dict[str, Any]]:
        """The runs of project ``pid`` in the order they were accepted."""
        folder = self._project(pid)
        views = []
        for rid in self._index(folder).run_ids():
            manifest = self._manifest(folder / RUNS_FOLDER / rid)
            if manifest is not None:
                self._remember(rid, pid, folder)
                views.append(self._view(manifest))
        return views

    def _manifest(self, place: Path) -> dict[str, Any] | None:
        """The manifest of the run in the folder ``place``: one that goes on has its own, which
        the disk may not have taken (#812). One that ends has the file's until its end is there
        (spec 1 "Finishing order"): a note written before it would be lost."""
        with self._lock:
            active, member = self._active.get(place.name), self._members.get(place.name)
        run = active.run if active is not None else member[2] if member is not None else None
        if run is not None and run.folder == place:
            manifest = run.manifest
            if manifest["state"] not in FINAL_STATES:
                return manifest
        return self.ends.read(place)

    def _remember(self, rid: str, pid: str, folder: Path) -> None:
        with self._lock:
            self._where[rid] = (pid, folder)
            self._where.move_to_end(rid)
            while len(self._where) > MOST_PLACES:
                self._where.popitem(last=False)

    def _known(self, rid: str) -> Path | None:
        """The project folder that run ``rid`` was in when it was last used, while its project
        is still listed there."""
        with self._lock:
            pid, folder = self._where.get(rid, (None, None))
        if pid is None or folder is None:
            return None
        try:
            return folder if self.projects.registered(pid) == folder else None
        except ServiceError as error:
            if error.status != 404:  # the list cannot be read just now
                raise
            return None

    def _search(self, rid: str) -> tuple[Path | None, list[Path]]:
        """The folder of the project whose run ``rid`` is, looked for in every available one,
        and the folders that did not answer."""
        silent_ones: list[Path] = []
        for entry in self.projects.entries():
            folder = Path(entry["path"])
            if entry["problem"] == "silent":
                silent_ones.append(folder)
            if not entry["available"]:
                continue
            try:
                self._prepare(entry["id"], folder)
            except FolderSilent:
                silent_ones.append(folder)
                continue
            if self._holds(folder, rid):
                self._remember(rid, entry["id"], folder)
                return folder, silent_ones
        return None, silent_ones

    def _holds(self, folder: Path, rid: str) -> bool:
        """Whether the project in ``folder`` has the run ``rid``; not when that cannot be
        read, which is that project's fault alone (#1028)."""
        index = self._index(folder)
        try:
            if not index.contains(rid) and (folder / RUNS_FOLDER / rid).is_dir():
                index.sync()  # a run folder the index lacks: the index is a cache
            return index.contains(rid)
        except OSError:
            _log.warning("The runs in %s cannot be read.", folder, exc_info=True)
            return False

    def find(self, rid: str) -> tuple[Path, dict[str, Any]]:
        """The folder and manifest of run ``rid``; 404 with E185 when no registered
        project has it, or its manifest cannot be read; E186 when its project's folder, or one
        that may hold it, does not answer."""
        if RUN_ID_PATTERN.fullmatch(rid) is None:
            raise _not_found(f"There is no run '{rid}'.")
        folder = self._known(rid)
        if folder is not None:
            self.projects.ask(folder)
        silent_ones: list[Path] = []
        if folder is None:
            folder, silent_ones = self._search(rid)
        if folder is None and silent_ones:
            unseen = ", ".join(f"'{each}'" for each in silent_ones)
            raise ServiceError(
                400,
                PROJECT_FOLDER,
                f"The run '{rid}' is not in the projects that answer, and these folders do not "
                f"answer: {unseen}. If one is on a network drive or a removable disk, connect it "
                "again.",
            )
        if folder is None:
            raise _not_found(f"There is no run '{rid}'.")
        place = folder / RUNS_FOLDER / rid
        manifest = self._manifest(place)
        if manifest is None:
            raise _not_found(f"The manifest of the run '{rid}' cannot be read.")
        return place, manifest

    def run(self, rid: str) -> dict[str, Any]:
        """Run ``rid`` as the API shows it."""
        return self._view(self.find(rid)[1])

    def cancel(self, rid: str) -> dict[str, Any]:
        """Cancels run ``rid``; 409 with E188 when it has ended."""
        self.find(rid)
        with self._lock:
            active = self._active.get(rid)
            member = self._members.get(rid)
        if member is not None:
            raise _not_allowed(
                f"The run '{rid}' is a member of the chain run '{member[1]}', which runs it; "
                "cancel the chain run to stop it."
            )
        if active is None or not active.run.cancel():
            raise _not_allowed(f"The run '{rid}' has ended, so it cannot be cancelled.")
        return self.run(rid)

    def keep_note(self, rid: str, note: str | None) -> dict[str, Any]:
        """Keeps ``note`` with run ``rid``, in place of the one it had, or none for ``None`` or
        blank text (#1144); the run as the API then shows it. 409 with E188 while it goes on,
        since its worker writes the manifest; 400 with E186 when the folder takes no file."""
        folder, manifest = self.find(rid)
        if self._view(manifest)["state"] not in FINAL_STATES:
            raise _not_allowed(f"The run '{rid}' has not ended, so it takes no note yet.")
        text = (note or "").strip()
        kept = {key: value for key, value in manifest.items() if key != "note"}
        if text:
            kept["note"] = text
        try:
            self.ends.write(folder, kept)
        except OSError as error:
            raise ServiceError(
                400,
                PROJECT_FOLDER,
                f"The note cannot be written in '{folder}': {error.strerror or error}.",
            ) from None
        return self._view(kept)

    def _done(self, rid: str) -> tuple[Path, dict[str, Any]]:
        """The folder and manifest of run ``rid``, which must be ``done``, or stopped with
        the results of the replications that had finished (#813)."""
        folder, manifest = self.find(rid)
        view = self._view(manifest)
        state = view["state"]
        if state != "done" and view["partial"] is None:
            raise _not_allowed(
                f"The run '{rid}' is {state}, so it has no results; they are written when it "
                "is done."
            )
        return folder, manifest

    def _run_model(self, rid: str, folder: Path, manifest: Mapping[str, Any]) -> Model:
        """The model that ran: the run folder's ``model.json``, loaded as the run loaded it
        except that its ``data`` references are not checked against the project's data
        again (the project's files may have changed or gone since; the run holds its own
        copies, and the finding rules read no data). The manifest's seed stands in for a
        seed the file leaves out. 404 with E185 when it cannot be read or loaded (a file
        changed outside the product)."""
        unreadable = _not_found(
            f"The {MODEL_FILE} of the run '{rid}' cannot be read as the model that ran, so its "
            "findings cannot be made."
        )
        try:
            document = read_json(read_model_file(folder / MODEL_FILE), unique_keys=True)
        except (OSError, ValueError):  # over the size limit, or the strict reader's refusal
            raise unreadable from None
        seed = manifest.get("seed")
        built = build_document(
            document,
            seed_source=lambda: seed if isinstance(seed, int) else 0,
            engines=installed_engines(self.adapters),
        )
        if built.model is None:
            raise unreadable
        if any(issue.severity == "error" for issue in meaning_pass(built.model, None)):
            raise unreadable
        return built.model

    def ran(self, rid: str) -> dict[str, Any]:
        """``{model}`` of run ``rid``, in any state: the model as the run read it, which the
        project's own may have moved on from; 404 with E185 when it cannot be read (#270)."""
        folder, _ = self.find(rid)
        try:
            document = read_json(read_model_file(folder / MODEL_FILE), unique_keys=True)
        except (OSError, ValueError):  # over the size limit, or the strict reader's refusal
            document = None
        if not isinstance(document, dict):
            raise _not_found(f"The {MODEL_FILE} of the run '{rid}' cannot be read.")
        return {"model": document}

    def _summary_file(self, rid: str, folder: Path) -> object:
        try:
            return read_json_file(folder / SUMMARY_FILE, MAX_SUMMARY_BYTES)
        except (OSError, ValueError):  # the strict reader's refusal is a ValueError
            raise _not_found(
                f"The {SUMMARY_FILE} of the run '{rid}' cannot be read, or holds more than "
                f"{MAX_SUMMARY_BYTES // 2**20} MiB."
            ) from None

    def _key_measure(self, model: Model) -> KeyMeasure | None:
        """What the template that the model was made from says it is about (#595)."""
        tid = model.meta.template
        if self.templates_dir is None or not isinstance(tid, str):
            return None
        found = key_measure(self.templates_dir, tid, model)
        return None if found is None else KeyMeasure(*found)

    def summary(self, rid: str, *, values: bool = True) -> dict[str, Any]:
        """``{summary, findings, issues, model_changed, made_by}`` of run ``rid``:
        ``summary.json``, the findings of ``ithax.findings`` for it and the model that ran, at
        the thresholds of ``settings.json`` read now, the W220 issues of reading them (AKS-135),
        whether the project's model has changed since (``ithax.service.model_changed``; #592),
        and which build made it (``ithax.service.made_by``; #1137). Without ``values`` it holds
        none of a plan's decisions and limits (#1120)."""
        folder, manifest = self._done(rid)
        settings = read_finding_settings(self.config_dir)
        summary, findings = self._recent.of(
            (folder / SUMMARY_FILE, folder / MODEL_FILE),
            manifest.get("seed"),
            settings.thresholds,
            make=lambda: self._found(rid, folder, manifest, settings.thresholds),
        )
        if not values:
            summary = _without_values(summary)
            findings = [
                {**item, "evidence": _without_values(item["evidence"])}
                if item["rule"] == "optimization_result"
                else item
                for item in findings
            ]
        return {
            "summary": summary,
            "findings": findings,
            "issues": [issue.as_dict() for issue in settings.issues],
            "model_changed": model_changed(
                folder, folder.parent.parent, manifest.get("experiment_id")
            ),
            "made_by": made_by(manifest),
        }

    def _found(
        self, rid: str, folder: Path, manifest: Mapping[str, Any], thresholds: Thresholds
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """The ``summary.json`` of run ``rid``, and its findings at ``thresholds``."""
        summary = self._summary_file(rid, folder)
        model = self._run_model(rid, folder, manifest)
        not_results = _not_found(
            f"The {SUMMARY_FILE} of the run '{rid}' does not hold a run's results, so its "
            "findings cannot be made."
        )
        if not isinstance(summary, dict):
            raise not_results
        try:
            findings = find(summary, model, thresholds, self._key_measure(model))
        except Exception:
            # The rules read a summary.json the product wrote; one changed outside it into
            # JSON of another layout cannot be read, which is E185, never a 500. The
            # traceback goes to the log.
            _log.warning("The findings of the run %s cannot be made.", rid, exc_info=True)
            raise not_results from None
        return summary, [finding.as_dict() for finding in findings]

    def _confidence(self, rid: str, folder: Path) -> float | None:
        """The confidence level that the run's estimates were made at; ``None`` for a run whose
        ``summary.json`` has none, as an optimization's, which has no ``replications`` either."""
        summary = self._summary_file(rid, folder)
        found = summary.get("confidence") if isinstance(summary, dict) else None
        if found is None or (is_number(found) and 0 < found < 1):
            return found
        raise _not_found(f"The {SUMMARY_FILE} of the run '{rid}' has no confidence level.")

    def table(self, rid: str, name: str, query: Mapping[str, str]) -> bytes | IO[bytes]:
        """The rows of table ``name`` of run ``rid`` that ``query`` asks for
        (``table_query.asked_part``): JSON text, or a file of CSV the caller closes."""
        form, part = asked_part(name, query)
        if name not in (*TABLE_NAMES, CONVERGENCE):
            self.find(rid)
            raise _not_found(
                f"There is no table '{name}'; a run's tables are {', '.join(TABLE_NAMES)} "
                f"and {CONVERGENCE}."
            )
        folder, _ = self._done(rid)
        stored = name
        if name == CONVERGENCE:
            stored = "replications"
            part = replace(part, confidence=self._confidence(rid, folder))
        read = read_run_table if form == "json" else write_run_csv
        try:
            return read(folder / TABLES_FOLDER / f"{stored}.parquet", name, part)
        except UnreadableTable as refused:
            raise _not_found(f"The run '{rid}' has no readable table '{name}'. {refused}") from None


class _Checked(RemoteTarget):
    """A remote target that keeps its last check's answer: ``RunService.submit`` checks the
    host outside every hold, and ``LocalTarget.create``, under them, then reuses that
    answer for the same adapter and request instead of reaching the host again (the
    review of #493). An adapter the model changed to meanwhile is checked afresh: the
    check is outside the holds for the model and data the first hold read, and a change
    made between the two holds (a run's target or engine edited, a data file imported)
    can bring it under them for that request."""

    def __init__(
        self, host: RemoteHost, folders: HostFolders, checks: HostChecks, ssh: Ssh | None = None
    ) -> None:
        super().__init__(host, folders, ssh, checks)
        self._answer: tuple[tuple[str, str, bool], tuple[Issue | None, int]] | None = None

    def check(self, adapter: EngineAdapter, *, requested: bool = False) -> tuple[Issue | None, int]:
        key = (adapter.name, adapter.version, requested)
        if self._answer is None or self._answer[0] != key:
            self._answer = (key, super().check(adapter, requested=requested))
        return self._answer[1]
