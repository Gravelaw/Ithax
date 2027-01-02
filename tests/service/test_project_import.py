"""Opening a project's zip or its copy (spec 3 "Endpoints", the open and import notes; #825).

Acceptance rows (M21c): a zip made by the export opens; a copy of a registered project opens as
a project of its own or in the place of the first; a zip that is not safe to unpack, and a
folder whose ``runs`` or ``data`` leads out of it, are refused with E186 and nothing is written.
"""

import io
import json
import shutil
import stat
import tracemalloc
import zipfile
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from ithax.files import atomic_write
from ithax.runs.manifest import MANIFEST_FILE, write_manifest
from ithax.runs.tables import MAX_SUMMARY_BYTES, SUMMARY_FILE
from ithax.service import project_zip
from service.service_support import assert_error
from service.test_runs import (
    FINAL,
    client,
    folder_of,
    project,
    run_config,
    shop,
    start,
    state_of,
    wait_state,
    waiting,
)

__all__ = ["client", "run_config"]  # fixtures used by name

Json = dict[str, Any]


def ended_run(client: TestClient, pid: str) -> str:
    rid = start(client, pid)
    waiting(client, rid)
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)
    return rid


def exported(client: TestClient, pid: str) -> bytes:
    return client.get(f"/v1/projects/{pid}/export").content


def import_zip(client: TestClient, zipped: bytes, way: str | None = None) -> Any:
    return client.post(
        "/v1/projects/import",
        files={"file": ("shop.zip", zipped, "application/zip")},
        data={} if way is None else {"as": way},
    )


def projects(client: TestClient) -> list[Json]:
    listed: list[Json] = client.get("/v1/projects").json()
    return listed


def refused(client: TestClient, response: Any, path: str = "/file") -> str:
    """The message of an E186 answer, which made no project and left no folder."""
    assert response.status_code == 400, response.text
    assert_error(response.json(), "E186")
    assert [issue["path"] for issue in response.json()["issues"]] == [path]
    message: str = response.json()["error"]["message"]
    return message


def made_folders(client: TestClient) -> set[str]:
    root = state_of(client).projects.data_dir / "projects"
    return {entry.name for entry in root.iterdir()} if root.is_dir() else set()


# --- a zip -----------------------------------------------------------------------------


def test_an_exported_project_opens_again_with_its_model_data_and_runs(client: TestClient) -> None:
    pid = project(client, shop())
    (folder_of(client, pid) / "data" / "waits.csv").write_text("wait\n1\n")
    rid = ended_run(client, pid)
    model = client.get(f"/v1/projects/{pid}/model").json()
    zipped = exported(client, pid)
    client.post(f"/v1/projects/{pid}/remove")

    opened = import_zip(client, zipped)

    assert opened.status_code == 200, opened.text
    assert opened.json()["id"] == pid
    assert opened.json()["available"]
    assert client.get(f"/v1/projects/{pid}/model").json() == model
    assert [run["run_id"] for run in client.get(f"/v1/projects/{pid}/runs").json()] == [rid]
    assert (folder_of(client, pid) / "data" / "waits.csv").read_text() == "wait\n1\n"


def test_a_project_exported_without_data_and_runs_opens_and_runs(client: TestClient) -> None:
    pid = project(client, shop())
    zipped = client.get(f"/v1/projects/{pid}/export?data=false&runs=false").content
    client.post(f"/v1/projects/{pid}/remove")
    assert import_zip(client, zipped).status_code == 200
    ended_run(client, pid)


def test_a_folder_zipped_by_hand_opens(client: TestClient) -> None:
    pid = project(client, shop())
    folder = folder_of(client, pid)
    client.get(f"/v1/projects/{pid}/runs")  # makes the run index
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        archive.writestr("__MACOSX/._project.json", "x")
        archive.writestr("My shop/", "")
        for path in folder.iterdir():
            if path.is_file():
                archive.write(path, f"My shop/{path.name}")
    opened = import_zip(client, made.getvalue(), "copy").json()
    names = {path.name for path in Path(opened["path"]).iterdir()}
    assert names == {"project.json", "model.json", "data", "runs"}  # its own index comes later


def test_a_copy_is_asked_about_first(client: TestClient) -> None:
    pid = project(client, shop())
    message = refused(client, import_zip(client, exported(client, pid)), "/as")
    assert str(folder_of(client, pid)) in message
    assert len(projects(client)) == 1
    assert made_folders(client) == {pid}


