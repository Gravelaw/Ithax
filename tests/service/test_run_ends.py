"""Runs of the service on a full disk or in a folder that takes no file (#812): what is shown,
when the end is written, and that a start that fails leaves nothing."""

import errno
import os
import shutil
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from failing_threads import fail_thread_start
from ithax.runs import manifest as manifest_module
from ithax.runs.index import RunIndex
from ithax.runs.manifest import read_manifest
from ithax.service import run_ends
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.run_ends import RunEnds
from service.service_support import AUTH, BASE_URL, assert_error
from service.test_runs import (  # noqa: F401 (client and run_config are fixtures)
    FINAL,
    client,
    folder_of,
    get_run,
    project,
    release,
    run_config,
    run_folder,
    shop,
    start,
    state_of,
    two_cafes,
    wait_state,
    wait_until,
    waiting,
)

#: More than a write takes, where one is not to wait.
WAIT_S = 60.0
FULL = OSError(errno.ENOSPC, "No space left on device")


def raising(error: Exception) -> Callable[..., Any]:
    def write(*_: Any, **__: Any) -> Any:
        raise error

    return write


def fill(monkeypatch: pytest.MonkeyPatch) -> None:
    """No manifest can be written."""
    for module in (manifest_module, run_ends):
        monkeypatch.setattr(module, "write_manifest", raising(FULL))


