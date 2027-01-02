"""A chain run's faults, cancels and reuse (spec 5 "Combining engines"; review of #519).

Each test kills one mutant of ``ithax.runs.chain`` the first tests let live: reuse of a
run that is not ``done``, of another experiment, of other project data or another engine
version; a cancel that does not reach a running member or that lands as a member ends; a
member that fails; and an error of the chain's own that would leave it ``running``.
"""

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from dummy_adapters import FailingAdapter, SlowAdapter
from test_chain_runs import cafe, chain_file, chain_run
from test_snapshots import data_ref, imported, minutes_column, shop

from ithax.model.data import DataIndex
from ithax.model.issues import Issue
from ithax.model.loading import load_text
from ithax.runs import chain as chain_module
from ithax.runs.chain import ChainRun, MemberRun
from ithax.runs.lock import LOCK_FILE, is_held
from ithax.runs.manager import ExperimentChoiceError
from ithax.runs.manifest import read_manifest, result_record, write_manifest
from ithax.runs.states import JobState
from ithax.runs.targets import LocalRun, LocalTarget, now, recover_interrupted
from ithax.strict_json import encode_json

WAIT_S = 60.0


def wait_for(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_S
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)  # sleep: polls a run in another thread until the deadline


def upstream_of(tmp_path: Path, raw: bytes, target: LocalTarget | None = None) -> Path:
    """Runs the chain once; the folder of its first member's run."""
    first = chain_run(tmp_path, raw, target)
    assert first.execute() == "done", first.manifest.get("error")
    run_id: str = first.manifest["chain"]["members"][0]["run_id"]
    return tmp_path / run_id


def edit_manifest(folder: Path, **fields: Any) -> None:
    manifest = read_manifest(folder)
    manifest.update(fields)
    write_manifest(folder, manifest)


def reused_again(tmp_path: Path, raw: bytes, target: LocalTarget | None = None) -> bool:
    again = chain_run(tmp_path, raw, target)
    assert again.execute() == "done", again.manifest.get("error")
    reused: bool = again.manifest["chain"]["members"][0]["reused"]
    return reused


# --- reuse ------------------------------------------------------------------------------


def test_an_unchanged_upstream_is_reused_and_a_changed_record_is_not(tmp_path: Path) -> None:
    raw = chain_file()
    upstream = upstream_of(tmp_path, raw)
    assert reused_again(tmp_path, raw) is True
    edit_manifest(upstream, engine={"name": "simpy", "version": "0.0.1"})
    assert reused_again(tmp_path, raw) is False  # the run just made is reused from now on


@pytest.mark.parametrize(
    "fields",
    [
        {"state": "failed", "error": None},
        {"state": "cancelled"},
        {"experiment_id": "other"},
        {"product_version": "0.0.0"},
        {"code_sha256": "0" * 64},
        {"code_sha256": None},
        {"generator": {"name": "PCG64DXSM", "numpy_version": "0.0.0"}},
        {"optimizer": {"name": "optuna", "version": "0.0.0"}},
    ],
    ids=[
        "failed",
        "cancelled",
        "another experiment",
        "another Ithax",
        "another build of Ithax",
        "a build that recorded no digest",
        "another numpy",
        "another optimizer",
    ],
)
def test_a_run_that_differs_is_not_reused(tmp_path: Path, fields: dict[str, Any]) -> None:
    raw = chain_file()
    upstream = upstream_of(tmp_path, raw)
    edit_manifest(upstream, **fields)
    again = chain_run(tmp_path, raw)
    assert again.execute() == "done"
    first = again.manifest["chain"]["members"][0]
    assert first["reused"] is False and first["run_id"] != upstream.name


def data_chain(minutes: dict[str, Any]) -> bytes:
    upstream = shop(minutes)
    upstream["format_version"] = "0.18"
    return encode_json(
        {
            "format_version": "0.18",
            "meta": {"name": "Data then a cafe"},
            "domain": "chain",
            "models": [
                {"id": "first", "experiment": "base", "model": upstream},
                {"id": "second", "experiment": "base", "model": cafe()},
            ],
            "links": [
                {
                    "from": {"model": "first", "metric": "till.utilization"},
                    "to": {"model": "second", "parameter": "service"},
                    "unit": "min",
                }
            ],
        }
    )


