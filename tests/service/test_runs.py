"""The run endpoints (spec 3 "Endpoints", "Service rules", "Progress events"; AKS-112):
``POST``/``GET /v1/projects/{pid}/runs``, ``GET /v1/runs/{rid}``, ``POST .../cancel``,
``GET .../events`` (WebSocket), ``GET .../summary`` and ``GET .../tables/{name}``, with the
run queue, the run limits, E191 recovery and the project ``run`` events.

Most runs use ``GatedAdapter`` (``run_adapters.py``), which waits for a ``GO`` file in its
workdir, so a test decides when each run ends; the search, the optimization model and the
coffee shop run through the product's own adapters. Every wait is on a condition with a
generous timeout, never on a fixed time.
"""

import concurrent.futures
import dataclasses
import faulthandler
import hashlib
import json
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from ithax.engines.adapter import EngineAdapter
from ithax.engines.optimize.adapter import HighsAdapter
from ithax.engines.process.adapter import ProcessAdapter
from ithax.engines.system_dynamics.adapter import PysdAdapter
from ithax.model import bounded_child
from ithax.model import issues as issues_module
from ithax.model.bounded_child import ChildrenEnded, allow_children, end_children
from ithax.runs.index import RunIndex
from ithax.runs.lock import LOCK_FILE, RunLock, take_lock
from ithax.runs.manifest import MANIFEST_FILE, read_manifest, write_manifest
from ithax.runs.targets import LocalTarget
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.errors import ServiceError
from ithax.service.hardware import SETTINGS_FILE, tier_workers
from ithax.service.projects_store import PROJECT_FILE
from ithax.service.run_table import BUSY, MAX_TABLE_ROWS, NO_TABLE
from ithax.service.state import ServiceState
from properties.documents import SYSTEM_DYNAMICS
from run_threads import refuse_run_threads
from service.run_adapters import GO_FILE, RUN_RECORD, WAITING, GatedAdapter
from service.service_support import AUTH, BASE_URL, TOKEN, WS_URL, assert_error

Json = dict[str, Any]

ROOT = Path(__file__).resolve().parents[2]
TIMEOUT_S = 120.0
FINAL = ("done", "failed", "cancelled")


def shop(engine: str = "gated") -> Json:
    """The coffee shop, short: 2 replications of 2 h."""
    model: Json = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
    model["experiments"][0].update(length="2 h", warmup="0 s", replications=2)
    model["run"]["engine"] = engine
    return model


def search_model() -> Json:
    """The machine-count benchmark, small: tills 1 or 2, 2 replications of 2 h."""
    model: Json = json.loads((ROOT / "benchmarks" / "machine_count" / "model.json").read_text())
    model["parameters"]["tills"]["max"] = 2
    model["experiments"][0].update(length="2 h", warmup="0 s", replications=2)
    model["experiments"][0]["search"].update(budget=2, replications=2)
    model["run"] = {"target": "local", "fidelity": "standard", "engine": "simpy"}
    return model


def product_mix() -> Json:
    model: Json = json.loads((ROOT / "benchmarks" / "product_mix" / "model.json").read_text())
    return model


@pytest.fixture
def run_config(config: ServiceConfig) -> ServiceConfig:
    adapters: dict[str, EngineAdapter] = {
        "gated": GatedAdapter(),
        "simpy": ProcessAdapter(),
        "highs": HighsAdapter(),
        "pysd": PysdAdapter(),
    }
    return dataclasses.replace(config, adapters=adapters, websocket_auth_timeout_s=1.0)


def write_settings(config: ServiceConfig, **settings: object) -> None:
    config.config_dir.mkdir(parents=True, exist_ok=True)
    (config.config_dir / SETTINGS_FILE).write_text(json.dumps(settings))


@pytest.fixture
def client(run_config: ServiceConfig) -> Iterator[TestClient]:
    with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as test_client:
        yield test_client


def state_of(client: TestClient) -> ServiceState:
    app = client.app
    assert isinstance(app, FastAPI)
    state = app.state.service
    assert isinstance(state, ServiceState)
    return state


def project(client: TestClient, model: Json | None = None, domain: str = "process") -> str:
    response = client.post("/v1/projects", json={"name": "Shop", "domain": domain})
    assert response.status_code == 200, response.text
    pid: str = response.json()["id"]
    if model is not None:
        put = client.put(f"/v1/projects/{pid}/model", content=json.dumps(model))
        assert put.status_code == 200, put.text
    return pid


@pytest.fixture
def stoppable(run_config: ServiceConfig) -> Iterator[tuple[TestClient, list[bool], list[float]]]:
    """A service that can be stopped, how often it was, and its lifetime's clock."""
    stopped: list[bool] = []
    now = [0.0]
    config = dataclasses.replace(
        run_config, on_idle=lambda: stopped.append(True), clock=lambda: now[0]
    )
    with TestClient(create_app(config), base_url=BASE_URL, headers=AUTH) as client:
        yield client, stopped, now


def asked_to_stop(client: TestClient, by: str = "script") -> dict[str, object]:
    """What the service is busy with when it is asked to stop; ``stopping`` when with nothing."""
    answer = client.post("/v1/system/stop", headers={"X-Client": by})
    assert answer.status_code == 200
    return {key: value for key, value in answer.json().items() if value}


def test_only_an_idle_service_is_stopped_for_another_build(
    stoppable: tuple[TestClient, list[bool], list[float]],
) -> None:
    """#815: a run or a window's stream keeps the service; else its stop is called."""
    client, stopped, _ = stoppable
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    assert asked_to_stop(client) == {"unfinished_runs": 1}
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, "cancelled")
    wait_until(lambda: state_of(client).lifetime.holds == 0)
    with client.websocket_connect(f"{WS_URL}/v1/projects/{pid}/events") as socket:
        socket.send_json({"token": TOKEN})
        socket.receive_json()
        assert asked_to_stop(client) == {"window_open": True}
    wait_until(lambda: state_of(client).lifetime.holds == 0)
    assert stopped == []
    assert asked_to_stop(client) == {"stopping": True}
    assert stopped == [True]


