"""Running a chain (spec 5 "Combining engines"; #444).

A chain run runs its members in the chain's order (``Chain.order``), each as an ordinary
run on the same target, with its own adapter, run folder and manifest. Before a member runs,
each parameter a link feeds is set, in a copy of the member's model file, to the upstream
metric's mean across replications, in the upstream's first scenario. With the link's
``unit``, a plain number is written in that unit; a time or rate metric is written in
seconds or per second, as the summary holds it. The member's ``manifest.json`` gains
``chain_inputs``: for each such parameter the upstream run id, the SHA-256 of the model
file that ran, the metric, the statistic (``mean``), the value and the unit.

An upstream member is not run again when a ``done`` run in the target's runs folder has the
same model file and the same result record (``manifest.RESULT_KEYS``: experiment, engine and
generator versions, the digest of Ithax's code, data digests and the rest) and a
``summary.json`` that can be read: that run is reused, and the chain's manifest says so. The
chain run itself is a run folder whose manifest is an ordinary one (engine ``chain``, no
experiment) with a ``chain`` record: the members in order, each with its run id and whether it
was reused. It ends ``done`` when every member is done, ``cancelled`` when cancelled, and
``failed`` with the failing member's issue, at its place in the chain file, otherwise; any
other error of its own fails it with E190, or E560 when the disk is full (#812).
"""

from __future__ import annotations

import copy
import hashlib
import socket
import sys
import threading
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import ithax
from ithax.model.bounded_child import ChildrenEnded
from ithax.model.issues import Issue, pointer
from ithax.model.loading.chain import in_member
from ithax.model.model import ChainLink, Model
from ithax.model.model_file import member_file, read_model_file
from ithax.runs.disk import abandon, issue_of
from ithax.runs.ids import new_run_id
from ithax.runs.lock import LOCK_FILE, RunLock, take_lock
from ithax.runs.manager import ExperimentChoiceError
from ithax.runs.manifest import (
    ManifestWriter,
    new_manifest,
    read_run_manifest,
    result_record,
    utc_text,
)
from ithax.runs.run_log import RunLog
from ithax.runs.states import FINAL_STATES, JobState, check_move
from ithax.runs.tables import MAX_SUMMARY_BYTES, SUMMARY_FILE
from ithax.runs.targets import RunRefused
from ithax.strict_json import read_json, read_json_object_file, real_in

__all__ = ["CHAIN_ENGINE", "ChainRun", "ChainTarget", "MemberRun", "member_document"]

#: The engine name a chain run's manifest records: no adapter runs it.
CHAIN_ENGINE = "chain"
_MODEL_FILE = "model.json"


class MemberRun(Protocol):
    """What a chain needs of a member run (``ithax.runs.targets.LocalRun``)."""

    run_id: str
    folder: Path

    @property
    def state(self) -> JobState: ...
    @property
    def error(self) -> object: ...
    def execute(self) -> JobState: ...
    def cancel(self) -> bool: ...
    def interrupt(self) -> None: ...


class ChainTarget(Protocol):
    """What a chain needs of its run target (``ithax.runs.targets.LocalTarget``)."""

    runs_root: Path

    def create(
        self,
        model_file: bytes,
        experiment_id: str | None = None,
        *,
        chain_inputs: Sequence[Mapping[str, Any]] | None = None,
    ) -> MemberRun: ...
    def result_record(
        self, model_file: bytes, experiment_id: str | None
    ) -> dict[str, Any] | None: ...


