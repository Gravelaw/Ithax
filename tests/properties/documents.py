"""Every kind of document the product reads, in one list, for the never-raises property (#568).

"Raises instead of returning an issue" came back with every new loader, since each got its
property after its code. Here a loader is one ``DocumentKind``: how it is read, what a refusal
looks like, and valid documents. ``test_documents_never_raise.py`` then gives every kind any
bytes, any JSON and its valid documents with hostile values, repeated parts and changed bytes,
and each valid JSON document with every place removed and set to each fixed value in turn.

``tests/test_document_kinds.py`` finds each function in ``src`` that decodes a document and
fails for one that is neither in a kind's ``readers`` nor in ``EXEMPT`` with its reason.
So a new loader needs an entry here: a ``_read`` function that writes the content where the
loader looks, asserts the answer's form, and lets any exception but the loader's own refusal out.
Its valid documents hold every field the loader reads, since a field they lack never gets a
hostile value: ``test_documents_never_raise.py`` fails for a field that is asked for and in none
of them, unless ``MAY_LACK`` names it with its reason. A file that a child process decodes also
has its ``packing``, so that bytes are changed inside its parts (``hostile_files.py``, #567).
"""

import asyncio
import contextlib
import functools
import io
import json
import re
import sys
import tarfile
import tempfile
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest import mock

import numpy
import pyarrow as pa
from starlette.websockets import WebSocketDisconnect

from ithax.engines.registry import installed_adapters
from ithax.mcp.client import ServiceClient, ServiceUnavailable
from ithax.model.bounded_child import ChildFailed, ChildLimits
from ithax.model.data import INDEX_FILE, read_data_index
from ithax.model.data_child import _answer_line
from ithax.model.data_files import (
    COLUMN_TYPES,
    MAX_RECORDS,
    PREVIEW_RECORDS,
    READER_MEMORY_BYTES,
    READER_SECONDS,
    Table,
    UnreadableData,
    _child_table,
    read_table,
)
from ithax.model.issues import Issue
from ithax.model.loading import LoadResult, load_document, load_text
from ithax.model.validation import InstalledEngine
from ithax.runs import remote_host
from ithax.runs.chain import ChainRun
from ithax.runs.host_folders import recorded_folder
from ithax.runs.live import Candidate, Replication
from ithax.runs.manager import run_experiment
from ithax.runs.manifest import MANIFEST_FILE, read_run_manifest, result_record
from ithax.runs.remote import RemoteHost, RemoteRun, _read_answer
from ithax.runs.reports import Report, UnreadableReport, decode, encode
from ithax.runs.tables import SUMMARY_FILE
from ithax.runs.targets import MODEL_FILE
from ithax.runs.worker import EXIT_ISSUE
from ithax.service.auth import authenticate_websocket
from ithax.service.commit import RECORD, CommitFailed, replay
from ithax.service.data_store import parse_units
from ithax.service.errors import ServiceError
from ithax.service.hardware import SETTINGS_FILE, TIERS, Hardware, active_tier
from ithax.service.licences import licence_record
from ithax.service.model_changed import model_changed
from ithax.service.model_store import ModelStore
from ithax.service.project_copy import renew_runs
from ithax.service.project_zip import packed, unpack
from ithax.service.projects_store import (
    NOTES_FILE,
    PROJECT_FILE,
    PROJECTS_FILE,
    ProjectRegistry,
    _is_ours,
    read_project,
)
from ithax.service.recent_findings import RecentFindings
from ithax.service.run_service import RunService, _is_chain
from ithax.service.run_table import LAYOUT, TABLE_LIMITS, UnreadableTable, read_run_table
from ithax.service.settings_store import INTERFACE_DEFAULTS, SettingsStore
from ithax.service_protocol import (
    SERVICE_FILE,
    ServiceInfo,
    page_code,
    read_service_file,
    replace_other_build,
)
from ithax.templates.package import key_measure, load_package
from properties import hostile_files
from properties.hostile_files import Packing

ROOT = Path(__file__).resolve().parents[2]
HARDWARE = Hardware(cores=4, memory=8 * 1024**3, graphics=())
DIGEST = "0" * 64
PID = "3f2b8c1e-5d47-4a90-8b6e-1c2d3e4f5a6b"
TOKEN = "a-token"


@dataclass(frozen=True)
class DocumentKind:
    """One kind of document: ``read`` takes any content and gives whether it was accepted; it
    asserts the form of the answer or refusal, and raises for anything else. ``valid`` gives
    documents it accepts. ``readers`` are the functions of ``src`` that decode it."""

    read: Callable[[bytes], bool]
    valid: Callable[[], tuple[bytes, ...]]
    readers: tuple[str, ...] = ()
    #: Examples in a short run, and at most in a long one (``profiles.examples``): fewer for a
    #: kind whose read starts a process.
    examples: int = 60
    at_most: int = 1000
    #: For a file that is a container: its parts, whose bytes are changed too.
    packing: Packing | None = None


def as_json(value: object) -> bytes:
    """``value`` as JSON text; ``NaN``, infinities and lone surrogates are written too."""
    return json.dumps(value).encode("ascii")


def _in_folder(read: Callable[[Path, bytes], bool]) -> Callable[[bytes], bool]:
    """``read`` with a new, empty folder for the content."""

    def reading(raw: bytes) -> bool:
        with tempfile.TemporaryDirectory() as folder:
            return read(Path(folder), raw)

    return reading


def _refused(error: ServiceError, *codes: str) -> bool:
    assert error.code in codes and error.message, error
    return False


#: What a read may take past its deadline, for the end of its child and of its readers, and a
#: child hold beside its data segment: the libraries it maps.
_END_S = 30.0
_LIBRARIES_BYTES = 256 * hostile_files.MIB


def _reader_raised(end: ChildFailed) -> bool:
    """Whether a child that gave no answer ended by a fault of our reader: with a status of its
    own (1 for an exception), or with more output than it may write. A decoder's abort is a
    signal, a negative status, and one that takes too long is ended for its time. Told by the
    end and never by the words of its standard error, which is cut to its last 2,000 bytes, so
    a long traceback loses its first line (review of PR #719)."""
    ended = re.match(r"status (-?[0-9]+)", end.details)
    # A Windows abort is a status with the high bit set, 0xC0000409 for one.
    by_the_system = ended is not None and not 0 <= int(ended[1]) < 2**31
    return end.reason != "time" and not by_the_system


