"""A project's folder that does not answer, cannot be written or is gone is that project's own
fault, at the start and in every use (#844, #1028).

A named pipe in the place of ``project.json`` stands in for a drive that does not answer: a
read of it waits until somebody writes.
"""

import json
import os
import shutil
import sys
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
import ithax.service.folder_checks as folder_checks
import ithax.service.projects_store as store
import ithax.service.run_service as run_service
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.errors import ServiceError
from ithax.service.folder_checks import FolderChecks, FolderSilent
from ithax.strict_json import read_json_file
from service.service_support import AUTH, BASE_URL, assert_error

LIMIT_S = 0.2


@pytest.fixture
def config(config: ServiceConfig) -> ServiceConfig:
    """The shared configuration with the templates the app ships."""
    return replace(config, templates_dir=Path(__file__).resolve().parents[2] / "templates")


# --- FolderChecks -----------------------------------------------------------------------


@pytest.fixture
def short(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(folder_checks, "LIMIT_S", LIMIT_S)
    monkeypatch.setattr(folder_checks, "ANSWERED_S", 0.0)
    monkeypatch.setattr(run_service, "ANSWERED_S", 0.01)


class Drive:
    """Stands in for ``_ask``: a folder whose name starts with ``dead`` answers once
    ``connected``."""

    def __init__(self) -> None:
        self.connected = threading.Event()
        self.asked: list[str] = []

    def ask(self, folder: Path) -> bool:
        self.asked.append(folder.name)
        return not folder.name.startswith("dead") or self.connected.wait(60)


@pytest.fixture
def drive(monkeypatch: pytest.MonkeyPatch, short: None) -> Iterator[Drive]:
    made = Drive()
    monkeypatch.setattr(folder_checks, "_ask", made.ask)
    yield made
    made.connected.set()


def test_a_folder_is_asked_once_while_it_is_silent(tmp_path: Path, drive: Drive) -> None:
    checks = FolderChecks()
    dead = tmp_path / "dead"
    with pytest.raises(FolderSilent):
        checks.ask(dead)
    began = time.monotonic()
    for _ in range(50):
        assert checks.silent([dead]) == {dead}
    assert time.monotonic() - began < 50 * LIMIT_S / 2  # none of them waited
    assert drive.asked == ["dead"]
    checks.ask(tmp_path / "other")
    waiting = checks._under_way[dead]
    drive.connected.set()
    assert waiting.answered.wait(60)
    checks.ask(dead)
    assert not checks._under_way


def test_many_silent_folders_hide_no_other(tmp_path: Path, drive: Drive) -> None:
    """More of them than the threads that ask at once."""
    checks = FolderChecks()
    count = 3 * folder_checks.MOST_AT_ONCE
    folders = [tmp_path / f"{kind}{n}" for n in range(count) for kind in ("dead", "good")]
    assert checks.silent(folders) == {each for each in folders if each.name.startswith("dead")}


def test_an_answer_stands_for_a_moment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[Path] = []

    def ask(folder: Path) -> bool:
        asked.append(folder)
        return True

    monkeypatch.setattr(folder_checks, "_ask", ask)
    checks = FolderChecks()
    for _ in range(3):
        checks.ask(tmp_path)
    assert asked == [tmp_path]


def test_a_silent_folder_holds_up_no_folder_behind_it(tmp_path: Path, drive: Drive) -> None:
    """Neither in the same list nor for a use of it meanwhile."""
    checks = FolderChecks()
    dead = [tmp_path / f"dead{n}" for n in range(5 * folder_checks.MOST_AT_ONCE)]
    good = tmp_path / "good"
    listing = threading.Thread(target=checks.silent, args=([*dead, good],))
    listing.start()
    checks.ask(good)
    listing.join(60)
    assert "good" in drive.asked
    began = time.monotonic()
    assert checks.silent([*dead, good]) == set(dead)
    assert time.monotonic() - began < LIMIT_S


def test_an_error_that_comes_late_is_no_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, short: None
) -> None:
    """As a network drive that is gone gives, after its own time limit."""
    monkeypatch.setattr(folder_checks, "ANSWERED_S", 60.0)
    checks = FolderChecks()
    refused = threading.Event()
    monkeypatch.setattr(folder_checks, "_ask", lambda folder: refused.wait(60))
    assert checks.silent([tmp_path]) == {tmp_path}
    question = checks._under_way[tmp_path]
    refused.set()
    assert question.answered.wait(60)
    refused.clear()
    assert checks.silent([tmp_path]) == {tmp_path}
    refused.set()