def test_an_end_the_disk_does_not_take_is_shown_and_written_when_it_can_be(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SWE-2: the run stayed ``running``, also after space was freed."""
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    with monkeypatch.context() as patch:
        fill(patch)
        release(client, pid, rid)
        run = wait_state(client, rid, *FINAL)
        assert run["state"] == "done" and run["ended"] is not None
        assert client.get(f"/v1/projects/{pid}/runs").json() == [run]
        assert client.get(f"/v1/runs/{rid}/summary").status_code == 200
        cancel = client.post(f"/v1/runs/{rid}/cancel")
        assert (cancel.status_code, cancel.json()["error"]["code"]) == (409, "E188")
        note = client.patch(f"/v1/runs/{rid}", json={"note": "x"})
        assert (note.status_code, note.json()["error"]["code"]) == (400, "E186")
        assert read_manifest(run_folder(client, pid, rid))["state"] == "running"
    assert get_run(client, rid) == run
    assert read_manifest(run_folder(client, pid, rid))["state"] == "done"


def test_a_run_without_room_fails_with_e560_and_says_so(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The second run waits for the first; the disk fills meanwhile."""
    pid = project(client, shop())
    first, second = start(client, pid), start(client, pid)
    waiting(client, first)
    with monkeypatch.context() as patch:
        fill(patch)
        empty = shutil.disk_usage("/")._replace(free=0)
        patch.setattr(shutil, "disk_usage", lambda _path: empty)
        release(client, pid, first)
        run = wait_state(client, second, *FINAL)
    assert (run["state"], run["error"]["code"]) == ("failed", "E560")
    assert client.post(f"/v1/projects/{pid}/remove").status_code == 200


def test_the_service_s_stop_writes_the_ends_it_kept(
    run_config: ServiceConfig,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as client:  # noqa: F811
        pid = project(client, shop())
        rid = start(client, pid)
        waiting(client, rid)
        folder = run_folder(client, pid, rid)
        with monkeypatch.context() as patch:
            fill(patch)
            assert client.post(f"/v1/runs/{rid}/cancel").status_code == 200
            wait_state(client, rid, "cancelled")
        assert read_manifest(folder)["state"] == "running"
    assert read_manifest(folder)["state"] == "cancelled"


def test_a_chain_s_ends_are_kept_with_its_member_s(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chain = two_cafes()
    for member in chain["models"]:
        member["model"]["run"]["engine"] = "gated"
    pid = project(client, chain)
    rid = start(client, pid, {})
    wait_until(lambda: get_run(client, rid)["chain"]["members"][0]["run_id"] is not None)
    member = get_run(client, rid)["chain"]["members"][0]["run_id"]
    wait_state(client, member, "running")
    with monkeypatch.context() as patch:
        fill(patch)
        client.post(f"/v1/runs/{rid}/cancel")
        assert wait_state(client, rid, *FINAL)["state"] == "cancelled"
        assert get_run(client, member)["state"] == "cancelled"


@pytest.mark.parametrize("chain", [False, True], ids=["run", "chain"])
@pytest.mark.parametrize(
    ("error", "code"),
    [(FULL, "E560"), (OSError(errno.EROFS, "Read-only file system"), "E186")],
)
def test_a_start_the_folder_does_not_take_is_400_and_leaves_nothing(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    chain: bool,
    error: OSError,
    code: str,
) -> None:
    """SWE-2 and ARUN-10: a bare 500, and an empty run folder."""
    pid = project(client, two_cafes() if chain else shop())
    monkeypatch.setattr(manifest_module, "write_manifest", raising(error))
    body = {} if chain else {"experiment_id": "base"}
    response = client.post(f"/v1/projects/{pid}/runs", json=body)
    assert response.status_code == 400, response.text
    assert_error(response.json(), code)
    assert [issue["code"] for issue in response.json()["issues"]] == [code]
    assert list((folder_of(client, pid) / "runs").iterdir()) == []
    assert client.get(f"/v1/projects/{pid}/runs").json() == []


@pytest.mark.parametrize("step", ["index", "events", "queue", "disk"])
def test_a_start_that_fails_once_the_run_is_made_leaves_no_ghost(
    run_config: ServiceConfig,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    step: str,
) -> None:
    """SWE-8: the run stayed ``queued``, the project could not be removed and the service never
    became idle."""
    app = create_app(run_config)
    with TestClient(app, base_url=BASE_URL, headers=AUTH, raise_server_exceptions=False) as client:  # noqa: F811
        pid = project(client, shop())
        state = state_of(client)
        runs, before = state.runs, state.lifetime.holds
        failure = FULL if step == "disk" else RuntimeError("what failed")
        with monkeypatch.context() as patch:
            if step == "events":
                patch.setattr(runs.events, "run_changed", raising(failure))
            elif step == "queue":
                patch.setattr(runs.queue, "submit", raising(failure))
            else:
                patch.setattr(RunIndex, "add", raising(failure))
            response = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
        assert response.status_code == (400 if step == "disk" else 500)
        assert_error(response.json(), "E560" if step == "disk" else "E187")
        assert list((folder_of(client, pid) / "runs").iterdir()) == []
        assert client.get(f"/v1/projects/{pid}/runs").json() == []
        assert runs.unfinished(pid) == [] and runs.feed.live() == []
        wait_until(lambda: state.lifetime.holds == before)
        assert client.post(f"/v1/projects/{pid}/remove").status_code == 200


def an_end(project: Path) -> tuple[Path, dict[str, Any]]:
    """The folder of a run in ``project`` and the manifest it is to have."""
    folder = project / "runs" / "20270102T000000-AAAAAA"
    folder.mkdir(parents=True)
    (project / "project.json").touch()
    return folder, {
        "run_id": folder.name,
        "state": "failed",
        "created": "now",
        "fraction": 0.5,
        "project_id": None,
        "experiment_id": None,
        "started": None,
        "ended": None,
        "seed": None,
    }


def test_an_end_is_kept_until_it_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    ends, (folder, end) = RunEnds(), an_end(tmp_path)
    assert ends.read(folder) is None
    ends.keep(folder, end)
    with monkeypatch.context() as patch:
        fill(patch)
        ends.write_kept(WAIT_S)
        assert "was not written" in caplog.text
        with pytest.raises(OSError):
            ends.write(folder, {**end, "note": "x"})
        assert ends.read(folder) == end
    ends.write(folder, {**end, "note": "x"})  # in place of the one kept
    assert ends.read(folder) == {**end, "note": "x"}


def test_a_stop_does_not_wait_for_a_folder_that_does_not_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Second review of #812: the stop had no limit any more; the other project's is written."""
    ends, answer, written = RunEnds(), threading.Event(), threading.Event()
    (stuck, end), (folder, other) = an_end(tmp_path / "stuck"), an_end(tmp_path / "other")
    real = manifest_module.write_manifest

    def write(place: Path, data: dict[str, Any]) -> None:
        if place == stuck:
            assert answer.wait(WAIT_S)
        real(place, data)
        if place == folder:
            written.set()

    monkeypatch.setattr(run_ends, "write_manifest", write)
    ends.keep(stuck, end)
    ends.keep(folder, other)
    try:
        ends.write_kept(0.05)
        assert f"{stuck} was not written" in caplog.text
        assert written.wait(WAIT_S)
    finally:
        answer.set()
    ends.write_kept(WAIT_S)
    assert read_manifest(stuck) == end and read_manifest(folder) == other


def test_a_stop_without_a_thread_to_be_had_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    ends, (folder, end) = RunEnds(), an_end(tmp_path)
    ends.keep(folder, end)
    fail_thread_start(monkeypatch, lambda thread: thread.name == "run-ends")
    ends.write_kept(WAIT_S)
    assert "was not written" in caplog.text


def test_the_end_of_a_run_that_was_deleted_is_dropped_but_not_with_its_project_away(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ends, project_folder = RunEnds(), tmp_path / "one"
    folder, end = an_end(project_folder)
    ends.keep(folder, end)
    project_folder.rename(tmp_path / "away")
    assert ends.read(folder) == end
    project_folder.mkdir()  # as the mount point of a drive that is away
    assert ends.read(folder) == end
    project_folder.rmdir()
    (tmp_path / "away").rename(project_folder)
    with monkeypatch.context() as patch:
        fill(patch)
        patch.setattr(os, "lstat", raising(OSError(errno.ESTALE, "Stale file handle")))
        assert ends.read(folder) == end
    folder.rmdir()
    assert ends.read(folder) is None
    folder.mkdir()
    assert ends.read(folder) is None  # dropped for good


def test_a_member_is_shown_as_ended_once_its_end_is_written(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Second review of #812: a note taken before that was lost, with the answer 200."""
    chain = two_cafes()
    for member in chain["models"]:
        member["model"]["run"]["engine"] = "gated"
    pid = project(client, chain)
    real, ending, go = manifest_module.write_manifest, threading.Event(), threading.Event()

    def write(folder: Path, data: dict[str, Any]) -> None:
        if data["state"] == "done":
            ending.set()
            assert go.wait(WAIT_S)
        real(folder, data)

    monkeypatch.setattr(manifest_module, "write_manifest", write)
    rid = start(client, pid, {})
    wait_until(lambda: get_run(client, rid)["chain"]["members"][0]["run_id"] is not None)
    member_run = get_run(client, rid)["chain"]["members"][0]["run_id"]
    wait_state(client, member_run, "running")
    release(client, pid, member_run)
    assert ending.wait(WAIT_S)
    try:
        assert get_run(client, member_run)["state"] == "running"
        assert client.patch(f"/v1/runs/{member_run}", json={"note": "Kept"}).status_code == 409
    finally:
        go.set()
    wait_state(client, member_run, "done")
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)


def test_a_running_chain_shows_the_members_its_folder_did_not_take(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chain = two_cafes()
    for member in chain["models"]:
        member["model"]["run"]["engine"] = "gated"
    pid = project(client, chain)
    real = manifest_module.write_manifest

    def write(folder: Path, data: dict[str, Any]) -> None:
        if data["state"] != "queued":
            raise FULL
        real(folder, data)

    monkeypatch.setattr(manifest_module, "write_manifest", write)
    rid = start(client, pid, {})

    def member_run() -> Any:
        return get_run(client, rid)["chain"]["members"][0]["run_id"]

    wait_until(lambda: member_run() is not None)
    wait_state(client, member_run(), "running")
    assert read_manifest(run_folder(client, pid, rid))["chain"]["members"][0]["run_id"] is None
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, "cancelled")