@contextlib.contextmanager
def _child_read(reader: str, limits: ChildLimits) -> Iterator[None]:
    """The read in the block ends within its child's ``limits``: its time, and the largest
    child this process ever waited for within their memory. The child itself does not end by a
    Python exception, which ``reader``, the module that starts it, takes for a refusal: a
    decoder's abort is expected, a reader that raises is a defect of ours."""
    ends: list[ChildFailed] = []
    run_child = sys.modules[reader].run_child

    def told(*asked: Any) -> bytes:
        try:
            return cast(bytes, run_child(*asked))
        except ChildFailed as end:
            ends.append(end)
            raise

    started = time.monotonic()
    try:
        with mock.patch(f"{reader}.run_child", told):
            yield
    finally:
        took = time.monotonic() - started
        raised = [end for end in ends if _reader_raised(end)]
        assert not raised, f"{raised[0].reason}: {raised[0].details}"
        assert took < limits.wall_seconds + _END_S
        assert _largest_child() < limits.memory_bytes + _LIBRARIES_BYTES


def _largest_child() -> int:
    """The most bytes any child this process waited for has held."""
    if sys.platform == "win32":
        return 0
    import resource

    unit = 1 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * unit


# --- models -----------------------------------------------------------------------------


def model_or_issue(result: LoadResult) -> bool:
    """The loader's answer: a model, or at least one issue, each with its code."""
    assert result.model is not None or result.issues
    assert all(issue.code and issue.message for issue in result.issues)
    return result.model is not None


#: The agent engine is named, so the meaning pass's agent checks run (review of PR #500).
AGENT_ENGINES = (InstalledEngine("mesa", ("agent",)),)


def agent_model_or_issue(document: object) -> bool:
    return model_or_issue(load_document(document, engines=AGENT_ENGINES))


#: A routing model (``docs/specs/domains/routing.md``; #627), and one with its tables.
ROUTING_ENGINES = (InstalledEngine("pyvrp", ("routing",)),)
ROUTING: dict[str, Any] = {
    "format_version": "0.23",
    "meta": {"name": "Round"},
    "domain": "routing",
    "parameters": {"vans": {"type": "integer", "value": 2}},
    "components": [
        {"id": "yard", "type": "depot", "params": {"x": 0, "y": 0}},
        {
            "id": "shop",
            "type": "stop",
            "params": {"x": 3, "y": 4, "demand": 2, "service": "5 min", "latest": "2 h"},
        },
        {
            "id": "van",
            "type": "vehicle",
            "params": {
                "start": "yard",
                "count": {"$param": "vans"},
                "capacity": 5,
                "speed": "50 1/h",
            },
        },
    ],
}
ROUTING_TABLE: dict[str, Any] = {
    **ROUTING,
    "components": [
        {
            "id": "yard",
            "type": "depot",
            "params": {"distance_to": {"shop": 5}, "time_to": {"shop": "6 min"}},
        },
        {
            "id": "shop",
            "type": "stop",
            "params": {"distance_to": {"yard": 5}, "time_to": {"yard": "7 min"}},
        },
        ROUTING["components"][2],
    ],
}

#: An agent model (spec 5 "Agent-based models"; #439).
AGENT: dict[str, Any] = {
    "format_version": "0.17",
    "meta": {"name": "SIR"},
    "domain": "agent",
    "parameters": {"beta": {"type": "quantity", "unit": "1/d", "value": "0.5 1/d"}},
    "components": [
        {
            "id": "people",
            "type": "population",
            "params": {
                "count": 100,
                "states": ["susceptible", "infected", "recovered"],
                "initial": {"susceptible": 95, "infected": 5},
            },
        },
        {
            "id": "infection",
            "type": "transition",
            "params": {
                "population": "people",
                "from": "susceptible",
                "to": "infected",
                "rate": {"$param": "beta"},
                "contact": "infected",
            },
        },
    ],
    "experiments": [{"id": "base", "length": "10 d", "time_step": "0.1 d", "replications": 3}],
}
SYSTEM_DYNAMICS: dict[str, Any] = {
    "format_version": "0.17",
    "meta": {"name": "Tank"},
    "domain": "system_dynamics",
    "time_unit": "s",
    "parameters": {"gain": {"type": "number", "value": 2.0}},
    "components": [
        {"id": "level", "type": "stock", "params": {"initial": "1"}},
        {
            "id": "fill",
            "type": "flow",
            "params": {"from": None, "to": "level", "rate": "max(1, level) * $gain"},
        },
    ],
    "experiments": [{"id": "base", "length": "2 s", "time_step": "1 s"}],
}

#: An optimization model over sets, one an alias, with tables of one and two of them.
INDEXED: dict[str, Any] = {
    "format_version": "0.18",
    "meta": {"name": "Transport"},
    "domain": "optimization",
    "sets": {"depots": ["north"], "shops": ["city", "park"], "from": {"alias": "depots"}},
    "tables": {
        "cost": {"over": ["depots", "shops"], "values": {"north": {"city": 4, "park": 9}}},
        "supply": {"over": ["from"], "values": {"north": 300}},
    },
    "variables": [
        {
            "id": "ship",
            "type": "continuous",
            "upper": {"$table": "cost"},
            "over": ["depots", "shops"],
        }
    ],
    "objective": {
        "sense": "minimize",
        "terms": [{"variable": "ship", "coefficient": {"$table": "cost"}}],
    },
    "constraints": [
        {
            "id": "supply",
            "for": ["depots"],
            "terms": [{"variable": "ship"}],
            "op": "<=",
            "rhs": 300,
        }
    ],
}

#: A plan whose numbers name parameters, with scenarios (#835).
VARIED_PLAN: dict[str, Any] = {
    "format_version": "0.23",
    "meta": {"name": "Varied"},
    "domain": "optimization",
    "parameters": {
        "growth": {"type": "number", "value": 1.1, "min": 0.5, "max": 3},
        "most": {"type": "integer", "value": 40},
    },
    "sets": {"shops": ["city", "park"], "others": {"alias": "shops"}},
    "tables": {"demand": {"over": ["shops"], "values": {"city": {"$param": "most"}, "park": 9}}},
    "variables": [
        {
            "id": "ship",
            "type": "continuous",
            "lower": 0,
            "upper": {"product": [{"$table": "demand"}, {"$param": "growth"}]},
            "over": ["shops"],
        },
        {"id": "extra", "type": "integer", "lower": 0, "upper": {"$param": "most"}},
    ],
    "objective": {
        "sense": "maximize",
        "linear": {"extra": {"product": [2, {"$param": "growth"}]}},
        "terms": [{"variable": "ship", "coefficient": {"$param": "growth"}}],
    },
    "constraints": [
        {
            "id": "room",
            "linear": {"extra": 1},
            "terms": [{"variable": "ship"}],
            "op": "<=",
            "rhs": {"$param": "most"},
        },
        {
            "id": "mixed",
            "for": ["shops"],
            "expression": {
                "sum": [
                    {"product": [{"$param": "growth"}, {"variable": "ship"}, {"$table": "demand"}]},
                    {
                        "sum_over": {
                            "sets": ["others"],
                            "of": {"variable": "ship", "index": ["others"]},
                        }
                    },
                ]
            },
            "op": "<=",
            "rhs": 900,
        },
    ],
    "scenarios": [{"id": "busy", "set": {"growth": 2, "most": 50}}],
}


