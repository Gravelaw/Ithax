"""A run on a full disk, or in a folder that takes no file (#812): what starts, how it ends and
what is left. The service's side is ``tests/service/test_run_ends.py``."""

import errno
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from dummy_adapters import (
    DiskFullAdapter,
    DummyAdapter,
    SearchDiskFullAdapter,
    TranslateFailingAdapter,
)
from test_chain_runs import chain_file, chain_run
from test_faults import created, left_loadable, log_text
from test_local_target import coffee_shop, file_bytes
from test_lock import refuse_writing

from ithax import files
from ithax.engines.adapter import RunIssue
from ithax.runs import chain, manifest, targets
from ithax.runs.chain import ChainRun
from ithax.runs.disk import MIN_FREE_BYTES, issue_of, no_room, refusal
from ithax.runs.lock import LOCK_FILE, is_held
from ithax.runs.manifest import read_manifest
from ithax.runs.targets import LocalRun, LocalTarget, RunRefused, recover_interrupted

FULL = OSError(errno.ENOSPC, "No space left on device")
READ_ONLY = OSError(errno.EROFS, "Read-only file system")


def raising(error: OSError) -> Callable[..., Any]:
    def write(*_: Any, **__: Any) -> Any:
        raise error

    return write


def leave(monkeypatch: pytest.MonkeyPatch, free: int) -> None:
    """The disk has ``free`` bytes left."""
    found = shutil.disk_usage("/")._replace(free=free)
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: found)


def refused(tmp_path: Path) -> str:
    """The code a run is refused with; nothing of it is left."""
    with pytest.raises(RunRefused) as found:
        created(tmp_path, DummyAdapter())
    runs = tmp_path / "runs"
    assert not runs.exists() or list(runs.iterdir()) == []
    [issue] = found.value.issues
    return issue.code


def test_a_run_starts_only_with_room_on_its_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        leave(patch, MIN_FREE_BYTES - 1)
        assert refused(tmp_path) == "E560"
        issue = no_room(tmp_path / "not" / "there")
        assert issue is not None and "less than 64 MiB free" in issue.message
        leave(patch, MIN_FREE_BYTES)
        assert no_room(tmp_path) is None
        patch.setattr(shutil, "disk_usage", raising(READ_ONLY))
        assert no_room(tmp_path) is None  # a write says what is wrong
    assert created(tmp_path, DummyAdapter()).execute() == "done"


@pytest.mark.parametrize(("error", "code"), [(FULL, "E560"), (READ_ONLY, "E186")])
@pytest.mark.parametrize("step", ["take_lock", "new_manifest", "write_snapshots", "ManifestWriter"])
def test_a_run_whose_folder_cannot_be_made_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, error: OSError, code: str
) -> None:
    monkeypatch.setattr(targets, step, raising(error))
    assert refused(tmp_path) == code


@pytest.mark.parametrize("step", ["take_lock", "new_manifest", "ManifestWriter"])
def test_a_chain_whose_folder_cannot_be_made_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    monkeypatch.setattr(chain, step, raising(FULL))
    with pytest.raises(OSError):
        chain_run(tmp_path, chain_file())
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("is_chain", [False, True])
def test_an_end_is_told_though_its_lock_file_cannot_be_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, is_chain: bool
) -> None:
    """Second review of #812: the disk went read-only, or away, while the run went on."""
    told: list[str] = []
    run: LocalRun | ChainRun
    if is_chain:
        run = chain_run(tmp_path, chain_file())
        run._on_state = lambda _run, state: told.append(state)
    else:
        run = created(tmp_path, DummyAdapter(), on_state=lambda _run, state: told.append(state))
    monkeypatch.setattr(manifest, "write_manifest", raising(READ_ONLY))
    monkeypatch.setattr(files, "remove", raising(READ_ONLY))
    assert run.cancel() is True
    assert told == ["cancelled"] and not run.is_written
    assert not is_held(run.folder / LOCK_FILE)


def test_a_file_system_that_says_it_holds_nothing_is_not_a_full_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nothing = shutil.disk_usage("/")._replace(total=0, free=0)
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: nothing)
    assert no_room(tmp_path) is None


def test_a_refusal_says_what_the_system_said() -> None:
    assert "Read-only file system" in refusal(Path("runs"), READ_ONLY).message
    assert refusal(Path("runs"), OSError(errno.EDQUOT, "Quota exceeded")).code == "E560"
    assert issue_of(None) is None and issue_of(READ_ONLY) is None
    own = refusal(Path("runs"), READ_ONLY)
    assert issue_of(RunIssue(own)) is own


def test_a_run_that_waited_while_the_disk_filled_fails_as_it_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = created(tmp_path, DummyAdapter())
    leave(monkeypatch, 0)
    assert run.execute() == "failed"
    assert left_loadable(run)["error"]["code"] == "E560"
    assert "worker started" not in log_text(run)


