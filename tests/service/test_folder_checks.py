"""A project's folder that does not answer, cannot be written or is gone is that project's own
fault, at the start and in every use (#844, #1028).

A named pipe in the place of ``project.json`` stands in for a drive that does not answer: a
read of it waits until somebody writes.
"""

import os
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import ithax.runs.index as index_module
import ithax.runs.targets as targets_module
import ithax.service.projects_store as store
import ithax.service.run_service as run_service
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.folder_checks import FolderChecks, FolderSilent
from ithax.strict_json import read_json_file
from service.service_support import AUTH, BASE_URL, assert_error

LIMIT_S = 0.2


@pytest.fixture
def config(config: ServiceConfig) -> ServiceConfig:
    """The shared configuration with the templates the app ships."""
    return replace(config, templates_dir=Path(__file__).resolve().parents[2] / "templates")


# --- FolderChecks -----------------------------------------------------------------------


def test_a_look_gives_what_it_finds_or_raises(tmp_path: Path) -> None:
    checks = FolderChecks()
    assert checks.run(tmp_path, lambda: 3) == 3

    def wrong() -> None:
        raise PermissionError("closed")

    with pytest.raises(PermissionError, match="closed"):
        checks.run(tmp_path, wrong)
    assert not checks._under_way


def test_a_folder_that_does_not_answer_keeps_one_thread_and_is_used_again(tmp_path: Path) -> None:
    checks = FolderChecks()
    answers = threading.Event()
    looked: list[int] = []

    def look() -> bool:
        looked.append(1)
        return answers.wait(60)

    with pytest.raises(FolderSilent):
        checks.run(tmp_path, look, LIMIT_S)
    began = time.monotonic()
    for _ in range(50):
        with pytest.raises(FolderSilent):
            checks.run(tmp_path, look, LIMIT_S)
    assert time.monotonic() - began < 50 * LIMIT_S / 2  # none of them waited
    assert len(looked) == 1
    assert checks.run(tmp_path / "other", lambda: 1, LIMIT_S) == 1
    [waiting] = checks._under_way[tmp_path]
    answers.set()
    assert waiting.answer(time.monotonic() + 60)
    assert checks.run(tmp_path, look, 60)