def _file(*parts: str) -> bytes:
    return ROOT.joinpath(*parts).read_bytes()


def _models() -> tuple[bytes, ...]:
    return (
        _file("examples", "coffee_shop.json"),
        _file("benchmarks", "product_mix", MODEL_FILE),
        _file("tests", "compat", "models", "0.18", "chain_of_two_cafes.json"),
        as_json(SYSTEM_DYNAMICS),
    )


def _stored_model(folder: Path, raw: bytes) -> bool:
    (folder / MODEL_FILE).write_bytes(raw)
    try:
        ModelStore._stored(folder)
    except ServiceError as error:
        return _refused(error, "E186")
    return True


def _model_beside(folder: Path, raw: bytes) -> bool:
    """The project's model, compared with that of a run of the coffee shop."""
    (folder / "run").mkdir()
    (folder / "run" / MODEL_FILE).write_bytes(_file("examples", "coffee_shop.json"))
    (folder / MODEL_FILE).write_bytes(raw)
    changed = model_changed(folder / "run", folder, "base")
    return changed is not None or _is_chain(raw)  # a chain's member has a model of its own


def _asked_for_a_chain(raw: bytes) -> bool:
    assert _is_chain(raw) in (True, False)
    return True


# --- files in the configuration folder --------------------------------------------------


def _settings(folder: Path, raw: bytes) -> bool:
    (folder / SETTINGS_FILE).write_bytes(raw)
    body = SettingsStore(folder, HARDWARE).read()
    assert set(body) == {"settings", "issues"}
    json.dumps(body, allow_nan=False)
    assert active_tier(folder, HARDWARE) in [tier.name for tier in TIERS]
    return not body["issues"]


def _settings_body(folder: Path, raw: bytes) -> bool:
    try:
        assert set(SettingsStore(folder, HARDWARE).write(raw)) == {"settings", "issues"}
    except ServiceError as error:
        return _refused(error, "E184")
    return True


SETTINGS = {
    "tier": "low",
    "max_concurrent_runs": 2,
    "run_time_limit_s": 60.0,
    "run_memory_limit_bytes": 2**30,
    "idle_timeout_minutes": 20,
    "finding_thresholds": {
        "bottleneck_utilization": 0.9,
        "idle_utilization": 0.2,
        "relative_half_width": 0.1,
        "min_time_s": 60,
        "min_rate_per_s": 0.001,
    },
    "interface": dict(INTERFACE_DEFAULTS),
    "remote": {"destination": "user@host", "python": "python3", "folder": "runs"},
    "panes": {"palette": {"size": 15.5, "collapsed": True}, "problems": {"size": 8}},
}


def _listed(folder: Path) -> list[dict[str, Any]]:
    config = folder / "config"
    listed = ProjectRegistry(config, folder / "data").entries()
    json.dumps(listed, allow_nan=False)
    return listed


def _projects(folder: Path, raw: bytes) -> bool:
    (folder / "config").mkdir()
    (folder / "config" / PROJECTS_FILE).write_bytes(raw)
    _listed(folder)
    return (folder / "config" / PROJECTS_FILE).exists()  # one that cannot be read is moved


def _notes(folder: Path, raw: bytes) -> bool:
    (folder / "config").mkdir()
    (folder / "config" / PROJECTS_FILE).write_bytes(as_json({PID: str(folder / "project")}))
    (folder / "config" / NOTES_FILE).write_bytes(raw)
    (entry,) = _listed(folder)
    return entry["opened"] is not None


def _service_file(folder: Path, raw: bytes) -> bool:
    (folder / SERVICE_FILE).write_bytes(raw)
    found = read_service_file(folder)
    assert found is None or isinstance(found, ServiceInfo)
    return found is not None


# --- files in a project folder ----------------------------------------------------------


def _project(folder: Path, raw: bytes) -> bool:
    (folder / PROJECT_FILE).write_bytes(raw)
    found = read_project(folder)
    assert found is None or found.model_revision >= 0
    # The one that an interrupted save would put in place is read for its layout alone.
    assert found is None or _is_ours({PROJECT_FILE: folder / PROJECT_FILE})
    return found is not None


PROJECT = {
    "id": PID,
    "name": "Shop",
    "created": "2026-12-23T00:00:00.000Z",
    "layout_version": 1,
    "model_revision": 3,
    "model_sha256": "0" * 64,
}


def _commit_record(folder: Path, raw: bytes) -> bool:
    (folder / "new.tmp").write_bytes(b"{}")
    (folder / RECORD).write_bytes(raw)
    try:
        return replay(folder)
    except CommitFailed as failed:
        assert failed.pending
        return False


def data_index_names(raw: bytes) -> list[str]:
    """The files the data index ``raw`` lists; none when it cannot be read."""
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / INDEX_FILE).write_bytes(raw)
        files = read_data_index(Path(folder)).files
    assert all(name == entry.name for name, entry in files.items())
    return list(files)


DATA_INDEX = {
    "index_version": 1,
    "files": [
        {
            "name": "a.csv",
            "format": "csv",
            "sheet": None,
            "size": 4,
            "sha256": DIGEST,
            "imported": "",
            "rows": 1,
            "columns": [
                {
                    "name": "x",
                    "type": "number",
                    "unit": None,
                    "largest": 1.0,
                    "evenly_rising": False,
                }
            ],
            "encoding": "utf-8",
            "delimiter": ",",
        }
    ],
}


# --- files in a run folder --------------------------------------------------------------


