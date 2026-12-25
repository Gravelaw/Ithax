"""``GET /v1/calculators`` and ``POST /v1/calculators/{kind}`` (spec 3 "Endpoints"; #779)."""

import io
import json
from typing import Any

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from starlette.testclient import TestClient

from ithax.calculators import CALCULATORS
from ithax.service.body_limit import MAX_BODY_BYTES
from service.service_support import assert_error


def test_the_list_holds_every_calculator(client: TestClient) -> None:
    response = client.get("/v1/calculators")
    assert response.status_code == 200
    assert response.json() == [item.entry() for item in CALCULATORS.values()]


def test_each_calculator_answers_its_own_example(client: TestClient) -> None:
    for entry in client.get("/v1/calculators").json():
        response = client.post(
            f"/v1/calculators/{entry['kind']}", json={"inputs": entry["example"]}
        )
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"kind", "answer", "citation", "issues"}
        assert (body["kind"], body["citation"]) == (entry["kind"], entry["citation"])
        assert body["issues"] == [] and set(body["answer"]) == {
            *("values", "tables", "not_shown"),
        }


def test_inputs_with_no_answer_are_issues_and_not_a_refusal(client: TestClient) -> None:
    response = client.post("/v1/calculators/spar_h", json={"inputs": {"action": {"x": 1}}})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] is None and body["citation"]["formula"]
    assert [(item["code"], item["severity"]) for item in body["issues"]] == [("E412", "error")]
    assert body["issues"][0]["path"] == "/inputs/action/x"


