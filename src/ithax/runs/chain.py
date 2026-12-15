"""Running a chain (spec 5 "Combining engines"; #444).

A chain run runs its members in the chain's order (``Chain.order``), each as an ordinary
run on the same target, with its own adapter, run folder and manifest. Before a member runs,
each parameter a link feeds is set, in a copy of the member's model file, to the upstream
metric's mean across replications, in the upstream's first scenario. With the link's
``unit``, a plain number is written in that unit; a time or rate metric is written in
seconds or per second, as the summary holds it. The member's ``manifest.json`` gains
``chain_inputs``: for each such parameter the upstream run id, the SHA-256 of the model
file that ran, the metric, the statistic (``mean``), the value and the unit.

An upstream member is not run again when a finished run of the same model file and
experiment is in the target's runs folder: that run is reused, and the chain's manifest
says so. The chain run itself is a run folder whose manifest is an ordinary one (engine
``chain``, no experiment) with a ``chain`` record: the members in order, each with its run
id and whether it was reused. It ends ``done`` when every member is done, ``cancelled``
when cancelled, and ``failed`` with the failing member's error otherwise.
"""

from __future__ import annotations

import hashlib
import socket
import sys
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

import ithax
from ithax.model.issues import Issue, pointer
from ithax.model.model import ChainLink, Model
from ithax.runs.ids import new_run_id
from ithax.runs.manager import ExperimentChoiceError
from ithax.runs.manifest import (
    ManifestWriter,
    new_manifest,
    read_run_manifest,
    utc_text,
)
from ithax.runs.states import FINAL_STATES, JobState, check_move
from ithax.runs.tables import SUMMARY_FILE
from ithax.runs.targets import RunRefused
from ithax.strict_json import encode_json, read_json, read_json_object_file, real_in

__all__ = ["CHAIN_ENGINE", "ChainRun", "member_document"]

#: The engine name a chain run's manifest records: no adapter runs it.
CHAIN_ENGINE = "chain"
_MODEL_FILE = "model.json"


class MemberRun(Protocol):
    """What a chain needs of a member run (``ithax.runs.targets.LocalRun``)."""

    run_id: str
    folder: Path

    @property
    def state(self) -> JobState: ...
    def execute(self) -> JobState: ...
    def cancel(self) -> bool: ...