@functools.cache
def finished_run() -> dict[str, bytes]:
    """``model.json`` and ``summary.json`` of one short run of the example."""
    document = json.loads(_file("examples", "coffee_shop.json"))
    document["experiments"][0].update(length="1 h", warmup="0 s", replications=2)
    model = load_document(document).model
    assert model is not None
    with tempfile.TemporaryDirectory() as folder:
        name = document["experiments"][0]["id"]
        done = run_experiment(installed_adapters()["simpy"], model, name, Path(folder))
    assert done.state == "done" and done.summary is not None
    # As of a run whose load comes and goes by the day.
    summary = {**done.summary, "load_period": 86_400.0}
    return {MODEL_FILE: as_json(document), SUMMARY_FILE: as_json(summary)}


def _manifest(folder: Path, raw: bytes) -> bool:
    run = folder / "r-1"
    run.mkdir()
    (run / MANIFEST_FILE).write_bytes(raw)
    read = read_run_manifest(run)
    assert read is None or read["run_id"] == "r-1"
    return read is not None


MANIFEST = {
    "run_id": "r-1",
    "state": "done",
    "created": "2026-12-23T00:00:00.000Z",
    "project_id": PID,
    "experiment_id": "base",
    "started": None,
    "ended": None,
    "fraction": 1.0,
    "seed": 1,
}


def _copied_manifest(folder: Path, raw: bytes) -> bool:
    """A run of a project that is opened as a copy of its own (#825)."""
    run = folder / "runs" / COPIED_RUN
    run.mkdir(parents=True)
    (run / MANIFEST_FILE).write_bytes(raw)
    renew_runs(folder, PID)
    (kept,) = (folder / "runs").iterdir()
    if kept == run:
        assert (kept / MANIFEST_FILE).read_bytes() == raw
        return False
    renewed = json.loads((kept / MANIFEST_FILE).read_bytes())
    assert (renewed["run_id"], renewed["project_id"]) == (kept.name, PID)
    return True


COPIED_RUN = "20261223T100000-ABCDEF"


def _projects_zip(folder: Path, raw: bytes) -> bool:
    try:
        with packed(io.BytesIO(raw)) as zipped:
            unpack(zipped, folder)
    except ServiceError as error:
        return _refused(error, "E186")
    held = [path for path in folder.rglob("*") if path.is_file()]
    assert all(path.resolve().is_relative_to(folder.resolve()) for path in held)
    assert folder / PROJECT_FILE in held
    return True


def _projects_zips() -> tuple[bytes, ...]:
    run = f"runs/{COPIED_RUN}/{MANIFEST_FILE}"
    held = {PROJECT_FILE: as_json(PROJECT), MODEL_FILE: b"{}", run: as_json(MANIFEST)}
    in_a_folder = {f"Shop/{name}": content for name, content in held.items()}
    return hostile_files.XLSX.closed(held), hostile_files.XLSX.closed(in_a_folder)


def _run_service(folder: Path, model: bytes) -> Any:
    """What ``RunService`` needs to read the results in ``folder``: a run found there."""
    (folder / MODEL_FILE).write_bytes(model)
    service: Any = SimpleNamespace(adapters=installed_adapters(), config_dir=folder)
    service._done = lambda rid: (folder, {"seed": 1})
    service._run_model = functools.partial(RunService._run_model, service)
    service._summary_file = functools.partial(RunService._summary_file, service)
    service._key_measure = lambda model: None
    service._found = functools.partial(RunService._found, service)
    service._recent = RecentFindings()
    return service


def _summary(folder: Path, raw: bytes) -> bool:
    (folder / SUMMARY_FILE).write_bytes(raw)
    try:
        body = RunService.summary(_run_service(folder, finished_run()[MODEL_FILE]), "r-1")
    except ServiceError as error:
        return _refused(error, "E185")
    json.dumps(body, allow_nan=False)
    return True


def _model_that_ran(folder: Path, raw: bytes) -> bool:
    try:
        _run_service(folder, raw)._run_model("r-1", folder, {"seed": 1})
    except ServiceError as error:
        return _refused(error, "E185")
    return True


def _model_shown(folder: Path, raw: bytes) -> bool:
    """The model that ran, as ``GET /v1/runs/{rid}/model`` gives it."""
    (folder / MODEL_FILE).write_bytes(raw)
    service: Any = SimpleNamespace(find=lambda rid: (folder, {}))
    try:
        body = RunService.ran(service, "r-1")
    except ServiceError as error:
        return _refused(error, "E185")
    json.dumps(body, allow_nan=False)
    return True


def _members_results(folder: Path, raw: bytes) -> bool:
    """A chain member's ``summary.json``, kept for the links from it."""
    (folder / MODEL_FILE).write_bytes(b"{}")
    (folder / SUMMARY_FILE).write_bytes(raw)
    chain = SimpleNamespace(
        _out_of={"first"},
        _fail=lambda issue: "failed",
    )
    values: dict[str, dict[str, Any]] = {}
    run = SimpleNamespace(folder=folder, run_id="r-1")
    failed = ChainRun._keep(cast(Any, chain), "first", cast(Any, run), values)
    assert failed in (None, "failed")
    return failed is None


def _reused_results(folder: Path, raw: bytes) -> bool:
    """A finished run's ``summary.json``, read before a chain takes the run as a member's."""
    run = folder / "r-1"
    run.mkdir()
    (run / MANIFEST_FILE).write_bytes(as_json(MANIFEST))
    (run / MODEL_FILE).write_bytes(b"{}")
    (run / SUMMARY_FILE).write_bytes(raw)
    manifest = read_run_manifest(run)
    assert manifest is not None and manifest["state"] == "done"
    record = result_record(manifest)
    target = SimpleNamespace(result_record=lambda model_file, experiment: record)
    chain = SimpleNamespace(_target=target, runs_root=folder)
    return ChainRun._finished(cast(Any, chain), b"{}", "first") is not None


def run_table_refusal(folder: Path, raw: bytes) -> str | None:
    """Why ``raw`` is refused as a run's ``replications`` table; ``None`` for one that is read,
    as rows of spec 1's layout."""
    path = folder / "table.parquet"
    path.write_bytes(raw)
    try:
        with _child_read("ithax.service.run_table", TABLE_LIMITS):
            rows = json.loads(read_run_table(path, "replications"))
    except UnreadableTable as refused:
        assert str(refused)
        return str(refused)
    kinds = {"text": str, "whole": int, "real": float}
    layout = {name: (kinds[kind], type(None)) for name, kind in LAYOUT["replications"].items()}
    for row in rows:
        assert list(row) == list(layout)
        assert all(isinstance(row[name], kind) for name, kind in layout.items()), row
    return None