class ChainRun:
    """One chain run on ``target``: created ``queued``; ``execute`` runs its members, each
    through the target's ``create``."""

    def __init__(
        self,
        target: ChainTarget,
        chain_file: bytes,
        model: Model,
        *,
        project_id: str | None = None,
        client: str = "",
        now: Callable[[], Any],
        on_state: Callable[[ChainRun, JobState], None] | None = None,
        on_progress: Callable[[ChainRun, float, str], None] | None = None,
    ) -> None:
        assert model.chain is not None
        self._chain = model.chain
        self._document = read_json(chain_file, unique_keys=True)
        self._target = target
        self._now = now
        # Told of each state the chain moves to, as a run target's ``on_state`` is.
        self._on_state = on_state
        # Told of the chain's progress as each member starts or is reused (review of #525).
        self._on_progress = on_progress
        self._mutex = threading.RLock()
        self._cancelled = False
        self._interrupted = False  # the service is stopping: E191, not ``cancelled``
        self._current: MemberRun | None = None
        runs_root = target.runs_root
        runs_root.mkdir(parents=True, exist_ok=True)
        while True:  # bound: a fresh run id each pass; ids repeat rarely
            created = now()
            run_id = new_run_id(created)
            folder = runs_root / run_id
            try:
                folder.mkdir()
            except FileExistsError:
                continue
            break
        self.run_id = run_id
        self.folder = folder
        self.runs_root = runs_root
        # Held until the chain is final, as a run's is, so ``recover_interrupted`` leaves a
        # live chain alone and marks one whose process is gone (review of #519).
        self._lock: RunLock | None = None
        try:
            self._lock = take_lock(folder / LOCK_FILE)
            self._write_start(model, chain_file, created, project_id, client)
        except BaseException:
            abandon(folder, self._lock)
            raise

    def _write_start(
        self,
        model: Model,
        chain_file: bytes,
        created: datetime,
        project_id: str | None,
        client: str,
    ) -> None:
        """Writes the chain file and the ``queued`` manifest into the new folder."""
        folder = self.folder
        run_id = self.run_id
        (folder / _MODEL_FILE).write_bytes(chain_file)
        manifest = new_manifest(
            run_id=run_id,
            project_id=project_id,
            experiment_id=None,
            scenario_ids=[],
            created=created,
            host=socket.gethostname(),
            client=client,
            engine_name=CHAIN_ENGINE,
            engine_version=ithax.__version__,
            format_version=model.format_version,
            seed=None,
            fidelity=model.run.fidelity if isinstance(model.run.fidelity, str) else "",
        )
        manifest["chain"] = {
            "members": [
                {
                    "id": member,
                    "experiment_id": self._chain.member(member).experiment,
                    "run_id": None,
                    "reused": False,
                }
                for member in self._chain.order
            ]
        }
        self._manifest = ManifestWriter(folder, manifest)

    @property
    def state(self) -> JobState:
        state: JobState = self._manifest.data["state"]
        return state

    @property
    def manifest(self) -> dict[str, Any]:
        return self._manifest.data

    @property
    def is_written(self) -> bool:
        """As ``LocalRun.is_written``."""
        return self._manifest.is_written

    def _move(self, state: JobState, **fields: object) -> None:
        """Moves the chain to ``state`` and writes the manifest; a final state releases
        the lock, as ``LocalRun.move`` does."""
        with self._mutex:
            check_move(self.state, state)
            if state == "running":
                fields["started"] = utc_text(self._now())
            if state in FINAL_STATES:
                fields["ended"] = utc_text(self._now())
            self._manifest.update(state=state, **fields)
            if state in FINAL_STATES:
                self._release()
            if self._on_state is not None:
                self._on_state(self, state)

    def _release(self) -> None:
        with self._mutex:
            if self._lock is not None:
                self._lock.release(remove=True)
                self._lock = None

    def _fail(self, issue: Issue) -> JobState:
        self._move("failed", error=issue.as_dict())
        return "failed"

    def _stop(self) -> JobState:
        """Ends a chain whose cancel was taken: ``cancelled``, or ``failed`` with E191 when
        the service is stopping (``interrupt``)."""
        if self._interrupted:
            return self._fail(_interrupted())
        self._move("cancelled")
        return "cancelled"

    def interrupt(self) -> None:
        """Stops the chain because the service is stopping: as ``cancel``, but the chain
        ends ``failed`` with E191, and so does its running member (``LocalRun.interrupt``;
        spec 3 "Runs outlive the interface"). A finished chain is left as it is."""
        with self._mutex:
            if self.state in FINAL_STATES:
                return
            self._interrupted = True
            self._cancelled = True
            if self.state == "queued":
                self._stop()
                return
            current = self._current
        if current is not None:
            current.interrupt()

    def cancel(self) -> bool:
        """Cancels the chain: a queued chain at once, a running one through its member."""
        with self._mutex:
            if self.state == "queued":
                self._cancelled = True
                self._move("cancelled")
                return True
            if self.state != "running":
                return False
            self._cancelled = True
            current = self._current
        if current is not None:
            current.cancel()
        return True

    def refuse(self, issue: Issue, details: str) -> None:
        """As ``LocalRun.refuse``: a chain still ``queued`` ends ``failed`` with ``issue``."""
        with self._mutex:
            if self.state != "queued":
                return
            RunLog(self.folder).write(self._now(), details)
            try:
                self._fail(issue)
            finally:
                self._release()  # as in ``execute``

    def execute(self) -> JobState:
        """Runs every member in order, then ends; a chain that is not ``queued`` is left
        as it is."""
        with self._mutex:
            if self.state != "queued":
                return self.state
            self._move("running")
        try:
            return self._drive()
        finally:
            # Every way out of ``execute`` lets go of the lock, even a manifest write that
            # failed: the chain is final, or its process can no longer end it.
            self._release()

    def _drive(self) -> JobState:
        """``execute`` once the chain is ``running``."""
        try:
            return self._members()
        except ChildrenEnded:
            # The service's stop ended the child reading a member's data, before the member
            # was created: the chain is interrupted, whether or not ``interrupt`` reached it
            # (second review of PR #685).
            self._interrupted = True
            return self._stop()
        except Exception as error:
            # Not a member's error (a member ends on its own) but the chain's, such as a
            # full disk: the chain must still end, or it would stay ``running`` (AKS-112).
            details = traceback.format_exc()
            with self._mutex:
                if self.state in FINAL_STATES:
                    raise
                current, self._current = self._current, None
            if current is not None:
                current.cancel()  # created but not yet run: it ends ``cancelled``
            RunLog(self.folder).write(self._now(), f"the chain run raised:\n{details}")
            return self._fail(issue_of(error) or _chain_error())

    def _members(self) -> JobState:
        values: dict[str, dict[str, Any]] = {}  # member id -> its summary and run
        for position, member in enumerate(self._chain.order):
            ended = self._member(position, member, values)
            if ended is not None:
                return ended
        with self._mutex:
            # A cancel taken while the last member was reused or its results kept reached
            # no check above; it still ends the chain (review of #519).
            if self._cancelled:
                return self._stop()
            self._move("done", fraction=1.0)
        return "done"

    def _member(
        self, position: int, member: str, values: dict[str, dict[str, Any]]
    ) -> JobState | None:
        """Runs (or reuses) one member; the chain's final state when it ends the chain."""
        if self._cancelled:
            return self._stop()
        feeding = [link for link in self._chain.links if link.target == member]
        try:
            inputs = [
                _input(link, self._chain.links.index(link), values[link.source]) for link in feeding
            ]
        except _NoValue as missing:
            return self._fail(missing.issue)
        model_file = member_file(member_document(self._document, member, inputs))
        if isinstance(model_file, Issue):  # over the size limit (#564)
            return self._fail(self._in_member(member, model_file, "was refused"))
        experiment = self._chain.member(member).experiment
        reused = None if feeding else self._finished(model_file, experiment)
        try:
            run = reused or self._target.create(model_file, experiment, chain_inputs=inputs)
        except RunRefused as refused:
            if self._cancelled:  # it ended the member's host check, which refused the member
                return self._stop()
            # A value passed in breaks the member's checks, such as its parameter's ``max``.
            return self._fail(self._in_member(member, refused.issues[0], "was refused"))
        except ExperimentChoiceError as refused:
            return self._fail(self._experiment_refused(member, str(refused)))
        with self._mutex:
            if reused is None:
                # A cancel from here on reaches the member; one made since the check above
                # cancels it while it is still queued, so it never starts. Set before the
                # manifest write, so a write that fails leaves the member to the guard in
                # ``execute``, which cancels it (review of #519).
                self._current = run
                if self._cancelled:
                    run.cancel()
            self._record(position, run.run_id, reused is not None)
        if reused is None:
            ended = self._execute(member, run)
            if ended is not None:
                return ended
        return self._keep(member, run, values)

    def _finished(self, model_file: bytes, experiment: str) -> MemberRun | None:
        """A ``done`` run in the runs folder, the newest, of the same model file whose
        ``result_record`` equals the one a new run would have, as a reused member."""
        record = self._target.result_record(model_file, experiment)
        if record is None:
            return None  # ``create`` refuses it and says why
        for folder in sorted(self.runs_root.iterdir(), reverse=True):
            manifest = read_run_manifest(folder)
            if manifest is None or manifest["state"] != "done":
                continue
            if result_record(manifest) != record:
                continue
            try:
                same = read_model_file(folder / _MODEL_FILE) == model_file
                if same:  # results that cannot be read are made again (#1019)
                    read_json_object_file(folder / SUMMARY_FILE, MAX_SUMMARY_BYTES)
            except (OSError, ValueError):  # UnreadableJSON and ModelFileTooLarge are
                continue
            if same:
                return _Finished(manifest["run_id"], folder)
        return None

    def _index(self, member: str) -> int:
        """The member's place in the chain file's ``models``."""
        assert isinstance(self._document, dict)  # a chain file that loaded
        return next(
            index for index, item in enumerate(self._document["models"]) if item["id"] == member
        )

    def _in_member(self, member: str, issue: Issue, verb: str) -> Issue:
        """A member's ``issue`` as the chain's error: at its place in the chain file, its
        message naming the member."""
        moved = in_member(issue, self._index(member))
        return replace(moved, message=f"Member {member!r} of the chain {verb}: {moved.message}")

    def _experiment_refused(self, member: str, why: str) -> Issue:
        return Issue(
            code="E422",
            component=None,
            path=pointer("models", self._index(member), "experiment"),
            message=f"Member {member!r} of the chain was refused: {why}",
            hint="Name an experiment the member's model has.",
        )

    def _execute(self, member: str, run: MemberRun) -> JobState | None:
        """Runs one member; the chain's final state when the member did not end ``done``."""
        run.execute()
        with self._mutex:
            self._current = None
        if run.state == "cancelled" or self._cancelled:
            return self._stop()
        if run.state != "done":
            issue = Issue.from_found(run.error) or _unreadable_error(run.run_id)
            return self._fail(self._in_member(member, issue, "failed"))
        return None

    def _keep(
        self, member: str, run: MemberRun, values: dict[str, dict[str, Any]]
    ) -> JobState | None:
        """Keeps a done member's results for the links from it; ``failed`` when a member
        something feeds from has results that cannot be read."""
        try:
            ran = read_model_file(run.folder / _MODEL_FILE)
            values[member] = {
                "run_id": run.run_id,
                "model_sha256": hashlib.sha256(ran).hexdigest(),
                "summary": read_json_object_file(run.folder / SUMMARY_FILE, MAX_SUMMARY_BYTES),
            }
        except (OSError, ValueError):  # UnreadableJSON and ModelFileTooLarge are
            if any(link.source == member for link in self._chain.links):
                return self._fail(_no_value(member, run.run_id, "its results cannot be read", ""))
        return None

    def _record(self, position: int, run_id: str, reused: bool) -> None:
        chain = self._manifest.data["chain"]
        members = [dict(item) for item in chain["members"]]
        members[position].update(run_id=run_id, reused=reused)
        fraction = position / len(members)
        self._manifest.update(chain={**chain, "members": members}, fraction=fraction)
        if self._on_progress is not None:
            member = members[position]["id"]
            verb = "Reusing" if reused else "Running"
            message = f"{verb} member '{member}' ({position + 1} of {len(members)})"
            self._on_progress(self, fraction, message)


