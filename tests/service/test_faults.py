"""Fault injection for the engine service process (#246; retrospective P12).

A real service process (``gated_service.py``) holds a run unfinished, and the test then
stops the service by SIGTERM, SIGINT, SIGTERM twice, SIGHUP or SIGKILL, kills the run's
worker, makes the worker ignore SIGTERM, makes stopping the runs raise, or makes the service
fail to start. Whatever happens, the project and the run folder are left in a state that
loads (``read_project``, ``read_run_manifest``), no worker is left running, and the next
service started on the same folders serves the run in a final state.

A cancel while the results are written goes through the same ``LocalRun._finish`` in the
service as anywhere else, so it is tested once, in ``tests/runs/test_faults.py``.
"""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx2
import pytest

from ithax.runs.lock import LOCK_FILE, is_held
from ithax.runs.manifest import read_run_manifest
from ithax.service.discovery import SERVICE_FILE, ServiceInfo, read_service_file
from ithax.service.main import SERVICE_LOCK
from ithax.service.projects_store import read_project
from processes import process_ended
from service.run_adapters import RUN_RECORD, WAITING
from service.stop_points import (
    CLOSE_VARIABLE,
    HANG_VARIABLE,
    LIMIT_VARIABLE,
    POINTS,
    READS_VARIABLE,
    SIGNAL_VARIABLE,
)
from signals import default_sighup

pytestmark = pytest.mark.skipif(os.name == "nt", reason="POSIX signals")

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = Path(__file__).resolve().parent / "gated_service.py"
TIMEOUT_S = 120.0


@pytest.fixture(autouse=True)
def sighup_by_default() -> Iterator[None]:
    """Processes the test starts end on SIGHUP, even under ``nohup`` (review of PR #335)."""
    with default_sighup():
        yield


def wait_until(condition: Callable[[], object], timeout_s: float = TIMEOUT_S) -> None:
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)


@dataclass
class Service:
    process: subprocess.Popen[str]
    info: ServiceInfo
    stderr: str = ""

    def client(self) -> httpx2.Client:
        return httpx2.Client(
            base_url=f"http://127.0.0.1:{self.info.port}",
            headers={"Authorization": f"Bearer {self.info.token}", "X-Client": "mcp"},
            trust_env=False,
            timeout=30,
        )

    def ended(self) -> int:
        """Waits for the service process to end; its exit status. Its error output is kept
        in ``stderr``."""
        _, self.stderr = self.process.communicate(timeout=TIMEOUT_S)
        return self.process.returncode


def start(tmp_path: Path, **env: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [
            sys.executable,
            str(LAUNCHER),
            "--config-dir",
            str(tmp_path / "config"),
            "--data-dir",
            str(tmp_path / "data"),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, **env},
    )


@contextmanager
def service(tmp_path: Path, **env: str) -> Iterator[Service]:
    """A gated service on ``tmp_path``'s folders, started anew (its ``service.json`` names
    this process), and ended at the end if a test left it running."""
    config_dir = tmp_path / "config"
    process = start(tmp_path, **env)

    def serving() -> bool:
        found = read_service_file(config_dir)
        return found is not None and found.pid == process.pid

    try:
        wait_until(lambda: serving() or process.poll() is not None)
        info = read_service_file(config_dir)
        assert info is not None and info.pid == process.pid, process.communicate()
        yield Service(process, info)
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate()


@dataclass
class HeldRun:
    project: Path
    folder: Path
    rid: str
    worker: int


def held_run(running: Service, engine: str = "gated") -> HeldRun:
    """A run of the coffee shop on ``engine``, started and waiting in its worker."""
    model: dict[str, Any] = json.loads((ROOT / "examples" / "coffee_shop.json").read_text())
    model["experiments"][0].update(length="2 h", warmup="0 s", replications=2)
    model["run"]["engine"] = engine
    with running.client() as client:
        pid = client.post("/v1/projects", json={"name": "Coffee shop"}).json()["id"]
        assert client.put(f"/v1/projects/{pid}/model", content=json.dumps(model)).status_code == 200
        response = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
        assert response.status_code == 202, response.text
        rid = response.json()["run_id"]
        wait_until(lambda: client.get(f"/v1/runs/{rid}").json()["message"] == WAITING)
        project = Path(client.get("/v1/projects").json()[0]["path"])
    folder = project / "runs" / rid
    worker = json.loads((folder / "engine" / RUN_RECORD).read_text(encoding="utf-8"))["pid"]
    return HeldRun(project, folder, rid, worker)