def _table_readers_answer(raw: bytes) -> bool:
    """What the child process that reads a run's table answers."""
    with mock.patch("ithax.service.run_table.run_child", return_value=raw):
        try:
            read_run_table(Path("table.parquet"), "replications")
        except UnreadableTable as refused:
            assert str(refused)
            return False
    return True


def _replications() -> tuple[bytes, ...]:
    values = {"text": pa.array(["a"]), "whole": pa.array([1]), "real": pa.array([0.5])}
    table = pa.table({name: values[kind] for name, kind in LAYOUT["replications"].items()})
    several = pa.concat_tables(
        [table, pa.table({n: [None] for n in table.column_names}, table.schema)] * 8
    )
    return (hostile_files.parquet(table), hostile_files.parquet(several, 2, compression="none"))


# --- imported data ----------------------------------------------------------------------


READER_LIMITS = ChildLimits(READER_MEMORY_BYTES, READER_SECONDS, answer_bytes=0)


def data_file_refusal(format: str, raw: bytes) -> str | None:
    """Why ``raw`` is refused as a ``format`` file (E189); ``None`` for one that is read."""
    try:
        with _child_read("ithax.model.data_files", READER_LIMITS):
            table = read_table(raw, format)
    except UnreadableData as unreadable:
        assert unreadable.code == "E189" and unreadable.message and unreadable.hint
        return unreadable.message
    _assert_is_a_table(table)
    return None


def _assert_is_a_table(table: Table) -> None:
    names = [column.name for column in table.columns]
    assert names and all(names) and len(set(names)) == len(names)
    assert 0 <= table.records <= MAX_RECORDS
    for column in table.columns:
        assert column.type in COLUMN_TYPES
        assert len(column.values) <= (table.records if column.type == "number" else 0)
        assert numpy.isfinite(column.values).all()
    assert len(table.preview) <= min(PREVIEW_RECORDS, table.records)
    assert all(len(row) == len(names) for row in table.preview)
    assert table.sheet is None if not table.sheets else table.sheet in table.sheets


def _data_file(format: str) -> Callable[[bytes], bool]:
    return lambda raw: data_file_refusal(format, raw) is None


def _childs_answer(raw: bytes) -> bool:
    try:
        _child_table(raw, "parquet")
    except UnreadableData as unreadable:
        assert unreadable.message and unreadable.hint
        return False
    return True


def _childs_answers() -> tuple[bytes, ...]:
    line = _answer_line(read_table(b"x\n1\n", "csv"))
    assert line is not None
    return (line + b"\x00" * 8,)


def _parquet() -> tuple[bytes, ...]:
    several = {
        "s": pa.array(["a", "bb", None, "ccc"] * 4),
        "n": pa.array([1.5, None, 3.0, 4.0] * 4),
        "d": pa.array(["x", "y", "x", "x"] * 4).dictionary_encode(),
        "t": pa.array([0, 1, None, 2] * 4, pa.timestamp("ms")),
    }
    return (
        hostile_files.parquet(pa.table({"x": [1, 2], "y": ["a", None]})),
        hostile_files.parquet(pa.table(several), 2, compression="none"),
    )


def _workbooks() -> tuple[bytes, ...]:
    kinds = (("minutes", "day", "open"), (1.5, datetime(2026, 12, 23), True), (None, "Mon", "=1"))
    return (
        hostile_files.workbook(("minutes",), (10,), (20,)),
        hostile_files.workbook(*kinds, C9="far"),
    )


def _units(raw: bytes) -> bool:
    try:
        parse_units(raw.decode("utf-8", "surrogateescape"))
    except ServiceError as error:
        return _refused(error, "E184")
    return True


# --- what another process sends ---------------------------------------------------------


def _report(raw: bytes) -> bool:
    """A message of a run's child process."""
    try:
        assert isinstance(decode(raw), Report)
    except UnreadableReport as unreadable:
        assert str(unreadable)
        return False
    return True


def _reports() -> tuple[bytes, ...]:
    issue = Issue("E196", "loop", "/components/1", "Items circle.", "Give a block a time.")
    candidate = Candidate(1, {"n": (2, "1")}, {"m": (None, "s")}, True)
    return (
        encode(Report("progress", 0.5, "half")),
        encode(Report("progress", 0.5, live=Replication("a", {"m": (1.5, "s")}, 2))),
        encode(Report("progress", 0.5, live=candidate)),
        encode(Report("issue", text="Traceback", step="run", issue=issue)),
    )


def _token_message(raw: bytes) -> bool:
    """The first message of a WebSocket, which holds the token."""
    closed: list[int] = []

    async def nothing() -> None: ...

    async def text() -> str:
        return raw.decode("utf-8", "surrogateescape")

    async def close(code: int, reason: str) -> None:
        closed.append(code)

    socket = SimpleNamespace(
        accept=nothing, receive_text=text, close=close, scope={"ithax.admit": lambda: None}
    )
    try:
        given = asyncio.run(authenticate_websocket(cast(Any, socket), TOKEN, 5.0))
    except WebSocketDisconnect:
        given = False
    assert given or closed == [1008]
    return given


def _services_answer(raw: bytes) -> bool:
    """The body of the service's answer to the MCP server."""
    client = SimpleNamespace(
        request_timeout_s=1.0,
        _opener=SimpleNamespace(open=lambda request, timeout: _Response(raw)),
    )
    info = ServiceInfo(8765, TOKEN, 1, "", "0.2.0", "0" * 40)
    try:
        ServiceClient._send(cast(Any, client), info, "GET", "/v1/system", None)
    except ServiceUnavailable as unavailable:
        assert str(unavailable)
        return False
    return True


class _Response(io.BytesIO):
    status = 200


def _services_word(raw: bytes) -> bool:
    """The body of the service's answer to the launcher: a page's code, or whether it stops."""
    info = ServiceInfo(8765, TOKEN, 1, "", "0.2.0", "0" * 40)
    answer = b"HTTP/1.1 200 OK\r\n\r\n" + raw
    with (
        tempfile.TemporaryDirectory() as folder,  # no ``service.json``: the service has gone
        mock.patch("ithax.service_protocol._exchange", lambda *_asked: answer),
        mock.patch("ithax.service_protocol.REQUESTS_WAIT_S", 0.0),
    ):
        code, why = page_code(info), replace_other_build(Path(folder), info)
    assert why is None or info.token not in why
    return code is not None


HOST_CORES = 4