@pytest.mark.parametrize("search", [False, True])
def test_a_disk_that_fills_in_the_worker_fails_the_run_with_e560(
    tmp_path: Path, search: bool
) -> None:
    adapter = SearchDiskFullAdapter() if search else DiskFullAdapter()
    run = created(tmp_path, adapter, search=search)
    assert run.execute() == "failed"
    assert left_loadable(run)["error"]["code"] == "E560"
    assert "No space left on device" in log_text(run)


def test_results_that_cannot_be_put_in_place_for_a_full_disk_are_e560(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = created(tmp_path, DummyAdapter())
    monkeypatch.setattr(targets, "place_results", raising(FULL))
    assert run.execute() == "failed"
    assert left_loadable(run)["error"]["code"] == "E560"


def test_a_progress_that_cannot_be_written_does_not_end_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ARUN-2: 1.5 s without space ended a healthy run, which then stayed ``running``."""
    real, failed = manifest.write_manifest, []

    def write(folder: Path, data: dict[str, Any]) -> None:
        if data["state"] == "running" and data["fraction"] > 0:
            failed.append(data["fraction"])
            raise FULL
        real(folder, data)

    run = created(tmp_path, DummyAdapter())
    monkeypatch.setattr(manifest, "write_manifest", write)
    assert run.execute() == "done"
    assert failed and run.is_written
    assert left_loadable(run)["fraction"] == 1.0


@pytest.mark.parametrize("end", ["done", "failed", "cancelled"])
def test_an_end_that_cannot_be_written_is_the_runs_all_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: str
) -> None:
    adapter = TranslateFailingAdapter() if end == "failed" else DummyAdapter()
    run = created(tmp_path, adapter)
    monkeypatch.setattr(manifest, "write_manifest", raising(FULL))
    if end == "cancelled":
        assert run.cancel() is True
    else:
        assert run.execute() == end
    assert run.state == end and not run.is_written
    assert run.cancel() is False
    assert read_manifest(run.folder)["state"] == "queued"
    assert not (run.folder / LOCK_FILE).exists()
    monkeypatch.undo()
    # A service that ended before it could write it: the next start says so.
    assert recover_interrupted(run.folder.parent) == [run.run_id]


def test_a_restart_on_a_full_disk_hands_on_the_end_it_cannot_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = created(tmp_path, DummyAdapter())
    assert run._lock is not None
    run._lock.release(remove=True)  # as when its process ends
    monkeypatch.setattr(targets, "write_manifest", raising(FULL))
    assert recover_interrupted(tmp_path / "runs") == []
    kept: dict[Path, dict[str, Any]] = {}
    assert recover_interrupted(tmp_path / "runs", kept.__setitem__) == [run.run_id]
    assert kept[run.folder]["error"]["code"] == "E191"


def test_a_restart_in_a_folder_that_may_only_be_read_finds_the_end_of_a_killed_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lock file is there, as a killed service leaves it."""
    run = created(tmp_path, DummyAdapter())
    assert run._lock is not None
    run._lock.release()
    assert (run.folder / LOCK_FILE).exists()
    refuse_writing(monkeypatch, run.folder / LOCK_FILE, errno.EROFS)
    monkeypatch.setattr(targets, "write_manifest", raising(READ_ONLY))
    monkeypatch.setattr(targets, "remove", raising(READ_ONLY))
    kept: dict[Path, dict[str, Any]] = {}
    assert recover_interrupted(tmp_path / "runs", kept.__setitem__) == [run.run_id]
    assert kept[run.folder]["error"]["code"] == "E191"


def test_a_chain_tells_its_member_s_full_disk_though_nothing_can_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = LocalTarget(tmp_path, adapters={"dummy": DiskFullAdapter()})
    run = chain_run(tmp_path, chain_file(), target)
    real = manifest.write_manifest

    def write(folder: Path, data: dict[str, Any]) -> None:
        if data["state"] != "queued":
            raise FULL
        real(folder, data)

    monkeypatch.setattr(manifest, "write_manifest", write)
    assert run.execute() == "failed"
    error = run.manifest["error"]
    assert (error["code"], error["path"]) == ("E560", "/models/0/model")
    assert not run.is_written


def test_a_chain_s_member_without_room_fails_the_chain_with_e560(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = LocalTarget(tmp_path, adapters={"dummy": DummyAdapter()})
    run = chain_run(tmp_path, chain_file(), target)
    leave(monkeypatch, 0)
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E560"
    assert [each for each in tmp_path.iterdir() if each.is_dir()] == [run.folder]


def test_the_model_file_is_the_first_thing_a_full_disk_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a patch of the product's own functions: the write itself fails."""
    monkeypatch.setattr(Path, "write_bytes", raising(FULL))
    target = LocalTarget(tmp_path / "runs", adapters={"dummy": DummyAdapter()})
    with pytest.raises(RunRefused):
        target.create(file_bytes(coffee_shop()), "base")
    assert list((tmp_path / "runs").iterdir()) == []