@pytest.mark.parametrize(
    "inputs", ['{"action": {"\\ud800": 1}}', '{"action": {"stress": ["\\ud800"]}}']
)
def test_text_that_is_not_unicode_is_e184(inputs: str, client: TestClient) -> None:
    response = client.post(
        "/v1/calculators/spar_h",
        content=f'{{"inputs": {inputs}}}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert_error(response.json(), "E184")


def test_a_kind_that_does_not_exist_is_e185(client: TestClient) -> None:
    response = client.post("/v1/calculators/astrology", json={"inputs": {}})
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    assert "'astrology'" in response.json()["error"]["message"]


def test_a_body_that_is_not_the_inputs_is_e184(client: TestClient) -> None:
    bodies: tuple[object, ...] = ({}, {"inputs": {}, "x": 1}, [])
    for body in bodies:
        response = client.post("/v1/calculators/spar_h", json=body)
        assert response.status_code == 400
        assert_error(response.json(), "E184")


COLUMNS = "/v1/calculators/columns"


def sent(client: TestClient, name: str, raw: bytes, **parts: str) -> Any:
    return client.post(COLUMNS, files={"file": (name, raw)}, data=parts)


def test_no_calculator_is_named_as_the_route_that_reads_a_file() -> None:
    assert "columns" not in CALCULATORS


def test_a_csv_a_workbook_and_a_parquet_file_give_the_same_columns(client: TestClient) -> None:
    rows = [("line", "minutes"), ("old", 32.5), ("new", None), (None, 31.0)]
    book = openpyxl.Workbook()
    assert book.active is not None
    book.active.title = "Times"
    book.create_sheet("Notes").append(["note"])
    for row in rows:
        book["Times"].append(row)
    workbook = io.BytesIO()
    book.save(workbook)
    parquet = io.BytesIO()
    pq.write_table(pa.table({"line": ["old", "new", None], "minutes": [32.5, None, 31.0]}), parquet)
    columns = [
        {"name": "line", "type": "text", "values": ["old", "new", None], "cut": False},
        {"name": "minutes", "type": "number", "values": [32.5, None, 31], "cut": False},
    ]
    for name, raw, sheet in (
        ("a.csv", b"line,minutes\nold,32.5\nnew,\n,31\n", None),
        ("a.xlsx", workbook.getvalue(), "Times"),
        ("a.parquet", parquet.getvalue(), None),
    ):
        response = sent(client, name, raw)
        assert response.status_code == 200, response.json()
        assert response.json() == {
            "name": name,
            "sheet": sheet,
            "sheets": ["Times", "Notes"] if sheet else [],
            "records": 3,
            "first": 1 if name == "a.parquet" else 2,
            "rows": [1, 2, 3] if name == "a.parquet" else [2, 3, 4],
            "columns": columns,
        }
    notes = sent(client, "a.xlsx", workbook.getvalue(), sheet="Notes").json()
    assert (notes["sheet"], notes["records"]) == ("Notes", 0)


def test_a_row_all_empty_shows_in_the_numbers_of_the_others(client: TestClient) -> None:
    book = openpyxl.Workbook()
    assert book.active is not None
    for row in (["flow"], [-1000], [], [500]):
        book.active.append(row)
    workbook = io.BytesIO()
    book.save(workbook)
    for name, raw in (("a.csv", b"flow\n-1000\n\n500\n"), ("a.xlsx", workbook.getvalue())):
        found = sent(client, name, raw).json()
        assert (found["rows"], found["columns"][0]["values"]) == ([2, 4], [-1000, 500])


def test_a_row_all_empty_right_after_the_header_shows_too(client: TestClient) -> None:
    """Found in review: also where the header itself comes after a blank row."""
    book = openpyxl.Workbook()
    assert book.active is not None
    book.active["A2"], book.active["A4"] = "flow", -100
    workbook = io.BytesIO()
    book.save(workbook)
    for name, raw in (("a.csv", b"\nflow\n\n-100\n"), ("a.xlsx", workbook.getvalue())):
        found = sent(client, name, raw).json()
        assert (found["first"], found["rows"]) == (3, [4])


def test_a_file_that_is_not_kept_may_have_any_name(client: TestClient) -> None:
    assert sent(client, "T&A sales (1).csv", b"x\n1\n").json()["name"] == "T&A sales (1).csv"


def test_a_file_and_lists_larger_than_a_plain_request_are_taken(client: TestClient) -> None:
    """The longest notes beside the numbers, and 20 groups of 5,000 measurements."""
    raw = b"note,x\n" + b"".join(b"n" * 300 + b",%d.5\n" % at for at in range(5000))
    assert len(raw) > MAX_BODY_BYTES
    assert sent(client, "a.csv", raw).json()["records"] == 5000
    groups = [
        {"name": str(at), "values": [1 / (at + 3 + row) for row in range(5000)]} for at in range(20)
    ]
    body = json.dumps({"inputs": {"groups": groups, "spread": "same"}})
    assert len(body) > MAX_BODY_BYTES
    response = client.post(
        "/v1/calculators/compare_groups",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 200 and response.json()["answer"] is not None


def test_a_column_with_text_too_long_to_send_says_that_it_is_cut(client: TestClient) -> None:
    raw = f"note,line\n{'a' * 300}1,old\n{'a' * 300}2,new\n".encode()
    note, line = sent(client, "a.csv", raw).json()["columns"]
    assert note["values"][0] == note["values"][1] == "a" * 199 + "…"
    assert (note["cut"], line["cut"]) == (True, False)


def test_as_many_records_as_a_list_holds_are_read_and_no_more(client: TestClient) -> None:
    raw = b"x\n" + b"1\n" * 5000
    assert len(sent(client, "a.csv", raw).json()["columns"][0]["values"]) == 5000
    wide = ",".join(f"c{at}" for at in range(101)) + "\n" + (",".join("1" * 101) + "\n") * 1000
    for refused in (raw + b"1\n", wide.encode()):
        response = sent(client, "a.csv", refused)
        assert response.status_code == 400
        assert_error(response.json(), "E189")
        assert "at most 5,000 records and 100,000 cells" in response.json()["error"]["message"]


def test_a_file_that_cannot_be_read_and_a_part_it_does_not_take(client: TestClient) -> None:
    for name, raw, parts, code in (
        ("a.csv", b"", {}, "E189"),
        ("a.txt", b"x\n1\n", {}, "E184"),
        ("a.csv", b"x\n1\n", {"units": "{}"}, "E184"),
        ("a.csv", b"x\n1\n", {"sheet": "One"}, "E184"),
    ):
        response = sent(client, name, raw, **parts)
        assert response.status_code == 400
        assert_error(response.json(), code)
    for name in ("report.xls", "report"):  # the user's file, not a name of ours (review)
        message = sent(client, name, b"x\n1\n").json()["error"]["message"]
        assert "does not end in .csv, .xlsx or .parquet" in message and "'file" not in message
    assert client.post(COLUMNS, json={"inputs": {}}).status_code == 400