def _chain_error() -> Issue:
    """E190: the chain run itself raised (its details are in its ``log.txt``)."""
    return Issue(
        code="E190",
        component=None,
        path="",
        message="The chain run stopped with an error of its own, so it failed.",
        hint="The details are in log.txt in the chain run's folder; run the chain again.",
    )


def _interrupted() -> Issue:
    """E191: the chain was stopped because the service stopped."""
    return Issue(
        code="E191",
        component=None,
        path="",
        message="The chain run was interrupted by a service restart.",
        hint="Run the chain again; a member nothing feeds that finished is reused.",
    )


def _unreadable_error(run_id: str) -> Issue:
    """E190: a member's run failed and left no error that can be read."""
    return Issue(
        code="E190",
        component=None,
        path="",
        message=f"its run {run_id} failed and left no error that can be read",
        hint="The details are in log.txt in the member's run folder.",
    )


class _NoValue(Exception):
    """A link's upstream run gave no value to pass (spec 5 "Combining engines"; #444)."""

    def __init__(self, issue: Issue) -> None:
        super().__init__(issue.message)
        self.issue = issue


def _no_value(member: str, run_id: str, why: str, path: str) -> Issue:
    """E422: what member ``member`` (run ``run_id``) should pass cannot be passed."""
    return Issue(
        code="E422",
        component=None,
        path=path,
        message=f"Member {member!r} of the chain (run {run_id}) gave no value to pass on: {why}.",
        hint="Open that run's results; a metric with no observations has no mean to pass.",
    )