def data_run(tmp_path: Path, raw: bytes, data: DataIndex) -> ChainRun:
    loaded = load_text(raw, data=data)
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    return ChainRun(LocalTarget(tmp_path / "runs", data=data), raw, loaded.model, now=now)


def test_a_run_of_other_project_data_is_not_reused(tmp_path: Path) -> None:
    """The reviewer's case: the same file bytes read another ``times.csv``."""
    raw = data_chain(data_ref("times.csv", "minutes"))
    data = imported(tmp_path, "times.csv", minutes_column(), {"minutes": "min"})
    first = data_run(tmp_path, raw, data)
    assert first.execute() == "done", first.manifest.get("error")
    same = data_run(tmp_path, raw, data)
    assert same.execute() == "done"
    assert same.manifest["chain"]["members"][0]["reused"] is True
    changed = imported(tmp_path, "times.csv", minutes_column(300), {"minutes": "min"})
    again = data_run(tmp_path, raw, changed)
    assert again.execute() == "done"
    assert again.manifest["chain"]["members"][0]["reused"] is False


def test_the_reuse_record_is_the_one_a_run_writes(tmp_path: Path) -> None:
    """``LocalTarget.result_record`` and a run's manifest read one helper, so they agree."""
    data = imported(tmp_path, "times.csv", minutes_column(), {"minutes": "min"})
    target = LocalTarget(tmp_path / "runs", data=data)
    model_file = encode_json(shop(data_ref("times.csv", "minutes")))
    run = target.create(model_file, "base")
    record = target.result_record(model_file, "base")
    assert record == result_record(read_manifest(run.folder))
    assert record is not None and record["data_files"] and record["engine"]["name"] == "simpy"
    assert target.result_record(model_file, "missing") is None


# --- failure ----------------------------------------------------------------------------


def test_a_member_whose_engine_fails_fails_the_chain(tmp_path: Path) -> None:
    target = LocalTarget(tmp_path, adapters={"dummy": FailingAdapter()})
    run = chain_run(tmp_path, chain_file(), target)
    assert run.execute() == "failed"
    error = run.manifest["error"]
    assert (error["code"], error["path"]) == ("E190", "/models/0/model")
    assert error["message"].startswith("Member 'first' of the chain failed: ")
    assert run.manifest["chain"]["members"][1]["run_id"] is None


class Wrapped:
    """A member run whose ``execute`` is replaced; everything else is the real run's."""

    def __init__(self, run: LocalRun, execute: Callable[[LocalRun], JobState]) -> None:
        self.run = run
        self.run_id = run.run_id
        self.folder = run.folder
        self._execute = execute
        self.cancels = 0

    @property
    def state(self) -> JobState:
        return self.run.state

    @property
    def error(self) -> object:
        return self.run.error

    def execute(self) -> JobState:
        return self._execute(self.run)

    def cancel(self) -> bool:
        self.cancels += 1
        return self.run.cancel()


def wrapping(tmp_path: Path, execute: Callable[[LocalRun], JobState]) -> tuple[Any, list[Wrapped]]:
    made: list[Wrapped] = []

    class Target(LocalTarget):
        def create(self, *args: Any, **options: Any) -> Any:
            made.append(Wrapped(super().create(*args, **options), execute))
            return made[-1]

    return Target(tmp_path), made


class FakeFailed(Wrapped):
    @property
    def state(self) -> JobState:
        return "failed"


def test_a_member_that_failed_without_a_readable_error_fails_the_chain_with_e190(
    tmp_path: Path,
) -> None:
    made: list[Wrapped] = []

    class Target(LocalTarget):
        def create(self, *args: Any, **options: Any) -> Any:
            made.append(FakeFailed(super().create(*args, **options), lambda run: "failed"))
            return made[-1]

    run = chain_run(tmp_path, chain_file(), Target(tmp_path))
    assert run.execute() == "failed"
    error = run.manifest["error"]
    assert (error["code"], error["path"]) == ("E190", "/models/0/model")
    assert "left no error that can be read" in error["message"]


