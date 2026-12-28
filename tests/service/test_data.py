"""The data endpoints (spec 3 "Endpoints", the data rows and notes, "Project folder";
AKS-113): ``POST``/``GET /v1/projects/{pid}/data``, ``DELETE .../data/{file}`` and
``POST .../data/{file}/fit``, the column index, and a run that uses ``empirical`` ``data``.
"""

import hashlib
import io
import json
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from ithax.model import bounded_child, data_files
from ithax.model import data as data_module
from ithax.model.data import INDEX_FILE
from ithax.model.data_files import FailedReader
from ithax.runs.manifest import read_manifest
from ithax.service import data as data_routes
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.projects_store import PROJECT_FILE
from ithax.service.state import ServiceState
from service.service_support import AUTH, BASE_URL, assert_error

Json = dict[str, Any]
ROOT = Path(__file__).resolve().parents[2]
TIMEOUT_S = 120.0

#: What the import's answer has beyond the file as listed (#260: a workbook's sheets).
RESPONSE_ONLY = ("preview", "sheets")

GAPS = "time,gap_min\n08:00:12,1.8\n08:02:40,2.5\n08:03:05,0.4\n08:06:51,3.8\n08:07:30,0.7\n"


@pytest.fixture
def client(config: ServiceConfig) -> Iterator[TestClient]:
    with TestClient(create_app(config), base_url=BASE_URL, headers=AUTH) as test_client:
        yield test_client


def state_of(client: TestClient) -> ServiceState:
    app = client.app
    assert isinstance(app, FastAPI)
    state = app.state.service
    assert isinstance(state, ServiceState)
    return state


def project(client: TestClient) -> str:
    response = client.post("/v1/projects", json={"name": "Shop"})
    assert response.status_code == 200, response.text
    pid: str = response.json()["id"]
    return pid


def folder_of(client: TestClient, pid: str) -> Path:
    return state_of(client).projects.folder(pid)


def upload(
    client: TestClient,
    pid: str,
    name: str = "arrivals.csv",
    raw: bytes = GAPS.encode(),
    units: object = None,
    *,
    content_type: str = "text/csv",
    parts: dict[str, str] | None = None,
) -> Any:
    form = (
        {} if units is None else {"units": units if isinstance(units, str) else json.dumps(units)}
    )
    form.update(parts or {})
    return client.post(
        f"/v1/projects/{pid}/data", files={"file": (name, raw, content_type)}, data=form
    )


def xlsx(*rows: tuple[object, ...]) -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Log"
    for row in rows:
        sheet.append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def refusal(response: Any, status: int, code: str, path: str | None = None) -> Json:
    assert response.status_code == status, response.text
    body: Json = response.json()
    assert_error(body, code, optional=("sheets",))
    if path is not None:
        assert [issue["path"] for issue in body["issues"]] == [path], body
        assert all(issue["code"] == code for issue in body["issues"])
    assert "Traceback" not in response.text and "Error:" not in response.text
    return body


def data_listing(folder: Path) -> list[str]:
    return sorted(path.name for path in (folder / "data").iterdir())


# --- POST .../data ---------------------------------------------------------------------


def test_an_uploaded_csv_gives_columns_types_units_and_a_preview(client: TestClient) -> None:
    pid = project(client)
    response = upload(client, pid, units={"gap_min": "min"})
    assert response.status_code == 200, response.text
    body = response.json()
    raw = GAPS.encode()
    assert body["name"] == "arrivals.csv"
    assert body["format"] == "csv" and body["sheet"] is None
    assert body["size"] == len(raw)
    assert body["sha256"] == hashlib.sha256(raw).hexdigest()
    assert body["imported"].endswith("Z")
    assert body["rows"] == 5
    assert body["columns"] == [
        {"name": "time", "type": "text", "unit": None, "largest": None, "evenly_rising": None},
        {
            "name": "gap_min",
            "type": "number",
            "unit": "min",
            "largest": 3.8,
            "evenly_rising": False,
        },
    ]
    assert body["preview"][:2] == [["08:00:12", 1.8], ["08:02:40", 2.5]]
    folder = folder_of(client, pid)
    # Imported unchanged, plus the column index.
    assert (folder / "data" / "arrivals.csv").read_bytes() == raw
    index = json.loads((folder / "data" / INDEX_FILE).read_text(encoding="utf-8"))
    entry = {key: value for key, value in body.items() if key not in RESPONSE_ONLY}
    assert index == {"index_version": 1, "files": [entry]}
    assert data_listing(folder) == ["arrivals.csv", INDEX_FILE]


