"""Running a chain (spec 5 "Combining engines"; #444).

Each member is an ordinary run on the same target; a downstream member's linked parameters
are set from the upstream summary, and its manifest records ``chain_inputs``.
"""

import copy
import io
import json
import os
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.model import bounded_child, model_file
from ithax.model.bounded_child import allow_children, end_children
from ithax.model.data import INDEX_FILE, index_bytes, new_entry, read_data_index
from ithax.model.data_files import read_table
from ithax.model.loading import load_text
from ithax.runs.chain import CHAIN_ENGINE, ChainRun, ChainTarget, MemberRun, member_document
from ithax.runs.manifest import read_manifest
from ithax.runs.targets import LocalRun, LocalTarget, RunRefused, now
from ithax.strict_json import encode_json, json_text, read_json_object_file

ROOT = Path(__file__).resolve().parents[2]
COFFEE: dict[str, Any] = json.loads((ROOT / "examples" / "coffee_shop.json").read_text("utf-8"))


def cafe(**parameter: Any) -> dict[str, Any]:
    document = copy.deepcopy(COFFEE)
    document["format_version"] = "0.18"
    document["experiments"][0].update({"length": "20 h", "warmup": "1 h", "replications": 2})
    document["parameters"]["service"] = {"type": "quantity", "value": "1.5 min", **parameter}
    document["components"][1]["params"]["service"]["mean"] = {"$param": "service"}
    return document


def chain_file(**parameter: Any) -> bytes:
    return encode_json(
        {
            "format_version": "0.18",
            "meta": {"name": "Two cafes"},
            "domain": "chain",
            "models": [
                {"id": "first", "experiment": "base", "model": cafe()},
                {"id": "second", "experiment": "base", "model": cafe(**parameter)},
            ],
            "links": [
                {
                    "from": {"model": "first", "metric": "till.utilization"},
                    "to": {"model": "second", "parameter": "service"},
                    "unit": "min",
                }
            ],
        }
    )


def chain_run(root: Path, raw: bytes, target: ChainTarget | None = None) -> ChainRun:
    loaded = load_text(raw)
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    return ChainRun(LocalTarget(root) if target is None else target, raw, loaded.model, now=now)


def test_members_run_in_order_and_the_downstream_records_its_inputs(tmp_path: Path) -> None:
    run = chain_run(tmp_path, chain_file())
    assert run.state == "queued"
    assert run.execute() == "done"
    manifest = read_manifest(run.folder)
    assert manifest["engine"]["name"] == CHAIN_ENGINE
    assert manifest["experiment_id"] is None and manifest["fraction"] == 1.0
    first, second = manifest["chain"]["members"]
    assert (first["id"], second["id"]) == ("first", "second")
    assert first["reused"] is False and second["reused"] is False
    upstream = read_json_object_file(tmp_path / first["run_id"] / "summary.json")
    utilization = upstream["scenarios"]["default"]["metrics"]["till.utilization"]["mean"]
    downstream = read_manifest(tmp_path / second["run_id"])
    [given] = downstream["chain_inputs"]
    assert given["run_id"] == first["run_id"]
    assert given["value"] == utilization
    assert (given["metric"], given["statistic"], given["unit"]) == (
        "till.utilization",
        "mean",
        "min",
    )
    assert len(given["model_sha256"]) == 64
    model = json.loads((tmp_path / second["run_id"] / "model.json").read_text("utf-8"))
    assert model["parameters"]["service"]["value"] == f"{utilization!r} min"


def test_an_unchanged_upstream_run_is_reused(tmp_path: Path) -> None:
    raw = chain_file()
    first = chain_run(tmp_path, raw)
    first.execute()
    again = chain_run(tmp_path, raw)
    assert again.execute() == "done"
    upstream, downstream = again.manifest["chain"]["members"]
    assert upstream["reused"] is True
    assert upstream["run_id"] == first.manifest["chain"]["members"][0]["run_id"]
    assert downstream["reused"] is False


def test_a_value_its_member_refuses_fails_the_chain(tmp_path: Path) -> None:
    """The utilization, about 0.75, read in minutes is below this parameter's ``min``."""
    run = chain_run(tmp_path, chain_file(min="1 min"))
    assert run.execute() == "failed"
    error = run.manifest["error"]
    assert error["code"] == "E151"
    assert error["message"].startswith("Member 'second' of the chain was refused: ")
    # Review of #519: at its place in the chain file, as loading reports a member's issue.
    assert error["path"] == "/models/1/model/parameters/service/value"
    assert set(error) == {"code", "severity", "component", "path", "message", "hint"}