def test_an_error_of_the_chain_s_own_ends_it_failed(tmp_path: Path) -> None:
    """The reviewer's case: ``create`` raises ``OSError(28)``; the chain does not stay
    ``running``."""

    class Full(LocalTarget):
        def create(self, *args: Any, **options: Any) -> LocalRun:
            raise OSError(28, "No space left on device")

    run = chain_run(tmp_path, chain_file(), Full(tmp_path))
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["state"] == "failed"
    error = run.manifest["error"]
    assert (error["code"], error["path"]) == ("E560", "")
    assert "No space left on device" in (run.folder / "log.txt").read_text(encoding="utf-8")


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="needs /dev/full")
def test_a_chain_ends_failed_when_its_log_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Third review of #686: the disk is full for ``log.txt`` too."""

    def full() -> JobState:
        raise OSError(28, "No space left on device")

    run = chain_run(tmp_path, chain_file())
    monkeypatch.setattr(run, "_members", full)
    (run.folder / "log.txt").symlink_to("/dev/full")
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["state"] == "failed"


def test_a_member_left_created_by_an_error_is_cancelled(tmp_path: Path) -> None:
    def raises(run: LocalRun) -> JobState:
        raise RuntimeError("the chain's own fault")

    target, made = wrapping(tmp_path, raises)
    run = chain_run(tmp_path, chain_file(), target)
    assert run.execute() == "failed"
    [member] = made
    assert member.cancels == 1 and member.run.state == "cancelled"


def test_an_experiment_the_target_refuses_fails_the_chain_with_e422(tmp_path: Path) -> None:
    class Refusing(LocalTarget):
        def create(self, *args: Any, **options: Any) -> LocalRun:
            raise ExperimentChoiceError("unknown", "there is no experiment 'base'")

    run = chain_run(tmp_path, chain_file(), Refusing(tmp_path))
    assert run.execute() == "failed"
    error = run.manifest["error"]
    assert (error["code"], error["path"]) == ("E422", "/models/0/experiment")
    assert set(error) == {"code", "severity", "component", "path", "message", "hint"}


# --- cancel -----------------------------------------------------------------------------


def test_a_cancel_reaches_the_running_member(tmp_path: Path) -> None:
    target = LocalTarget(tmp_path, adapters={"dummy": SlowAdapter()})
    run = chain_run(tmp_path, chain_file(), target)
    thread = threading.Thread(target=run.execute)
    thread.start()

    def member() -> Path | None:
        found = run.manifest["chain"]["members"][0]["run_id"]
        return None if found is None else tmp_path / found

    wait_for(lambda: (folder := member()) is not None and read_manifest(folder)["fraction"] > 0)
    assert run.cancel() is True
    thread.join(timeout=10)  # SlowAdapter runs 30 s unless the cancel reaches it
    assert not thread.is_alive()
    assert run.state == "cancelled"
    folder = member()
    assert folder is not None and read_manifest(folder)["state"] == "cancelled"


def test_a_cancel_as_the_last_member_ends_cancels_the_chain(tmp_path: Path) -> None:
    holder: list[ChainRun] = []

    def then_cancel(member: LocalRun) -> JobState:
        state = member.execute()
        if len(made) == 2:  # the last member: no later member's check would see the cancel
            holder[0].cancel()
        return state

    target, made = wrapping(tmp_path, then_cancel)
    run = chain_run(tmp_path, chain_file(), target)
    holder.append(run)
    assert run.execute() == "cancelled"
    assert [member.state for member in made] == ["done", "done"]


def test_a_cancel_while_a_member_is_reused_stops_the_next(tmp_path: Path) -> None:
    raw = chain_file()
    upstream_of(tmp_path, raw)
    holder: list[ChainRun] = []

    class Cancelling(LocalTarget):
        def result_record(self, *args: Any) -> dict[str, Any] | None:
            record = super().result_record(*args)
            holder[0].cancel()
            return record

    run = chain_run(tmp_path, raw, Cancelling(tmp_path))
    holder.append(run)
    assert run.execute() == "cancelled"
    first, second = run.manifest["chain"]["members"]
    assert first["reused"] is True and second["run_id"] is None


def test_a_member_run_satisfies_the_protocol(tmp_path: Path) -> None:
    member: MemberRun = LocalTarget(tmp_path).create(encode_json(cafe()), "base")
    assert member.state == "queued"


# --- the rest of the run manager -----------------------------------------------------------