def test_a_separate_copy_has_its_own_id_name_and_runs(client: TestClient) -> None:
    pid = project(client, shop())
    rid = ended_run(client, pid)
    opened = import_zip(client, exported(client, pid), "copy").json()
    new = opened["id"]
    assert new != pid
    assert opened["name"] == f"{projects(client)[0]['name']} (copy)"
    (run,) = client.get(f"/v1/projects/{new}/runs").json()
    assert run["run_id"] != rid
    assert run["run_id"][:15] == rid[:15]
    assert run["project_id"] == new
    assert client.get(f"/v1/runs/{run['run_id']}").json() == run
    # The first project is as it was, and each has its own model.
    assert [run["run_id"] for run in client.get(f"/v1/projects/{pid}/runs").json()] == [rid]
    changed = {**shop(), "meta": {"name": "Changed"}}
    assert client.put(f"/v1/projects/{new}/model", json=changed).status_code == 200
    assert client.get(f"/v1/projects/{pid}/model").json()["model"]["meta"]["name"] != "Changed"


def test_a_copy_in_the_place_of_the_first_keeps_the_firsts_folder(client: TestClient) -> None:
    pid = project(client, shop())
    zipped = exported(client, pid)
    first = folder_of(client, pid)
    before = client.get(f"/v1/projects/{pid}/model").json()
    changed = {**shop(), "meta": {"name": "Changed since"}}
    client.put(f"/v1/projects/{pid}/model", json=changed)
    seen = client.get(f"/v1/projects/{pid}/model").json()["revision"]

    opened = import_zip(client, zipped, "replace").json()

    assert opened["id"] == pid
    assert [entry["id"] for entry in projects(client)] == [pid]
    assert Path(opened["path"]) != first
    now = client.get(f"/v1/projects/{pid}/model").json()
    assert now["model"] == before["model"]
    assert now["revision"] > seen  # a window that states the old one is refused (E181)
    assert json.loads((first / "model.json").read_text())["meta"]["name"] == "Changed since"


def test_a_project_with_a_run_going_is_not_replaced(client: TestClient) -> None:
    pid = project(client, shop())
    zipped = exported(client, pid)
    rid = start(client, pid)
    waiting(client, rid)
    response = import_zip(client, zipped, "replace")
    assert response.status_code == 409
    assert_error(response.json(), "E188")
    assert made_folders(client) == {pid}
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)
    assert import_zip(client, zipped, "replace").status_code == 200


def test_the_way_must_be_one_of_the_two(client: TestClient) -> None:
    pid = project(client, shop())
    response = import_zip(client, exported(client, pid), "merge")
    assert response.status_code == 400
    assert_error(response.json(), "E184")
    folder = str(folder_of(client, pid))
    response = client.post("/v1/projects/open", json={"path": folder, "as": "merge"})
    assert response.status_code == 400
    assert_error(response.json(), "E184")


# --- a zip that is refused -------------------------------------------------------------


def zip_of(client: TestClient, *extra: tuple[str | zipfile.ZipInfo, str]) -> bytes:
    """A project's zip, not registered, with the ``extra`` files."""
    pid = project(client, shop())
    folder = folder_of(client, pid)
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        for name in ("project.json", "model.json"):
            archive.write(folder / name, name)
        for name_or_info, text in extra:
            archive.writestr(name_or_info, text)
    client.post(f"/v1/projects/{pid}/remove")
    return made.getvalue()


def _linked() -> zipfile.ZipInfo:
    info = zipfile.ZipInfo("runs")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    return info


@pytest.mark.parametrize(
    "name",
    [
        "../outside.txt",
        "data/../../outside.txt",
        "/tmp/outside.txt",
        "data//outside.txt",
        "./outside.txt",
        "a\\..\\..\\outside.txt",
        "data/\x01.txt",
        "model.json",
        _linked(),
    ],
)
@pytest.mark.filterwarnings("ignore:Duplicate name:UserWarning")
def test_a_zip_with_a_name_that_leaves_the_folder_is_refused(
    client: TestClient, name: str | zipfile.ZipInfo
) -> None:
    zipped = zip_of(client, (name, "../elsewhere"))
    before = made_folders(client)
    assert "cannot have" in refused(client, import_zip(client, zipped))
    assert projects(client) == []
    assert made_folders(client) == before