def test_no_thread_to_be_had_is_no_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def none(self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    checks = FolderChecks()
    monkeypatch.setattr(threading.Thread, "start", none)
    with pytest.raises(FolderSilent):
        checks.run(tmp_path, lambda: 1)
    assert not checks._under_way


# --- a drive that does not answer ---------------------------------------------------------


@pytest.fixture
def short(monkeypatch: pytest.MonkeyPatch) -> None:
    for module in (store, run_service):
        monkeypatch.setattr(module, "LISTED_S", LIMIT_S)
        monkeypatch.setattr(module, "USED_S", LIMIT_S)


def new(client: TestClient, path: Path, template: str = "product_mix") -> dict[str, Any]:
    body = {"name": path.name, "template": template, "path": str(path)}
    made = client.post("/v1/projects", json=body)
    assert made.status_code == 200, made.text
    return dict(made.json())


def run_to_end(client: TestClient, pid: str) -> str:
    rid = str(client.post(f"/v1/projects/{pid}/runs", json={}).json()["run_id"])
    until = time.monotonic() + 60
    while client.get(f"/v1/runs/{rid}").json()["state"] != "done":  # bound: until
        assert time.monotonic() < until
        time.sleep(0.02)  # sleep: between two looks at the state, not a wait for it
    return rid


@pytest.fixture
def dead(tmp_path: Path) -> Iterator[Callable[[], None]]:
    """Makes the folder ``dead`` stop answering; its waiting reads end with the test."""
    pipe = tmp_path / "dead" / store.PROJECT_FILE

    def stop() -> None:
        pipe.unlink()
        os.mkfifo(pipe)

    yield stop
    if pipe.is_fifo():
        writer = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
        os.write(writer, b"x")
        pipe.unlink()
        os.close(writer)


def client_of(config: ServiceConfig) -> TestClient:
    return TestClient(create_app(config), base_url=BASE_URL, headers=AUTH)


@pytest.mark.skipif(os.name == "nt", reason="named pipes")
def test_a_folder_that_does_not_answer_holds_up_no_other_project(
    config: ServiceConfig, tmp_path: Path, dead: Callable[[], None], short: None
) -> None:
    with client_of(config) as client:
        gone = new(client, tmp_path / "dead")
        good = new(client, tmp_path / "good")
        rid = run_to_end(client, good["id"])
        lost = run_to_end(client, gone["id"])
        dead()
        for _ in range(60):  # more than the 40 threads that answer requests
            listed = client.get("/v1/projects").json()
        assert [(each["available"], each["problem"]) for each in listed] == [
            (False, "silent"),
            (True, None),
        ]
        refused = client.get(f"/v1/projects/{gone['id']}/model")
        assert refused.status_code == 400
        assert_error(refused.json(), "E186")
        assert "does not answer" in refused.json()["error"]["message"]
        assert client.get(f"/v1/runs/{rid}/summary").status_code == 200
    with client_of(config) as client:  # the service starts, and finds the other's run
        assert client.get(f"/v1/projects/{good['id']}/model").status_code == 200
        assert client.get(f"/v1/runs/{rid}").json()["state"] == "done"
        missing = client.get(f"/v1/runs/{lost}")
        assert missing.status_code == 404
        assert str(tmp_path / "dead") in missing.json()["error"]["message"]
        # Its folder is not needed to take it off the list.
        assert client.post(f"/v1/projects/{gone['id']}/remove").status_code == 200
        assert len(client.get("/v1/projects").json()) == 1


# --- a folder that cannot be written, or is gone --------------------------------------------


@pytest.mark.parametrize("fault", ["read_only", "full", "missing"])
def test_the_service_starts_with_a_project_at_fault(
    config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    bad_folder = tmp_path / "bad"
    with client_of(config) as client:
        good = new(client, tmp_path / "good")
        bad = new(client, bad_folder)
        rid, other = run_to_end(client, good["id"]), run_to_end(client, bad["id"])
    (bad_folder / "index.sqlite").unlink()  # as in a project's zip
    manifest = bad_folder / "runs" / other / "manifest.json"
    manifest.write_text(manifest.read_text().replace('"state": "done"', '"state": "running"'))
    if fault == "missing":
        bad_folder.rename(tmp_path / "elsewhere")

    def refusing(real: Callable[..., Any]) -> Callable[..., Any]:
        def write(path: Path, *args: Any, **kwargs: Any) -> Any:
            if path.is_relative_to(bad_folder):
                raise OSError(30 if fault == "read_only" else 28, "cannot be written")
            return real(path, *args, **kwargs)

        return write

    for module, name in (
        (index_module, "atomic_write_with"),
        (targets_module, "write_manifest"),
    ):
        monkeypatch.setattr(module, name, refusing(getattr(module, name)))
    if fault == "read_only":
        monkeypatch.setattr(os, "access", lambda path, mode: path != bad_folder)
    with client_of(config) as client:
        assert client.get(f"/v1/runs/{rid}").json()["state"] == "done"
        listed = {each["id"]: each for each in client.get("/v1/projects").json()}
        assert listed[good["id"]]["problem"] is None
        expected = {"read_only": "read_only", "full": None, "missing": "missing"}[fault]
        assert listed[bad["id"]]["problem"] == expected
        assert listed[bad["id"]]["available"] is (fault != "missing")
        if fault != "missing":
            runs = client.get(f"/v1/projects/{bad['id']}/runs").json()
            assert [each["run_id"] for each in runs] == [other]
            assert client.get(f"/v1/runs/{other}").status_code == 200


# --- projects.json ----------------------------------------------------------------------


def test_a_list_that_cannot_be_read_now_is_left_as_it_is(
    client: TestClient, config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = new(client, tmp_path / "one")
    client.patch(f"/v1/projects/{made['id']}", json={"lesson_step": 3})
    listed = Path(config.config_dir) / store.PROJECTS_FILE
    held = listed.read_bytes()
    real = read_json_file

    def busy(path: Path, *args: Any) -> Any:
        if path.parent == listed.parent:
            raise OSError(24, "Too many open files")
        return real(path, *args)

    with monkeypatch.context() as patch:
        patch.setattr(store, "read_json_file", busy)
        for answer in (
            client.get("/v1/projects"),
            client.post("/v1/projects", json={"name": "Two"}),
            client.get(f"/v1/projects/{made['id']}/model"),
        ):
            assert answer.status_code == 503
            assert_error(answer.json(), "E187")
    assert listed.read_bytes() == held
    assert [each["id"] for each in client.get("/v1/projects").json()] == [made["id"]]


def test_notes_that_cannot_be_read_now_are_not_written_over(
    client: TestClient, config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = new(client, tmp_path / "one")
    client.patch(f"/v1/projects/{made['id']}", json={"lesson_step": 3})
    notes = Path(config.config_dir) / store.NOTES_FILE
    held = notes.read_bytes()
    real = read_json_file

    def busy(path: Path, *args: Any) -> Any:
        if path == notes:
            raise OSError(5, "Input/output error")
        return real(path, *args)

    with monkeypatch.context() as patch:
        patch.setattr(store, "read_json_file", busy)
        assert client.get("/v1/projects").json()[0]["lesson_step"] is None
        client.patch(f"/v1/projects/{made['id']}", json={"opened": True})
    assert notes.read_bytes() == held


def test_a_damaged_list_is_kept_and_made_again_from_the_data_folder(
    client: TestClient, config: ServiceConfig
) -> None:
    pids = [client.post("/v1/projects", json={"name": f"P{n}"}).json()["id"] for n in range(2)]
    listed = Path(config.config_dir) / store.PROJECTS_FILE
    for damage in ("{", "[]"):
        listed.write_text(damage)
        assert sorted(each["id"] for each in client.get("/v1/projects").json()) == sorted(pids)
    kept = sorted(path.name for path in listed.parent.glob("projects.json.unreadable*"))
    assert kept == ["projects.json.unreadable", "projects.json.unreadable-2"]
    assert (listed.parent / kept[0]).read_text() == "{"