def test_a_run_id_taken_already_is_passed_over(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = iter(["20261215T000000Z-aaaa", "20261215T000000Z-aaaa", "20261215T000000Z-bbbb"])
    monkeypatch.setattr(chain_module, "new_run_id", lambda created: next(ids))
    first = chain_run(tmp_path, chain_file())
    second = chain_run(tmp_path, chain_file())
    assert (first.run_id, second.run_id) == ("20261215T000000Z-aaaa", "20261215T000000Z-bbbb")


def test_an_error_after_the_chain_ended_is_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fault once the chain is final has no state left to record, so it is raised."""
    run = chain_run(tmp_path, chain_file())

    def ends_then_raises() -> JobState:
        run._move("cancelled")
        raise RuntimeError("after the end")

    monkeypatch.setattr(run, "_members", ends_then_raises)
    with pytest.raises(RuntimeError, match="after the end"):
        run.execute()
    assert run.state == "cancelled"


def test_a_member_the_target_would_refuse_is_never_reused(tmp_path: Path) -> None:
    raw = chain_file()
    upstream_of(tmp_path, raw)

    class NoRecord(LocalTarget):
        def result_record(self, *args: Any) -> dict[str, Any] | None:
            return None

    again = chain_run(tmp_path, raw, NoRecord(tmp_path))
    assert again.execute() == "done"
    assert again.manifest["chain"]["members"][0]["reused"] is False


def test_a_run_whose_model_file_is_gone_is_not_reused(tmp_path: Path) -> None:
    raw = chain_file()
    (upstream_of(tmp_path, raw) / "model.json").unlink()
    assert reused_again(tmp_path, raw) is False


def test_unreadable_results_of_a_member_nothing_feeds_from_are_not_needed(
    tmp_path: Path,
) -> None:
    def then_lose_results(member: LocalRun) -> JobState:
        state = member.execute()
        if len(made) == 2:
            (member.folder / "summary.json").unlink()
        return state

    target, made = wrapping(tmp_path, then_lose_results)
    assert chain_run(tmp_path, chain_file(), target).execute() == "done"


def test_unreadable_results_of_a_member_that_feeds_another_fail_the_chain(tmp_path: Path) -> None:
    def then_lose_results(member: LocalRun) -> JobState:
        state = member.execute()
        (member.folder / "summary.json").write_bytes(b'{"scenarios": NaN}')
        return state

    target, _ = wrapping(tmp_path, then_lose_results)
    chain = chain_run(tmp_path, chain_file(), target)
    assert chain.execute() == "failed"
    assert chain.manifest["error"]["code"] == "E422"
    assert "its results cannot be read" in chain.manifest["error"]["message"]


@pytest.mark.parametrize(
    "error",
    [
        None,
        [],
        {"code": "E190", "component": None, "path": "", "message": "m"},
        {"code": "E190", "path": "", "message": "m", "hint": "h", "component": 3},
        {"code": "X1", "component": None, "path": "", "message": "m", "hint": "h"},
        {"code": "E190", "component": None, "path": "no slash", "message": "m", "hint": "h"},
        {"code": "E190", "component": None, "path": "", "message": "", "hint": "h"},
    ],
)
def test_a_recorded_error_that_is_not_an_issue_is_not_taken(error: object) -> None:
    assert Issue.from_found(error) is None


def test_a_recorded_issue_is_taken() -> None:
    error = {"code": "E192", "path": "/x", "message": "m", "hint": "h", "component": "till"}
    issue = Issue.from_found(error)
    assert issue is not None
    assert (issue.code, issue.component, issue.path) == ("E192", "till", "/x")


def test_a_reused_run_is_done_and_cannot_run_or_be_cancelled(tmp_path: Path) -> None:
    reused = chain_module._Finished("r", tmp_path)
    assert (reused.state, reused.execute(), reused.cancel()) == ("done", "done", False)
    assert reused.error is None


def test_a_member_whose_record_cannot_be_written_is_cancelled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #519: the chain's manifest write fails after the member is created; the
    guard cancels the member, so it does not stay ``queued`` holding its lock."""
    made: list[LocalRun] = []

    class Keeping(LocalTarget):
        def create(self, *args: Any, **options: Any) -> LocalRun:
            made.append(super().create(*args, **options))
            return made[-1]

    run = chain_run(tmp_path, chain_file(), Keeping(tmp_path))

    def full(_position: int, **fields: Any) -> None:
        if "run_id" in fields:
            raise OSError(28, "No space left on device")

    monkeypatch.setattr(run, "_record", full)
    assert run.execute() == "failed"
    assert run.manifest["error"]["code"] == "E560"
    [member] = made
    assert member.state == "cancelled"
    assert read_manifest(member.folder)["state"] == "cancelled"


def three_cafes() -> bytes:
    """``a`` feeds ``b``; ``c`` is fed by nothing and runs last, so it can be reused."""
    return encode_json(
        {
            "format_version": "0.18",
            "meta": {"name": "Three cafes"},
            "domain": "chain",
            "models": [
                {"id": "a", "experiment": "base", "model": cafe()},
                {"id": "b", "experiment": "base", "model": cafe()},
                {"id": "c", "experiment": "base", "model": cafe()},
            ],
            "links": [
                {
                    "from": {"model": "a", "metric": "till.utilization"},
                    "to": {"model": "b", "parameter": "service"},
                    "unit": "min",
                }
            ],
        }
    )


def test_a_cancel_while_the_last_member_is_reused_cancels_the_chain(tmp_path: Path) -> None:
    """Review of #519 (the reviewer's probe): a reused member reaches no ``_execute``, so a
    cancel taken during the last member's reuse check left the chain ``done``."""
    raw = three_cafes()
    first = chain_run(tmp_path, raw)
    assert first.execute() == "done"
    holder: list[ChainRun] = []
    checks: list[str] = []

    class Cancelling(LocalTarget):
        def result_record(self, *args: Any) -> dict[str, Any] | None:
            checks.append("check")
            if len(checks) == 2:  # a's check, then c's: b is fed, so never reused
                assert holder[0].cancel() is True
            return super().result_record(*args)

    run = chain_run(tmp_path, raw, Cancelling(tmp_path))
    holder.append(run)
    assert run.execute() == "cancelled"
    members = run.manifest["chain"]["members"]
    assert [(item["id"], item["reused"]) for item in members] == [
        ("a", True),
        ("b", False),
        ("c", True),
    ]


# --- the chain's lock ---------------------------------------------------------------------


def test_a_live_chain_is_left_alone_by_the_restart_check(tmp_path: Path) -> None:
    """Review of #519 (the reviewer's probe): a running chain held no ``worker.lock``, so
    ``recover_interrupted`` marked it E191 while its member ran on."""
    target = LocalTarget(tmp_path, adapters={"dummy": SlowAdapter()})
    run = chain_run(tmp_path, chain_file(), target)
    thread = threading.Thread(target=run.execute)
    thread.start()

    def member() -> Path | None:
        found = run.manifest["chain"]["members"][0]["run_id"]
        return None if found is None else tmp_path / found

    wait_for(lambda: (folder := member()) is not None and read_manifest(folder)["fraction"] > 0)
    assert recover_interrupted(tmp_path) == []
    assert read_manifest(run.folder)["state"] == "running"
    assert run.cancel() is True
    thread.join(timeout=10)
    assert not thread.is_alive()
    ended = read_manifest(run.folder)
    assert (ended["state"], ended.get("error")) == ("cancelled", None)
    assert not (run.folder / LOCK_FILE).exists()


def test_a_chain_whose_process_is_gone_is_marked_interrupted(tmp_path: Path) -> None:
    run = chain_run(tmp_path, chain_file())
    assert is_held(run.folder / LOCK_FILE)
    run._release()  # as when its process ends without finishing it
    assert recover_interrupted(tmp_path) == [run.run_id]
    assert read_manifest(run.folder)["error"]["code"] == "E191"


@pytest.mark.parametrize("end", ["done", "cancelled before it starts", "failed"])
def test_a_final_chain_lets_go_of_its_lock(tmp_path: Path, end: str) -> None:
    raw = chain_file(min="1 min") if end == "failed" else chain_file()
    run = chain_run(tmp_path, raw)
    if end.startswith("cancelled"):
        assert run.cancel() is True
    else:
        assert run.execute() == end
    assert not (run.folder / LOCK_FILE).exists()


def test_a_chain_that_cannot_record_its_end_still_lets_go_of_its_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = chain_run(tmp_path, chain_file())

    def raises(*args: Any) -> Any:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(run, "_members", raises)
    monkeypatch.setattr(run, "_fail", raises)
    with pytest.raises(OSError):
        run.execute()
    assert not (run.folder / LOCK_FILE).exists()


def test_a_chain_that_cannot_be_written_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*args: Any, **options: Any) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(chain_module, "ManifestWriter", full)
    with pytest.raises(OSError):
        chain_run(tmp_path, chain_file())
    assert list(tmp_path.iterdir()) == []