def _hosts_check(raw: bytes) -> bool:
    """A remote host's answer to ``check``."""
    adapter = installed_adapters()["simpy"]
    found = _read_answer(0, raw)
    assert found.cores >= 1
    # The document has what is read.
    assert found.cores == HOST_CORES or raw not in _hosts_checks()
    return found.problem is None and found.lacks(adapter) is None


def _hosts_checks() -> tuple[bytes, ...]:
    import ithax
    from ithax.code_digest import code_sha256

    adapter = installed_adapters()["simpy"]
    answer = {
        "product_version": ithax.__version__,
        "code_sha256": code_sha256(),
        "engines": {adapter.name: adapter.version},
        "cores": HOST_CORES,
    }
    return (as_json(answer),)


#: A remote run's folder, as ``ithax.runs.host_folders`` writes it down.
HOSTS_FOLDER = "ithax-runs/20261224T101500-ABCDEF/1"


def _hosts_folder(raw: bytes) -> bool:
    """The record of a folder on a remote host: only a folder that this service named is ever
    taken from it, since what it names is removed there (#666)."""
    found = recorded_folder(raw, "20261224T101500-ABCDEF-1.json", "host")
    assert found is None or found.endswith("/20261224T101500-ABCDEF/1")
    assert found is None or not ({"\0", "\n"} & set(found) or found.startswith("-"))
    return found is not None


def _hosts_line(raw: bytes) -> bool:
    """A line a remote run writes, and the outcome its issue gives."""
    told: list[float] = []
    run = SimpleNamespace(
        _report_progress=lambda fraction, message, live: told.append(fraction),
        _adapter=SimpleNamespace(name="simpy"),
        _driver_failure=None,
        _cancel=SimpleNamespace(is_set=lambda: False),
        _target=SimpleNamespace(limits=None, host=RemoteHost("host")),
    )
    issue = RemoteRun._read_line(cast(Any, run), raw)
    outcome = RemoteRun._outcome(cast(Any, run), EXIT_ISSUE, issue, None, "")
    assert outcome is not None
    assert outcome[0] == issue if issue is not None else outcome[0].code == "E190"
    return bool(told) or issue is not None


HOSTS_LINES = (
    {"type": "progress", "fraction": 0.5, "message": "half"},
    {
        "type": "progress",
        "fraction": 0.5,
        "message": "half",
        "live": {"scenario": "a", "metrics": {"m": [1.5, "s"], "n": [None, "1"]}, "measures": 2},
    },
    {
        "type": "progress",
        "fraction": 0.5,
        "message": "half",
        "live": {
            "scenario": None,
            "candidate": 1,
            "values": {"n": [2, "1"]},
            "objectives": {"m": [None, "s"]},
            "feasible": True,
        },
    },
    {
        "type": "issue",
        "issue": {"code": "E409", "component": None, "path": "", "message": "m", "hint": "h"},
    },
)


def framed_run() -> bytes:
    """A framed archive of a run the helper would start: ``manifest.json`` and ``engine/``."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:", format=tarfile.PAX_FORMAT) as archive:
        for name, content in (("manifest.json", b"{}"), ("engine/input.json", b"[1, 2]")):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    data = buffer.getvalue()
    return str(len(data)).encode("ascii") + b"\n" + data


def _sent_run(scratch: Path, raw: bytes) -> bool:
    folder = scratch / "host" / "RUN" / "1"
    problem = remote_host._receive(io.BytesIO(raw), folder)
    if problem is None:
        assert remote_host.layout_problem(folder) is None
        return True
    assert isinstance(problem, str) and problem
    assert not folder.exists()  # a refused run leaves nothing
    return False


# --- files of the package ---------------------------------------------------------------

TEMPLATE = "coffee_shop"


def _template_file(name: str, *more: bytes) -> DocumentKind:
    """The template package's file ``name``, with the other files as they are; ``more`` are
    valid documents beside the package's own."""

    def reading(root: Path, raw: bytes) -> bool:
        folder = root / TEMPLATE
        folder.mkdir()
        for path in (ROOT / "templates" / TEMPLATE).iterdir():
            (folder / path.name).write_bytes(raw if path.name == name else path.read_bytes())
        result = load_package(folder)
        assert result.package is not None or result.issues
        return result.package is not None

    readers = {
        "template.json": ("ithax.templates.package:_Loader.json",),
        MODEL_FILE: ("ithax.templates.package:_Loader.model",),
    }
    return DocumentKind(
        _in_folder(reading),
        lambda: (_file("templates", TEMPLATE, name), *more),
        readers.get(name, ()),
        examples=30,
    )


def _key_measure(root: Path, raw: bytes) -> bool:
    """``template.json`` as a run's results read it (#595)."""
    (root / TEMPLATE).mkdir()
    (root / TEMPLATE / "template.json").write_bytes(raw)
    model = _file("templates", TEMPLATE, MODEL_FILE)
    (root / TEMPLATE / MODEL_FILE).write_bytes(model)
    ran = load_text(model).model
    assert ran is not None
    return key_measure(root, TEMPLATE, ran) is not None


def _template_with_a_new_parameter() -> bytes:
    """``template.json`` with an exercise that gives every field of a parameter."""
    template = json.loads(_file("templates", TEMPLATE, "template.json"))
    new = {"edit": "set_parameter", "id": "pause", "type": "quantity", "unit": "min"}
    bounds = {"value": "5 min", "min": "1 min", "max": "10 min"}
    template["exercise"]["edits"].append({**new, **bounds})
    return as_json(template)


def _licences(folder: Path, raw: bytes) -> bool:
    (folder / "licences.json").write_bytes(raw)
    found = licence_record(folder / "licences.json")
    assert isinstance(found, dict)
    return found != {}


# --- the list ---------------------------------------------------------------------------


def _always(*documents: object) -> Callable[[], tuple[bytes, ...]]:
    return lambda: tuple(as_json(document) for document in documents)


def _ran(name: str) -> Callable[[], tuple[bytes, ...]]:
    return lambda: (finished_run()[name],)