def test_an_error_after_a_second_is_no_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A drive that is gone may refuse each read within the limit, yet slowly; a list that then
    read the folder would wait so again at every file."""
    monkeypatch.setattr(folder_checks, "ANSWERED_S", 0.0)
    monkeypatch.setattr(folder_checks, "_LATE_S", 0.05)
    opened = Path.open
    gone = True

    def late(self: Path, *args: Any, **kwargs: Any) -> Any:
        if gone:
            time.sleep(0.1)  # sleep: the drive's own time limit
            raise TimeoutError(110, "timed out")
        return opened(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", late)
    checks = FolderChecks()
    assert checks.silent([tmp_path]) == {tmp_path}
    gone = False
    assert checks.silent([tmp_path]) == set()  # no project.json there: a quick refusal


def test_no_thread_to_be_had_is_no_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def none(self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    checks = FolderChecks()
    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", none)
        assert checks.silent([tmp_path / "one", tmp_path / "two"]) == {
            tmp_path / "one",
            tmp_path / "two",
        }
    assert not checks._under_way
    checks.ask(tmp_path / "one")


# --- a drive that does not answer ---------------------------------------------------------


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
        assert missing.status_code == 400  # it may be there, so not "there is no run"
        assert_error(missing.json(), "E186")
        assert str(tmp_path / "dead") in missing.json()["error"]["message"]
        # Its folder is not needed to take it off the list.
        assert client.post(f"/v1/projects/{gone['id']}/remove").status_code == 200
        assert len(client.get("/v1/projects").json()) == 1


def test_a_preparation_that_takes_long_is_waited_for(
    config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, short: None
) -> None:
    """Only a folder that does not answer is silent, not one with many runs to read."""
    with client_of(config) as client:
        made = new(client, tmp_path / "slow")
        rid = run_to_end(client, made["id"])
    begun = threading.Event()
    real = targets_module.recover_interrupted
    # A good folder on a busy machine has to answer within the limit here.
    limit_s = 1.5
    monkeypatch.setattr(folder_checks, "LIMIT_S", limit_s)

    def slow(runs_root: Path, *keep: Any) -> list[str]:
        begun.set()
        time.sleep(2 * limit_s)  # sleep: many runs to read
        return real(runs_root, *keep)

    monkeypatch.setattr(run_service, "recover_interrupted", slow)
    with client_of(config) as client:
        assert begun.wait(60)
        assert client.get("/v1/projects").json()[0]["problem"] is None
        opened = client.post("/v1/projects/open", json={"path": made["path"]})
        assert opened.json()["id"] == made["id"]
        assert client.get(f"/v1/runs/{rid}").json()["state"] == "done"


def test_a_preparation_without_a_thread_is_made_by_the_request(
    config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with client_of(config) as client:
        made = new(client, tmp_path / "one")
        rid = run_to_end(client, made["id"])
    real = threading.Thread.start

    def start(self: threading.Thread) -> None:
        if self.name == "prepare":
            raise RuntimeError("can't start new thread")
        real(self)

    monkeypatch.setattr(run_service.RunService, "start", lambda self: None)
    monkeypatch.setattr(threading.Thread, "start", start)
    with client_of(config) as client:
        for _ in range(2):
            assert len(client.get(f"/v1/projects/{made['id']}/runs").json()) == 1
        assert client.get(f"/v1/runs/{rid}").json()["state"] == "done"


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


def test_a_damaged_list_that_cannot_be_kept_aside_is_not_written_over(
    client: TestClient, config: ServiceConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.post("/v1/projects", json={"name": "One"})
    listed = Path(config.config_dir) / store.PROJECTS_FILE
    listed.write_text('{"half')

    def full(path: Path, data: bytes) -> None:
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(store, "atomic_write", full)
        assert client.get("/v1/projects").status_code == 503
        assert client.post("/v1/projects", json={"name": "Two"}).status_code == 503
        assert listed.read_text() == '{"half'
    assert [each["name"] for each in client.get("/v1/projects").json()] == ["One"]


def test_a_list_with_one_bad_entry_keeps_the_others(
    client: TestClient, config: ServiceConfig, tmp_path: Path
) -> None:
    kept = new(client, tmp_path / "elsewhere")["id"]
    lost, removed = (
        client.post("/v1/projects", json={"name": name}).json()["id"] for name in ("Bad", "Off")
    )
    client.post(f"/v1/projects/{removed}/remove")
    listed = Path(config.config_dir) / store.PROJECTS_FILE
    listed.write_text(json.dumps({**json.loads(listed.read_text()), lost: 3}))
    assert {each["id"] for each in client.get("/v1/projects").json()} == {kept, lost}


def test_of_a_project_and_the_one_it_replaced_the_listed_one_is_found(
    client: TestClient, config: ServiceConfig
) -> None:
    made = client.post("/v1/projects", json={"name": "Twice"}).json()
    folder = Path(made["path"])
    for name in ("0-old", "z-old"):
        shutil.copytree(folder, folder.with_name(name))
    listed = Path(config.config_dir) / store.PROJECTS_FILE
    listed.write_text(listed.read_text().rstrip().rstrip("}"))
    assert [each["path"] for each in client.get("/v1/projects").json()] == [str(folder)]


def test_a_list_made_again_that_cannot_be_saved_yet_is_made_again(
    client: TestClient, config: ServiceConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = client.post("/v1/projects", json={"name": "One"}).json()["id"]
    listed = Path(config.config_dir) / store.PROJECTS_FILE
    listed.write_text("{")

    def full(path: Path, value: object) -> None:
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(store, "write_json", full)
        for _ in range(2):
            assert [each["id"] for each in client.get("/v1/projects").json()] == [pid]
    assert [each["id"] for each in client.get("/v1/projects").json()] == [pid]
    assert len(list(listed.parent.glob("*.unreadable*"))) == 1


def test_damaged_notes_are_kept_and_unknown_fields_stay(
    client: TestClient, config: ServiceConfig, tmp_path: Path
) -> None:
    one, two = new(client, tmp_path / "one")["id"], new(client, tmp_path / "two")["id"]
    notes = Path(config.config_dir) / store.NOTES_FILE
    held = json.loads(notes.read_text())
    held[one]["later"] = [1]
    notes.write_text(json.dumps(held))
    client.patch(f"/v1/projects/{two}", json={"lesson_step": 2})
    assert json.loads(notes.read_text())[one] == held[one]
    for damaged in ('{"half', "[]"):
        notes.write_text(damaged)
        client.patch(f"/v1/projects/{two}", json={"lesson_step": 3})
    assert notes.with_name(f"{notes.name}.unreadable").read_text() == '{"half'
    assert notes.with_name(f"{notes.name}.unreadable-2").read_text() == "[]"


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


@pytest.mark.skipif(os.name == "nt" or sys.platform == "darwin", reason="names are Unicode there")
def test_a_damaged_list_leaves_out_a_folder_whose_name_it_cannot_hold(
    client: TestClient, config: ServiceConfig
) -> None:
    pid = client.post("/v1/projects", json={"name": "P"}).json()["id"]
    listed = Path(config.config_dir) / store.PROJECTS_FILE
    folder = Path(json.loads(listed.read_text())[pid])
    shutil.copytree(folder, folder.with_name(os.fsdecode(b"caf\xe9")))
    listed.write_text("{")
    for _ in range(2):
        assert [each["id"] for each in client.get("/v1/projects").json()] == [pid]
    assert json.loads(listed.read_text()) == {pid: str(folder)}


def test_a_list_that_cannot_be_read_at_the_start_is_read_at_its_first_use(
    config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with client_of(config) as client:
        rid = run_to_end(client, new(client, tmp_path / "one")["id"])

    def busy(path: Path, *args: Any) -> Any:
        raise OSError(24, "Too many open files")

    with monkeypatch.context() as patch:
        patch.setattr(store, "read_json_file", busy)
        client = client_of(config)
        client.__enter__()
        assert client.get(f"/v1/runs/{rid}").status_code == 503
    assert client.get(f"/v1/runs/{rid}").json()["state"] == "done"
    client.__exit__(None, None, None)


def test_a_run_found_before_is_looked_for_in_the_list_as_it_is_now(
    config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with client_of(config) as client:
        made = new(client, tmp_path / "one")
        rid = run_to_end(client, made["id"])
        assert client.get(f"/v1/runs/{rid}").status_code == 200

        def busy(path: Path, *args: Any) -> Any:
            raise OSError(24, "Too many open files")

        with monkeypatch.context() as patch:
            patch.setattr(store, "read_json_file", busy)
            assert client.get(f"/v1/runs/{rid}").status_code == 503  # not "there is no run"
        client.post(f"/v1/projects/{made['id']}/remove")
        assert client.get(f"/v1/runs/{rid}").status_code == 404


def test_runs_that_cannot_be_read_hide_no_run_of_another_project(
    config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with client_of(config) as client:
        new(client, tmp_path / "bad")
        rid = run_to_end(client, new(client, tmp_path / "good")["id"])
    real = index_module.RunIndex.contains

    def contains(self: index_module.RunIndex, run_id: str) -> bool:
        if self.path.parent.name == "bad":
            raise OSError(5, "Input/output error")
        return real(self, run_id)

    monkeypatch.setattr(index_module.RunIndex, "contains", contains)
    with client_of(config) as client:
        assert client.get(f"/v1/runs/{rid}").json()["state"] == "done"


def test_a_place_that_cannot_be_written_takes_no_project(
    config: ServiceConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "file"
    file.write_text("")
    registry = store.ProjectRegistry(tmp_path / "config", file)
    with pytest.raises(ServiceError) as refused, registry.arriving():
        pass
    assert (refused.value.status, refused.value.code) == (400, "E186")
    registry = store.ProjectRegistry(tmp_path / "config", tmp_path / "data")

    def full(source: Path, target: Path) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(store, "move", full)
    record = store.ProjectRecord("p", "P", "2026-12-28T00:00:00Z", 1, 0)
    with registry.arriving() as folder, pytest.raises(ServiceError) as refused:
        registry.take(record, folder)
    assert (refused.value.status, refused.value.code) == (400, "E186")
    assert not folder.exists()
    with pytest.raises(ServiceError) as unknown:
        registry.note("p", {"opened": True})
    assert unknown.value.status == 404