def left_loadable(run: HeldRun) -> dict[str, Any]:
    """The project and the run folder load and no worker is left; the run's manifest."""
    assert read_project(run.project) is not None
    wait_until(lambda: process_ended(run.worker))
    manifest = read_run_manifest(run.folder)
    assert manifest is not None
    return manifest


def interrupted(run: HeldRun) -> None:
    """The run's folder and project load, it ended failed with E191 (the service stopped
    it), and it released its lock (review of PR #335)."""
    manifest = left_loadable(run)
    assert manifest["state"] == "failed" and manifest["error"]["code"] == "E191"
    assert manifest["ended"] is not None
    assert not (run.folder / LOCK_FILE).exists()


def served_after_restart(tmp_path: Path, run: HeldRun) -> dict[str, Any]:
    """Starts the service again on the same folders; the run as it serves it."""
    with service(tmp_path) as again, again.client() as client:
        found: dict[str, Any] = client.get(f"/v1/runs/{run.rid}").json()
        listed = client.get("/v1/projects").json()
        assert [Path(entry["path"]) for entry in listed] == [run.project]
        again.process.send_signal(signal.SIGTERM)
        again.ended()
    return found


# --- a stop signal --------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["SIGTERM", "SIGINT", "SIGHUP"])
def test_a_service_stopped_by_a_signal_interrupts_its_run(tmp_path: Path, name: str) -> None:
    number = getattr(signal, name)  # by name: Windows has no SIGHUP to import (PR #663)
    # Without a run: test_main.py, test_a_service_stopped_by_a_signal_removes_its_file.
    with service(tmp_path) as running:
        run = held_run(running)
        running.process.send_signal(number)
        assert running.ended() == -number
    assert not (tmp_path / "config" / SERVICE_FILE).exists()
    interrupted(run)
    assert served_after_restart(tmp_path, run)["state"] == "failed"


def test_sigterm_sent_twice_still_interrupts_the_run_and_removes_the_file(tmp_path: Path) -> None:
    with service(tmp_path) as running:
        run = held_run(running)
        running.process.send_signal(signal.SIGTERM)
        running.process.send_signal(signal.SIGTERM)
        assert running.ended() == -signal.SIGTERM
    assert not (tmp_path / "config" / SERVICE_FILE).exists()
    interrupted(run)


#: The points a service passes before a test can signal it, and those after a stop began.
STARTING = ("the file is written", "the runs start")
STOPPING = tuple(point for point in POINTS if point not in STARTING)


def nothing_left(tmp_path: Path) -> None:
    """No file names the stopped service, and its lock can be taken."""
    assert not (tmp_path / "config" / SERVICE_FILE).exists()
    assert not is_held(tmp_path / "config" / SERVICE_LOCK)


@pytest.mark.parametrize("name", ["SIGTERM", "SIGINT"])
@pytest.mark.parametrize("point", STOPPING)
def test_a_second_signal_at_any_point_of_the_stop_leaves_nothing_behind(
    tmp_path: Path, point: str, name: str
) -> None:
    """#703: one that came once uvicorn had put the handlers back ended the process before
    ``service.json`` was removed. The service sends itself the second at ``point``; its run
    is interrupted, its worker gone, and its file and lock with it."""
    number = getattr(signal, name)
    with service(tmp_path, **{SIGNAL_VARIABLE: f"{point}={number}"}) as running:
        run = held_run(running)
        running.process.send_signal(number)
        assert running.ended() == -number, running.stderr
    nothing_left(tmp_path)
    interrupted(run)