#: The most examples of a kind whose every read starts a process, about 0.3 s: with 400 each,
#: the three kinds and the corpus could take the nightly run past its 20 minutes on a slow
#: runner (review of PR #719; `docs/decisions/2026-12-04-nightly-example-ceiling.md`).
CHILD_READS = 100
_SERVICE = "ithax.service"
KINDS: dict[str, DocumentKind] = {
    "model text": DocumentKind(
        lambda raw: model_or_issue(load_text(raw)),
        _models,
        ("ithax.model.loading:load_text",),
        examples=100,
    ),
    "agent model": DocumentKind(
        lambda raw: model_or_issue(load_text(raw, engines=AGENT_ENGINES)), _always(AGENT)
    ),
    "routing model": DocumentKind(
        lambda raw: model_or_issue(load_text(raw, engines=ROUTING_ENGINES)),
        _always(ROUTING, ROUTING_TABLE),
    ),
    "indexed model": DocumentKind(
        lambda raw: model_or_issue(load_text(raw)), _always(INDEXED, VARIED_PLAN)
    ),
    "stored model": DocumentKind(
        _in_folder(_stored_model), _models, (f"{_SERVICE}.model_store:ModelStore._parse",)
    ),
    "model beside a run's": DocumentKind(
        _in_folder(_model_beside), _models, (f"{_SERVICE}.model_changed:_document",)
    ),
    "model asked about": DocumentKind(
        _asked_for_a_chain, _models, (f"{_SERVICE}.run_service:_is_chain",)
    ),
    "key measure": DocumentKind(
        _in_folder(_key_measure),
        lambda: (_file("templates", TEMPLATE, "template.json"),),
        ("ithax.templates.package:key_measure",),
        examples=100,
    ),
    "settings.json": DocumentKind(
        _in_folder(_settings),
        _always(SETTINGS),
        (
            f"{_SERVICE}.settings_store:_stored",
            f"{_SERVICE}.run_settings:read_run_settings",
            f"{_SERVICE}.finding_settings:read_finding_settings",
            f"{_SERVICE}.idle_settings:read_idle_settings",
            f"{_SERVICE}.hardware:active_tier",
        ),
    ),
    "settings body": DocumentKind(
        _in_folder(_settings_body),
        _always(SETTINGS),
        (f"{_SERVICE}.settings_store:_read_body",),
    ),
    "projects.json": DocumentKind(
        _in_folder(_projects),
        _always({PID: "/nowhere/project"}),
        (f"{_SERVICE}.projects_store:ProjectRegistry._load",),
    ),
    "project-notes.json": DocumentKind(
        _in_folder(_notes),
        _always({PID: {"opened": "2026-12-23", "template": "coffee_shop", "lesson_step": 2}}),
        (f"{_SERVICE}.projects_store:ProjectRegistry._read_notes",),
    ),
    "service.json": DocumentKind(
        _in_folder(_service_file),
        _always(
            {
                **{"port": 8765, "token": TOKEN, "pid": 1, "started": "2026-12-23"},
                **{"version": "0.2.0", "commit": "0" * 40},
            }
        ),
        ("ithax.service_protocol:read_service_file",),
    ),
    "project.json": DocumentKind(
        _in_folder(_project),
        _always(PROJECT),
        (f"{_SERVICE}.projects_store:_content", f"{_SERVICE}.projects_store:_is_ours"),
    ),
    "project's zip": DocumentKind(
        _in_folder(_projects_zip),
        _projects_zips,
        (f"{_SERVICE}.project_zip:packed",),
        packing=hostile_files.XLSX,  # a zip as well
    ),
    "manifest.json of a copy": DocumentKind(
        _in_folder(_copied_manifest),
        _always(
            {
                **MANIFEST,
                "chain": {"members": [{"run_id": COPIED_RUN}, {"run_id": "r-1"}]},
                "chain_inputs": [{"run_id": "r-1"}],
            }
        ),
        (f"{_SERVICE}.project_copy:_runs",),
    ),
    "commit record": DocumentKind(
        _in_folder(_commit_record),
        _always({"renames": [["new.tmp", MODEL_FILE]]}),
        (f"{_SERVICE}.commit:_renames",),
    ),
    "data index": DocumentKind(
        lambda raw: data_index_names(raw) != [],
        _always(DATA_INDEX),
        ("ithax.model.data:read_data_index",),
    ),
    "manifest.json": DocumentKind(
        _in_folder(_manifest), _always(MANIFEST), ("ithax.runs.manifest:read_run_manifest",)
    ),
    "summary.json": DocumentKind(
        _in_folder(_summary),
        _ran(SUMMARY_FILE),
        (f"{_SERVICE}.run_service:RunService._summary_file",),
        examples=30,
    ),
    "model that ran": DocumentKind(
        _in_folder(_model_that_ran),
        _ran(MODEL_FILE),
        (f"{_SERVICE}.run_service:RunService._run_model",),
    ),
    "model shown of a run": DocumentKind(
        _in_folder(_model_shown), _ran(MODEL_FILE), (f"{_SERVICE}.run_service:RunService.ran",)
    ),
    "member's summary.json": DocumentKind(
        _in_folder(_members_results), _ran(SUMMARY_FILE), ("ithax.runs.chain:ChainRun._keep",)
    ),
    "earlier run's summary.json": DocumentKind(
        _in_folder(_reused_results),
        lambda: (*_ran(SUMMARY_FILE)(), as_json({"status": "infeasible", "objective": None})),
        ("ithax.runs.chain:ChainRun._finished",),
    ),
    # Each read starts the bounded child process, as the data files' do.
    "run table": DocumentKind(
        _in_folder(lambda folder, raw: run_table_refusal(folder, raw) is None),
        _replications,
        (f"{_SERVICE}.run_table_child:write_table",),
        examples=20,
        at_most=CHILD_READS,
        packing=hostile_files.PARQUET,
    ),
    "table reader's answer": DocumentKind(
        _table_readers_answer,
        lambda: (b'{"bytes":2}\n[]',),
        (f"{_SERVICE}.run_table:_head",),
    ),
    "csv file": DocumentKind(
        _data_file("csv"),
        lambda: (b"x,y\n1,a\n2,b\n",),
        ("ithax.model.data_files:_read_csv",),
        examples=100,
    ),
    # Each read starts the bounded child process, about 0.3 s.
    "parquet file": DocumentKind(
        _data_file("parquet"),
        _parquet,
        ("ithax.model.data_files:read_parquet_here",),
        examples=20,
        at_most=CHILD_READS,
        packing=hostile_files.PARQUET,
    ),
    "xlsx file": DocumentKind(
        _data_file("xlsx"),
        _workbooks,
        ("ithax.model.data_files:_open_workbook", "ithax.model.data_files:_unpacked_size"),
        examples=20,
        at_most=CHILD_READS,
        packing=hostile_files.XLSX,
    ),
    "decoder's answer": DocumentKind(
        _childs_answer, _childs_answers, ("ithax.model.data_files:_child_table",)
    ),
    "units part": DocumentKind(
        _units, _always({"x": "min", "y": None}), (f"{_SERVICE}.data_store:parse_units",)
    ),
    "token message": DocumentKind(
        _token_message, _always({"token": TOKEN}), (f"{_SERVICE}.auth:authenticate_websocket",)
    ),
    "service's answer": DocumentKind(
        _services_answer, _always({"version": "0"}), ("ithax.mcp.client:ServiceClient._send",)
    ),
    "service's answer to the launcher": DocumentKind(
        _services_word,
        _always(
            {
                **{"code": "c", "stopping": True, "unfinished_runs": 0, "requests": 0},
                **{"window_open": False, "window_recent": False},
            }
        ),
        ("ithax.service_protocol:_ask",),
    ),
    "run's child's report": DocumentKind(_report, _reports, ("ithax.runs.reports:decode",)),
    "remote host's check": DocumentKind(
        _hosts_check, _hosts_checks, ("ithax.runs.remote:_read_answer",)
    ),
    "folder on a remote host": DocumentKind(
        _hosts_folder,
        _always({"destination": "host", "folder": HOSTS_FOLDER}),
        ("ithax.runs.host_folders:recorded_folder",),
    ),
    "remote run's line": DocumentKind(
        _hosts_line, _always(*HOSTS_LINES), ("ithax.runs.remote:RemoteRun._read_line",)
    ),
    "run sent to a host": DocumentKind(
        _in_folder(_sent_run), lambda: (framed_run(),), ("ithax.runs.remote_host:unpack",)
    ),
    "licences.json": DocumentKind(
        _in_folder(_licences),
        _always({"distributions": {}, "python": {}, "crates": []}),
        (f"{_SERVICE}.licences:licence_record",),
    ),
    "template.json": _template_file("template.json", _template_with_a_new_parameter()),
    "template's model.json": _template_file(MODEL_FILE),
    "expected.json": _template_file("expected.json"),
    "lesson.md": _template_file("lesson.md"),
}