def test_a_run_that_is_being_started_keeps_the_service_and_none_starts_after_the_stop(
    stoppable: tuple[TestClient, list[bool], list[float]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #815: a run was accepted between the look and the stop, and ended E191."""
    client, stopped, _ = stoppable
    pid = project(client, shop())
    runs = state_of(client).runs
    submit, entered, go_on = runs.submit, threading.Event(), threading.Event()

    def slow(*args: Any) -> str:
        entered.set()
        assert go_on.wait(TIMEOUT_S)
        return submit(*args)

    monkeypatch.setattr(runs, "submit", slow)
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        starting = pool.submit(start, client, pid)
        try:
            assert entered.wait(TIMEOUT_S)
            assert asked_to_stop(client) == {"requests": 1}
        finally:
            go_on.set()
        rid = starting.result(TIMEOUT_S)
    wait_until(lambda: state_of(client).lifetime.holds == 1)
    assert asked_to_stop(client) == {"unfinished_runs": 1}
    client.post(f"/v1/runs/{rid}/cancel")
    wait_until(lambda: state_of(client).lifetime.holds == 0)

    assert asked_to_stop(client) == {"stopping": True}
    late = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert late.status_code == 503
    assert_error(late.json(), "E187")
    with client.websocket_connect(f"{WS_URL}/v1/projects/{pid}/events") as socket:
        socket.send_json({"token": TOKEN})
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert (closed.value.code, closed.value.reason) == (1001, "E187")
    assert asked_to_stop(client) == {"stopping": True}
    assert runs.unfinished(pid) == []
    assert stopped == [True, True]


def test_an_assistant_does_not_stop_a_service_whose_window_was_used_lately(
    stoppable: tuple[TestClient, list[bool], list[float]],
) -> None:
    """Review of #815: a window on Home or Settings holds no stream. The person who starts
    another build is not kept from it."""
    client, stopped, now = stoppable
    assert client.get("/v1/projects", headers={"X-Client": "ui"}).status_code == 200
    limit = state_of(client).lifetime.timeout_s
    now[0] += limit - 1
    client.get("/v1/projects", headers={"X-Client": "mcp"})
    assert asked_to_stop(client, by="mcp") == {"window_recent": True}
    assert stopped == []
    now[0] += 1
    assert asked_to_stop(client, by="mcp") == {"stopping": True}


def test_the_person_s_own_start_stops_a_service_whose_window_was_used_lately(
    stoppable: tuple[TestClient, list[bool], list[float]],
) -> None:
    client, stopped, _ = stoppable
    client.get("/v1/projects", headers={"X-Client": "ui"})
    assert asked_to_stop(client) == {"stopping": True}
    assert stopped == [True]


def test_a_page_that_is_refused_the_token_is_no_window(
    stoppable: tuple[TestClient, list[bool], list[float]],
) -> None:
    client, _, _ = stoppable
    client.post("/v1/page-codes/take", json={"code": "x"}, headers={"X-Client": "ui"})
    assert asked_to_stop(client, by="mcp") == {"stopping": True}


def test_a_service_that_nothing_stops_says_so(client: TestClient) -> None:
    assert client.post("/v1/system/stop").json()["stopping"] is False


def folder_of(client: TestClient, pid: str) -> Path:
    return state_of(client).projects.folder(pid)


def run_folder(client: TestClient, pid: str, rid: str) -> Path:
    return folder_of(client, pid) / "runs" / rid


def start(client: TestClient, pid: str, body: Json | None = None, **headers: str) -> str:
    response = client.post(
        f"/v1/projects/{pid}/runs",
        json={"experiment_id": "base"} if body is None else body,
        headers=headers,
    )
    assert response.status_code == 202, response.text
    body_out = response.json()
    assert set(body_out) == {"run_id"}
    rid: str = body_out["run_id"]
    return rid


def get_run(client: TestClient, rid: str) -> Json:
    response = client.get(f"/v1/runs/{rid}")
    assert response.status_code == 200, response.text
    run: Json = response.json()
    return run


def wait_until(condition: Callable[[], object], timeout_s: float = TIMEOUT_S) -> None:
    deadline = time.monotonic() + timeout_s
    while not condition():
        if time.monotonic() >= deadline:
            # Where each thread is: a run that never ends is waiting somewhere (#1148).
            faulthandler.dump_traceback(2, all_threads=True)
            pytest.fail("timed out")
        time.sleep(0.02)


def wait_state(client: TestClient, rid: str, *states: str) -> Json:
    found: Json = {}

    def reached() -> bool:
        found.update(get_run(client, rid))
        return found["state"] in states

    wait_until(reached)
    return found


def release(client: TestClient, pid: str, rid: str) -> None:
    (run_folder(client, pid, rid) / "engine" / GO_FILE).write_text("")


def waiting(client: TestClient, rid: str) -> Json:
    """Waits until the gated run is running and has reported its progress."""
    found: Json = {}

    def reported() -> bool:
        found.update(get_run(client, rid))
        return bool(found["state"] == "running" and found["message"] == WAITING)

    wait_until(reported)
    return found


def events_of(client: TestClient, rid: str) -> Any:
    socket = client.websocket_connect(f"{WS_URL}/v1/runs/{rid}/events")
    return socket


def read_until_closed(socket: Any) -> tuple[list[Json], int]:
    events: list[Json] = []
    while True:
        message = socket.receive()
        if message["type"] == "websocket.close":
            return events, message["code"]
        events.append(json.loads(message["text"]))


# --- POST /v1/projects/{pid}/runs --------------------------------------------------------


def test_a_run_is_accepted_with_202_and_reaches_done_with_a_full_run_folder(
    client: TestClient,
) -> None:
    pid = project(client, shop())
    rid = start(client, pid, None, **{"X-Client": "ui"})
    waiting(client, rid)
    release(client, pid, rid)
    run = wait_state(client, rid, *FINAL)
    assert run["state"] == "done"
    folder = run_folder(client, pid, rid)
    for name in ("model.json", "manifest.json", "summary.json", "log.txt", "engine"):
        assert (folder / name).exists(), name
    assert (folder / "tables" / "replications.parquet").is_file()
    assert not (folder / LOCK_FILE).exists()
    manifest = read_manifest(folder)
    assert manifest["client"] == "ui"
    assert manifest["project_id"] == pid
    assert manifest["target"] == "local"
    assert manifest["experiment_id"] == "base"
    record = json.loads((folder / "engine" / RUN_RECORD).read_text())
    hardware = state_of(client).hardware
    assert record["workers"] == tier_workers(state_of(client).tier, hardware.cores)
    model_bytes = (folder_of(client, pid) / "model.json").read_bytes()
    assert (folder / "model.json").read_bytes() == model_bytes


def test_a_run_without_x_client_records_script(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    assert read_manifest(run_folder(client, pid, rid))["client"] == "script"
    release(client, pid, rid)
    assert wait_state(client, rid, *FINAL)["state"] == "done"


@pytest.mark.parametrize(
    ("body", "path"),
    [
        ({}, "/experiment_id"),
        ({"experiment_id": "nope"}, "/experiment_id"),
        ({"experiment_id": 5}, "/experiment_id"),
        ({"experiment_id": "base", "extra": 1}, "/extra"),
        ({"experiment_id": "base", "target": ["local"]}, "/target"),
        ([1, 2], ""),
    ],
)
def test_a_bad_run_request_is_400_with_e184_and_creates_nothing(
    client: TestClient, body: object, path: str
) -> None:
    pid = project(client, shop())
    response = client.post(f"/v1/projects/{pid}/runs", json=body)
    assert response.status_code == 400, response.text
    assert_error(response.json(), "E184")
    assert [issue["path"] for issue in response.json()["issues"]] == [path]
    assert list((folder_of(client, pid) / "runs").iterdir()) == []


def test_a_request_body_that_is_not_json_is_400_with_e184(client: TestClient) -> None:
    pid = project(client, shop())
    response = client.post(
        f"/v1/projects/{pid}/runs", content=b"{nope", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 400
    assert_error(response.json(), "E184")


def test_an_optimization_model_runs_without_a_body_and_has_no_tables(
    client: TestClient,
) -> None:
    pid = project(client, product_mix(), domain="optimization")
    response = client.post(f"/v1/projects/{pid}/runs")
    assert response.status_code == 202, response.text
    rid = response.json()["run_id"]
    run = wait_state(client, rid, *FINAL)
    assert run["state"] == "done"
    assert run["experiment_id"] is None
    summary = client.get(f"/v1/runs/{rid}/summary").json()
    assert summary["summary"]["objective"] == 2200.0
    assert summary["summary"]["variables"] == {"chairs": 24.0, "tables": 14.0}  # #76
    # Spec 4 optimization_result for a mathematical optimization (AKS-117, AKS-135).
    [finding] = summary["findings"]
    assert finding["evidence"]["variables"] == {"chairs": 24.0, "tables": 14.0}
    assert finding["rule"] == "optimization_result"
    assert finding["text"] == (
        "The best plan reaches a goal of 2,200; no other plan within "
        "these limits does better, for the rules as entered. It sets chairs to 24 and "
        "tables to 14. 2 of 2 limits are fully used."
    )
    assert summary["issues"] == []
    for name in ("replications", "timeseries"):
        response = client.get(f"/v1/runs/{rid}/tables/{name}")
        assert response.status_code == 404
        assert_error(response.json(), "E185")
        assert response.json()["error"]["message"].endswith(
            NO_TABLE
        )  # not damaged (review of PR #678)


def test_the_summary_of_a_plan_without_its_values(client: TestClient) -> None:
    """What the Model screen's card asks for: the same fields, the lists of each decision and
    limit empty, and the text and the goal as they are (#1120)."""
    pid = project(client, product_mix(), domain="optimization")
    rid = client.post(f"/v1/projects/{pid}/runs").json()["run_id"]
    wait_state(client, rid, *FINAL)
    whole = client.get(f"/v1/runs/{rid}/summary").json()
    short = client.get(f"/v1/runs/{rid}/summary", params={"values": "false"}).json()
    evidence = whole["findings"][0]["evidence"]
    assert whole["summary"]["variables"] and whole["summary"]["constraints"]
    assert evidence["variables"] and evidence["tight"]
    whole["summary"].update(variables={}, constraints={})
    evidence.update(variables={}, tight=[])
    assert short == whole
    assert client.get(f"/v1/runs/{rid}/summary", params={"values": "x"}).status_code == 400


def test_the_summary_of_a_plan_s_scenarios_without_their_values(client: TestClient) -> None:
    model = {
        **product_mix(),
        "format_version": "0.23",
        "parameters": {"labour": {"type": "number", "value": 450}},
        "scenarios": [{"id": "more", "set": {"labour": 500}}],
    }
    model["constraints"][1]["rhs"] = {"$param": "labour"}
    pid = project(client, model, domain="optimization")
    rid = client.post(f"/v1/projects/{pid}/runs").json()["run_id"]
    wait_state(client, rid, *FINAL)
    whole = client.get(f"/v1/runs/{rid}/summary").json()
    short = client.get(f"/v1/runs/{rid}/summary", params={"values": "false"}).json()
    more = whole["summary"]["scenario_plans"]["more"]
    assert more["objective"] == pytest.approx(2400)
    assert "against 2,200 for the model as written" in whole["findings"][1]["text"]
    more.update(variables={}, constraints={})
    assert short["summary"]["scenario_plans"]["more"] == more
    assert short["findings"][1]["evidence"]["variables"] == {}


def test_the_summary_of_a_trade_off_without_its_values(client: TestClient) -> None:
    model: Json = json.loads((ROOT / "benchmarks" / "trade_off" / "model.json").read_text())
    pid = project(client, model, domain="optimization")
    rid = client.post(f"/v1/projects/{pid}/runs").json()["run_id"]
    wait_state(client, rid, *FINAL)
    whole = client.get(f"/v1/runs/{rid}/summary").json()["summary"]["trade_off"]
    query = {"values": "false"}
    short = client.get(f"/v1/runs/{rid}/summary", params=query).json()["summary"]["trade_off"]
    assert whole["front"][0]["variables"]
    whole["constraints"] = type(whole["constraints"])()
    for plan in whole["front"]:
        plan["variables"] = type(plan["variables"])()
    assert short == whole


def test_an_experiment_id_for_an_optimization_model_is_400(client: TestClient) -> None:
    pid = project(client, product_mix(), domain="optimization")
    response = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert response.status_code == 400
    assert_error(response.json(), "E184")
    assert response.json()["issues"][0]["path"] == "/experiment_id"


def test_a_model_with_errors_is_422_listing_the_issues_and_creates_nothing(
    client: TestClient,
) -> None:
    model = shop()
    model["components"][1]["params"]["service"]["mean"] = "-1 min"
    model["connections"].pop()
    pid = project(client, model)
    response = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert response.status_code == 422, response.text
    body = response.json()
    assert_error(body, body["issues"][0]["code"])
    errors = [issue for issue in body["issues"] if issue["severity"] == "error"]
    assert body["error"]["code"] == errors[0]["code"]
    assert len(errors) >= 2
    assert list((folder_of(client, pid) / "runs").iterdir()) == []


def test_a_target_in_the_request_overrides_the_files(client: TestClient) -> None:
    model = shop()
    model["run"]["target"] = "cluster"
    pid = project(client, model)
    refused = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert refused.status_code == 422
    assert_error(refused.json(), "E172")
    assert refused.json()["issues"][0]["path"] == "/run/target"
    rid = start(client, pid, {"experiment_id": "base", "target": "local"})
    waiting(client, rid)
    assert read_manifest(run_folder(client, pid, rid))["target"] == "local"
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)


@pytest.mark.parametrize("target", ["remote", "cluster", "moon"])
def test_an_unavailable_target_in_the_request_is_422_with_e172(
    client: TestClient, target: str
) -> None:
    pid = project(client, shop())
    response = client.post(
        f"/v1/projects/{pid}/runs", json={"experiment_id": "base", "target": target}
    )
    assert response.status_code == 422
    assert_error(response.json(), "E172")
    issue = response.json()["issues"][0]
    assert issue["path"] == "/target"
    assert target in issue["message"]
    assert list((folder_of(client, pid) / "runs").iterdir()) == []


def test_runs_of_an_unknown_project_are_404(client: TestClient) -> None:
    for response in (
        client.post("/v1/projects/nope/runs", json={"experiment_id": "base"}),
        client.get("/v1/projects/nope/runs"),
    ):
        assert response.status_code == 404
        assert_error(response.json(), "E185")


def test_runs_of_a_project_that_cannot_be_read_are_400_with_e186(client: TestClient) -> None:
    pid = project(client, shop())
    (folder_of(client, pid) / PROJECT_FILE).write_text("{")
    for response in (
        client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"}),
        client.get(f"/v1/projects/{pid}/runs"),
    ):
        assert response.status_code == 400
        assert_error(response.json(), "E186")


def test_a_model_json_that_cannot_be_used_is_400_with_e186(client: TestClient) -> None:
    pid = project(client, shop())
    (folder_of(client, pid) / "model.json").write_text("{")
    response = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert response.status_code == 400
    assert_error(response.json(), "E186")


# --- GET /v1/projects/{pid}/runs and GET /v1/runs/{rid} ---------------------------------


def test_the_runs_of_a_project_are_listed_in_the_order_accepted(client: TestClient) -> None:
    pid = project(client, shop())
    other = project(client, shop())
    first = start(client, pid)
    second = start(client, pid)
    start(client, other)
    runs = client.get(f"/v1/projects/{pid}/runs").json()
    assert [run["run_id"] for run in runs] == [first, second]
    for run in runs:
        assert set(run) == {
            "run_id",
            "project_id",
            "experiment_id",
            "engine",
            "target",
            "host",
            "state",
            "fraction",
            "message",
            "created",
            "started",
            "ended",
            "replicating",
            "partial",
            "size",
            "error",
            "chain",
            "time_limit_s",
            "note",
        }
        assert run["project_id"] == pid and run["chain"] is None
        assert run["engine"] == {"name": "gated", "version": "1.0.0"}
        assert run["size"] == {"scenarios": 1, "replications": 2, "search": False}
    assert runs[1]["state"] == "queued"
    assert runs[1]["fraction"] == 0
    assert runs[1]["message"] == ""


def test_a_run_shows_its_state_progress_and_timings(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    run = waiting(client, rid)
    assert run["fraction"] == 0.5
    assert run["started"] is not None
    assert run["ended"] is None
    assert run["error"] is None
    release(client, pid, rid)
    done = wait_state(client, rid, *FINAL)
    assert done["fraction"] == 1.0
    assert done["ended"] is not None


@pytest.mark.parametrize("rid", ["nope", "20261107T120000-AAAAAA", "20261107t120000-aaaaaa"])
def test_an_unknown_run_is_404_on_every_run_route(client: TestClient, rid: str) -> None:
    project(client, shop())
    for response in (
        client.get(f"/v1/runs/{rid}"),
        client.post(f"/v1/runs/{rid}/cancel"),
        client.get(f"/v1/runs/{rid}/summary"),
        client.get(f"/v1/runs/{rid}/tables/replications"),
    ):
        assert response.status_code == 404, response.text
        assert_error(response.json(), "E185")


def test_a_run_folder_of_an_unregistered_project_is_not_found(
    client: TestClient, tmp_path: Path
) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)
    # The project moves to another folder: its old folder's runs are no longer found.
    copy = tmp_path / "moved"
    copy.mkdir()
    (copy / PROJECT_FILE).write_text((folder_of(client, pid) / PROJECT_FILE).read_text())
    (copy / "model.json").write_text((folder_of(client, pid) / "model.json").read_text())
    (folder_of(client, pid) / PROJECT_FILE).unlink()
    opened = client.post("/v1/projects/open", json={"path": str(copy)})
    assert opened.status_code == 200, opened.text
    response = client.get(f"/v1/runs/{rid}")
    assert response.status_code == 404
    assert_error(response.json(), "E185")


def test_a_run_whose_manifest_cannot_be_read_is_404_and_not_listed(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)
    (run_folder(client, pid, rid) / MANIFEST_FILE).write_text("[]")
    response = client.get(f"/v1/runs/{rid}")
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    assert client.get(f"/v1/projects/{pid}/runs").json() == []


def test_a_lost_index_is_rebuilt_from_the_run_folders(client: TestClient) -> None:
    pid = project(client, shop())
    first = start(client, pid)
    second = start(client, pid)
    for rid in (second, first):
        client.post(f"/v1/runs/{rid}/cancel")
        wait_state(client, rid, *FINAL)
    index = folder_of(client, pid) / "index.sqlite"
    assert index.is_file()
    index.write_bytes(b"not a database at all, not even close" * 100)
    assert [run["run_id"] for run in client.get(f"/v1/projects/{pid}/runs").json()] == [
        first,
        second,
    ]
    index.unlink()
    assert get_run(client, second)["state"] == "cancelled"


# --- POST /v1/runs/{rid}/cancel ----------------------------------------------------------


def test_cancelling_a_queued_run_ends_it_at_once(client: TestClient) -> None:
    pid = project(client, shop())
    first = start(client, pid)
    second = start(client, pid)
    waiting(client, first)
    response = client.post(f"/v1/runs/{second}/cancel")
    assert response.status_code == 200
    assert response.json()["state"] == "cancelled"
    assert response.json()["run_id"] == second
    client.post(f"/v1/runs/{first}/cancel")
    assert wait_state(client, first, *FINAL)["state"] == "cancelled"
    assert read_manifest(run_folder(client, pid, second))["started"] is None


def test_cancelling_a_running_run_is_accepted_and_ends_it_cancelled(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    response = client.post(f"/v1/runs/{rid}/cancel")
    assert response.status_code == 200
    assert response.json()["state"] in ("running", "cancelled")
    again = client.post(f"/v1/runs/{rid}/cancel")
    assert again.status_code in (200, 409)
    run = wait_state(client, rid, *FINAL)
    assert run["state"] == "cancelled"
    assert not (run_folder(client, pid, rid) / "summary.json").exists()


def test_cancelling_a_run_that_has_ended_is_409_with_e188(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    release(client, pid, rid)
    wait_state(client, rid, *FINAL)
    response = client.post(f"/v1/runs/{rid}/cancel")
    assert response.status_code == 409
    assert_error(response.json(), "E188")
    assert get_run(client, rid)["state"] == "done"


# --- GET .../summary and GET .../tables/{name} ------------------------------------------


@pytest.fixture
def done_run(client: TestClient) -> str:
    """A run that is done: the run endpoints show ``done`` only once it has left the live
    feed (CI on PR #36), which the fixture also checks."""
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    release(client, pid, rid)
    assert wait_state(client, rid, *FINAL)["state"] == "done"
    wait_until(lambda: state_of(client).runs.feed.snapshot(rid) is None)
    return rid


@pytest.fixture
def slow_final(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Widens the gap between the manifest saying ``done`` and the run leaving the live
    feed, as a slow runner does (CI on PR #36)."""
    feed = state_of(client).runs.feed
    original = feed.state

    def state(run_id: str, new: str) -> None:
        if new in FINAL:
            time.sleep(1.0)  # sleep: a delay injected into the step under test
        original(run_id, new)

    monkeypatch.setattr(feed, "state", state)


def test_a_note_is_kept_with_a_run_that_has_ended(client: TestClient, done_run: str) -> None:
    """The run's results stay as they were (#1144)."""
    before = get_run(client, done_run)
    summary = client.get(f"/v1/runs/{done_run}/summary").json()
    assert before["note"] is None
    note = {"note": "  Two tills: the queue is gone.\nNext: three. "}
    kept = client.patch(f"/v1/runs/{done_run}", json=note)
    assert kept.status_code == 200, kept.text
    said = {**before, "note": "Two tills: the queue is gone.\nNext: three."}
    assert kept.json() == get_run(client, done_run) == said
    assert client.get(f"/v1/projects/{before['project_id']}/runs").json() == [said]
    assert client.get(f"/v1/runs/{done_run}/summary").json() == summary
    for none in (" ", None):
        client.patch(f"/v1/runs/{done_run}", json=note)
        assert client.patch(f"/v1/runs/{done_run}", json={"note": none}).json() == before
    assert "note" not in read_manifest(run_folder(client, before["project_id"], done_run))


def test_a_note_that_cannot_be_kept_is_refused(
    client: TestClient, done_run: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    for body in ({}, {"note": 3}, {"note": "x" * 2001}, {"note": "\ud800"}, {"state": "queued"}):
        refused = client.patch(f"/v1/runs/{done_run}", content=json.dumps(body))
        assert (refused.status_code, refused.json()["error"]["code"]) == (400, "E184"), body

    def full(*_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("ithax.service.run_ends.write_manifest", full)
    refused = client.patch(f"/v1/runs/{done_run}", json={"note": "x"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (400, "E186")
    assert "No space left on device" in refused.json()["error"]["message"]


def test_a_run_that_goes_on_takes_no_note(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    refused = client.patch(f"/v1/runs/{rid}", json={"note": "x"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "E188")
    release(client, pid, rid)
    wait_state(client, rid, *FINAL)


@pytest.mark.usefixtures("slow_final")
def test_done_run_is_not_live_even_when_the_run_leaves_the_feed_slowly(
    client: TestClient, done_run: str
) -> None:
    assert state_of(client).runs.feed.snapshot(done_run) is None
    with events_of(client, done_run) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        events, code = read_until_closed(socket)
    assert events == [
        {"type": "state", "state": "done"},
        {"type": "progress", "fraction": 1.0, "message": ""},
    ]
    assert code == 1000


def test_a_stream_opened_while_a_run_is_finishing_sends_done_exactly_once(
    client: TestClient, slow_unlock: None
) -> None:
    """Opened while the manifest is final but the run is not yet published (its lock is
    still being removed): the stream starts from the live ``running`` and ends with
    ``done`` once."""
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    release(client, pid, rid)
    folder = run_folder(client, pid, rid)
    wait_until(lambda: read_manifest(folder)["state"] == "done")
    with events_of(client, rid) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        events, code = read_until_closed(socket)
    assert code == 1000
    states = [event for event in events if event["type"] == "state"]
    assert states[-1] == {"type": "state", "state": "done"}
    assert states.count({"type": "state", "state": "done"}) == 1
    assert not (folder / LOCK_FILE).exists()


def test_the_summary_is_summary_json_with_its_findings_and_issues(
    client: TestClient, done_run: str
) -> None:
    """The gated run has one replication of one metric, so its answer is all there is to say
    (AKS-135; the runs with more findings are in test_summary_findings.py)."""
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"summary", "findings", "issues", "model_changed", "made_by"}
    assert [item["rule"] for item in body["findings"]] == ["answer"]
    assert body["issues"] == []
    assert body["made_by"]["this_build"] is True
    assert body["summary"]["experiment"] == "base"
    assert body["summary"]["scenarios"]["default"]["metrics"]["till.wait.mean"]["n"] == 1


def test_a_deterministic_run_has_no_repeat_runs(client: TestClient) -> None:
    pid = project(client, SYSTEM_DYNAMICS, "system_dynamics")
    assert wait_state(client, start(client, pid), *FINAL)["size"] == {
        "scenarios": 1,
        "replications": None,
        "search": False,
    }


def test_the_summary_says_when_the_model_has_changed_since(client: TestClient) -> None:
    pid = project(client, search_model())
    rid = start(client, pid)
    assert wait_state(client, rid, *FINAL)["size"] == {
        "scenarios": 1,
        "replications": 2,
        "search": True,
    }
    assert client.get(f"/v1/runs/{rid}/summary").json()["model_changed"] is False
    model = search_model()
    model["parameters"]["tills"]["max"] = 3
    assert client.put(f"/v1/projects/{pid}/model", json=model).status_code == 200
    assert client.get(f"/v1/runs/{rid}/summary").json()["model_changed"] is True


def test_a_table_as_json_is_one_object_per_row_with_nan_as_null(
    client: TestClient, done_run: str
) -> None:
    for query in ("", "?format=json"):
        response = client.get(f"/v1/runs/{done_run}/tables/replications{query}")
        assert response.status_code == 200
        assert response.json() == [
            {
                "scenario": "default",
                "replication": 0,
                "metric": "till.wait.mean",
                "value": 12.5,
                "unit": "s",
            },
            {
                "scenario": "default",
                "replication": 1,
                "metric": "till.wait.mean",
                "value": None,
                "unit": "s",
            },
        ]
    timeseries = client.get(f"/v1/runs/{done_run}/tables/timeseries").json()
    assert timeseries[0]["time_s"] == 0.0


def test_a_table_as_csv_has_a_header_and_an_empty_field_for_nan(
    client: TestClient, done_run: str
) -> None:
    response = client.get(f"/v1/runs/{done_run}/tables/replications?format=csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.text.splitlines() == [
        "scenario,replication,metric,value,unit",
        "default,0,till.wait.mean,12.5,s",
        "default,1,till.wait.mean,,s",
    ]


@pytest.mark.parametrize("value", ["xml", "JSON", ""])
def test_another_table_format_is_400_with_e184(
    client: TestClient, done_run: str, value: str
) -> None:
    response = client.get(f"/v1/runs/{done_run}/tables/replications?format={value}")
    assert response.status_code == 400
    assert_error(response.json(), "E184")


def test_a_part_of_a_table_is_what_the_query_names(client: TestClient, done_run: str) -> None:
    """#606: filters, points and a page, in both forms."""
    url = f"/v1/runs/{done_run}/tables"
    second = client.get(f"{url}/replications?replication=1").json()
    assert [row["replication"] for row in second] == [1]
    assert client.get(f"{url}/replications?offset=1&limit=1").json() == second
    text = client.get(f"{url}/replications?format=csv&offset=1&limit=1").text
    assert text.splitlines()[1:] == ["default,1,till.wait.mean,,s"]
    whole = client.get(f"{url}/timeseries").json()
    named = {"scenario": whole[0]["scenario"], "metric": whole[0]["metric"], "points": 1}
    [last] = client.get(f"{url}/timeseries", params={**named, "replication": 0}).json()
    assert last == [row for row in whole if row["metric"] == named["metric"]][-1]


@pytest.mark.parametrize(
    "query",
    [
        "offset=-1",
        "offset=x",
        "offset=",
        "limit=0",
        "limit=2000001",
        "limit=1.0",
        "points=0",
        "points=10001",
        "replication=%C2%B2",
        "offset=99999999999999999",
    ],
)
def test_a_part_that_cannot_be_read_is_400_with_e184(
    client: TestClient, done_run: str, query: str
) -> None:
    response = client.get(f"/v1/runs/{done_run}/tables/timeseries?{query}")
    assert response.status_code == 400
    assert_error(response.json(), "E184")
    assert query.split("=")[0] in response.json()["error"]["message"]


def test_points_do_not_go_with_a_table_of_single_values(client: TestClient, done_run: str) -> None:
    response = client.get(f"/v1/runs/{done_run}/tables/replications?points=5&limit=x")
    assert response.status_code == 400
    assert_error(response.json(), "E184")
    assert len(response.json()["issues"]) == 2


@pytest.mark.parametrize(("kind", "confidence"), [("plain", 0.9), ("search", 0.95)])
def test_convergence_ends_at_the_summary(client: TestClient, kind: str, confidence: float) -> None:
    """#269, #548: the last row of each metric is the summary's own estimate, exactly, at the
    run's confidence and for a search, whose confirmation numbers its replications on."""
    model = search_model() if kind == "search" else shop("simpy")
    model["experiments"][0].update(replications=5, confidence=confidence)
    rid = start(client, project(client, model))
    assert wait_state(client, rid, *FINAL)["state"] == "done"
    summary = client.get(f"/v1/runs/{rid}/summary").json()["summary"]
    url = f"/v1/runs/{rid}/tables/convergence"
    rows = client.get(url).json()
    metrics = {
        (scenario, metric): found
        for scenario, results in summary["scenarios"].items()
        for metric, found in results["metrics"].items()
    }
    last = {(row["scenario"], row["metric"]): row for row in rows if row["replications"] == 5}
    assert list(last) == list(metrics)
    for key, row in last.items():
        assert {name: row[name] for name in ("mean", "half_width", "unit", "n")} == metrics[key]
    assert len(rows) == 4 * len(metrics)
    (scenario, metric), *_ = metrics
    one = client.get(url, params={"scenario": scenario, "metric": metric, "points": 2}).json()
    assert one == [rows[0], last[scenario, metric]]


def test_convergence_is_asked_for_as_the_other_tables(client: TestClient, done_run: str) -> None:
    """The gated engine's second value is undefined, so there is an average of one."""
    url = f"/v1/runs/{done_run}/tables/convergence"
    [row] = client.get(url).json()
    assert (row["replications"], row["n"], row["mean"]) == (2, 1, 12.5)
    assert row["half_width"] is None
    text = client.get(f"{url}?format=csv").text
    assert text.splitlines()[1:] == ["default,till.wait.mean,2,1,12.5,,s"]
    response = client.get(f"{url}?replication=1")
    assert response.status_code == 400
    assert_error(response.json(), "E184")


@pytest.mark.parametrize("confidence", [0, 1, "0.95", True])
def test_convergence_without_a_confidence_level_is_404(
    client: TestClient, done_run: str, confidence: object
) -> None:
    pid = client.get(f"/v1/runs/{done_run}").json()["project_id"]
    path = run_folder(client, pid, done_run) / "summary.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "confidence": confidence}))
    response = client.get(f"/v1/runs/{done_run}/tables/convergence")
    assert response.status_code == 404
    assert_error(response.json(), "E185")


@pytest.mark.parametrize("name", ["summary", "Replications", "...", "replications.parquet"])
def test_another_table_name_is_404(client: TestClient, done_run: str, name: str) -> None:
    response = client.get(f"/v1/runs/{done_run}/tables/{name}")
    assert response.status_code == 404
    assert_error(response.json(), "E185")


def test_a_table_the_service_s_stop_keeps_from_being_read_is_not_called_unreadable(
    client: TestClient, done_run: str
) -> None:
    """#638: ``ChildrenEnded`` says nothing of the table, so it is no 404 with E185."""
    try:
        assert end_children(0.0)
        with pytest.raises(ChildrenEnded):
            client.get(f"/v1/runs/{done_run}/tables/replications")
    finally:
        allow_children()
    assert client.get(f"/v1/runs/{done_run}/tables/replications").status_code == 200


def test_a_table_whose_turn_to_be_read_does_not_come_is_404(
    client: TestClient, done_run: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#655: nothing was read, so nothing is said of the table's file."""
    with monkeypatch.context() as patched:
        patched.setattr(bounded_child._allowed, "most", 0)
        patched.setattr(bounded_child, "TURN_WAIT_S", 0.0)
        response = client.get(f"/v1/runs/{done_run}/tables/replications")
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    assert BUSY in response.json()["error"]["message"]
    assert client.get(f"/v1/runs/{done_run}/tables/replications").status_code == 200


def test_a_table_file_that_cannot_be_read_is_404(client: TestClient, done_run: str) -> None:
    pid = get_run(client, done_run)["project_id"]
    (run_folder(client, pid, done_run) / "tables" / "timeseries.parquet").write_text("x")
    response = client.get(f"/v1/runs/{done_run}/tables/timeseries")
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    (run_folder(client, pid, done_run) / "summary.json").write_text("{")
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 404
    assert_error(response.json(), "E185")


def test_the_summary_and_tables_of_a_run_not_done_are_409_with_e188(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    for response in (
        client.get(f"/v1/runs/{rid}/summary"),
        client.get(f"/v1/runs/{rid}/tables/replications"),
        client.get(f"/v1/runs/{rid}/tables/replications?format=csv"),
        client.get(f"/v1/runs/{rid}/tables/convergence"),
    ):
        assert response.status_code == 409
        assert_error(response.json(), "E188")
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)


# --- The run queue and the run limits ---------------------------------------------------


def test_a_second_run_waits_in_queued_until_the_first_ends(client: TestClient) -> None:
    pid = project(client, shop())
    first = start(client, pid)
    second = start(client, pid)
    waiting(client, first)
    assert get_run(client, second)["state"] == "queued"
    release(client, pid, first)
    wait_state(client, first, *FINAL)
    waiting(client, second)
    release(client, pid, second)
    assert wait_state(client, second, *FINAL)["state"] == "done"


def test_concurrent_requests_start_in_the_order_they_were_accepted(client: TestClient) -> None:
    pids = [project(client, shop()) for _ in range(2)]
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        rids = list(pool.map(lambda n: start(client, pids[n % 2]), range(6)))
    # One run at a time: each starts only after the one before it has ended, and the order
    # in which they start is the order of acceptance, which the lists and the manifests'
    # "created" times show.
    started: list[str] = []
    for _ in rids:
        wait_until(lambda: any(get_run(client, rid)["state"] == "running" for rid in rids))
        running = [rid for rid in rids if get_run(client, rid)["state"] == "running"]
        assert len(running) == 1
        current = running[0]
        started.append(current)
        waiting(client, current)
        release(client, get_run(client, current)["project_id"], current)
        wait_state(client, current, *FINAL)
    assert sorted(started) == sorted(rids)
    created = [get_run(client, rid)["created"] for rid in started]
    assert created == sorted(created)
    for pid in pids:
        listed = [run["run_id"] for run in client.get(f"/v1/projects/{pid}/runs").json()]
        assert listed == [rid for rid in started if rid in listed]
        assert len(listed) == 3


def locate(client: TestClient, rid: str) -> Path:
    run = get_run(client, rid)
    return run_folder(client, run["project_id"], rid)


def test_max_concurrent_runs_from_the_settings_lets_two_run_at_once(
    run_config: ServiceConfig,
) -> None:
    write_settings(run_config, max_concurrent_runs=2)
    with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as client:
        pid = project(client, shop())
        rids = [start(client, pid) for _ in range(3)]
        waiting(client, rids[0])
        waiting(client, rids[1])
        assert get_run(client, rids[2])["state"] == "queued"
        for rid in rids:
            client.post(f"/v1/runs/{rid}/cancel")
            wait_state(client, rid, *FINAL)


@pytest.mark.parametrize("chain", [False, True], ids=["run", "chain"])
def test_a_run_whose_thread_cannot_start_fails_and_the_next_one_runs(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, chain: bool
) -> None:
    """#729: it stayed ``queued`` and kept its place, and stopping the service raised."""
    refuse_run_threads(monkeypatch, 1)
    pid = project(client, two_cafes() if chain else shop())
    refused = start(client, pid, {} if chain else None)
    run = get_run(client, refused)
    assert (run["state"], run["error"]["code"], run["started"]) == ("failed", "E190", None)
    assert "could not start" in run["error"]["message"]
    state = state_of(client)
    assert state.runs.queue.running == 0
    assert not state.runs._active
    after = start(client, project(client, shop()))
    waiting(client, after)
    release(client, get_run(client, after)["project_id"], after)
    assert wait_state(client, after, *FINAL)["state"] == "done"


def test_a_run_over_its_time_limit_fails_with_e192(run_config: ServiceConfig) -> None:
    write_settings(run_config, run_time_limit_s=0.5)
    with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as client:
        pid = project(client, shop())
        rid = start(client, pid)
        run = wait_state(client, rid, *FINAL)
        assert run["state"] == "failed"
        assert run["error"]["code"] == "E192"
        assert "0.5 s" in run["error"]["message"]


def test_a_run_shows_the_time_limit_in_force_while_it_is_live(run_config: ServiceConfig) -> None:
    """#799: the limit is read when the service starts, so one saved since is not the run's."""
    write_settings(run_config, run_time_limit_s=90)
    with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as client:
        pid = project(client, shop())
        rid = start(client, pid)
        waiting(client, rid)
        saved = client.put("/v1/settings", json={"run_time_limit_s": 5})
        assert saved.json()["settings"]["run_time_limit_s"] == 5
        assert get_run(client, rid)["time_limit_s"] == 90
        assert client.get(f"/v1/projects/{pid}/runs").json()[0]["time_limit_s"] == 90
        release(client, pid, rid)
        # An ended run may be one of an earlier start of the service, with another limit.
        assert wait_state(client, rid, *FINAL)["time_limit_s"] is None


def test_a_run_holds_the_service_until_it_ends(client: TestClient) -> None:
    lifetime = state_of(client).lifetime
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    assert lifetime.holds >= 1
    release(client, pid, rid)
    wait_state(client, rid, *FINAL)
    wait_until(lambda: lifetime.holds == 0)


# --- Progress events --------------------------------------------------------------------


def test_events_mid_run_start_with_state_and_progress_then_follow_to_done(
    client: TestClient,
) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    with events_of(client, rid) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        assert socket.receive_json() == {"type": "state", "state": "running"}
        first = socket.receive_json()
        assert first.pop("age_s") >= 0
        assert first == {"type": "progress", "fraction": 0.5, "message": WAITING}
        release(client, pid, rid)
        events, code = read_until_closed(socket)
    assert code == 1000
    assert events[-1] == {"type": "state", "state": "done"}
    assert [event for event in events if event["type"] == "state"] == [events[-1]]
    assert {"type": "progress", "fraction": 0.9, "message": "Finishing"} in events


def test_events_after_done_send_the_final_state_and_progress_and_close(
    client: TestClient, done_run: str
) -> None:
    with events_of(client, done_run) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        events, code = read_until_closed(socket)
    assert events == [
        {"type": "state", "state": "done"},
        {"type": "progress", "fraction": 1.0, "message": ""},
    ]
    assert code == 1000


def test_events_of_a_queued_run_follow_it_through_cancel(client: TestClient) -> None:
    pid = project(client, shop())
    first = start(client, pid)
    second = start(client, pid)
    with events_of(client, second) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        assert socket.receive_json() == {"type": "state", "state": "queued"}
        progress = socket.receive_json()
        assert progress.pop("age_s") >= 0
        assert progress == {"type": "progress", "fraction": 0.0, "message": ""}
        client.post(f"/v1/runs/{second}/cancel")
        events, code = read_until_closed(socket)
    assert events == [{"type": "state", "state": "cancelled"}]
    assert code == 1000
    client.post(f"/v1/runs/{first}/cancel")
    wait_state(client, first, *FINAL)


def test_events_of_an_unknown_run_close_with_1008_and_e185(client: TestClient) -> None:
    with events_of(client, "20261107T120000-AAAAAA") as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == 1008
    assert closed.value.reason == "E185"


def test_events_without_the_token_close_with_1008_and_e182(
    client: TestClient, done_run: str
) -> None:
    with events_of(client, done_run) as socket:
        socket.send_text(json.dumps({"token": "wrong"}))
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == 1008
    assert closed.value.reason == "E182"


def test_a_watcher_that_leaves_does_not_stop_the_run(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    with events_of(client, rid) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        socket.receive_json()
    release(client, pid, rid)
    assert wait_state(client, rid, *FINAL)["state"] == "done"


def test_project_events_carry_every_run_state_change(client: TestClient) -> None:
    pid = project(client, shop())
    with client.websocket_connect(f"{WS_URL}/v1/projects/{pid}/events") as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        assert socket.receive_json()["type"] == "model"
        rid = start(client, pid)
        waiting(client, rid)
        release(client, pid, rid)
        seen = [socket.receive_json() for _ in range(3)]
    assert seen == [
        {"type": "run", "run_id": rid, "state": "queued"},
        {"type": "run", "run_id": rid, "state": "running"},
        {"type": "run", "run_id": rid, "state": "done"},
    ]


# --- Search and optimization runs -------------------------------------------------------


def test_a_run_s_numbers_so_far_reach_the_stream_and_the_last_are_the_summary_s(
    client: TestClient,
) -> None:
    pid = project(client, shop("simpy"))
    rid = start(client, pid)
    with events_of(client, rid) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        events, _code = read_until_closed(socket)
    numbers = [event for event in events if event["type"] == "metrics"]
    summary = client.get(f"/v1/runs/{rid}/summary").json()["summary"]
    metrics = summary["scenarios"]["default"]["metrics"]
    sent = numbers[-1]["values"]
    assert sent and sent == {name: metrics[name] for name in sent}
    assert numbers[-1]["finished"] == numbers[-1]["planned"] == summary["replications"]


def test_a_search_runs_through_the_api_and_its_progress_messages_reach_the_stream(
    client: TestClient,
) -> None:
    pid = project(client, search_model())
    rid = start(client, pid)
    with events_of(client, rid) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        events, code = read_until_closed(socket)
    assert code == 1000
    assert events[-1] == {"type": "state", "state": "done"}
    messages = [event["message"] for event in events if event["type"] == "progress"]
    assert any(message.startswith("Search, candidate ") for message in messages)
    assert any(message.startswith("Confirmation, candidate ") for message in messages)
    # Each candidate once, in order, and no numbers of the replications inside one (#116).
    assert [event["candidate"] for event in events if event["type"] == "candidate"] == [0, 1]
    assert not [event for event in events if event["type"] == "metrics"]
    fractions = [event["fraction"] for event in events if event["type"] == "progress"]
    assert fractions == sorted(fractions)
    summary = client.get(f"/v1/runs/{rid}/summary").json()["summary"]
    assert "search" in summary
    assert "optimizer" in read_manifest(run_folder(client, pid, rid))


@pytest.mark.parametrize(
    ("op", "value", "words"),
    [
        (">=", 10**400, "at least a number too large"),
        ("<=", -(10**400), "at most a number too far"),
    ],
)
def test_a_limit_too_large_for_a_float_runs_and_opens(
    client: TestClient, op: str, value: int, words: str
) -> None:
    """#1102: the search raised, and then its results did not open."""
    model = search_model()
    model["constraints"] = [{"id": "far", "metric": "till.utilization", "op": op, "value": value}]
    pid = project(client, model)
    rid = start(client, pid)
    wait_state(client, rid, "done")
    response = client.get(f"/v1/runs/{rid}/summary")
    assert response.status_code == 200
    assert words in response.text


# --- Recovery, shutdown -----------------------------------------------------------------


def orphan(folder: Path, rid: str, state: str) -> Path:
    """A run folder whose manifest says ``state`` and whose process is gone."""
    run = folder / "runs" / rid
    (run / "engine").mkdir(parents=True)
    manifest = {
        "run_id": rid,
        "project_id": None,
        "experiment_id": "base",
        "scenario_ids": ["default"],
        "state": state,
        "created": "2026-11-07T10:00:00.000Z",
        "started": None,
        "ended": None,
        "target": "local",
        "host": "h",
        "client": "script",
        "engine": {"name": "gated", "version": "1"},
        "generator": {"name": "PCG64DXSM", "numpy_version": "2"},
        "product_version": "0",
        "format_version": "0.1",
        "seed": 1,
        "fraction": 0.25,
        "data_files": [],
    }
    write_manifest(run, manifest)
    (run / LOCK_FILE).write_text("")
    return run


def test_orphaned_runs_are_failed_with_e191_when_the_service_starts(
    run_config: ServiceConfig,
) -> None:
    with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as client:
        pid = project(client, shop())
        folder = folder_of(client, pid)
    running = orphan(folder, "20261107T100000-AAAAAA", "running")
    queued = orphan(folder, "20261107T100001-BBBBBB", "queued")
    broken = folder / "runs" / "20261107T100002-CCCCCC"
    broken.mkdir()
    (broken / MANIFEST_FILE).write_text("{")
    held = orphan(folder, "20261107T100003-DDDDDD", "running")
    lock = take_lock(held / LOCK_FILE)
    try:
        with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as client:
            # The service recovers beside the requests, and a use of the project waits for it.
            assert client.get(f"/v1/projects/{pid}/runs").status_code == 200
            for run in (running, queued):
                manifest = read_manifest(run)
                assert manifest["state"] == "failed"
                assert manifest["error"]["code"] == "E191"
                assert not (run / LOCK_FILE).exists()
            assert read_manifest(held)["state"] == "running"
            assert (broken / MANIFEST_FILE).read_text() == "{"
            listed = [run["run_id"] for run in client.get(f"/v1/projects/{pid}/runs").json()]
            assert listed == [running.name, queued.name, held.name]
            assert get_run(client, running.name)["error"]["code"] == "E191"
    finally:
        lock.release()


def test_a_project_opened_later_is_recovered_when_first_used(
    client: TestClient, tmp_path: Path
) -> None:
    folder = tmp_path / "elsewhere"
    pid = project(client, shop())
    source = folder_of(client, pid)
    folder.mkdir()
    for name in (PROJECT_FILE, "model.json"):
        (folder / name).write_text((source / name).read_text())
    (source / PROJECT_FILE).unlink()
    run = orphan(folder, "20261107T100000-AAAAAA", "running")
    assert client.post("/v1/projects/open", json={"path": str(folder)}).status_code == 200
    assert get_run(client, run.name)["state"] == "failed"
    assert read_manifest(run)["error"]["code"] == "E191"


def test_a_service_that_stops_marks_its_unfinished_runs_failed_with_e191(
    run_config: ServiceConfig,
) -> None:
    with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as client:
        pid = project(client, shop())
        first = start(client, pid)
        second = start(client, pid)
        waiting(client, first)
        folder = folder_of(client, pid)
    for rid in (first, second):
        manifest = read_manifest(folder / "runs" / rid)
        assert manifest["state"] == "failed", rid
        assert manifest["error"]["code"] == "E191"
        assert not (folder / "runs" / rid / LOCK_FILE).exists()


def test_a_service_that_stops_marks_its_unfinished_chains_failed_with_e191(
    run_config: ServiceConfig,
) -> None:
    """Review of #519: the service stops a chain as it stops a run, its running member too;
    a chain still queued ends without running a member."""
    chain = two_cafes()
    for member in chain["models"]:
        member["model"]["run"]["engine"] = "gated"
    with TestClient(create_app(run_config), base_url=BASE_URL, headers=AUTH) as client:
        pid = project(client, chain)
        first = start(client, pid, {})
        second = start(client, pid, {})
        wait_until(lambda: get_run(client, first)["chain"]["members"][0]["run_id"] is not None)
        member = get_run(client, first)["chain"]["members"][0]["run_id"]
        wait_state(client, member, "running")
        folder = folder_of(client, pid)
    for rid in (first, second, member):
        manifest = read_manifest(folder / "runs" / rid)
        assert (manifest["state"], manifest["error"]["code"]) == ("failed", "E191"), rid
        assert not (folder / "runs" / rid / LOCK_FILE).exists()
    assert read_manifest(folder / "runs" / second)["chain"]["members"][0]["run_id"] is None


# --- Edges ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [None, b"{", b'{"format_version": "1.0"}', b'{"mean": NaN}', b"[]"],
    ids=["missing", "not-json", "fails-the-schema", "nan", "not-an-object"],
)
def test_a_run_model_the_findings_cannot_read_is_404_not_500(
    client: TestClient, done_run: str, content: bytes | None
) -> None:
    """The rules read the run folder's model.json (AKS-135); one changed outside the product
    so that it cannot be read or loaded is E185, as for summary.json."""
    pid = get_run(client, done_run)["project_id"]
    model_file = run_folder(client, pid, done_run) / "model.json"
    if content is None:
        model_file.unlink()
    else:
        model_file.write_bytes(content)
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 404, response.text
    assert_error(response.json(), "E185")
    assert "model.json" in response.json()["error"]["message"]


def test_a_run_model_with_a_key_written_twice_is_404(client: TestClient, done_run: str) -> None:
    """Review of PR #688: the findings were made from the last value of each key."""
    pid = get_run(client, done_run)["project_id"]
    model_file = run_folder(client, pid, done_run) / "model.json"
    text = model_file.read_text("utf-8")
    assert client.get(f"/v1/runs/{done_run}/summary").status_code == 200
    model_file.write_text(text.replace("{", '{"parameters": {}, "components": [],', 1), "utf-8")
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 404, response.text
    assert_error(response.json(), "E185")
    assert "model.json" in response.json()["error"]["message"]


def test_a_run_model_with_a_meaning_error_is_404_not_500(client: TestClient, done_run: str) -> None:
    pid = get_run(client, done_run)["project_id"]
    model = shop()
    model["connections"].append({"from": "till.out", "to": "nowhere.in"})  # E130
    (run_folder(client, pid, done_run) / "model.json").write_text(json.dumps(model))
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 404, response.text
    assert_error(response.json(), "E185")


def test_the_limit_of_a_model_s_issues_does_not_refuse_the_model_that_ran(
    client: TestClient, done_run: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of PR #723: the expected E162 of a data reference was taken out by its code, which
    the limit replaces, so the summary of a run of a valid model was 404. An error still is."""
    pid = get_run(client, done_run)["project_id"]
    model_file = run_folder(client, pid, done_run) / "model.json"
    model = shop()
    model["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "times.csv", "column": "minutes"},
    }
    monkeypatch.setattr(issues_module, "MAX_ISSUE_TEXT", 10)
    model_file.write_text(json.dumps(model))
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 200, response.text
    model["connections"].append({"from": "till.out", "to": "nowhere.in"})  # E130
    model_file.write_text(json.dumps(model))
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 404, response.text


def test_a_refused_run_counts_the_errors_that_are_not_listed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = shop()
    model["components"][1]["params"].update(one=1, two=2, three=3)  # E122 each
    pid = project(client, model)

    def refusal() -> str:
        response = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
        assert response.status_code == 422, response.text
        return str(response.json()["error"]["message"])

    assert refusal() == "The model has 3 errors, so it cannot run; each is listed in 'issues'."
    monkeypatch.setattr(issues_module, "MAX_ISSUE_TEXT", 10)
    assert refusal() == (
        "The model has 3 errors, so it cannot run; not all are listed in 'issues'."
    )


@pytest.mark.parametrize(
    "summary",
    [{}, {"warnings": [], "scenarios": {"default": {}}, "differences": []}, {"warnings": 3}, []],
    ids=["empty", "no-metrics", "warnings-not-a-list", "not-an-object"],
)
def test_a_summary_the_rules_cannot_read_is_404_not_500(
    client: TestClient, done_run: str, summary: object
) -> None:
    """A summary.json changed outside the product into JSON that is not a run's summary is
    E185, as one the strict reader refuses (AKS-135)."""
    pid = get_run(client, done_run)["project_id"]
    (run_folder(client, pid, done_run) / "summary.json").write_text(json.dumps(summary))
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 404, response.text
    assert_error(response.json(), "E185")
    assert "summary.json" in response.json()["error"]["message"]


def test_a_summary_holding_nan_is_404_not_500(client: TestClient, done_run: str) -> None:
    pid = get_run(client, done_run)["project_id"]
    (run_folder(client, pid, done_run) / "summary.json").write_text('{"mean": NaN}')
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 404
    assert_error(response.json(), "E185")


def test_text_that_is_not_valid_unicode_in_a_run_request_is_400(client: TestClient) -> None:
    pid = project(client, shop())
    for field in ("experiment_id", "target"):
        body = '{"' + field + '": "\\ud800"}'
        response = client.post(
            f"/v1/projects/{pid}/runs",
            content=body.encode(),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 400, response.text
        assert_error(response.json(), "E184")
        assert response.json()["issues"][0]["path"] == f"/{field}"
    assert list((folder_of(client, pid) / "runs").iterdir()) == []


def test_a_project_that_cannot_be_read_does_not_hide_other_projects_runs(
    client: TestClient,
) -> None:
    broken = project(client, shop())
    pid = project(client, shop())
    rid = start(client, pid)
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)
    (folder_of(client, broken) / PROJECT_FILE).unlink()
    assert get_run(client, rid)["state"] == "cancelled"


def test_events_close_with_1008_when_the_run_vanishes_after_it_was_found(
    client: TestClient, done_run: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = state_of(client).runs

    def vanished(rid: str) -> Json:
        raise ServiceError(404, "E185", "gone")

    monkeypatch.setattr(runs, "run", vanished)
    with events_of(client, done_run) as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == 1008
    assert closed.value.reason == "E185"


def test_a_stop_that_cannot_wait_for_its_runs_says_so(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    state_of(client).runs.stop(timeout_s=0)
    assert "still ending" in caplog.text
    run = wait_state(client, rid, *FINAL)
    assert run["state"] == "failed"
    assert run["error"]["code"] == "E191"


def test_a_run_folder_the_index_lacks_is_found_and_added(client: TestClient) -> None:
    pid = project(client, shop())
    rid = start(client, pid)
    client.post(f"/v1/runs/{rid}/cancel")
    wait_state(client, rid, *FINAL)
    index = folder_of(client, pid) / "index.sqlite"
    with sqlite3.connect(index) as connection:
        connection.execute("DELETE FROM runs")
    connection.close()
    # As for a run folder this service has not used, whose project it does not remember.
    client.app.state.service.runs._where.clear()  # type: ignore[attr-defined]
    assert get_run(client, rid)["state"] == "cancelled"
    assert [run["run_id"] for run in client.get(f"/v1/projects/{pid}/runs").json()] == [rid]


def test_a_table_of_another_layout_or_past_a_limit_is_404_and_the_run_stays_done(
    client: TestClient, done_run: str
) -> None:
    """Spec 1 "Run folder and results": a refused table leaves the run as it is (#563)."""
    pid = get_run(client, done_run)["project_id"]
    path = run_folder(client, pid, done_run) / "tables" / "timeseries.parquet"
    pq.write_table(pa.table({"when": pa.array([0], pa.timestamp("s")), "unit": ["s"]}), path)
    response = client.get(f"/v1/runs/{done_run}/tables/timeseries")
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    replications = path.with_name("replications.parquet")
    columns = pq.read_table(replications).slice(0, 1).to_pydict()
    zeros = pa.array(numpy.zeros(MAX_TABLE_ROWS + 1, numpy.int32))
    long = {name: pa.DictionaryArray.from_arrays(zeros, cell) for name, cell in columns.items()}
    long["replication"] = zeros
    long["value"] = zeros.cast(pa.float64())
    pq.write_table(pa.table(long), replications)
    response = client.get(f"/v1/runs/{done_run}/tables/replications")
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    assert f"{MAX_TABLE_ROWS + 1:,} rows" in response.json()["error"]["message"]
    # A part of it, though, is read (#606).
    response = client.get(f"/v1/runs/{done_run}/tables/replications?offset={MAX_TABLE_ROWS}")
    assert response.status_code == 200 and len(response.json()) == 1
    assert get_run(client, done_run)["state"] == "done"
    assert client.get(f"/v1/runs/{done_run}/summary").status_code == 200


#: Values json.loads takes but no response may carry (review of PR #36).
POISONED = ["1e999", "-1e999", "NaN", "-Infinity", '"\\ud800"']


@pytest.mark.parametrize("value", POISONED)
def test_a_manifest_that_cannot_be_written_back_is_404_everywhere_not_500(
    client: TestClient, done_run: str, value: str
) -> None:
    pid = get_run(client, done_run)["project_id"]
    path = run_folder(client, pid, done_run) / MANIFEST_FILE
    manifest = json.loads(path.read_text())
    path.write_text(json.dumps(manifest).replace('"fraction": 1.0', f'"fraction": {value}'))
    assert f'"fraction": {value}' in path.read_text()
    for response in (
        client.get(f"/v1/runs/{done_run}"),
        client.post(f"/v1/runs/{done_run}/cancel"),
        client.get(f"/v1/runs/{done_run}/summary"),
        client.get(f"/v1/runs/{done_run}/tables/replications"),
        client.get(f"/v1/runs/{done_run}/tables/replications?format=csv"),
    ):
        assert response.status_code == 404, response.text
        assert_error(response.json(), "E185")
    listed = client.get(f"/v1/projects/{pid}/runs")
    assert listed.status_code == 200
    assert listed.json() == []


@pytest.mark.parametrize("value", POISONED)
def test_a_summary_that_cannot_be_written_back_is_404_not_500(
    client: TestClient, done_run: str, value: str
) -> None:
    pid = get_run(client, done_run)["project_id"]
    (run_folder(client, pid, done_run) / "summary.json").write_text(f'{{"mean": {value}}}')
    response = client.get(f"/v1/runs/{done_run}/summary")
    assert response.status_code == 404, response.text
    assert_error(response.json(), "E185")
    assert client.get(f"/v1/runs/{done_run}").status_code == 200


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("fraction", 10**400),
        ("fraction", -1),
        ("fraction", 1.5),
        ("fraction", True),
        ("fraction", "1"),
        ("fraction", None),
        ("seed", 10**400),
        ("seed", -1),
        ("seed", 2**63),
        ("seed", 1.5),
        ("seed", True),
        ("seed", "1"),
        ("started", 5),
        ("ended", 10**400),
        ("experiment_id", 7),
        ("project_id", 7),
    ],
)
def test_a_manifest_field_of_another_kind_or_out_of_range_is_404(
    client: TestClient, done_run: str, key: str, value: object
) -> None:
    """Review of PR #36: every number read from disk is typed and bounded."""
    pid = get_run(client, done_run)["project_id"]
    path = run_folder(client, pid, done_run) / MANIFEST_FILE
    manifest = json.loads(path.read_text())
    manifest[key] = value
    path.write_text(json.dumps(manifest))
    for response in (
        client.get(f"/v1/runs/{done_run}"),
        client.get(f"/v1/runs/{done_run}/summary"),
        client.get(f"/v1/runs/{done_run}/tables/replications"),
    ):
        assert response.status_code == 404, response.text
        assert_error(response.json(), "E185")
    assert client.get(f"/v1/projects/{pid}/runs").json() == []


# --- The finishing order (CI on PR #36) -------------------------------------------------


@pytest.fixture
def slow_unlock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Widens the gap between the manifest turning final and ``worker.lock`` going away."""
    original = RunLock.release

    def release(self: RunLock, *, remove: bool = False) -> None:
        if remove:
            time.sleep(1.0)  # sleep: a delay injected into the step under test
        original(self, remove=remove)

    monkeypatch.setattr(RunLock, "release", release)


@pytest.mark.usefixtures("slow_unlock")
@pytest.mark.parametrize("ending", ["done", "cancelled"])
def test_a_final_state_is_visible_only_once_the_run_has_finished(
    client: TestClient, ending: str
) -> None:
    """Whoever sees the final state (the run endpoints, the run's events, the project's
    events) finds the run folder final: no ``worker.lock``, its queue place free and the
    run gone from the live feed."""
    pid = project(client, shop())
    with client.websocket_connect(f"{WS_URL}/v1/projects/{pid}/events") as project_socket:
        project_socket.send_text(json.dumps({"token": TOKEN}))
        project_socket.receive_json()
        rid = start(client, pid)
        waiting(client, rid)
        with events_of(client, rid) as socket:
            socket.send_text(json.dumps({"token": TOKEN}))
            if ending == "done":
                release(client, pid, rid)
            else:
                client.post(f"/v1/runs/{rid}/cancel")
            run = wait_state(client, rid, *FINAL)
            folder = run_folder(client, pid, rid)
            assert run["state"] == ending
            assert not (folder / LOCK_FILE).exists()
            assert state_of(client).runs.feed.snapshot(rid) is None
            assert state_of(client).runs.queue.running == 0
            events, _code = read_until_closed(socket)
        assert events[-1] == {"type": "state", "state": ending}
        assert not (folder / LOCK_FILE).exists()
        seen = [project_socket.receive_json() for _ in range(3)]
    assert seen[-1] == {"type": "run", "run_id": rid, "state": ending}
    assert not (folder / LOCK_FILE).exists()


@pytest.mark.usefixtures("slow_unlock")
def test_a_finishing_run_is_shown_as_it_was_until_it_has_finished(client: TestClient) -> None:
    """In the gap the manifest is final but the run endpoints still show ``running``, with
    no end time or error, and the summary is not yet readable."""
    pid = project(client, shop())
    rid = start(client, pid)
    waiting(client, rid)
    release(client, pid, rid)
    folder = run_folder(client, pid, rid)
    wait_until(lambda: read_manifest(folder)["state"] == "done")
    if (folder / LOCK_FILE).exists():  # inside the 1 s gap
        run = get_run(client, rid)
        assert run["state"] == "running"
        assert run["ended"] is None
        assert run["error"] is None
        assert client.get(f"/v1/runs/{rid}/summary").status_code == 409
    assert wait_state(client, rid, *FINAL)["state"] == "done"


def test_the_finishing_hooks_ignore_runs_they_do_not_know(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """Defensive paths: a run this service does not drive, and a job that returned
    without a final state (logged)."""
    runs = state_of(client).runs
    pid = project(client, shop())
    local = LocalTarget(folder_of(client, pid) / "runs", adapters=runs.adapters)
    run = local.create(json.dumps(shop()).encode(), "base")
    runs._on_state(run, "running")
    runs._publish_final(run.run_id, "done")
    runs._finished(run)
    assert "returned without reaching a final state" in caplog.text
    run.cancel()


# --- removing a project with a live run (review of PR #200, #97) ------------------------------


def test_a_project_with_a_queued_or_running_run_is_not_removed(client: TestClient) -> None:
    """Taking a project off the list while a run is queued or running would leave the run
    going with its status and cancel at 404: 409 with E188 instead, and once the run has
    ended the project can be removed."""
    pid = project(client, shop())
    first = start(client, pid)
    second = start(client, pid)
    waiting(client, first)
    refused = client.post(f"/v1/projects/{pid}/remove")
    assert refused.status_code == 409
    body = refused.json()
    assert body["error"]["code"] == "E188"
    assert first in body["error"]["message"] or second in body["error"]["message"]
    assert [item["id"] for item in client.get("/v1/projects").json()] == [pid]
    assert client.get(f"/v1/runs/{first}").status_code == 200
    for rid in (second, first):
        client.post(f"/v1/runs/{rid}/cancel")
        wait_state(client, rid, *FINAL)
    assert client.post(f"/v1/projects/{pid}/remove").status_code == 200
    assert client.get("/v1/projects").json() == []


def two_cafes() -> Json:
    chain: Json = json.loads(
        (ROOT / "tests" / "compat" / "models" / "0.18" / "chain_of_two_cafes.json").read_text(
            "utf-8"
        )
    )
    for member in chain["models"]:  # this service has two process engines
        member["model"]["run"] = {**member["model"].get("run", {}), "engine": "simpy"}
        member["model"]["experiments"][0].update(length="2 h", warmup="0 s", replications=2)
    return chain


@pytest.mark.parametrize("key", ["experiment_id", "target"])
def test_a_chain_run_naming_an_experiment_or_a_target_is_400_and_creates_nothing(
    client: TestClient, key: str
) -> None:
    """A chain runs each member's own experiment on the member's own run target (#444)."""
    pid = project(client, two_cafes())
    refused = client.post(f"/v1/projects/{pid}/runs", json={key: "base"})
    assert refused.status_code == 400, refused.text
    assert_error(refused.json(), "E184")
    assert refused.json()["issues"][0]["path"] == f"/{key}"
    assert list((folder_of(client, pid) / "runs").iterdir()) == []


def test_a_chain_runs_through_the_service_and_lists_its_members(client: TestClient) -> None:
    """Review of PR #495 found a chain reached the engine choice and failed (500); a chain
    now runs (#444), its members listed after it as ordinary runs, each reaching the
    project's events."""
    pid = project(client, two_cafes())
    rid = start(client, pid, {})
    ended = wait_state(client, rid, *FINAL)
    assert ended["state"] == "done", ended
    assert ended["engine"]["name"] == "chain" and ended["experiment_id"] is None
    members = ended["chain"]["members"]
    assert [item["id"] for item in members] == ["first", "second"]
    listed = [run["run_id"] for run in client.get(f"/v1/projects/{pid}/runs").json()]
    assert listed == [rid, *(item["run_id"] for item in members)]
    for item in members:
        member = get_run(client, item["run_id"])
        assert (member["state"], member["chain"]) == ("done", None)
    assert state_of(client).runs.unfinished(pid) == []


def test_the_summary_of_a_member_too_large_once_indented_is_served(client: TestClient) -> None:
    """Second review of PR #657: a chain under the limit, one of whose members is over it
    indented, runs, and no file the product wrote is refused as too large."""
    chain = two_cafes()
    chain["models"][0]["model"]["components"][0]["ui"] = {"points": [0] * 700_000}
    pid = project(client, two_cafes())
    raw = json.dumps(chain, separators=(",", ":"))
    (folder_of(client, pid) / "model.json").write_text(raw, encoding="utf-8")
    assert client.post(f"/v1/projects/{pid}/validate").json()["issues"] == []
    ended = wait_state(client, start(client, pid, {}), *FINAL)
    assert ended["state"] == "done", ended
    for item in ended["chain"]["members"]:
        summary = client.get(f"/v1/runs/{item['run_id']}/summary")
        assert summary.status_code == 200, summary.text


# --- a chain run in the service (review of #525) -------------------------------------------


def gated_chain(second: Json | None = None) -> Json:
    """Two cafes, the first on ``GatedAdapter`` so a test decides when it ends; the second
    as given, else gated too. No link: the gated engine reports no metric to pass."""
    chain = two_cafes()
    chain["links"] = []
    chain["models"][0]["model"]["run"]["engine"] = "gated"
    chain["models"][1]["model"] = second or {
        **chain["models"][1]["model"],
        "run": {**chain["models"][1]["model"]["run"], "engine": "gated"},
    }
    # Not the first's bytes, so the second is run, not reused from the first.
    chain["models"][1]["model"]["meta"] = {"name": "The second cafe"}
    return chain


def member_ids(client: TestClient, rid: str) -> list[str | None]:
    return [item["run_id"] for item in get_run(client, rid)["chain"]["members"]]


def test_a_running_chain_shows_its_progress_through_its_members(client: TestClient) -> None:
    pid = project(client, gated_chain())
    rid = start(client, pid, {})
    wait_until(lambda: member_ids(client, rid)[0] is not None)
    first = member_ids(client, rid)[0]
    assert first is not None
    wait_state(client, first, "running")
    shown = get_run(client, rid)
    assert (shown["fraction"], shown["message"]) == (0.0, "Running member 'first' (1 of 2)")
    # The limit is each member's, not the chain's (#799).
    assert shown["time_limit_s"] is None
    assert get_run(client, first)["time_limit_s"] == 600
    release(client, pid, first)
    wait_until(lambda: member_ids(client, rid)[1] is not None)
    second = member_ids(client, rid)[1]
    assert second is not None
    wait_state(client, second, "running")
    shown = get_run(client, rid)
    assert (shown["fraction"], shown["message"]) == (0.5, "Running member 'second' (2 of 2)")
    release(client, pid, second)
    assert wait_state(client, rid, *FINAL)["state"] == "done"


def test_a_data_import_during_a_chain_reaches_its_later_member(client: TestClient) -> None:
    """Each member reads the project's data in the project's hold when it is made, as a run
    does: an import between members no longer fails the later one with E162."""
    second = two_cafes()["models"][1]["model"]
    second["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "times.csv", "column": "minutes"},
    }
    pid = project(client)
    old = b"minutes\n1.0\n1.5\n2.0\n"
    new = b"minutes\n0.5\n0.75\n1.0\n"
    for raw in (old,):
        imported = client.post(
            f"/v1/projects/{pid}/data",
            files={"file": ("times.csv", raw, "text/csv")},
            data={"units": json.dumps({"minutes": "min"})},
        )
        assert imported.status_code == 200, imported.text
    put = client.put(f"/v1/projects/{pid}/model", content=json.dumps(gated_chain(second)))
    assert put.status_code == 200, put.text
    rid = start(client, pid, {})
    wait_until(lambda: member_ids(client, rid)[0] is not None)
    first = member_ids(client, rid)[0]
    assert first is not None
    wait_state(client, first, "running")
    again = client.post(
        f"/v1/projects/{pid}/data",
        files={"file": ("times.csv", new, "text/csv")},
        data={"units": json.dumps({"minutes": "min"})},
    )
    assert again.status_code == 200, again.text
    release(client, pid, first)
    ended = wait_state(client, rid, *FINAL)
    assert ended["state"] == "done", ended["error"]
    later = member_ids(client, rid)[1]
    assert later is not None
    [record] = read_manifest(run_folder(client, pid, later))["data_files"]
    assert record["sha256"] == hashlib.sha256(new).hexdigest()


def test_a_chain_member_is_cancelled_through_its_chain(client: TestClient) -> None:
    pid = project(client, gated_chain())
    rid = start(client, pid, {})
    wait_until(lambda: member_ids(client, rid)[0] is not None)
    first = member_ids(client, rid)[0]
    assert first is not None
    refused = client.post(f"/v1/runs/{first}/cancel")
    assert refused.status_code == 409, refused.text
    assert_error(refused.json(), "E188")
    assert f"member of the chain run '{rid}'" in refused.json()["error"]["message"]
    assert client.post(f"/v1/runs/{rid}/cancel").status_code == 200
    assert wait_state(client, rid, *FINAL)["state"] == "cancelled"
    assert wait_state(client, first, *FINAL)["state"] == "cancelled"


def test_a_chain_s_members_reach_the_project_s_run_events(client: TestClient) -> None:
    pid = project(client, two_cafes())
    with client.websocket_connect(f"{WS_URL}/v1/projects/{pid}/events") as socket:
        socket.send_text(json.dumps({"token": TOKEN}))
        assert socket.receive_json()["type"] == "model"
        rid = start(client, pid, {})
        seen: list[tuple[str, str]] = []
        while (rid, "done") not in seen:
            event = socket.receive_json()
            if event["type"] == "run":
                seen.append((event["run_id"], event["state"]))
    first, second = member_ids(client, rid)
    assert seen == [
        (rid, "queued"),
        (rid, "running"),
        (first, "queued"),
        (first, "running"),
        (first, "done"),
        (second, "queued"),
        (second, "running"),
        (second, "done"),
        (rid, "done"),
    ]


def test_a_chain_s_project_is_recovered_before_the_chain_starts(client: TestClient) -> None:
    """Decision item 5 (#444): ``submit`` runs the restart check for the project first, so a
    run whose process is gone is E191 before any member of a chain is made."""
    pid = project(client, two_cafes())
    folder = folder_of(client, pid)
    state_of(client).runs._prepared.discard(str(folder))  # as for a project opened later
    gone = orphan(folder, "20261107T100000-AAAAAA", "running")
    start(client, pid, {})
    manifest = read_manifest(gone)
    assert (manifest["state"], manifest["error"]["code"]) == ("failed", "E191")


def test_a_member_the_service_cannot_record_is_cancelled_and_forgotten(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #525: when adding a new member to the project's runs raises, the chain
    ends E190, and the member it never got is cancelled, not left queued with its lock and
    named a member of that ended chain."""
    pid = project(client, two_cafes())
    adds: list[str] = []
    add = RunIndex.add

    def failing(index: RunIndex, rid: str, *args: Any) -> None:
        adds.append(rid)
        if len(adds) == 2:  # the chain run's own add is the first
            raise sqlite3.OperationalError("database is locked")
        add(index, rid, *args)

    monkeypatch.setattr(RunIndex, "add", failing)
    rid = start(client, pid, {})
    ended = wait_state(client, rid, *FINAL)
    assert (ended["state"], ended["error"]["code"]) == ("failed", "E190")
    member = adds[1]
    manifest = read_manifest(run_folder(client, pid, member))
    assert manifest["state"] == "cancelled"
    assert not (run_folder(client, pid, member) / LOCK_FILE).exists()
    assert state_of(client).runs._members == {}


def test_a_run_gives_the_model_it_read(client: TestClient) -> None:
    pid = project(client, model := shop("simpy"))
    rid = start(client, pid, {"experiment_id": "base"})
    changed = {**model, "meta": {"name": "Changed since"}}
    assert client.put(f"/v1/projects/{pid}/model", json=changed).status_code == 200
    assert client.get(f"/v1/runs/{rid}/model").json() == {"model": model}
    wait_state(client, rid, *FINAL)
    (run_folder(client, pid, rid) / "model.json").write_text("{", encoding="utf-8")
    refused = client.get(f"/v1/runs/{rid}/model")
    assert refused.status_code == 404
    assert_error(refused.json(), "E185")
