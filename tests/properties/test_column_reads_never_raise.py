"""Property: a column of an imported file is numbers or an issue with a code, whatever the
index records (review of PR #484; #260).

A small CSV is imported, then its index entry is edited to every listed encoding and every
listed delimiter, one at a time, as a hand edit could. Every column name, the file's and
absent ones, is then asked for through both readers of an imported file: a fit through the
service, and a run's snapshot (``read_columns``). Neither raises; a refusal is E189 (the
fit) or an issue with a code (the run).
"""

import json
import tempfile
from pathlib import Path
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from starlette.testclient import TestClient

from ithax.model.data import INDEX_FILE, read_data_index
from ithax.model.data_files import DELIMITERS, ENCODINGS
from ithax.model.loading import load_text
from ithax.runs.snapshots import read_columns
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.hardware import Hardware
from properties.last_input import keep
from properties.profiles import examples

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "column-token"
NAMES = ["a", "b", "c d", "é"]
CELLS = st.one_of(st.integers(-9, 9).map(str), st.sampled_from(["1.5", "x", "", "2;3", '"4,5"']))
EDITS = [("encoding", value) for value in ENCODINGS] + [
    ("delimiter", value) for value in DELIMITERS
]


@st.composite
def small_csvs(draw: st.DrawFn) -> bytes:
    """A comma-separated file of 1 to 3 named columns and 1 to 4 records."""
    header = draw(st.lists(st.sampled_from(NAMES), min_size=1, max_size=3, unique=True))
    rows = draw(st.lists(st.lists(CELLS, min_size=len(header), max_size=len(header)), max_size=4))
    rows = [["1"] * len(header), *rows]  # every column holds a number at first
    lines = [",".join(header), *(",".join(row) for row in rows)]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _shop(column: str) -> bytes:
    document: dict[str, Any] = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
    document["experiments"][0].update(length="1 h", warmup="0 s", replications=1)
    document["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "f.csv", "column": column},
    }
    return json.dumps(document).encode("utf-8")


def _edit(index: Path, key: str, value: str) -> None:
    document = json.loads(index.read_text(encoding="utf-8"))
    document["files"][0][key] = value
    index.write_text(json.dumps(document), encoding="utf-8")


def test_any_column_through_any_recorded_options_is_numbers_or_an_issue() -> None:
    with tempfile.TemporaryDirectory() as folder:
        config = ServiceConfig(
            config_dir=Path(folder) / "config",
            data_dir=Path(folder) / "data",
            port=8769,
            token=TOKEN,
            hardware=Hardware(cores=2, memory=4 * 1024**3, graphics=()),
        )
        headers = {"Authorization": f"Bearer {TOKEN}"}
        with TestClient(
            create_app(config), base_url="http://127.0.0.1:8769", headers=headers
        ) as client:
            pid = client.post("/v1/projects", json={"name": "Columns"}).json()["id"]
            _any_column(client, pid)


def _any_column(client: TestClient, pid: str) -> None:
    @settings(max_examples=examples(15, at_most=60), deadline=None)
    @given(small_csvs())
    def columns(raw: bytes) -> None:
        keep(raw)
        upload = client.post(f"/v1/projects/{pid}/data", files={"file": ("f.csv", raw, "text/csv")})
        assert upload.status_code == 200, upload.text
        names = [column["name"] for column in upload.json()["columns"]]
        folder = client.app.state.service.projects.folder(pid) / "data"  # type: ignore[attr-defined]
        for key, value in EDITS:
            client.post(f"/v1/projects/{pid}/data", files={"file": ("f.csv", raw, "text/csv")})
            _edit(folder / INDEX_FILE, key, value)
            index = read_data_index(folder)
            for name in [*names, "absent"]:
                fitted = client.post(f"/v1/projects/{pid}/data/f.csv/fit", json={"column": name})
                assert fitted.status_code in (200, 400, 404), fitted.text
                if fitted.status_code != 200:
                    assert fitted.json()["error"]["code"] in ("E184", "E185", "E189")
                loaded = load_text(_shop(name), data=index)
                if loaded.model is None:
                    continue  # validation refused it from the index: nothing is read
                read, issues = read_columns(loaded.model, index)
                assert read or issues
                assert all(issue.code for issue in issues)

    columns()