def test_a_member_over_the_size_limit_is_refused_before_it_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Second review of PR #657: a member is written compact when only that fits, and one
    that does not fit either is E100 at its place, with no run made."""
    raw = chain_file()
    members = [item["model"] for item in json.loads(raw)["models"]]
    compact = max(len(json_text(item, compact=True)) for item in members)
    smallest = min(len(json_text(item, compact=True)) for item in members)
    assert compact + 200 < min(len(encode_json(item)) for item in members)
    monkeypatch.setattr(model_file, "MAX_MODEL_BYTES", compact + 200)
    fits = chain_run(tmp_path / "fits", raw)
    assert fits.execute() == "done"
    for item in fits.manifest["chain"]["members"]:
        written = (tmp_path / "fits" / item["run_id"] / "model.json").read_bytes()
        assert len(written) <= compact + 200
    monkeypatch.setattr(model_file, "MAX_MODEL_BYTES", smallest - 1)
    refused = chain_run(tmp_path / "refused", raw)
    assert refused.execute() == "failed"
    error = refused.manifest["error"]
    assert (error["code"], error["path"]) == ("E100", "/models/0/model")
    assert error["message"].startswith("Member 'first' of the chain was refused: ")
    assert [run.name for run in (tmp_path / "refused").iterdir()] == [refused.run_id]


def test_a_run_whose_model_json_is_over_the_limit_is_not_reused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = chain_file()
    first = chain_run(tmp_path, raw)
    assert first.execute() == "done"
    [old, _] = first.manifest["chain"]["members"]
    path = tmp_path / old["run_id"] / "model.json"
    monkeypatch.setattr(model_file, "MAX_MODEL_BYTES", 20_000)
    path.write_bytes(path.read_bytes() + b" " * 20_000)
    again = chain_run(tmp_path, raw)
    assert again.execute() == "done"
    assert again.manifest["chain"]["members"][0]["reused"] is False


def test_a_cancelled_chain_runs_no_more_members(tmp_path: Path) -> None:
    run = chain_run(tmp_path, chain_file())
    assert run.cancel() is True
    assert run.state == "cancelled"
    assert run.execute() == "cancelled"
    assert run.manifest["chain"]["members"][0]["run_id"] is None


def test_member_document_writes_a_number_as_a_number() -> None:
    document = json.loads(chain_file())
    document["models"][1]["model"]["parameters"]["share"] = {"type": "number", "value": 1}
    inputs = [{"parameter": "share", "value": 0.25, "unit": "1"}]
    assert member_document(document, "second", inputs)["parameters"]["share"]["value"] == 0.25
    assert document["models"][1]["model"]["parameters"]["share"]["value"] == 1  # a copy


@pytest.mark.parametrize("state", ["done", "failed"])
def test_a_finished_chain_is_left_as_it_is(tmp_path: Path, state: str) -> None:
    run = chain_run(tmp_path, chain_file(min="1 min") if state == "failed" else chain_file())
    assert run.execute() == state
    assert run.execute() == state
    assert run.cancel() is False


def test_a_cancel_while_a_member_is_created_stops_it_before_it_starts(tmp_path: Path) -> None:
    """A cancel that lands between the chain's own check and the member's start cancels
    the member while it is queued, so it never runs."""
    holder: list[ChainRun] = []
    created: list[MemberRun] = []

    class Cancelling(LocalTarget):
        def create(self, *args: Any, **options: Any) -> LocalRun:
            run = super().create(*args, **options)
            created.append(run)
            assert holder[0].cancel() is True
            return run

    run = chain_run(tmp_path, chain_file(), Cancelling(tmp_path))
    holder.append(run)
    assert run.execute() == "cancelled"
    [member] = created
    assert member.state == "cancelled"
    assert read_manifest(member.folder)["started"] is None
    assert not (member.folder / "summary.json").exists()


@pytest.mark.parametrize(
    "change",
    [
        lambda summary: summary["scenarios"]["default"]["metrics"]["till.utilization"].update(
            mean=None
        ),
        lambda summary: summary["scenarios"]["default"]["metrics"].pop("till.utilization"),
        lambda summary: summary.update(scenarios={}),
        lambda summary: summary.update(scenarios=[]),
    ],
    ids=["null mean", "metric gone", "no scenario", "scenarios not an object"],
)
def test_an_upstream_without_a_finite_mean_fails_the_chain_with_e422(
    tmp_path: Path, change: Any
) -> None:
    """Review walk of #444: a reused upstream's summary is read from disk, so a mean it
    lacks fails the chain with an issue rather than raising or writing ``None min``."""
    raw = chain_file()
    first = chain_run(tmp_path, raw)
    assert first.execute() == "done"
    upstream = tmp_path / first.manifest["chain"]["members"][0]["run_id"]
    summary = read_json_object_file(upstream / "summary.json")
    change(summary)
    (upstream / "summary.json").write_bytes(encode_json(summary))
    again = chain_run(tmp_path, raw)
    assert again.execute() == "failed"
    error = again.manifest["error"]
    assert (error["code"], error["path"]) == ("E422", "/links/0")
    assert "gave no value to pass on" in error["message"]
    assert again.manifest["chain"]["members"][1]["run_id"] is None


def test_an_upstream_whose_summary_cannot_be_read_fails_the_chain(tmp_path: Path) -> None:
    raw = chain_file()
    first = chain_run(tmp_path, raw)
    assert first.execute() == "done"
    upstream = tmp_path / first.manifest["chain"]["members"][0]["run_id"]
    (upstream / "summary.json").write_bytes(b'{"scenarios": NaN}')
    again = chain_run(tmp_path, raw)
    assert again.execute() == "failed"
    assert again.manifest["error"]["code"] == "E422"
    assert "its results cannot be read" in again.manifest["error"]["message"]


def test_a_chain_file_sent_to_a_target_directly_is_e102(tmp_path: Path) -> None:
    """A chain runs as a chain run (``ChainRun``), never as one model on a target."""
    with pytest.raises(RunRefused) as refused:
        LocalTarget(tmp_path).create(chain_file())
    [issue] = refused.value.issues
    assert (issue.code, issue.path) == ("E102", "/domain")
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def children_allowed() -> Iterator[None]:
    yield
    allow_children()


@pytest.mark.skipif(os.name == "nt", reason="the child is a shell script")
@pytest.mark.parametrize("ended", ["while it reads", "before it reads", "while it waits"])
def test_a_chain_whose_member_s_read_the_stop_ends_is_interrupted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, children_allowed: None, ended: str
) -> None:
    """Second review of PR #685: the service's stop ends the child that reads a member's
    Parquet file, or refuses it, and the chain said that the good file was a bad one (E162)."""
    out = io.BytesIO()
    pq.write_table(pa.table({"minutes": [1.0, 2.0, 1.5]}), out)
    raw, folder = out.getvalue(), tmp_path / "data"
    folder.mkdir()
    (folder / "times.parquet").write_bytes(raw)
    entry = new_entry(
        "times.parquet", raw, read_table(raw, "parquet"), {"minutes": "min"}, "2026-12-23T10:00:00Z"
    )
    (folder / INDEX_FILE).write_bytes(index_bytes([entry]))
    data = read_data_index(folder)
    document = json.loads(chain_file())
    document["models"][0]["model"]["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "times.parquet", "column": "minutes"},
    }
    content = encode_json(document)
    loaded = load_text(content, data=data)
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    run = ChainRun(LocalTarget(tmp_path / "runs", data=data), content, loaded.model, now=now)

    child, started = tmp_path / "child", tmp_path / "started"
    child.write_text(f"#!/bin/sh\ntouch {started}\nexec sleep 60\n", encoding="utf-8")
    child.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(child))
    if ended == "before it reads":
        assert end_children(0.0)
    if ended == "while it waits":  # its turn never comes (#655)
        monkeypatch.setattr(bounded_child._allowed, "most", 0)
    states: list[str] = []
    executing = threading.Thread(target=lambda: states.append(run.execute()))
    executing.start()
    if ended != "before it reads":
        deadline = time.monotonic() + 20
        while not (started.exists() or bounded_child._line):
            assert time.monotonic() < deadline, "the read did not start"
            time.sleep(0.02)  # sleep: between two looks for the child
        assert end_children(10.0)
    executing.join(20)
    assert states == ["failed"]
    error = read_manifest(run.folder)["error"]
    assert error["code"] == "E191", error
    assert started.exists() == (ended == "while it reads")