#: The fields a reader asks for that no valid document of the kind has, each with its reason.
#: ``*`` stands for every field.
_FINDINGS = "read by the finding rules only, whose any exception is E185 (RunService.summary)"
_MODEL = {
    "*": "each block type has fields of its own; the schema refuses a value of another kind "
    "before the loader reads it, and test_loading_never_raises.py tries models"
}
MAY_LACK: dict[str, dict[str, str]] = {
    "summary.json": {
        "search": _FINDINGS,
        "searches": _FINDINGS,
        "scenarios.default.below_zero": _FINDINGS,
    },
    **dict.fromkeys(
        (
            "model text",
            "agent model",
            "routing model",
            "indexed model",
            "model that ran",
            "template's model.json",
        ),
        _MODEL,
    ),
}


def check(kind: str, content: bytes) -> bool:
    """Reads ``content`` as ``kind``; whether it was accepted. For a property with inputs of
    its own, so that every loader's answer is judged in one place."""
    return KINDS[kind].read(content)


_WORKER = (
    "a file this run's own steps wrote, read in the run's worker, which makes any exception a "
    "failed run (ithax.runs.run_child._run, ithax.runs.drive_child and ithax.runs.worker.main)"
)
_COLLECT = (
    "what an engine wrote. Every run reads it in a child process: a plain local run in its "
    "worker (ithax.runs.run_child._run), a search too, and a remote run in its driver "
    "(ithax.runs.drive_child). An exception there is E190, and so is a decoder that ends the child"
)
_REQUEST = "the parent's request line; the child's exit is the refusal"
#: The functions that do not take a document from outside, or whose caller takes any exception
#: as the refusal, by reason.
EXEMPT: dict[str, str] = {
    **dict.fromkeys(
        (
            "ithax.engines.agent.adapter:_input",
            "ithax.engines.nonlinear.adapter:ScipAdapter._solved",
            "ithax.engines.nonlinear.adapter:ScipAdapter._sound_plan",
            "ithax.engines.routing.adapter:PyvrpAdapter.run",
            "ithax.engines.stepped_adapter:SteppedAdapter.run",
        ),
        _WORKER,
    ),
    **dict.fromkeys(
        (
            "ithax.engines.nonlinear.adapter:ScipAdapter.read_plan",
            "ithax.engines.optimize.adapter:HighsAdapter.read_plan",
            "ithax.engines.optimize.scenarios:PlanAdapter._read",
            "ithax.engines.optimize.scenarios:PlanAdapter._scenario",
            "ithax.engines.routing.adapter:PyvrpAdapter.collect",
            "ithax.engines.run_tables:read_run_table",
            "ithax.engines.run_tables:RunTables.parts",
            "ithax.engines.stepped_adapter:SteppedAdapter.collect",
        ),
        _COLLECT,
    ),
    **dict.fromkeys(
        (
            "ithax.engines.nonlinear.adapter:_timed",
            "ithax.engines.optimize.scenarios:_scenarios",
            "ithax.engines.optimize.translate:read_input",
            "ithax.engines.process.translate:read_input",
            "ithax.engines.routing.translate:read_input",
            "ithax.engines.time_limit:read_time_limit",
        ),
        "the engine's input this product wrote; read by the adapter's run in the worker, whose "
        "exception is a failed run",
    ),
    "ithax.runs.worker:_engine_name": "main gives EXIT_USAGE for a manifest it cannot read",
    "ithax_scip_driver.__main__:main": "the input ScipAdapter.translate wrote; a driver "
    "that fails is a failed run",
    "ithax.calculators.bounded:calculate_in_child": "what this product's child wrote, from inputs "
    "read already; tests/properties/test_calculators_never_raise.py tries those",
    "ithax.calculators.child:main": _REQUEST,
    "ithax.model.data_child:main": _REQUEST,
    "ithax.service.run_table_child:main": _REQUEST,
    "ithax.model.domain:schema_with": "schema.json, shipped in the package",
    "ithax.runs.targets:LocalRun._place_partial": "what this run's worker has just written; "
    "whatever it raises is caught there, and the run keeps nothing",
    "ithax.runs.chain:ChainRun.__init__": "the chain file, already loaded as a model",
    "ithax.runs.manifest:read_manifest": "a manifest this process holds and writes",
    "ithax.runs.remote_host:pack": "writes an archive",
    "ithax.service.export:archive_project": "writes an archive",
    "ithax.runs.index:_connected": "a cache; RunIndex._use rebuilds one SQLite cannot read",
}
