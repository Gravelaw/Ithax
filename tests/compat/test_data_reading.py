"""Compatibility of what a data read records (#260): a column index and a run manifest
written before the encoding, delimiter and worksheet were recorded keep reading.

An index entry without ``encoding`` and ``delimiter`` reads its CSV as UTF-8 at a comma,
as every file was read before, and a run made from it records both. A manifest whose
``data_files`` entries lack them is still a run's manifest.
"""

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from ithax.model.data import INDEX_FILE, read_data_index
from ithax.runs.manifest import read_manifest, read_run_manifest, write_manifest
from ithax.runs.targets import LocalTarget

ROOT = Path(__file__).resolve().parents[2]
RAW = b"minutes\n" + b"".join(f"{1 + n % 5}.5\n".encode() for n in range(40))
OLD_ENTRY = {
    "name": "times.csv",
    "format": "csv",
    "sheet": None,
    "size": len(RAW),
    "sha256": hashlib.sha256(RAW).hexdigest(),
    "imported": "2026-11-07T10:00:00.000Z",
    "rows": 40,
    "columns": [{"name": "minutes", "type": "number", "unit": "min", "largest": 5.5}],
}


def shop() -> dict[str, Any]:
    document: dict[str, Any] = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
    document["experiments"][0].update(length="2 h", warmup="0 s", replications=2)
    document["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "times.csv", "column": "minutes"},
    }
    return document


def old_run(folder: Path) -> Path:
    """A run made from a project whose index lists ``times.csv`` without the options."""
    data = folder / "data"
    data.mkdir()
    (data / "times.csv").write_bytes(RAW)
    document = {"index_version": 1, "files": [OLD_ENTRY]}
    (data / INDEX_FILE).write_text(json.dumps(document), encoding="utf-8")
    index = read_data_index(data)
    assert list(index.files) == ["times.csv"]
    run = LocalTarget(folder / "runs", data=index).create(json.dumps(shop()).encode(), "base")
    return run.folder


def test_an_index_written_before_the_encodings_still_reads_and_runs(tmp_path: Path) -> None:
    run = old_run(tmp_path)
    [record] = read_manifest(run)["data_files"]
    assert (record["encoding"], record["delimiter"]) == ("utf-8", ",")


def test_a_manifest_written_before_the_encodings_is_still_a_run(tmp_path: Path) -> None:
    run = old_run(tmp_path)
    manifest = read_manifest(run)
    for record in manifest["data_files"]:
        del record["encoding"], record["delimiter"], record["sheet"], record["unit"]
    older = tmp_path / "older" / run.name
    shutil.copytree(run, older)
    write_manifest(older, manifest)
    read = read_run_manifest(older)
    assert read is not None
    assert read["data_files"][0] == {
        "component": "till",
        "setting": "service",
        "file": "times.csv",
        "column": "minutes",
        "sha256": OLD_ENTRY["sha256"],
    }


def test_a_manifest_written_before_the_unit_is_still_a_run(tmp_path: Path) -> None:
    """Review of PR #490: a manifest written between #260 and #261 has the encoding and
    delimiter of each entry but no ``unit``."""
    run = old_run(tmp_path)
    manifest = read_manifest(run)
    for record in manifest["data_files"]:
        del record["unit"]
    older = tmp_path / "older" / run.name
    shutil.copytree(run, older)
    write_manifest(older, manifest)
    read = read_run_manifest(older)
    assert read is not None
    [record] = read["data_files"]
    assert "unit" not in record
    assert (record["encoding"], record["delimiter"]) == ("utf-8", ",")


def test_a_manifest_written_before_the_worksheet_is_still_a_run(tmp_path: Path) -> None:
    """Review of PR #489 (the class #490 found for ``unit``): a manifest written after the
    encoding, delimiter and unit were recorded but before the worksheet has no ``sheet``."""
    run = old_run(tmp_path)
    manifest = read_manifest(run)
    for record in manifest["data_files"]:
        del record["sheet"]
    older = tmp_path / "older" / run.name
    shutil.copytree(run, older)
    write_manifest(older, manifest)
    read = read_run_manifest(older)
    assert read is not None
    [record] = read["data_files"]
    assert "sheet" not in record
    assert (record["encoding"], record["delimiter"]) == ("utf-8", ",")