@pytest.mark.parametrize("point", STARTING)
def test_a_signal_while_the_service_starts_leaves_nothing_behind(
    tmp_path: Path, point: str
) -> None:
    """#703: from the moment ``service.json`` is there, before uvicorn takes the signals."""
    process = start(tmp_path, **{SIGNAL_VARIABLE: f"{point}={signal.SIGTERM.value}"})
    _, stderr = process.communicate(timeout=TIMEOUT_S)
    assert process.returncode == -signal.SIGTERM, stderr
    nothing_left(tmp_path)


def test_a_second_signal_ends_a_stop_that_hangs(tmp_path: Path) -> None:
    """Closing the event loop waits without limit for a request's thread, so a signal must
    end the process there, at once, and still leave nothing (#703)."""
    marker = tmp_path / "closing"
    with service(tmp_path, **{CLOSE_VARIABLE: str(marker)}) as running:
        run = held_run(running)
        running.process.send_signal(signal.SIGTERM)
        wait_until(marker.exists)
        assert running.process.poll() is None
        running.process.send_signal(signal.SIGTERM)
        assert running.process.wait(60) == -signal.SIGTERM  # the hang itself lasts 120 s
    nothing_left(tmp_path)
    interrupted(run)


#: The requests that hold a thread each: AnyIO's default limit, which the service keeps.
THREADS = 40


def test_a_second_sigint_ends_a_service_whose_threads_are_all_blocked(tmp_path: Path) -> None:
    """Review of PR #722: the second SIGINT skips the wait that cancels the open requests,
    and the application's own stop then waited for a thread without limit, with the signals
    still caught. The clients have gone; the second signal comes as uvicorn's stop begins."""
    reads = tmp_path / "reads"
    reads.mkdir()
    second = f"the connections close={signal.SIGINT.value}"
    with service(tmp_path, **{READS_VARIABLE: str(reads), SIGNAL_VARIABLE: second}) as running:
        run = held_run(running)
        info = running.info
        request = (
            f"GET /v1/projects/any/model HTTP/1.1\r\nHost: 127.0.0.1:{info.port}\r\n"
            f"Authorization: Bearer {info.token}\r\n\r\n"
        )
        clients = []
        for _ in range(THREADS + 5):
            clients.append(socket.create_connection(("127.0.0.1", info.port), timeout=30))
            clients[-1].sendall(request.encode())
        wait_until(lambda: len(list(reads.iterdir())) == THREADS)
        for client in clients:
            client.close()
        running.process.send_signal(signal.SIGINT)
        _, stderr = running.process.communicate(timeout=60)
        assert running.process.returncode == -signal.SIGINT, stderr
    nothing_left(tmp_path)
    interrupted(run)


def test_a_second_sigint_does_not_skip_the_application_s_own_stop(tmp_path: Path) -> None:
    """The runs have ended before the event loop closes (``SignalServer.shutdown``): uvicorn
    leaves them to that close, where the next signal would cut their stop."""
    marker = tmp_path / "closing"
    second = f"the connections close={signal.SIGINT.value}"
    with service(tmp_path, **{CLOSE_VARIABLE: str(marker), SIGNAL_VARIABLE: second}) as running:
        run = held_run(running)
        running.process.send_signal(signal.SIGINT)
        wait_until(marker.exists)
        assert not (tmp_path / "config" / SERVICE_FILE).exists()
        running.process.send_signal(signal.SIGTERM)
        assert running.process.wait(60) == -signal.SIGTERM
    interrupted(run)


@pytest.mark.parametrize("point", ["the runs start", "the runs stop"])
def test_a_stop_that_waits_without_limit_ends_at_its_own(tmp_path: Path, point: str) -> None:
    """Whatever the service waits for on its event loop while it catches the signals, one
    signal is enough: ``STOP_LIMIT_S`` later it cleans up and ends."""
    marker = tmp_path / "hanging"
    hang = {HANG_VARIABLE: f"{point}={marker}", LIMIT_VARIABLE: "1"}
    with service(tmp_path, **hang) as running:
        if point == "the runs start":
            wait_until(marker.exists)
        running.process.send_signal(signal.SIGTERM)
        _, stderr = running.process.communicate(timeout=60)
        assert running.process.returncode == -signal.SIGTERM, stderr
        assert "was still stopping after 1 s" in stderr
    nothing_left(tmp_path)