def test_a_zip_over_a_limit_is_refused(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    zipped = zip_of(client, ("big.txt", "0" * 100_000))
    before = made_folders(client)
    for name, limit in (
        ("MAX_FILES", 2),
        ("MAX_UNPACKED_BYTES", 100_000),
        ("MAX_DIRECTORY_BYTES", 60),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(project_zip, name, limit)
            refused(client, import_zip(client, zipped))
    with monkeypatch.context() as patch:
        patch.setattr("ithax.service.project_import.MAX_ZIP_BYTES", 1000)
        patch.setattr("ithax.service.project_import.MAX_FORM_BYTES", 0)
        assert "larger than" in refused(client, import_zip(client, zipped))
    with monkeypatch.context() as patch:
        full = shutil.disk_usage(".")._replace(free=10)
        patch.setattr(shutil, "disk_usage", lambda _path: full)
        assert "no room" in refused(client, import_zip(client, zipped))
    assert made_folders(client) == before
    assert import_zip(client, zipped).status_code == 200


def test_a_zip_of_too_many_folders_or_too_deep_or_with_huge_manifests_is_refused(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #825: each costs time or memory after the zip is unpacked."""
    deep = zip_of(client, ("/".join("a" * 16) + "/x.txt", ""))
    refused(client, import_zip(client, deep))
    monkeypatch.setattr(project_zip, "MAX_FILES", 16)
    refused(client, import_zip(client, zip_of(client, ("/".join("abcdefghijklmno") + "/x", ""))))
    rid = "20261227T100000-ABCDEF"
    for name in (f"runs/{rid}/manifest.json", "data/index.json"):
        monkeypatch.setattr(project_zip, "MAX_READ_WHOLE_BYTES", 1000)
        refused(client, import_zip(client, zip_of(client, (name, "[" + "[]," * 400 + "[]]"))))


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_a_file_packed_in_another_way_is_refused(client: TestClient, method: int) -> None:
    made = io.BytesIO(zip_of(client))
    with zipfile.ZipFile(made, "a") as archive:
        archive.writestr("data/a.csv", "wait", compress_type=method)
    assert "packed in another way" in refused(client, import_zip(client, made.getvalue()))


def test_a_size_that_lies_is_refused_without_the_memory_it_would_take(client: TestClient) -> None:
    """The directory says 1,000 bytes for a ``project.json`` that unpacks to 300 MiB."""
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as archive:
        with archive.open("project.json", "w") as packed:
            for _ in range(300):
                packed.write(b" " * 2**20)
    raw = made.getvalue().replace((300 * 2**20).to_bytes(4, "little"), (1000).to_bytes(4, "little"))
    tracemalloc.start()
    try:
        refused(client, import_zip(client, raw))
        assert tracemalloc.get_traced_memory()[1] < 50 * 2**20
    finally:
        tracemalloc.stop()


def test_a_name_that_is_not_utf_8_is_refused(client: TestClient) -> None:
    zipped = zip_of(client, ("a\u00e9.txt", "")).replace("a\u00e9".encode(), b"a\xff\xfe")
    refused(client, import_zip(client, zipped))


def test_a_damaged_file_or_one_that_is_no_project_is_refused(client: TestClient) -> None:
    zipped = zip_of(client, ("data/a.csv", "wait\n1\n2\n"))
    before = made_folders(client)
    damaged = zipped.replace(b"wait\n1\n2\n", b"wait\n9\n9\n")
    assert "damaged" in refused(client, import_zip(client, damaged))
    empty = io.BytesIO()
    zipfile.ZipFile(empty, "w").close()
    for content in (b"", b"not a zip", empty.getvalue()):
        refused(client, import_zip(client, content))
    assert made_folders(client) == before


@pytest.mark.parametrize("record", ["{", "[]", '{"id": "../../x"}', "9" * 5000])
def test_a_zip_whose_project_json_is_not_one_is_refused(client: TestClient, record: str) -> None:
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        archive.writestr("project.json", record)
    assert "not the zip of a project" in refused(client, import_zip(client, made.getvalue()))


def test_a_zip_of_a_newer_layout_is_refused(client: TestClient) -> None:
    """#815: it says to update, not that the zip is no project's."""
    record = json.loads((folder_of(client, project(client, shop())) / "project.json").read_text())
    before = made_folders(client)
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        archive.writestr("project.json", json.dumps(record | {"layout_version": 2}))
    response = import_zip(client, made.getvalue())
    assert "newer version" in refused(client, response)
    assert "Update Ithax" in response.json()["issues"][0]["hint"]
    assert made_folders(client) == before


def test_a_form_without_the_file_is_400(client: TestClient) -> None:
    for response in (
        client.post("/v1/projects/import", json={}),
        client.post("/v1/projects/import", files={"as": (None, "copy")}),
    ):
        assert response.status_code == 400
        assert_error(response.json(), "E184")


# --- at the same time as something else ----------------------------------------------


def test_a_run_being_started_while_its_project_is_replaced_is_refused(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #825: it went to the old folder, where nothing found or stopped it."""
    pid = project(client, shop())
    zipped = exported(client, pid)
    runs = state_of(client).runs
    whole = runs._checked_remote

    def replaced_meanwhile(*given: Any) -> Any:
        assert import_zip(client, zipped, "replace").status_code == 200
        return whole(*given)

    with monkeypatch.context() as patch:
        patch.setattr(runs, "_checked_remote", replaced_meanwhile)
        response = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert response.status_code == 409, response.text
    assert_error(response.json(), "E188")
    assert runs.unfinished(pid) == []
    ended_run(client, pid)


def test_two_imports_of_one_zip_leave_the_first_whole(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #825: the second's failure removed the folder of the first."""
    pid = project(client, shop())
    zipped = exported(client, pid)
    client.post(f"/v1/projects/{pid}/remove")
    shutil.rmtree(state_of(client).projects.data_dir / "projects" / pid)
    unpack = project_zip.unpack
    first: list[Any] = []

    def overtaken(*given: Any) -> None:
        unpack(*given)
        if not first:
            first.append(None)
            first[0] = import_zip(client, zipped)

    monkeypatch.setattr("ithax.service.project_import.unpack", overtaken)
    refused(client, import_zip(client, zipped), "/as")
    assert first[0].status_code == 200
    assert projects(client)[0]["available"]
    assert made_folders(client) == {pid}


def test_results_of_too_many_values_are_not_read(client: TestClient) -> None:
    """Review of #825: opening the project read them, which took 1.7 GB."""
    pid = project(client, shop())
    rid = ended_run(client, pid)
    empty = "[" + "[]," * (MAX_SUMMARY_BYTES // 32) + "[]]"
    run = folder_of(client, pid) / "runs" / rid
    (run / SUMMARY_FILE).write_text(f'{{"x":{empty}}}')
    write_manifest(run, {**json.loads((run / MANIFEST_FILE).read_text()), "state": "done"})
    copy = import_zip(client, exported(client, pid), "copy").json()["id"]
    (done,) = client.get(f"/v1/projects/{copy}/runs").json()
    response = client.get(f"/v1/runs/{done['run_id']}/summary")
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    assert "more than 64 MiB" in response.text


def test_what_a_stopped_service_left_half_unpacked_is_removed(client: TestClient) -> None:
    pid = project(client, shop())
    store = state_of(client).projects
    with store.arriving() as folder:
        (folder / "model.json").write_text("{")
        store.clear_arriving()
        assert made_folders(client) == {pid}


# --- a folder --------------------------------------------------------------------------


def copied(client: TestClient, pid: str, to: Path) -> Path:
    shutil.copytree(folder_of(client, pid), to)
    return to


def test_a_copied_folder_opens_as_a_separate_copy(client: TestClient, tmp_path: Path) -> None:
    pid = project(client, shop())
    first, second = ended_run(client, pid), ended_run(client, pid)
    chain = folder_of(client, pid) / "runs" / second
    manifest = json.loads((chain / MANIFEST_FILE).read_text())
    member = {"id": "m", "experiment_id": "base", "run_id": first, "reused": True}
    write_manifest(chain, {**manifest, "chain": {"members": [member]}})
    copy = copied(client, pid, tmp_path / "copy")
    record = json.loads((copy / "project.json").read_text())
    (copy / "project.json").write_text(json.dumps(record | {"later": [1]}))

    opened = client.post("/v1/projects/open", json={"path": str(copy), "as": "copy"})

    assert opened.status_code == 200, opened.text
    assert json.loads((copy / "project.json").read_text())["later"] == [1]  # unknown, kept (#815)
    assert opened.json()["path"] == str(copy)
    own = client.get(f"/v1/projects/{opened.json()['id']}/runs").json()
    assert {run["run_id"] for run in own}.isdisjoint({first, second})
    chained = next(run for run in own if run["chain"] is not None)
    other = next(run for run in own if run["chain"] is None)
    assert chained["chain"]["members"][0]["run_id"] == other["run_id"]
    # Opened again, it is what it was made: a project of its own, under one id.
    again = client.post("/v1/projects/open", json={"path": str(copy), "as": "copy"})
    assert again.json()["id"] == opened.json()["id"]


def test_a_copied_folder_opens_in_the_place_of_the_first(
    client: TestClient, tmp_path: Path
) -> None:
    pid = project(client, shop())
    rid = ended_run(client, pid)
    copy = copied(client, pid, tmp_path / "copy")
    asked = client.post("/v1/projects/open", json={"path": str(copy)})
    refused(client, asked, "/as")
    opened = client.post("/v1/projects/open", json={"path": str(copy), "as": "replace"}).json()
    assert (opened["id"], opened["path"]) == (pid, str(copy))
    assert [run["run_id"] for run in client.get(f"/v1/projects/{pid}/runs").json()] == [rid]
    assert len(projects(client)) == 1


def test_a_separate_copy_stopped_half_way_names_no_run_of_the_first(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = project(client, shop())
    first, second = sorted((ended_run(client, pid), ended_run(client, pid)))
    chain = folder_of(client, pid) / "runs" / second
    manifest = json.loads((chain / MANIFEST_FILE).read_text())
    member = {"id": "m", "experiment_id": "base", "run_id": first, "reused": True}
    named = {"chain": {"members": [member]}, "chain_inputs": [{"run_id": first}]}
    write_manifest(chain, {**manifest, **named})
    copy = copied(client, pid, tmp_path / "copy")
    body = {"path": str(copy), "as": "copy"}
    write = atomic_write

    def full(path: Path, data: bytes) -> None:
        if b'"chain": {' in data:
            raise OSError("disk full")
        write(path, data)

    with monkeypatch.context() as patch:
        patch.setattr("ithax.service.project_copy.atomic_write", full)
        refused_open = client.post("/v1/projects/open", json=body)
    assert refused_open.status_code == 400
    assert len(projects(client)) == 1
    opened = client.post("/v1/projects/open", json=body).json()
    own = client.get(f"/v1/projects/{opened['id']}/runs").json()
    assert len(own) == 2
    chained = next(run for run in own if run["chain"] is not None)
    assert chained["chain"]["members"][0]["run_id"] is None
    kept = folder_of(client, opened["id"]) / "runs" / chained["run_id"] / MANIFEST_FILE
    assert first not in kept.read_text()


@pytest.mark.parametrize("name", ["runs", "data"])
def test_a_folder_whose_files_would_go_elsewhere_is_refused(
    client: TestClient, tmp_path: Path, name: str
) -> None:
    pid = project(client, shop())
    folder = folder_of(client, pid)
    outside = tmp_path / "outside"
    shutil.move(folder / name, outside)
    try:
        (folder / name).symlink_to(outside, target_is_directory=True)
    except OSError:  # pragma: no cover - Windows without the right to make links
        pytest.skip("symbolic links cannot be made here")
    answers = [
        client.post(f"/v1/projects/{pid}/runs", json={}),
        client.get(f"/v1/projects/{pid}/model"),
        client.post("/v1/projects/open", json={"path": str(folder)}),
    ]
    for response in answers:
        assert response.status_code == 400
        assert_error(response.json(), "E186")
        assert f"'{name}'" in response.json()["error"]["message"]
    assert not projects(client)[0]["available"]
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("name", ["runs", "data"])
@pytest.mark.parametrize("target", [None, "nowhere", "itself"])
def test_a_folder_that_is_no_folder_is_refused(
    client: TestClient, name: str, target: str | None
) -> None:
    """A file, a link to nothing and a link to itself, on every version of Python."""
    pid = project(client, shop())
    place = folder_of(client, pid) / name
    shutil.rmtree(place)
    try:
        if target is None:
            place.write_text("")
        else:
            place.symlink_to(place if target == "itself" else place.with_name(target))
    except OSError:  # pragma: no cover - Windows without the right to make links
        pytest.skip("symbolic links cannot be made here")
    for response in (
        client.post(f"/v1/projects/{pid}/runs", json={}),
        client.post("/v1/projects/open", json={"path": str(place.parent), "as": "copy"}),
    ):
        assert response.status_code == 400
        assert_error(response.json(), "E186")
        assert f"'{name}'" in response.json()["error"]["message"]


def test_a_project_without_its_folders_still_opens(client: TestClient) -> None:
    pid = project(client, shop())
    for name in ("runs", "data"):
        shutil.rmtree(folder_of(client, pid) / name)
    assert client.get(f"/v1/projects/{pid}/model").status_code == 200