# --- the service stopping ----------------------------------------------------------------


def test_an_interrupted_running_chain_fails_with_e191_and_so_does_its_member(
    tmp_path: Path,
) -> None:
    """Review of #519: the service stops a chain as it stops a run (``LocalRun.interrupt``)."""
    target = LocalTarget(tmp_path, adapters={"dummy": SlowAdapter()})
    run = chain_run(tmp_path, chain_file(), target)
    thread = threading.Thread(target=run.execute)
    thread.start()

    def member() -> Path | None:
        found = run.manifest["chain"]["members"][0]["run_id"]
        return None if found is None else tmp_path / found

    wait_for(lambda: (folder := member()) is not None and read_manifest(folder)["fraction"] > 0)
    run.interrupt()
    thread.join(timeout=10)
    assert not thread.is_alive()
    ended = read_manifest(run.folder)
    assert (ended["state"], ended["error"]["code"]) == ("failed", "E191")
    folder = member()
    assert folder is not None and read_manifest(folder)["error"]["code"] == "E191"
    assert run.manifest["chain"]["members"][1]["run_id"] is None
    assert not (run.folder / LOCK_FILE).exists()


def test_an_interrupted_queued_chain_fails_with_e191_and_runs_nothing(tmp_path: Path) -> None:
    run = chain_run(tmp_path, chain_file())
    run.interrupt()
    assert (run.state, run.manifest["error"]["code"]) == ("failed", "E191")
    assert run.execute() == "failed"
    assert run.manifest["chain"]["members"][0]["run_id"] is None


