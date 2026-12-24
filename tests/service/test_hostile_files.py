"""Hostile files sent to the import, the fit and the run table routes (#567; spec 3
"Acceptance tests"): each is one refused request, the service's own memory hardly grows, and
it answers the next. The whole corpus is read without the routes in
``tests/properties/test_hostile_files.py``."""

import hashlib
import json
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from ithax.model import data_files
from ithax.model.bounded_child import run_child
from ithax.model.data import INDEX_FILE
from ithax.runs.manifest import MANIFEST_FILE
from ithax.runs.tables import SUMMARY_FILE
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from properties.documents import DATA_INDEX, KINDS, MANIFEST
from properties.hostile_files import CORPUS
from service.service_support import AUTH, BASE_URL, assert_error

RUN = "20261223T000000-ABCDEF"
#: The most the service's process may grow while a child reads: at most 2.8 MiB was measured,
#: and one of these files decoded in it takes over 100.
GROWTH_BYTES = 64 * 2**20


def flipped(kind: str, part: str) -> Callable[[], bytes]:
    """A valid file with the first byte of its ``part`` flipped."""
    packing = KINDS[kind].packing
    assert packing is not None

    def made() -> bytes:
        parts = packing.opened(KINDS[kind].valid()[0])
        held = bytearray(parts[part])
        held[0] ^= 0xFF
        return packing.closed({**parts, part: bytes(held)})

    return made


DATA_FILES: dict[str, tuple[str, Callable[[], bytes]]] = {
    "a workbook with one far cell": ("xlsx", CORPUS["a far cell"].make),
    "a table that decodes to gigabytes": (
        "parquet",
        CORPUS["1,048,576 records of one 4 KiB text"].make,
    ),
    "a footer that understates that": (
        "parquet",
        CORPUS["1,024 texts of 1 MiB, understated"].make,
    ),
    "a footer that aborts pyarrow": ("parquet", CORPUS["a footer that aborts pyarrow"].make),
    "a workbook with a byte flipped": ("xlsx", flipped("xlsx file", "xl/workbook.xml")),
    "a Parquet file with a byte flipped": ("parquet", flipped("parquet file", "footer")),
}
RUN_TABLES: dict[str, Callable[[], bytes]] = {
    "8,388,608 rows": CORPUS["a run table of 8,388,608 rows"].make,
    "a footer that aborts pyarrow": CORPUS["a run table that aborts pyarrow"].make,
    "a byte flipped": flipped("run table", "footer"),
}


@pytest.fixture
def client(config: ServiceConfig) -> Iterator[TestClient]:
    with TestClient(create_app(config), base_url=BASE_URL, headers=AUTH) as test_client:
        yield test_client


@pytest.fixture
def project(client: TestClient) -> str:
    pid: str = client.post("/v1/projects", json={"name": "Shop"}).json()["id"]
    return pid


def folder_of(client: TestClient, pid: str) -> Path:
    folder: Path = client.app.state.service.projects.folder(pid)  # type: ignore[attr-defined]
    return folder


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The child processes started to read a file, by module."""
    started: list[str] = []

    def counted(module: str, *rest: Any) -> bytes:
        started.append(module)
        return run_child(module, *rest)

    monkeypatch.setattr(data_files, "run_child", counted)
    return started


def peak(reset: bool = False) -> int:
    """The most this process has held since the last ``reset``; 0 where /proc does not say."""
    if sys.platform != "linux":
        return 0
    if reset:
        Path("/proc/self/clear_refs").write_text("5")
    status = Path("/proc/self/status").read_text()
    return int(status.split("VmHWM:")[1].split()[0]) * 1024


@pytest.mark.parametrize("name", DATA_FILES)
def test_a_hostile_data_file_is_one_e189_at_the_import_and_at_the_fit(
    client: TestClient, project: str, reads: list[str], name: str
) -> None:
    form, make = DATA_FILES[name]
    raw = make()
    url, stored = f"/v1/projects/{project}/data", f"a.{form}"
    before = peak(reset=True)
    imported = client.post(url, files={"file": (stored, raw)})
    # The fit reads the file of a project folder that someone else made.
    data = folder_of(client, project) / "data"
    data.mkdir(exist_ok=True)
    (data / stored).write_bytes(raw)
    entry = {
        **DATA_INDEX["files"][0],  # type: ignore[index]
        **{"name": stored, "format": form, "size": len(raw), "encoding": None, "delimiter": None},
        "sheet": "Sheet" if form == "xlsx" else None,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    (data / INDEX_FILE).write_text(json.dumps({"index_version": 1, "files": [entry]}))
    fitted = client.post(f"{url}/{stored}/fit", json={"column": "x"})
    assert peak() - before < GROWTH_BYTES
    for answer in (imported, fitted):
        assert answer.status_code == 400, answer.text
        assert_error(answer.json(), "E189")
        assert [issue["path"] for issue in answer.json()["issues"]] == ["/file"]
    assert len(reads) == 2  # the fit read it too, and did not refuse it by its hash
    following = client.post(url, files={"file": ("b.csv", b"x\n1\n")})
    assert following.status_code == 200, following.text


@pytest.mark.parametrize("name", RUN_TABLES)
def test_a_hostile_run_table_is_one_404_with_e185(
    client: TestClient, project: str, name: str
) -> None:
    run = folder_of(client, project) / "runs" / RUN
    (run / "tables").mkdir(parents=True)
    manifest = {**MANIFEST, "run_id": RUN, "project_id": project}
    (run / MANIFEST_FILE).write_text(json.dumps(manifest))
    (run / SUMMARY_FILE).write_text("{}")
    kept = {path.name: path.read_bytes() for path in run.iterdir() if path.is_file()}
    table = run / "tables" / "replications.parquet"
    table.write_bytes(RUN_TABLES[name]())
    before = peak(reset=True)
    answer = client.get(f"/v1/runs/{RUN}/tables/replications")
    assert peak() - before < GROWTH_BYTES
    assert answer.status_code == 404, answer.text
    assert_error(answer.json(), "E185")
    assert "has no readable table" in answer.json()["error"]["message"]
    # Spec 1's run folder: the refusal is the read's, and says nothing of the run.
    assert client.get(f"/v1/runs/{RUN}").json()["state"] == "done"
    assert {path.name: path.read_bytes() for path in run.iterdir() if path.is_file()} == kept
    table.write_bytes(KINDS["run table"].valid()[0])
    assert client.get(f"/v1/runs/{RUN}/tables/replications").status_code == 200