def test_a_signal_ends_a_service_whose_main_thread_hangs(tmp_path: Path) -> None:
    """No timeout of the event loop reaches a call that holds its thread, so a signal that
    comes ``LET_GO_AFTER_S`` after the first cleans up and ends the process itself."""
    marker = tmp_path / "hanging"
    hang = {HANG_VARIABLE: f"the file is written={marker}", LIMIT_VARIABLE: "1"}
    with service(tmp_path, **hang) as running:
        wait_until(marker.exists)

        def ended_by_another() -> bool:
            running.process.send_signal(signal.SIGTERM)
            return running.process.poll() is not None

        wait_until(ended_by_another, 60)
        assert running.process.returncode == -signal.SIGTERM
    nothing_left(tmp_path)


def test_a_service_ended_without_cleanup_leaves_a_run_the_next_start_recovers(
    tmp_path: Path,
) -> None:
    # SIGKILL cannot be caught: service.json and the run's lock are left, and the worker,
    # which watches the process that started it, ends by itself. (SIGHUP was here until
    # #337 made it stop the service as SIGTERM does.)
    with service(tmp_path) as running:
        run = held_run(running)
        running.process.send_signal(signal.SIGKILL)
        assert running.ended() == -signal.SIGKILL
    manifest = left_loadable(run)
    assert manifest["state"] == "running"
    found = served_after_restart(tmp_path, run)
    assert found["state"] == "failed" and found["error"]["code"] == "E191"
    interrupted(run)


# --- the run's worker -------------------------------------------------------------------------


def test_a_killed_worker_fails_its_run_and_the_service_keeps_serving(tmp_path: Path) -> None:
    with service(tmp_path) as running, running.client() as client:
        run = held_run(running)
        os.kill(run.worker, signal.SIGKILL)
        wait_until(lambda: client.get(f"/v1/runs/{run.rid}").json()["state"] == "failed")
        assert client.get(f"/v1/runs/{run.rid}").json()["error"]["code"] == "E190"
        assert client.get("/v1/system").status_code == 200
        manifest = left_loadable(run)
        assert manifest["state"] == "failed" and manifest["error"]["code"] == "E190"


def test_a_worker_that_ignores_sigterm_is_killed_when_the_service_stops(tmp_path: Path) -> None:
    with service(tmp_path) as running:
        run = held_run(running, engine="stubborn")
        running.process.send_signal(signal.SIGTERM)
        assert running.ended() == -signal.SIGTERM
    interrupted(run)
    assert "killed" in (run.folder / "log.txt").read_text(encoding="utf-8")
    assert not (tmp_path / "config" / SERVICE_FILE).exists()


# --- starting and cleaning up -----------------------------------------------------------------


def test_a_service_that_cannot_start_leaves_nothing_behind(tmp_path: Path) -> None:
    # Its runs cannot start, so its start fails after it took the lock and wrote the file.
    process = start(tmp_path, ITHAX_TEST_START_RAISES="1")
    _, stderr = process.communicate(timeout=TIMEOUT_S)
    assert process.returncode != 0
    assert "start detail 1729" in stderr
    assert not (tmp_path / "config" / SERVICE_FILE).exists()
    # The lock was released: the next start serves.
    with service(tmp_path) as running, running.client() as client:
        assert client.get("/v1/system").status_code == 200


@pytest.mark.parametrize("when", ["before", "after"])
def test_an_exception_while_stopping_the_runs_still_removes_the_file(
    tmp_path: Path, when: str
) -> None:
    # Stopping the runs raises before it interrupts them, or once it has stopped them. The
    # service still removes service.json, ends by the signal, and logs the exception; a run
    # it did not interrupt is recovered by the next start (E191).
    with service(tmp_path, ITHAX_TEST_STOP_RAISES=when) as running:
        run = held_run(running)
        running.process.send_signal(signal.SIGTERM)
        assert running.ended() == -signal.SIGTERM
    assert "RuntimeError: cleanup detail 6174" in running.stderr
    assert not (tmp_path / "config" / SERVICE_FILE).exists()
    found = served_after_restart(tmp_path, run)
    assert found["state"] == "failed" and found["error"]["code"] == "E191"
    interrupted(run)