class ChainRun:
    """One chain run on a target: created ``queued``; ``execute`` runs its members.

    ``create`` is the target's ``create`` for one member's model file, experiment and
    chain inputs; it returns a run with ``run_id``, ``folder``, ``state``, ``execute`` and
    ``cancel`` (``ithax.runs.targets.LocalRun``)."""

    def __init__(
        self,
        runs_root: Path,
        chain_file: bytes,
        model: Model,
        create: Callable[[bytes, str, list[dict[str, Any]]], MemberRun],
        *,
        project_id: str | None = None,
        client: str = "",
        now: Callable[[], Any],
    ) -> None:
        assert model.chain is not None
        self._chain = model.chain
        self._document = read_json(chain_file)
        self._create = create
        self._now = now
        self._mutex = threading.RLock()
        self._cancelled = False
        self._current: MemberRun | None = None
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

    def _move(self, state: JobState, **fields: object) -> None:
        with self._mutex:
            check_move(self.state, state)
            if state == "running":
                fields["started"] = utc_text(self._now())
            if state in FINAL_STATES:
                fields["ended"] = utc_text(self._now())
            self._manifest.update(state=state, **fields)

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

    def execute(self) -> JobState:
        """Runs every member in order, then ends; a chain that is not ``queued`` is left
        as it is."""
        with self._mutex:
            if self.state != "queued":
                return self.state
            self._move("running")
        values: dict[str, dict[str, Any]] = {}  # member id -> its summary and run
        for position, member in enumerate(self._chain.order):
            ended = self._member(position, member, values)
            if ended is not None:
                return ended
        self._move("done", fraction=1.0)
        return "done"

    def _member(
        self, position: int, member: str, values: dict[str, dict[str, Any]]
    ) -> JobState | None:
        """Runs (or reuses) one member; the chain's final state when it ends the chain."""
        if self._cancelled:
            self._move("cancelled")
            return "cancelled"
        feeding = [link for link in self._chain.links if link.target == member]
        try:
            inputs = [
                _input(link, self._chain.links.index(link), values[link.source]) for link in feeding
            ]
        except _NoValue as missing:
            self._move("failed", error=missing.issue.as_dict())
            return "failed"
        document = member_document(self._document, member, inputs)
        model_file = encode_json(document)
        experiment = self._chain.member(member).experiment
        reused = None if feeding else _finished_run(self.runs_root, model_file, experiment)
        try:
            run = reused or self._create(model_file, experiment, inputs)
        except (RunRefused, ExperimentChoiceError) as refused:
            # A value passed in breaks the member's checks, such as its parameter's ``max``.
            issues = getattr(refused, "issues", ())
            error = issues[0].as_dict() if issues else {"code": "E184", "message": str(refused)}
            error["message"] = f"Member {member!r} of the chain was refused: {error['message']}"
            self._move("failed", error=error)
            return "failed"
        with self._mutex:
            self._record(position, run.run_id, reused is not None)
            if reused is None:
                # A cancel from here on reaches the member; one made since the check above
                # cancels it while it is still queued, so it never starts.
                self._current = run
                if self._cancelled:
                    run.cancel()
        if reused is None:
            ended = self._execute(member, run)
            if ended is not None:
                return ended
        return self._keep(member, run, values)

    def _execute(self, member: str, run: MemberRun) -> JobState | None:
        """Runs one member; the chain's final state when the member did not end ``done``."""
        run.execute()
        with self._mutex:
            self._current = None
        if run.state == "cancelled" or self._cancelled:
            self._move("cancelled")
            return "cancelled"
        if run.state != "done":
            error = dict((read_run_manifest(run.folder) or {}).get("error") or {})
            error["message"] = f"Member {member!r} of the chain failed: " + str(
                error.get("message", "")
            )
            self._move("failed", error=error)
            return "failed"
        return None

    def _keep(
        self, member: str, run: MemberRun, values: dict[str, dict[str, Any]]
    ) -> JobState | None:
        """Keeps a done member's results for the links from it; ``failed`` when a member
        something feeds from has results that cannot be read."""
        try:
            values[member] = {
                "run_id": run.run_id,
                "model_sha256": hashlib.sha256((run.folder / _MODEL_FILE).read_bytes()).hexdigest(),
                "summary": read_json_object_file(run.folder / SUMMARY_FILE),
            }
        except (OSError, ValueError):  # UnreadableJSON is a ValueError
            if any(link.source == member for link in self._chain.links):
                issue = _no_value(member, run.run_id, "its results cannot be read", "")
                self._move("failed", error=issue.as_dict())
                return "failed"
        return None

    def _record(self, position: int, run_id: str, reused: bool) -> None:
        chain = self._manifest.data["chain"]
        members = [dict(item) for item in chain["members"]]
        members[position].update(run_id=run_id, reused=reused)
        fraction = position / len(members)
        self._manifest.update(chain={**chain, "members": members}, fraction=fraction)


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
    copied = read_json(encode_json(raw["model"]))  # a deep copy
    assert isinstance(copied, dict)
    document: dict[str, Any] = copied
    for item in inputs:
        parameter = document["parameters"][item["parameter"]]
        value = item["value"]
        # A summary's units (``s``, ``1/s``) and a link's are spec 1 units, so the value is
        # written as a quantity the member's file reads.
        quantity = parameter["type"] == "quantity"
        parameter["value"] = f"{value!r} {item['unit']}" if quantity else value
    return document


def _finished_run(runs_root: Path, model_file: bytes, experiment: str) -> MemberRun | None:
    """A finished run of the same model file and experiment in ``runs_root``, newest
    first, as a reused member, or ``None``."""
    for folder in sorted(runs_root.iterdir(), reverse=True):
        manifest = read_run_manifest(folder)
        if manifest is None or manifest["state"] != "done":
            continue
        try:
            same = (folder / _MODEL_FILE).read_bytes() == model_file
        except OSError:
            continue
        if same and manifest["experiment_id"] == experiment:
            return _Finished(manifest["run_id"], folder)
    return None


class _Finished:
    """A member run reused from an earlier chain run: done, so never run or cancelled."""

    def __init__(self, run_id: str, folder: Path) -> None:
        self.run_id = run_id
        self.folder = folder

    @property
    def state(self) -> JobState:
        return "done"

    def execute(self) -> JobState:
        return "done"

    def cancel(self) -> bool:
        return False