def test_an_uploaded_excel_file_gives_a_column_index_with_units(client: TestClient) -> None:
    pid = project(client)
    raw = xlsx(("machine", "repair_h"), ("A", 1.5), ("B", 2), ("C", 0.5))
    response = upload(
        client, pid, "repairs.xlsx", raw, {"repair_h": "h"}, content_type="application/octet-stream"
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["format"] == "xlsx" and body["sheet"] == "Log"
    assert body["columns"] == [
        {"name": "machine", "type": "text", "unit": None, "largest": None, "evenly_rising": None},
        {"name": "repair_h", "type": "number", "unit": "h", "largest": 2.0, "evenly_rising": False},
    ]
    assert body["preview"] == [["A", 1.5], ["B", 2.0], ["C", 0.5]]
    assert client.get(f"/v1/projects/{pid}/data").json()[0]["columns"][1]["unit"] == "h"


def test_an_uploaded_parquet_file_is_listed_and_fitted(client: TestClient) -> None:
    # #117 (D6): a Parquet file is imported, listed and fitted as a CSV or a workbook is.
    import pyarrow as pa
    import pyarrow.parquet as pq

    out = io.BytesIO()
    gaps = [float(line) for line in exponential_column().decode().split()[1:]]
    pq.write_table(pa.table({"gap": pa.array(gaps), "day": pa.array(["Mon"] * len(gaps))}), out)
    pid = project(client)
    response = upload(
        client,
        pid,
        "gaps.parquet",
        out.getvalue(),
        {"gap": "min"},
        content_type="application/octet-stream",
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["format"], body["sheet"], body["encoding"], body["delimiter"]) == (
        "parquet",
        None,
        None,
        None,
    )
    assert body["sheets"] is None
    assert body["columns"][0] == {
        "name": "gap",
        "type": "number",
        "unit": "min",
        "largest": max(gaps),
        "evenly_rising": False,
    }
    assert client.get(f"/v1/projects/{pid}/data").json()[0]["format"] == "parquet"
    fit = client.post(f"/v1/projects/{pid}/data/gaps.parquet/fit", json={"column": "gap"})
    assert fit.status_code == 200, fit.text
    assert fit.json()["values"] == len(gaps)
    # A sheet is for a workbook only.
    refused = upload(
        client,
        pid,
        "gaps.parquet",
        out.getvalue(),
        parts={"sheet": "Log"},
        content_type="application/octet-stream",
    )
    refusal(refused, 400, "E184", "/sheet")


@pytest.mark.parametrize("name", ["a.parquet", "a.csv"])
def test_a_file_whose_turn_to_be_read_does_not_come_is_e189(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """#655: as many files as may be read at once are, and this one waited its time."""
    pid = project(client)
    assert upload(client, pid, "b.csv").status_code == 200
    monkeypatch.setattr(bounded_child._allowed, "most", 0)
    monkeypatch.setattr(bounded_child, "TURN_WAIT_S", 0.0)
    with bounded_child.own_turn():
        responses = [upload(client, pid, name, b"PAR1 any PAR1")]
        if name == "a.csv":
            fit = f"/v1/projects/{pid}/data/b.csv/fit"
            responses.append(client.post(fit, json={"column": "gap_min"}))
    for response in responses:
        body = refusal(response, 400, "E189", "/file")
        assert "other files" in json.dumps(body) and "damaged" not in json.dumps(body)


def test_a_parquet_file_that_cannot_be_read_is_e189(client: TestClient) -> None:
    pid = project(client)
    body = refusal(upload(client, pid, "a.parquet", b"PAR1 not parquet PAR1"), 400, "E189", "/file")
    assert body["error"]["message"].startswith("The file cannot be read as Parquet")
    assert "sheets" not in body


def test_a_unit_may_be_null_and_columns_left_out_have_none(client: TestClient) -> None:
    pid = project(client)
    response = upload(client, pid, units={"gap_min": None})
    assert response.status_code == 200, response.text
    assert [column["unit"] for column in response.json()["columns"]] == [None, None]


def test_importing_a_name_again_replaces_it_in_place(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    upload(client, pid, "b.csv", b"y\n2\n")
    again = upload(client, pid, "a.csv", b"x\n1\n5\n", {"x": "s"})
    assert again.status_code == 200, again.text
    listed = client.get(f"/v1/projects/{pid}/data").json()
    assert [entry["name"] for entry in listed] == ["a.csv", "b.csv"]
    assert listed[0]["rows"] == 2 and listed[0]["columns"][0]["unit"] == "s"
    assert (folder_of(client, pid) / "data" / "a.csv").read_bytes() == b"x\n1\n5\n"


def test_a_windows_path_sent_as_the_file_name_is_reduced_to_its_last_part(
    client: TestClient,
) -> None:
    """python-multipart keeps only the last part of a name such as ``C:\\data\\a.csv`` or
    ``\\\\server\\a.csv``, as old browsers sent the whole path (spec 3 data notes)."""
    pid = project(client)
    response = upload(client, pid, "C:\\data\\a.csv", b"x\n1\n")
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "a.csv"
    assert data_listing(folder_of(client, pid)) == ["a.csv", INDEX_FILE]


def test_a_name_that_differs_only_in_case_is_refused(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    refusal(upload(client, pid, "A.CSV", b"x\n2\n"), 400, "E184", "/file")
    assert data_listing(folder_of(client, pid)) == ["a.csv", INDEX_FILE]


def test_a_non_ascii_name_is_imported_and_kept_composed(client: TestClient) -> None:
    """#260 (M6-54): letters of any script; a decomposed name is stored composed, and the
    two forms are one file."""
    pid = project(client)
    upload(client, pid, "zeita\u0308.csv", b"x\n1\n")
    assert data_listing(folder_of(client, pid)) == sorted(["zeit\u00e4.csv", INDEX_FILE])
    upload(client, pid, "zeit\u00e4.csv", b"x\n2\n")
    assert data_listing(folder_of(client, pid)) == sorted(["zeit\u00e4.csv", INDEX_FILE])
    refusal(upload(client, pid, "ZEIT\u00c4.CSV", b"x\n3\n"), 400, "E184", "/file")


@pytest.mark.parametrize("spelling", ["zeita\u0308.csv", "ZEIT\u00c4.CSV"])
def test_each_data_route_takes_any_spelling_of_a_stored_name(
    client: TestClient, spelling: str
) -> None:
    """Review of PR #480: fit and delete find the stored ``zeitä.csv`` by any spelling."""
    pid = project(client)
    upload(client, pid, "zeit\u00e4.csv", exponential_column(), {"gap": "min"})
    fitted = client.post(f"/v1/projects/{pid}/data/{spelling}/fit", json={"column": "gap"})
    assert fitted.status_code == 200, fitted.text
    removed = client.delete(f"/v1/projects/{pid}/data/{spelling}")
    assert removed.status_code == 200, removed.text
    assert data_listing(folder_of(client, pid)) == [INDEX_FILE]


def test_a_name_past_two_hundred_bytes_is_e184_and_one_at_the_limit_imports(
    client: TestClient,
) -> None:
    """Review of PR #480: 80 three-byte letters and .csv is 84 characters but 244 bytes;
    its staging file went past ext4's 255 bytes (E186). It is now E184 naming the byte
    limit, and a name of 200 bytes, whose staging name no longer carries it, imports."""
    pid = project(client)
    response = upload(client, pid, "\u65e5" * 80 + ".csv", b"x\n1\n")
    refusal(response, 400, "E184", "/file")
    assert "200 bytes" in response.text
    name = "\u65e5" * 65 + "a.csv"
    assert upload(client, pid, name, b"x\n1\n").status_code == 200
    assert data_listing(folder_of(client, pid)) == sorted([name, INDEX_FILE])


@pytest.mark.parametrize(
    "name",
    ["../escape.csv", "sub/a.csv", "sub\\a.csv", "con.csv", "a.txt", "", ".a.csv", "a\u200b.csv"],
)
def test_a_file_name_the_naming_rule_refuses_is_e184_and_saves_nothing(
    client: TestClient, name: str
) -> None:
    pid = project(client)
    response = upload(client, pid, name, b"x\n1\n")
    if name == "":
        # Without a file name the part is a field, not a file.
        refusal(response, 400, "E184")
    else:
        refusal(response, 400, "E184", "/file")
    folder = folder_of(client, pid)
    assert data_listing(folder) == []
    assert not (folder.parent / "escape.csv").exists()


@pytest.mark.parametrize(
    "raw",
    [b"", "café\n1\n".encode("windows-1252"), b"a,a\n1,2\n", b"a,b\n1,2,3\n", b"1,2\n3,4\n"],
)
def test_a_file_that_cannot_be_imported_is_e189_and_keeps_the_previous_files(
    client: TestClient, raw: bytes
) -> None:
    pid = project(client)
    upload(client, pid, "keep.csv", b"x\n1\n")
    before = client.get(f"/v1/projects/{pid}/data").json()
    refusal(upload(client, pid, "new.csv", raw), 400, "E189", "/file")
    refusal(upload(client, pid, "keep.csv", raw), 400, "E189", "/file")
    assert client.get(f"/v1/projects/{pid}/data").json() == before
    assert (folder_of(client, pid) / "data" / "keep.csv").read_bytes() == b"x\n1\n"


@pytest.mark.parametrize("raw", [b"not a zip", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600)])
def test_a_workbook_that_cannot_be_read_is_e189(client: TestClient, raw: bytes) -> None:
    pid = project(client)
    body = refusal(upload(client, pid, "a.xlsx", raw), 400, "E189", "/file")
    assert "Excel" in body["error"]["message"]


def test_a_file_above_the_size_limit_is_e189(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = project(client)
    monkeypatch.setattr(data_files, "MAX_FILE_BYTES", 10)
    refusal(upload(client, pid, "a.csv", b"x\n1\n2\n3\n4\n5\n"), 400, "E189", "/file")
    assert data_listing(folder_of(client, pid)) == []


def parquet_of_records(records: int) -> bytes:
    import pyarrow as pa
    import pyarrow.parquet as pq

    out = io.BytesIO()
    pq.write_table(pa.table({"gap": pa.nulls(records, pa.float64()).fill_null(1.5)}), out)
    return out.getvalue()


def parquet_of_bytes(size: int) -> bytes:
    """A Parquet file of exactly ``size`` bytes: 32 KiB texts stored as they are, then a note
    in the footer that fills what is left."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    def written(records: int, note: str) -> bytes:
        out = io.BytesIO()
        table = pa.table({"note": pa.array(["x" * 2**15] * records)})
        with pq.ParquetWriter(
            out, table.schema, compression="none", use_dictionary=False, store_schema=False
        ) as writer:
            writer.write_table(table)
            writer.add_key_value_metadata({"note": note})
        return out.getvalue()

    records = size // 2**15 - 2
    note = "y" * 2**15
    note += "y" * (size - len(written(records, note)))
    raw = written(records, note)
    assert len(raw) == size
    return raw


@pytest.mark.parametrize(
    ("made", "limit", "said"),
    [
        (parquet_of_records, 1_048_576, "The file has more than 1,048,576 records."),
        (parquet_of_bytes, 64 * 2**20, "at most 64 MiB (67,108,864 bytes) is taken."),
    ],
    ids=["records", "bytes"],
)
def test_a_parquet_file_at_each_real_limit_imports_and_one_over_it_is_e189(
    client: TestClient, made: Callable[[int], bytes], limit: int, said: str
) -> None:
    """The limits as shipped, not lowered by the test, and written out here (#650)."""
    pid = project(client)
    at = upload(client, pid, "at.parquet", made(limit), content_type="application/octet-stream")
    assert at.status_code == 200, at.text
    if made is parquet_of_records:
        assert at.json()["rows"] == limit
    else:
        assert at.json()["size"] == limit
    over = upload(
        client, pid, "over.parquet", made(limit + 1), content_type="application/octet-stream"
    )
    assert said in refusal(over, 400, "E189", "/file")["error"]["message"]
    assert data_listing(folder_of(client, pid)) == ["at.parquet", INDEX_FILE]


def test_a_request_above_the_size_limit_is_refused_while_it_is_read(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = project(client)
    monkeypatch.setattr(data_routes, "MAX_REQUEST_BYTES", 300)
    body = b"x\n" + b"1\n" * 400

    def chunks() -> Iterator[bytes]:  # no Content-Length: the limit applies while reading
        head = (
            b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n'
            b"Content-Type: text/csv\r\n\r\n"
        )
        yield head
        yield body
        yield b"\r\n--b--\r\n"

    response = client.post(
        f"/v1/projects/{pid}/data",
        content=chunks(),
        headers={"Content-Type": "multipart/form-data; boundary=b"},
    )
    refusal(response, 400, "E189", "/file")
    big = client.post(
        f"/v1/projects/{pid}/data",
        files={"file": ("a.csv", body, "text/csv")},
    )
    refusal(big, 400, "E189", "/file")
    assert data_listing(folder_of(client, pid)) == []


@pytest.mark.parametrize(
    ("request_kwargs", "path"),
    [
        ({"json": {"file": "a.csv"}}, ""),
        ({"content": b"x", "headers": {"Content-Type": "multipart/form-data"}}, ""),
        (
            {"content": b"garbage", "headers": {"Content-Type": "multipart/form-data; boundary=b"}},
            None,
        ),
        ({"files": {"data": ("a.csv", b"x\n1\n", "text/csv")}}, "/data"),
        ({"data": {"file": "a.csv"}}, ""),
        ({"files": {"file": (None, b"a.csv")}}, "/file"),
        ({"files": {"units": (None, b"{}")}}, "/file"),
        (
            {
                "files": [
                    ("file", ("a.csv", b"x\n1\n", "text/csv")),
                    ("file", ("b.csv", b"x\n1\n", "text/csv")),
                ]
            },
            "",
        ),
        ({"files": {"file": ("a.csv", b"x\n1\n", "text/csv")}, "data": {"other": "1"}}, "/other"),
    ],
)
def test_a_malformed_form_is_e184(
    client: TestClient, request_kwargs: dict[str, Any], path: str | None
) -> None:
    pid = project(client)
    response = client.post(f"/v1/projects/{pid}/data", **request_kwargs)
    refusal(response, 400, "E184", path)
    assert data_listing(folder_of(client, pid)) == []


@pytest.mark.parametrize(
    ("units", "path"),
    [
        ("not json", "/units"),
        ("[1]", "/units"),
        ('{"gap_min": NaN}', "/units"),
        ({"gap_min": "ms"}, "/units/gap_min"),
        ({"gap_min": 5}, "/units/gap_min"),
        ({"nope": "min"}, "/units/nope"),
        ({"time": "min"}, "/units/time"),
    ],
)
def test_units_that_cannot_be_used_are_e184(client: TestClient, units: object, path: str) -> None:
    pid = project(client)
    refusal(upload(client, pid, units=units), 400, "E184", path)
    assert data_listing(folder_of(client, pid)) == []


def test_an_unknown_project_is_404_and_an_unreadable_one_e186(client: TestClient) -> None:
    unknown = "00000000-0000-4000-8000-000000000000"
    refusal(upload(client, unknown), 404, "E185")
    refusal(client.get(f"/v1/projects/{unknown}/data"), 404, "E185")
    refusal(client.delete(f"/v1/projects/{unknown}/data/a.csv"), 404, "E185")
    refusal(
        client.post(f"/v1/projects/{unknown}/data/a.csv/fit", json={"column": "x"}), 404, "E185"
    )
    pid = project(client)
    (folder_of(client, pid) / PROJECT_FILE).write_text("{", encoding="utf-8")
    refusal(upload(client, pid), 400, "E186")
    refusal(client.get(f"/v1/projects/{pid}/data"), 400, "E186")


def test_an_import_that_fails_after_its_record_is_finished_on_next_use(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Redo only (#71, review of PR #182): the file and the index never disagree; the
    import is refused, and the next use of the project finishes it."""
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    folder = folder_of(client, pid)
    real = os.replace

    def replace(source: Any, target: Any) -> None:
        if Path(target).name == INDEX_FILE:
            raise PermissionError("denied")
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    response = upload(client, pid, "a.csv", b"x\n9\n")
    monkeypatch.undo()
    body = refusal(response, 400, "E186")
    assert "denied" not in json.dumps(body)
    assert "recorded" in body["error"]["message"]
    listed = client.get(f"/v1/projects/{pid}/data").json()
    assert [entry["name"] for entry in listed] == ["a.csv"]
    assert (folder / "data" / "a.csv").read_bytes() == b"x\n9\n"


def test_an_import_is_saved_while_the_project_s_writes_are_held(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """So no model write or run creation sees half an import."""
    pid = project(client)
    locks = state_of(client).models.locks
    held: list[bool] = []
    real = os.replace

    def replace(source: Any, target: Any) -> None:
        held.append(locks.is_held(pid))
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    assert upload(client, pid).status_code == 200
    monkeypatch.undo()
    assert held == [True, True, True]  # the commit record (#71), the file, the index


def test_a_data_folder_that_is_missing_is_made_again(client: TestClient) -> None:
    pid = project(client)
    (folder_of(client, pid) / "data").rmdir()
    assert client.get(f"/v1/projects/{pid}/data").json() == []
    assert upload(client, pid).status_code == 200


# --- GET .../data ----------------------------------------------------------------------


def test_the_list_holds_the_files_in_the_order_first_imported(client: TestClient) -> None:
    pid = project(client)
    assert client.get(f"/v1/projects/{pid}/data").json() == []
    first = upload(client, pid, "z.csv", b"x\n1\n").json()
    second = upload(client, pid, "a.csv", b"y\n2\n").json()
    listed = client.get(f"/v1/projects/{pid}/data").json()
    assert listed == [
        {key: value for key, value in entry.items() if key not in RESPONSE_ONLY}
        for entry in (first, second)
    ]


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (lambda index: index.write_text('{"index_version": 1, "files": [NaN]}'), "damaged"),
        (lambda index: index.write_text(index.read_text()[:-20]), "damaged"),
        (lambda index: index.write_text('{"index_version": 2, "files": []}'), "newer version"),
    ],
)
def test_an_index_that_cannot_be_used_is_refused_and_never_written_over(
    client: TestClient, change: Callable[[Path], object], words: str
) -> None:
    """#1028: an import then made the empty list true."""
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    index = folder_of(client, pid) / "data" / INDEX_FILE
    change(index)
    held = index.read_bytes()
    for answer in (
        client.get(f"/v1/projects/{pid}/data"),
        upload(client, pid, "b.csv", b"y\n1\n"),
        client.delete(f"/v1/projects/{pid}/data/a.csv"),
    ):
        refusal(answer, 400, "E186")
        assert words in answer.json()["error"]["message"]
    assert index.read_bytes() == held
    assert data_listing(folder_of(client, pid)) == ["a.csv", INDEX_FILE]


def test_files_listed_with_a_later_field_show_and_the_list_is_not_written(
    client: TestClient,
) -> None:
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    listed = client.get(f"/v1/projects/{pid}/data").json()
    index = folder_of(client, pid) / "data" / INDEX_FILE
    index.write_text(index.read_text().replace('"rows"', '"later": 1, "rows"'))
    held = index.read_bytes()
    assert client.get(f"/v1/projects/{pid}/data").json() == listed
    refusal(upload(client, pid, "b.csv", b"y\n1\n"), 400, "E186")
    assert index.read_bytes() == held


# --- DELETE .../data/{file} -------------------------------------------------------------


def test_delete_removes_the_file_and_its_entry(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    kept = upload(client, pid, "b.csv", b"y\n2\n").json()
    response = client.delete(f"/v1/projects/{pid}/data/a.csv")
    assert response.status_code == 200, response.text
    expected = [{key: value for key, value in kept.items() if key not in RESPONSE_ONLY}]
    assert response.json() == expected
    assert client.get(f"/v1/projects/{pid}/data").json() == expected
    assert data_listing(folder_of(client, pid)) == ["b.csv", INDEX_FILE]


# "A.csv" names the stored "a.csv": names are compared case-folded, as the import compares
# them (review of PR #480); test_each_data_route_takes_any_spelling_of_a_stored_name.
@pytest.mark.parametrize("name", ["missing.csv", "index.json", "..", "%2E%2E"])
def test_delete_of_a_name_not_in_the_index_is_404(client: TestClient, name: str) -> None:
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    response = client.delete(f"/v1/projects/{pid}/data/{name}")
    # '..' folds to DELETE /v1/projects/{pid}: a path with routes (PATCH, #97) but no DELETE,
    # so 405; refused with E185 either way, and nothing is removed.
    refusal(response, 405 if name == ".." else 404, "E185")
    assert data_listing(folder_of(client, pid)) == ["a.csv", INDEX_FILE]
    assert [entry["id"] for entry in client.get("/v1/projects").json()] == [pid]


def test_a_file_whose_removal_fails_after_the_commit_is_logged(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    real = Path.unlink

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if self.name == "a.csv":
            raise PermissionError("denied")
        real(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    response = client.delete(f"/v1/projects/{pid}/data/a.csv")
    monkeypatch.undo()
    assert response.status_code == 200 and response.json() == []
    assert "could not be removed" in caplog.text


def test_a_delete_whose_commit_fails_changes_nothing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    before = client.get(f"/v1/projects/{pid}/data").json()

    def replace(source: Any, target: Any) -> None:
        raise PermissionError("denied")

    monkeypatch.setattr(os, "replace", replace)
    response = client.delete(f"/v1/projects/{pid}/data/a.csv")
    monkeypatch.undo()
    refusal(response, 400, "E186")
    assert client.get(f"/v1/projects/{pid}/data").json() == before
    assert data_listing(folder_of(client, pid)) == ["a.csv", INDEX_FILE]


# --- POST .../data/{file}/fit ----------------------------------------------------------


def exponential_column(count: int = 300) -> bytes:
    from ithax.model.distributions import sampler_from_numbers
    from ithax.model.streams import generator_for

    sampler = sampler_from_numbers("exponential", {"mean": 2.0})
    rng = generator_for(1, 0, "column")
    values = [round(sampler(rng), 4) for _ in range(count)]
    return ("gap\n" + "".join(f"{value}\n" for value in values)).encode()


def test_the_fit_returns_spec_1_candidates_best_first(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "gaps.csv", exponential_column(), {"gap": "min"})
    response = client.post(f"/v1/projects/{pid}/data/gaps.csv/fit", json={"column": "gap"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file"] == "gaps.csv" and body["column"] == "gap" and body["unit"] == "min"
    assert body["values"] == 300 and body["score"] == "ks"
    # The histogram of the column, in its unit, for the Data screen's chart (AKS-120).
    histogram = body["histogram"]
    assert len(histogram["counts"]) == 10 and len(histogram["edges"]) == 11
    assert sum(histogram["counts"]) == 300
    names = [candidate["distribution"]["dist"] for candidate in body["candidates"]]
    assert set(names) == {"exponential", "uniform", "triangular", "normal", "lognormal", "weibull"}
    scores = [candidate["score"] for candidate in body["candidates"]]
    assert scores == sorted(scores)
    best = body["candidates"][0]["distribution"]
    assert best["dist"] in ("exponential", "weibull")
    # A candidate is a distribution set_setting takes as it is.
    model = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
    assert client.put(f"/v1/projects/{pid}/model", content=json.dumps(model)).status_code == 200
    for candidate in body["candidates"]:
        edit = {
            "edit": "set_setting",
            "id": "arrivals",
            "path": "/interarrival",
            "value": candidate["distribution"],
        }
        saved = client.post(f"/v1/projects/{pid}/model/edits", json={"edits": [edit]})
        assert saved.status_code == 200, saved.text
        errors = [issue for issue in saved.json()["issues"] if issue["severity"] == "error"]
        assert errors == [], candidate


def test_a_constant_column_gives_constant(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "c.csv", b"t\n2\n2\n2\n", {"t": "h"})
    body = client.post(f"/v1/projects/{pid}/data/c.csv/fit", json={"column": "t"}).json()
    assert body["candidates"] == [
        {"distribution": {"dist": "constant", "value": "2.0 h"}, "score": 0.0}
    ]
    assert body["histogram"] == {"edges": [2.0, 2.0], "counts": [3]}


def test_the_fit_of_an_excel_column(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "r.xlsx", xlsx(("r",), (1.0,), (2.0,), (4.0,)), {"r": "h"})
    body = client.post(f"/v1/projects/{pid}/data/r.xlsx/fit", json={"column": "r"}).json()
    assert body["values"] == 3 and body["candidates"]


def test_fit_refusals(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, units={"gap_min": "min"})
    fit = f"/v1/projects/{pid}/data/arrivals.csv/fit"
    refusal(
        client.post(f"/v1/projects/{pid}/data/other.csv/fit", json={"column": "x"}), 404, "E185"
    )
    refusal(client.post(fit, json={"column": "nope"}), 400, "E184", "/column")
    refusal(client.post(fit, json={"column": "time"}), 400, "E189", "/column")
    refusal(client.post(fit, json={"column": "gap_min", "extra": 1}), 400, "E184", "/extra")
    refusal(client.post(fit, json={"column": 3}), 400, "E184", "/column")
    refusal(client.post(fit, json={}), 400, "E184", "/column")
    refusal(client.post(fit, content=b"not json"), 400, "E184")
    lone = client.post(
        fit, content=b'{"column": "\\ud800"}', headers={"Content-Type": "application/json"}
    )
    refusal(lone, 400, "E184", "/column")
    data = folder_of(client, pid) / "data" / "arrivals.csv"
    data.write_bytes(GAPS.encode() + b"08:09:00,1.0\n")
    refusal(client.post(fit, json={"column": "gap_min"}), 400, "E189", "/file")
    data.unlink()
    refusal(client.post(fit, json={"column": "gap_min"}), 400, "E189", "/file")


def test_an_empty_column_cannot_be_fitted(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "e.csv", b"a,b\n1,\n")
    body = refusal(
        client.post(f"/v1/projects/{pid}/data/e.csv/fit", json={"column": "b"}),
        400,
        "E189",
        "/column",
    )
    assert "no values" in body["error"]["message"]


# --- a run that uses data --------------------------------------------------------------


def wait_until_final(client: TestClient, rid: str) -> Json:
    deadline = time.monotonic() + TIMEOUT_S
    while time.monotonic() < deadline:
        run: Json = client.get(f"/v1/runs/{rid}").json()
        if run["state"] in ("done", "failed", "cancelled"):
            return run
        time.sleep(0.05)
    raise AssertionError(f"the run {rid} did not finish")


def breakdown() -> Json:
    model: Json = json.loads((ROOT / "benchmarks" / "failure" / "model.json").read_text())
    model["experiments"][0].update(length="4 h", warmup="0 s", replications=2)
    params = model["components"][2]["params"]
    params["time_to_failure"] = {"dist": "empirical", "data": {"file": "log.csv", "column": "up_h"}}
    params["time_to_repair"] = {
        "dist": "empirical",
        "data": {"file": "log.csv", "column": "down_min"},
    }
    return model


def test_a_run_with_two_data_distributions_on_one_component(client: TestClient) -> None:
    pid = project(client)
    log = b"up_h,down_min\n1.5,20\n2,35\n0.75,10\n"
    upload(client, pid, "log.csv", log, {"up_h": "h", "down_min": "min"})
    put = client.put(f"/v1/projects/{pid}/model", content=json.dumps(breakdown()))
    assert put.status_code == 200 and put.json()["issues"] == [], put.text
    assert client.post(f"/v1/projects/{pid}/validate").json()["issues"] == []
    started = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "benchmark"})
    assert started.status_code == 202, started.text
    rid = started.json()["run_id"]
    assert wait_until_final(client, rid)["state"] == "done"
    folder = folder_of(client, pid) / "runs" / rid
    assert sorted(path.name for path in (folder / "data").iterdir()) == [
        "breakdown.time_to_failure.parquet",
        "breakdown.time_to_repair.parquet",
    ]
    digest = hashlib.sha256(log).hexdigest()
    assert read_manifest(folder)["data_files"] == [
        {
            "component": "breakdown",
            "setting": name,
            "file": "log.csv",
            "column": column,
            "sha256": digest,
            "encoding": "utf-8",
            "delimiter": ",",
            "sheet": None,
            "unit": unit,
        }
        for name, column, unit in (
            ("time_to_failure", "up_h", "h"),
            ("time_to_repair", "down_min", "min"),
        )
    ]
    # Changing the file afterwards: validation reports E162, and a new run is refused.
    (folder_of(client, pid) / "data" / "log.csv").write_bytes(log + b"1,5\n")
    issues = client.post(f"/v1/projects/{pid}/validate").json()["issues"]
    assert [issue["code"] for issue in issues] == ["E162", "E162"]
    refused = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "benchmark"})
    refusal(refused, 422, "E162")
    # The run already made keeps its snapshots.
    assert len(list((folder / "data").iterdir())) == 2
    # Its summary and findings do not depend on the project's data either (AKS-135): the
    # rules read the run folder's model without checking its data references again.
    summary = client.get(f"/v1/runs/{rid}/summary")
    assert summary.status_code == 200, summary.text
    assert isinstance(summary.json()["findings"], list)
    assert client.delete(f"/v1/projects/{pid}/data/log.csv").status_code == 200
    assert client.get(f"/v1/runs/{rid}/summary").json() == summary.json()


def test_removing_a_file_the_model_names_is_allowed_and_validation_reports_it(
    client: TestClient,
) -> None:
    pid = project(client)
    upload(client, pid, "log.csv", b"up_h,down_min\n1.5,20\n", {"up_h": "h", "down_min": "min"})
    client.put(f"/v1/projects/{pid}/model", content=json.dumps(breakdown()))
    assert client.delete(f"/v1/projects/{pid}/data/log.csv").status_code == 200
    issues = client.post(f"/v1/projects/{pid}/validate").json()["issues"]
    assert [(issue["code"], issue["path"]) for issue in issues] == [
        ("E162", "/components/2/params/time_to_failure/data/file"),
        ("E162", "/components/2/params/time_to_repair/data/file"),
    ]


def test_a_run_reads_the_data_while_the_project_s_writes_are_held(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """So an import cannot replace a file between the run's check and its copy. The first
    check finds the columns unread; the run is made by the second (#655)."""
    pid = project(client)
    upload(client, pid, "log.csv", b"up_h,down_min\n1.5,20\n", {"up_h": "h", "down_min": "min"})
    client.put(f"/v1/projects/{pid}/model", content=json.dumps(breakdown()))
    state = state_of(client)
    locks = state.models.locks
    held: list[bool] = []
    from ithax.runs import snapshots, targets

    real = snapshots.read_columns

    def read_columns(*args: Any, **kwargs: Any) -> Any:
        held.append(locks.is_held(pid))
        return real(*args, **kwargs)

    monkeypatch.setattr(targets, "read_columns", read_columns)
    started = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "benchmark"})
    assert started.status_code == 202, started.text
    assert held == [True, True]
    wait_until_final(client, started.json()["run_id"])


def test_a_data_folder_that_cannot_be_made_is_e186(client: TestClient) -> None:
    pid = project(client)
    folder = folder_of(client, pid)
    (folder / "data").rmdir()
    (folder / "data").write_bytes(b"not a folder")
    refusal(client.get(f"/v1/projects/{pid}/data"), 400, "E186")
    refusal(upload(client, pid), 400, "E186")


def test_an_index_that_is_a_folder_cannot_be_written_and_is_e186(client: TestClient) -> None:
    pid = project(client)
    (folder_of(client, pid) / "data" / INDEX_FILE).mkdir()
    refusal(client.get(f"/v1/projects/{pid}/data"), 400, "E186")
    refusal(upload(client, pid), 400, "E186")
    assert data_listing(folder_of(client, pid)) == [INDEX_FILE]


def test_importing_again_a_file_missing_from_the_folder(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n")
    (folder_of(client, pid) / "data" / "a.csv").unlink()
    again = upload(client, pid, "a.csv", b"x\n2\n")
    assert again.status_code == 200, again.text
    assert (folder_of(client, pid) / "data" / "a.csv").read_bytes() == b"x\n2\n"


def test_the_preview_of_a_listed_file_is_the_one_its_import_gave(client: TestClient) -> None:
    """After a reload or in another window (#888), read as the import read it."""
    pid = project(client)
    book = xlsx(("day", "minutes"), ("Mon", 1), ("Tue", None))
    long = "x\n" + "".join(f"{at}\n" for at in range(200))
    for name, raw, parts in (
        ("a.csv", "Tag;Zeit\nMärz;1\n;2\n".encode("cp1252"), {"encoding": "windows-1252"}),
        ("long.csv", long.encode(), None),
        ("b.xlsx", book, None),
    ):
        given = upload(client, pid, name, raw, parts=parts)
        assert given.status_code == 200, given.text
        again = client.get(f"/v1/projects/{pid}/data/{name}/preview")
        assert again.json() == {"file": name, "preview": given.json()["preview"]}
        assert given.json()["preview"]


def test_the_preview_of_a_file_that_is_gone_or_changed_is_refused(client: TestClient) -> None:
    pid = project(client)
    refusal(client.get(f"/v1/projects/{pid}/data/a.csv/preview"), 404, "E185")
    upload(client, pid, "a.csv", b"x\n1\n2\n")
    stored = folder_of(client, pid) / "data" / "a.csv"
    stored.write_bytes(b"x\n1\n3\n")
    body = refusal(client.get(f"/v1/projects/{pid}/data/a.csv/preview"), 400, "E189", "/file")
    assert "changed since it was imported" in body["error"]["message"]
    stored.unlink()
    refusal(client.get(f"/v1/projects/{pid}/data/a.csv/preview"), 400, "E189", "/file")


def test_the_preview_follows_the_columns_that_the_index_lists(client: TestClient) -> None:
    """An index edited by hand: each value stays under its own name, or none is shown."""
    pid = project(client)
    upload(client, pid, "a.csv", b"x,y\n1,2\n")
    index = folder_of(client, pid) / "data" / "index.json"
    listed = json.loads(index.read_text("utf-8"))
    path = f"/v1/projects/{pid}/data/a.csv/preview"
    [entry] = listed["files"]
    entry["columns"].reverse()
    index.write_text(json.dumps(listed), "utf-8")
    assert client.get(path).json()["preview"] == [[2.0, 1.0]]
    entry["columns"][0]["name"] = "z"
    index.write_text(json.dumps(listed), "utf-8")
    refusal(client.get(path), 400, "E189", "/file")


def test_a_fit_whose_file_no_longer_reads_is_e189(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The bytes hashed as imported read as imported; were the reader to change, the fit
    is refused rather than fitting something else."""
    from ithax.model import data as data_module
    from ithax.model.data_files import UnreadableData

    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n2\n", {"x": "s"})

    def unreadable(raw: bytes, form: str, **options: str | None) -> Any:
        raise UnreadableData("unreadable", "hint")

    monkeypatch.setattr(data_module, "read_table", unreadable)
    response = client.post(f"/v1/projects/{pid}/data/a.csv/fit", json={"column": "x"})
    refusal(response, 400, "E189", "/file")


def test_a_reader_that_is_stopped_is_one_e189_and_the_service_goes_on(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#561: the import and the fit of a workbook are read in a child process; its end is a
    refusal at ``/file`` that says so, not that the file changed, and the next request works."""
    pid = project(client)
    workbook = openpyxl.Workbook()
    assert workbook.active is not None
    for row in (["x"], [1], [2], [4]):
        workbook.active.append(row)
    out = io.BytesIO()
    workbook.save(out)
    upload(client, pid, "a.xlsx", out.getvalue(), {"x": "s"})
    with monkeypatch.context() as patched:
        patched.setattr(sys, "executable", "/nonexistent/python")
        fitted = client.post(f"/v1/projects/{pid}/data/a.xlsx/fit", json={"column": "x"})
        refusal(fitted, 400, "E189", "/file")
        assert "changed" not in fitted.text
        files = {"file": ("b.xlsx", out.getvalue())}
        imported = client.post(f"/v1/projects/{pid}/data", files=files)
        refusal(imported, 400, "E189", "/file")
        for answer in (fitted, imported):  # the real cause, and not the file's (#699)
            assert "could not start the process" in answer.text
            assert "damaged" not in answer.text
    again = client.post(f"/v1/projects/{pid}/data/a.xlsx/fit", json={"column": "x"})
    assert again.status_code == 200


def test_a_fit_whose_decoder_fails_on_unchanged_bytes_does_not_say_they_changed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The hash was just confirmed, so the decoder ran out of memory (review of PR #676)."""

    def failed(*_args: object, **_options: object) -> None:
        raise FailedReader("The file cannot be read: it needs more memory.", "A hint.")

    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n2\n4\n", {"x": "s"})
    monkeypatch.setattr(data_module, "read_table", failed)
    fitted = client.post(f"/v1/projects/{pid}/data/a.csv/fit", json={"column": "x"})
    body = refusal(fitted, 400, "E189", "/file")
    assert "more memory" in body["error"]["message"] and "changed" not in fitted.text


def test_validation_hashes_the_data_files_while_the_project_s_writes_are_held(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An import renames its file before its index; a validation between the two would see
    a changed file (E162) that is not."""
    from ithax.model.data import DataIndex

    pid = project(client)
    upload(client, pid, "log.csv", b"up_h,down_min\n1.5,20\n", {"up_h": "h", "down_min": "min"})
    client.put(f"/v1/projects/{pid}/model", content=json.dumps(breakdown()))
    locks = state_of(client).models.locks
    held: list[bool] = []
    real = DataIndex.current_sha256

    def current_sha256(self: DataIndex, name: str) -> str | None:
        held.append(locks.is_held(pid))
        return real(self, name)

    monkeypatch.setattr(DataIndex, "current_sha256", current_sha256)
    assert client.post(f"/v1/projects/{pid}/validate").json()["issues"] == []
    put = client.put(f"/v1/projects/{pid}/model", content=json.dumps(breakdown()))
    assert put.json()["issues"] == []
    assert held and all(held)


def test_a_column_that_overflows_in_seconds_is_refused_by_validate_and_by_runs(
    client: TestClient,
) -> None:
    """1e308 min is finite in the file but not in seconds; it is E162 before any run
    exists, as an inline "1e308 min" is E141 (Codex on PR #37)."""
    pid = project(client)
    upload(client, pid, "log.csv", b"up_h,down_min\n1.5,1e308\n", {"up_h": "h", "down_min": "min"})
    put = client.put(f"/v1/projects/{pid}/model", content=json.dumps(breakdown()))
    assert put.status_code == 200
    expected = [("E162", "/components/2/params/time_to_repair/data/column")]
    assert [(issue["code"], issue["path"]) for issue in put.json()["issues"]] == expected
    issues = client.post(f"/v1/projects/{pid}/validate").json()["issues"]
    assert [(issue["code"], issue["path"]) for issue in issues] == expected
    refused = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "benchmark"})
    body = refusal(refused, 422, "E162")
    assert [(issue["code"], issue["path"]) for issue in body["issues"]] == expected
    runs = folder_of(client, pid) / "runs"
    assert not runs.exists() or list(runs.iterdir()) == []


def test_validation_never_reads_data_an_import_left_unfinished_after_it_settled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fifth review of PR #182: ``validate`` settled the folder in one hold of the project's
    lock and read the column index in a second. An import that failed at its index rename
    between the two left the new file beside the old index, and validation reported E162.
    Every read of the folder is now made in the hold that settled it, so the import waits."""
    from ithax.service.errors import ServiceError
    from ithax.service.model_store import ModelStore

    pid = project(client)
    log = b"up_h,down_min\n1.5,20\n2,35\n0.75,10\n"
    units = {"up_h": "h", "down_min": "min"}
    upload(client, pid, "log.csv", log, units)
    assert (
        client.put(f"/v1/projects/{pid}/model", content=json.dumps(breakdown())).status_code == 200
    )
    store = state_of(client).data
    real_replace, real_load = os.replace, ModelStore._load
    refused: list[str] = []

    def replace(source: Any, target: Any) -> None:
        if Path(target).name == INDEX_FILE and threading.current_thread().name == "import":
            raise PermissionError("denied")
        real_replace(source, target)

    def importing() -> None:
        try:
            store.upload(pid, "log.csv", log + b"1,5\n", units)
        except ServiceError as error:
            refused.append(error.code)

    importer = threading.Thread(target=importing, name="import")

    def load(self: ModelStore, *args: Any, **options: Any) -> Any:
        if threading.current_thread() is not importer and not importer.is_alive():
            importer.start()
            importer.join(1)  # it finishes here only if the project's lock is free
        return real_load(self, *args, **options)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(ModelStore, "_load", load)
    issues = client.post(f"/v1/projects/{pid}/validate").json()["issues"]
    importer.join(30)
    monkeypatch.setattr(os, "replace", real_replace)
    monkeypatch.setattr(ModelStore, "_load", real_load)
    assert refused == ["E186"]  # the import is recorded, not finished
    assert issues == [], issues
    # The next use finishes the import; validation then sees the changed file whole.
    assert client.get(f"/v1/projects/{pid}/data").status_code == 200
    assert (folder_of(client, pid) / "data" / "log.csv").read_bytes() == log + b"1,5\n"
    assert client.post(f"/v1/projects/{pid}/validate").json()["issues"] == []


# --- encodings and delimiters (#260) -------------------------------------------------------

CAFE = "minutes;note\n1,5;café\n2;thé\n3;crème\n".encode("windows-1252")


def test_a_csv_is_read_in_the_chosen_encoding_and_at_the_chosen_delimiter(
    client: TestClient,
) -> None:
    pid = project(client)
    response = upload(
        client, pid, "cafe.csv", CAFE, parts={"encoding": "windows-1252", "delimiter": ";"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["encoding"], body["delimiter"]) == ("windows-1252", ";")
    assert [column["name"] for column in body["columns"]] == ["minutes", "note"]
    assert body["preview"][0] == ["1,5", "café"]
    [listed] = client.get(f"/v1/projects/{pid}/data").json()
    assert (listed["encoding"], listed["delimiter"]) == ("windows-1252", ";")
    assert (folder_of(client, pid) / "data" / "cafe.csv").read_bytes() == CAFE


def test_the_response_says_which_encoding_and_delimiter_were_found(client: TestClient) -> None:
    """Without a choice: a byte order mark or UTF-8 decides the encoding, and the sniffer
    the delimiter; the response says which, so the interface can offer the others."""
    pid = project(client)
    text = "a\tb\n1\t2\n3\t4\n"
    found = upload(client, pid, "tabs.csv", text.encode("utf-16"))
    assert found.status_code == 200, found.text
    assert found.json()["encoding"] in ("utf-16-le", "utf-16-be")
    assert found.json()["delimiter"] == "\t"
    plain = upload(client, pid, "plain.csv", b"x,y\n1,2\n").json()
    assert (plain["encoding"], plain["delimiter"]) == ("utf-8", ",")


def test_a_file_that_is_not_utf8_without_a_choice_is_e189_asking_for_one(
    client: TestClient,
) -> None:
    pid = project(client)
    body = refusal(upload(client, pid, "cafe.csv", CAFE), 400, "E189", "/file")
    assert "encoding" in body["issues"][0]["message"]
    assert data_listing(folder_of(client, pid)) == []


def test_an_excel_file_records_no_encoding_or_delimiter(client: TestClient) -> None:
    pid = project(client)
    body = upload(client, pid, "log.xlsx", xlsx(("x",), (1,)), content_type="application/x").json()
    assert (body["encoding"], body["delimiter"]) == (None, None)


@pytest.mark.parametrize(
    ("parts", "path"),
    [
        ({"encoding": "utf-16"}, "/encoding"),
        ({"encoding": "UTF-8"}, "/encoding"),
        ({"encoding": ""}, "/encoding"),
        ({"delimiter": ":"}, "/delimiter"),
        ({"delimiter": ",;"}, "/delimiter"),
    ],
)
def test_an_encoding_or_delimiter_outside_the_lists_is_e184(
    client: TestClient, parts: dict[str, str], path: str
) -> None:
    pid = project(client)
    refusal(upload(client, pid, "a.csv", b"x\n1\n", parts=parts), 400, "E184", path)
    assert data_listing(folder_of(client, pid)) == []


def test_a_text_part_sent_twice_is_e184(client: TestClient) -> None:
    """One of each: a second ``encoding`` is not taken in place of the first."""
    pid = project(client)
    response = client.post(
        f"/v1/projects/{pid}/data",
        files=[
            ("file", ("a.csv", b"x\n1\n", "text/csv")),
            ("encoding", (None, b"utf-8")),
            ("encoding", (None, b"windows-1252")),
        ],
    )
    refusal(response, 400, "E184", "/encoding")


def test_a_fit_reads_the_file_with_its_recorded_encoding_and_delimiter(
    client: TestClient,
) -> None:
    pid = project(client)
    raw = "x;note\n1;é\n2;é\n3;é\n4;é\n5;é\n".encode("windows-1252")
    parts = {"encoding": "windows-1252", "delimiter": ";"}
    assert upload(client, pid, "a.csv", raw, {"x": "s"}, parts=parts).status_code == 200
    fitted = client.post(f"/v1/projects/{pid}/data/a.csv/fit", json={"column": "x"})
    assert fitted.status_code == 200, fitted.text
    assert fitted.json()["values"] == 5


@pytest.mark.parametrize(("key", "value"), [("encoding", "latin-9"), ("delimiter", ":")])
def test_a_fit_refuses_an_encoding_or_delimiter_outside_the_lists_with_e189(
    client: TestClient, key: str, value: str
) -> None:
    """An index edited to name another encoding is E189 at the column, never read as UTF-8
    or at a comma in its place."""
    pid = project(client)
    upload(client, pid, "a.csv", b"x\n1\n2\n", {"x": "s"})
    index = folder_of(client, pid) / "data" / INDEX_FILE
    document = json.loads(index.read_text(encoding="utf-8"))
    document["files"][0][key] = value
    index.write_text(json.dumps(document), encoding="utf-8")
    response = client.post(f"/v1/projects/{pid}/data/a.csv/fit", json={"column": "x"})
    body = refusal(response, 400, "E189", "/column")
    assert repr(value) in body["issues"][0]["message"]


@pytest.mark.parametrize("value", [b"\xff", b"\xed\xa0\x80", b"utf-8\x00", b"x" * 60_000])
@pytest.mark.parametrize("part", ["encoding", "delimiter"])
def test_hostile_bytes_in_an_encoding_or_delimiter_part_are_e184(
    client: TestClient, part: str, value: bytes
) -> None:
    """Bytes that are not UTF-8, a lone surrogate's encoding or a long value are refused
    at the part, and the answer is JSON."""
    pid = project(client)
    response = client.post(
        f"/v1/projects/{pid}/data",
        files=[("file", ("a.csv", b"x\n1\n", "text/csv")), (part, (None, value))],
    )
    body = refusal(response, 400, "E184", f"/{part}")
    assert len(body["issues"][0]["message"]) < 500


def raw_form(client: TestClient, pid: str, body: bytes, charset: str) -> Any:
    """A multipart request written by hand, so its charset and header bytes are exactly
    the ones a client may send."""
    return client.post(
        f"/v1/projects/{pid}/data",
        content=body,
        headers={"Content-Type": f"multipart/form-data; charset={charset}; boundary=XyZ"},
    )


def test_a_file_name_that_decodes_to_a_lone_surrogate_is_e184(client: TestClient) -> None:
    """Codex on PR 480: under UTF-7, ``a+2AA-.csv`` decodes to ``a\\ud800.csv``, which
    strict UTF-8 cannot encode; it is E184 at ``/file``, never an exception."""
    pid = project(client)
    body = (
        b"--XyZ\r\n"
        b'Content-Disposition: form-data; name="file"; filename="a+2AA-.csv"\r\n'
        b"Content-Type: text/csv\r\n\r\n"
        b"x\n1\n\r\n"
        b"--XyZ--\r\n"
    )
    response = raw_form(client, pid, body, "utf-7")
    body_json = refusal(response, 400, "E184", "/file")
    assert "Unicode" in body_json["issues"][0]["message"]
    assert data_listing(folder_of(client, pid)) == []


@pytest.mark.parametrize(
    ("units", "charset", "message"),
    [
        (b'{"x": "+2AA-"}', "utf-7", "not valid Unicode text"),
        (b'{"x": "s"}\x00', "utf-8", "holds a control character"),
    ],
)
def test_a_units_part_that_is_not_text_is_e184_at_units(
    client: TestClient, units: bytes, charset: str, message: str
) -> None:
    pid = project(client)
    body = (
        b"--XyZ\r\n"
        b'Content-Disposition: form-data; name="file"; filename="a.csv"\r\n'
        b"Content-Type: text/csv\r\n\r\n"
        b"x\n1\n\r\n"
        b"--XyZ\r\n"
        b'Content-Disposition: form-data; name="units"\r\n\r\n' + units + b"\r\n"
        b"--XyZ--\r\n"
    )
    found = refusal(raw_form(client, pid, body, charset), 400, "E184", "/units")
    assert message in found["issues"][0]["message"]
    assert data_listing(folder_of(client, pid)) == []


def test_a_decomposed_name_longer_than_200_characters_as_sent_is_judged_composed(
    client: TestClient,
) -> None:
    """Review of PR 480: ``Ǻ`` decomposes to three characters (A, a ring, an acute), so
    70 of them sent decomposed are 214 characters, but 74 characters and 144 UTF-8 bytes
    once composed, which the name rule takes. Both spellings get the same answer."""
    import unicodedata

    composed = "Ǻ" * 70 + ".csv"
    decomposed = unicodedata.normalize("NFD", composed)
    assert len(decomposed) > 200 and len(composed) == 74
    pid = project(client)
    first = upload(client, pid, decomposed, b"x\n1\n")
    assert first.status_code == 200, first.text
    assert first.json()["name"] == composed
    again = upload(client, pid, composed, b"x\n2\n")
    assert again.status_code == 200, again.text
    assert [entry["name"] for entry in client.get(f"/v1/projects/{pid}/data").json()] == [composed]


@pytest.mark.parametrize(
    ("change", "path"), [({"delimiter": ";"}, "/column"), ({"encoding": "utf-16-le"}, None)]
)
def test_a_fit_whose_column_is_gone_after_an_index_edit_is_e189(
    client: TestClient, change: dict[str, str], path: str | None
) -> None:
    """Codex on PR 484: ``x,y`` re-read at ``;`` is one column ``x,y``; the bytes still
    hash as imported, so the fit reads them, and the column the index lists is not there.
    It is E189 at ``/column``, never an exception."""
    pid = project(client)
    upload(client, pid, "a.csv", b"x,y\n1,2\n3,4\n", {"x": "s"})
    index = folder_of(client, pid) / "data" / INDEX_FILE
    document = json.loads(index.read_text(encoding="utf-8"))
    document["files"][0].update(change)
    index.write_text(json.dumps(document), encoding="utf-8")
    response = client.post(f"/v1/projects/{pid}/data/a.csv/fit", json={"column": "x"})
    refusal(response, 400, "E189", path)


# --- a worksheet chosen by name (#260) ------------------------------------------------------


def two_sheets() -> bytes:
    """``Arrivals`` with ``gap`` first, then ``Repairs`` with ``minutes``."""
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = "Arrivals"
    for row in (("gap",), (1.5,), (2.0,)):
        first.append(list(row))
    second = workbook.create_sheet("Repairs")
    for row in (("minutes",), (10,), (20,), (30,), (40,), (50,)):
        second.append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def test_a_workbook_is_read_from_the_sheet_chosen_and_lists_its_sheets(
    client: TestClient,
) -> None:
    pid = project(client)
    first = upload(client, pid, "log.xlsx", two_sheets(), content_type=XLSX).json()
    assert (first["sheet"], first["sheets"]) == ("Arrivals", ["Arrivals", "Repairs"])
    chosen = upload(
        client,
        pid,
        "log.xlsx",
        two_sheets(),
        {"minutes": "min"},
        content_type=XLSX,
        parts={"sheet": "Repairs"},
    )
    assert chosen.status_code == 200, chosen.text
    body = chosen.json()
    assert body["sheet"] == "Repairs"
    assert [column["name"] for column in body["columns"]] == ["minutes"]
    [listed] = client.get(f"/v1/projects/{pid}/data").json()
    assert listed["sheet"] == "Repairs" and "sheets" not in listed
    # The fit reads the sheet the index records, not the first.
    fitted = client.post(f"/v1/projects/{pid}/data/log.xlsx/fit", json={"column": "minutes"})
    assert fitted.status_code == 200, fitted.text
    assert fitted.json()["values"] == 5


def test_a_csv_lists_no_sheets(client: TestClient) -> None:
    pid = project(client)
    assert upload(client, pid, "a.csv", b"x\n1\n").json()["sheets"] is None


@pytest.mark.parametrize(
    ("name", "raw", "sheet"),
    [("log.xlsx", None, "Nope"), ("log.xlsx", None, "repairs"), ("a.csv", b"x\n1\n", "Repairs")],
)
def test_a_sheet_the_workbook_lacks_or_a_sheet_for_a_csv_is_e184(
    client: TestClient, name: str, raw: bytes | None, sheet: str
) -> None:
    pid = project(client)
    response = upload(
        client,
        pid,
        name,
        two_sheets() if raw is None else raw,
        content_type=XLSX,
        parts={"sheet": sheet},
    )
    refusal(response, 400, "E184", "/sheet")
    assert data_listing(folder_of(client, pid)) == []


def test_a_run_reads_the_sheet_chosen_and_records_it(client: TestClient) -> None:
    pid = project(client)
    upload(
        client,
        pid,
        "log.xlsx",
        two_sheets(),
        {"minutes": "min"},
        content_type=XLSX,
        parts={"sheet": "Repairs"},
    )
    model = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
    model["experiments"][0].update(length="1 h", warmup="0 s", replications=2)
    model["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "log.xlsx", "column": "minutes"},
    }
    client.put(f"/v1/projects/{pid}/model", content=json.dumps(model))
    started = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert started.status_code in (200, 202), started.text
    rid = started.json()["run_id"]
    folder = folder_of(client, pid) / "runs" / rid
    [record] = read_manifest(folder)["data_files"]
    assert (record["sheet"], record["encoding"], record["delimiter"]) == ("Repairs", None, None)


def test_a_workbook_whose_first_sheet_is_empty_names_its_sheets_and_one_is_chosen(
    client: TestClient,
) -> None:
    """Review of PR #489: the refusal of an empty first sheet names the worksheets, so the
    data on another is reached through the API with ``sheet``."""
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = "Notes"
    second = workbook.create_sheet("Repairs")
    for row in (("minutes",), (10,), (20,)):
        second.append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    pid = project(client)
    body = refusal(
        upload(client, pid, "log.xlsx", out.getvalue(), content_type=XLSX), 400, "E189", "/file"
    )
    assert "'Notes', 'Repairs'" in body["issues"][0]["message"]
    chosen = upload(
        client, pid, "log.xlsx", out.getvalue(), content_type=XLSX, parts={"sheet": "Repairs"}
    )
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["sheet"] == "Repairs"


def test_a_fit_of_a_worksheet_the_workbook_lacks_is_e189_at_file(client: TestClient) -> None:
    """Spec 3 "Project folder" (review of PR #489): a fit reads the worksheet the index
    records; one the workbook no longer has (an edited index) is E189 at /file, never the
    first sheet read in its place."""
    pid = project(client)
    upload(
        client,
        pid,
        "log.xlsx",
        two_sheets(),
        {"minutes": "min"},
        content_type=XLSX,
        parts={"sheet": "Repairs"},
    )
    index = folder_of(client, pid) / "data" / INDEX_FILE
    document = json.loads(index.read_text(encoding="utf-8"))
    document["files"][0]["sheet"] = "Gone"
    index.write_text(json.dumps(document), encoding="utf-8")
    response = client.post(f"/v1/projects/{pid}/data/log.xlsx/fit", json={"column": "minutes"})
    refusal(response, 400, "E189", "/file")


def many_sheets(titles: tuple[str, ...]) -> bytes:
    """A workbook of ``titles`` whose first sheet is empty and whose last has ``minutes``."""
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = titles[0]
    for title in titles[1:]:
        workbook.create_sheet(title)
    for row in (("minutes",), (10,), (20,)):
        workbook[titles[-1]].append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_a_refusal_lists_every_worksheet_in_sheets_and_any_listed_one_can_be_chosen(
    client: TestClient,
) -> None:
    """Review of PR #489: past the 20 the message names, the refusal's ``sheets`` carries
    every worksheet, and a listed title with a tab or a line break is a ``sheet`` the
    upload takes."""
    titles = ("Notes", *(f"S{index}" for index in range(24)), "a', 'b", "Line\tone\ntwo\rthree")
    raw = many_sheets(titles)
    pid = project(client)
    body = refusal(upload(client, pid, "log.xlsx", raw, content_type=XLSX), 400, "E189", "/file")
    assert body["sheets"] == list(titles)
    unknown = upload(client, pid, "log.xlsx", raw, content_type=XLSX, parts={"sheet": "Nope"})
    assert refusal(unknown, 400, "E184", "/sheet")["sheets"] == list(titles)
    chosen = upload(client, pid, "log.xlsx", raw, content_type=XLSX, parts={"sheet": titles[-1]})
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["sheet"] == titles[-1]


def test_a_refusal_of_a_csv_has_no_sheets(client: TestClient) -> None:
    pid = project(client)
    body = refusal(upload(client, pid, "a.csv", b""), 400, "E189", "/file")
    assert "sheets" not in body


def test_a_run_of_a_worksheet_the_workbook_lacks_is_e162_and_says_to_import_again(
    client: TestClient,
) -> None:
    """Spec 1 "Distributions" (review of PR #489): an index edited to name a worksheet the
    workbook lacks refuses the run with E162 at the reference's column."""
    pid = project(client)
    upload(
        client,
        pid,
        "log.xlsx",
        two_sheets(),
        {"minutes": "min"},
        content_type=XLSX,
        parts={"sheet": "Repairs"},
    )
    model = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
    model["experiments"][0].update(length="1 h", warmup="0 s", replications=2)
    model["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "log.xlsx", "column": "minutes"},
    }
    client.put(f"/v1/projects/{pid}/model", content=json.dumps(model))
    index = folder_of(client, pid) / "data" / INDEX_FILE
    document = json.loads(index.read_text(encoding="utf-8"))
    document["files"][0]["sheet"] = "Gone"
    index.write_text(json.dumps(document), encoding="utf-8")
    refused = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    body = refusal(refused, 422, "E162", "/components/1/params/service/data/column")
    assert body["issues"][0]["hint"].startswith("Import the file again")


# --- a column's unit changed without importing again (#261) --------------------------------

TIMES = b"minutes,note\n1.5,a\n2,b\n0.5,c\n"


def change_units(client: TestClient, pid: str, name: str, body: object) -> Any:
    return client.patch(f"/v1/projects/{pid}/data/{name}", json=body)


def test_a_unit_is_changed_without_importing_again(client: TestClient) -> None:
    pid = project(client)
    before = upload(client, pid, "times.csv", TIMES, {"minutes": "min"}).json()
    changed = change_units(client, pid, "times.csv", {"units": {"minutes": "h"}})
    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert body["columns"][0] == {
        "name": "minutes",
        "type": "number",
        "unit": "h",
        "largest": 2.0,
        "evenly_rising": False,
    }
    # The file, its hash and everything but the unit are as imported.
    assert {key: value for key, value in body.items() if key != "columns"} == {
        key: value for key, value in before.items() if key not in ("columns", *RESPONSE_ONLY)
    }
    assert (folder_of(client, pid) / "data" / "times.csv").read_bytes() == TIMES
    [listed] = client.get(f"/v1/projects/{pid}/data").json()
    assert listed == body
    # Undo is the previous units sent back.
    undone = change_units(client, pid, "times.csv", {"units": {"minutes": "min"}}).json()
    assert undone["columns"] == before["columns"]


def test_a_unit_can_be_taken_away_and_a_column_left_out_keeps_its_unit(
    client: TestClient,
) -> None:
    pid = project(client)
    upload(client, pid, "two.csv", b"a,b\n1,2\n", {"a": "s", "b": "d"})
    body = change_units(client, pid, "two.csv", {"units": {"a": None}}).json()
    assert [(column["name"], column["unit"]) for column in body["columns"]] == [
        ("a", None),
        ("b", "d"),
    ]


def test_the_values_a_run_reads_after_a_change_match_a_fresh_import(client: TestClient) -> None:
    """The column is converted at load with the new unit: a run reads the same seconds as
    from the file imported with that unit at first."""
    from ithax.model.data import read_data_index
    from ithax.model.loading import load_text
    from ithax.runs.snapshots import read_columns

    def seconds(pid: str) -> list[float]:
        model = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
        model["components"][1]["params"]["service"] = {
            "dist": "empirical",
            "data": {"file": "times.csv", "column": "minutes"},
        }
        index = read_data_index(folder_of(client, pid) / "data")
        loaded = load_text(json.dumps(model).encode(), data=index)
        assert loaded.model is not None, [issue.message for issue in loaded.issues]
        [column], issues = read_columns(loaded.model, index)
        assert issues == ()
        return [float(value) for value in column.seconds()]

    changed = project(client)
    upload(client, changed, "times.csv", TIMES, {"minutes": "min"})
    change_units(client, changed, "times.csv", {"units": {"minutes": "h"}})
    fresh = project(client)
    upload(client, fresh, "times.csv", TIMES, {"minutes": "h"})
    assert seconds(changed) == seconds(fresh) == [5400.0, 7200.0, 1800.0]


@pytest.mark.parametrize(
    ("body", "path"),
    [
        ({"units": {"absent": "s"}}, "/units/absent"),
        ({"units": {"note": "s"}}, "/units/note"),
        ({"units": {"minutes": "fortnight"}}, "/units/minutes"),
        ({"units": {"minutes": 5}}, None),
        ({"units": []}, None),
        ({}, None),
        ({"units": {}, "more": 1}, None),
        ({"units": {"Minutes": "h"}}, "/units/Minutes"),
        ({"units": {" minutes": "h"}}, "/units/ minutes"),
    ],
)
def test_a_unit_change_the_file_cannot_take_is_e184_and_changes_nothing(
    client: TestClient, body: object, path: str | None
) -> None:
    pid = project(client)
    upload(client, pid, "times.csv", TIMES, {"minutes": "min"})
    index = (folder_of(client, pid) / "data" / INDEX_FILE).read_bytes()
    refusal(change_units(client, pid, "times.csv", body), 400, "E184", path)
    assert (folder_of(client, pid) / "data" / INDEX_FILE).read_bytes() == index


def test_a_unit_change_of_no_column_changes_nothing_and_answers_the_entry(
    client: TestClient,
) -> None:
    """Spec 3 data notes (review of PR #490): ``{"units": {}}`` names no column, so every
    unit is kept and the answer is the file as listed."""
    pid = project(client)
    upload(client, pid, "times.csv", TIMES, {"minutes": "min"})
    index = (folder_of(client, pid) / "data" / INDEX_FILE).read_bytes()
    answered = change_units(client, pid, "times.csv", {"units": {}})
    assert answered.status_code == 200, answered.text
    [listed] = client.get(f"/v1/projects/{pid}/data").json()
    assert answered.json() == listed
    assert (folder_of(client, pid) / "data" / INDEX_FILE).read_bytes() == index


def test_a_unit_change_of_a_file_not_imported_is_e185(client: TestClient) -> None:
    pid = project(client)
    refusal(change_units(client, pid, "none.csv", {"units": {}}), 404, "E185")


def test_a_unit_change_finds_the_file_by_any_spelling(client: TestClient) -> None:
    pid = project(client)
    upload(client, pid, "zeitä.csv", TIMES, {"minutes": "min"})
    body = change_units(client, pid, "ZEITÄ.CSV", {"units": {"minutes": "s"}}).json()
    assert body["name"] == "zeitä.csv" and body["columns"][0]["unit"] == "s"


def test_a_run_after_a_unit_change_records_the_unit_it_read_with(client: TestClient) -> None:
    """One SHA-256 can stand for the same bytes read in another unit (#261), so the run
    says which unit it read the column in."""
    pid = project(client)
    upload(client, pid, "times.csv", TIMES, {"minutes": "min"})
    change_units(client, pid, "times.csv", {"units": {"minutes": "h"}})
    model = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
    model["experiments"][0].update(length="1 h", warmup="0 s", replications=2)
    model["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "times.csv", "column": "minutes"},
    }
    client.put(f"/v1/projects/{pid}/model", content=json.dumps(model))
    started = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert started.status_code in (200, 202), started.text
    folder = folder_of(client, pid) / "runs" / started.json()["run_id"]
    [record] = read_manifest(folder)["data_files"]
    assert record["unit"] == "h"
    assert record["sha256"] == hashlib.sha256(TIMES).hexdigest()