def test_a_chain_that_is_refused_a_thread_fails_and_runs_nothing(tmp_path: Path) -> None:
    """The run queue's refusal (#729); a chain that a cancel ended first stays cancelled."""
    issue = Issue(code="E190", component=None, path="", message="not started", hint="again")
    run, cancelled = (chain_run(tmp_path, chain_file()) for _ in range(2))
    run.refuse(issue, "why")
    assert (run.state, run.manifest["error"]) == ("failed", issue.as_dict())
    assert "why" in (run.folder / "log.txt").read_text(encoding="utf-8")
    assert not (run.folder / LOCK_FILE).exists()
    assert run.execute() == "failed"
    assert run.manifest["chain"]["members"][0]["run_id"] is None
    cancelled.cancel()
    cancelled.refuse(issue, "why")
    assert cancelled.state == "cancelled"


def test_a_refused_chain_that_cannot_be_written_lets_go_of_its_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = chain_run(tmp_path, chain_file())
    monkeypatch.setattr(
        run._manifest, "update", lambda **fields: (_ for _ in ()).throw(OSError("full"))
    )
    with pytest.raises(OSError, match="full"):
        run.refuse(Issue("E190", None, "", "not started", "again"), "why")
    assert not is_held(run.folder / LOCK_FILE)


def test_a_finished_chain_is_not_interrupted(tmp_path: Path) -> None:
    run = chain_run(tmp_path, chain_file())
    assert run.execute() == "done"
    run.interrupt()
    assert run.state == "done" and "error" not in run.manifest


def test_an_interrupt_while_a_member_is_reused_ends_the_chain_with_e191(tmp_path: Path) -> None:
    raw = three_cafes()
    chain_run(tmp_path, raw).execute()
    holder: list[ChainRun] = []

    class Interrupting(LocalTarget):
        def result_record(self, *args: Any) -> dict[str, Any] | None:
            holder[0].interrupt()
            return super().result_record(*args)

    run = chain_run(tmp_path, raw, Interrupting(tmp_path))
    holder.append(run)
    assert run.execute() == "failed"
    assert run.manifest["error"]["code"] == "E191"


def test_the_chain_tells_its_hook_of_each_state(tmp_path: Path) -> None:
    seen: list[str] = []
    loaded = load_text(chain_file())
    assert loaded.model is not None
    run = ChainRun(
        LocalTarget(tmp_path),
        chain_file(),
        loaded.model,
        now=now,
        on_state=lambda chain, state: seen.append(f"{chain.run_id == run.run_id}:{state}"),
    )
    assert run.execute() == "done"
    assert seen == ["True:running", "True:done"]


def test_a_reused_run_cannot_be_interrupted(tmp_path: Path) -> None:
    reused = chain_module._Finished("r", tmp_path)
    reused.interrupt()
    assert reused.state == "done"