def _input(link: ChainLink, index: int, upstream: Mapping[str, Any]) -> dict[str, Any]:
    """What one link passes: the upstream metric's mean in its one scenario. Raises
    ``_NoValue`` when the summary holds no finite mean for it (a metric with no
    observations, or a summary changed on disk)."""
    metric: object = None
    try:
        scenario = next(iter(upstream["summary"]["scenarios"].values()))
        metric = scenario["metrics"][link.metric]
    except (AttributeError, KeyError, StopIteration, TypeError):
        pass
    mean = metric.get("mean") if isinstance(metric, dict) else None
    unit = metric.get("unit") if isinstance(metric, dict) else None
    value = real_in(mean, -sys.float_info.max, sys.float_info.max)
    if value is None or (link.unit is None and not isinstance(unit, str)):
        why = f"its summary holds no finite mean of {link.metric!r}"
        raise _NoValue(_no_value(link.source, upstream["run_id"], why, pointer("links", index)))
    return {
        "parameter": link.parameter,
        "run_id": upstream["run_id"],
        "model_sha256": upstream["model_sha256"],
        "member": link.source,
        "metric": link.metric,
        "statistic": "mean",
        "value": mean,
        "unit": link.unit if link.unit is not None else unit,
    }


def member_document(
    chain_document: object, member: str, inputs: list[dict[str, Any]]
) -> dict[str, Any]:
    """A member's model file with each linked parameter's ``value`` set from ``inputs``."""
    assert isinstance(chain_document, dict)
    raw = next(item for item in chain_document["models"] if item["id"] == member)
    document: dict[str, Any] = copy.deepcopy(raw["model"])
    for item in inputs:
        parameter = document["parameters"][item["parameter"]]
        value = item["value"]
        # A summary's units (``s``, ``1/s``) and a link's are spec 1 units, so the value is
        # written as a quantity the member's file reads.
        quantity = parameter["type"] == "quantity"
        parameter["value"] = f"{value!r} {item['unit']}" if quantity else value
    return document


class _Finished:
    """A member run reused from an earlier chain run: done, so never run or cancelled."""

    def __init__(self, run_id: str, folder: Path) -> None:
        self.run_id = run_id
        self.folder = folder

    @property
    def state(self) -> JobState:
        return "done"

    @property
    def error(self) -> object:
        return None

    def execute(self) -> JobState:
        return "done"

    def cancel(self) -> bool:
        return False

    def interrupt(self) -> None:
        return None
