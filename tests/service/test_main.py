"""``python -m ithax.service`` (spec 3 "Discovery", "One service per user" and "Lifetime";
AKS-110 acceptance: ``service.json`` written, second start exits when the first answers).

``main`` runs in a thread here, so coverage sees it; one test also runs the module as a
real process, as the interface and the MCP server will start it.
"""

import asyncio
import contextlib
import dataclasses
import faulthandler
import io
import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import uvicorn

from ithax.model import bounded_child
from ithax.model.bounded_child import (
    ChildFailed,
    ChildLimits,
    ChildrenEnded,
    allow_children,
    children_for,
    run_child,
)
from ithax.runs.manifest import read_manifest
from ithax.service import main as service_main
from ithax.service.config import ServiceConfig, default_ui_dir
from ithax.service.discovery import SERVICE_FILE, ServiceInfo, read_service_file
from ithax.service.hardware import SETTINGS_FILE, physical_memory
from ithax.service.main import (
    CHILDREN_WAIT_S,
    DUMP_AFTER_S,
    GRACEFUL_SHUTDOWN_S,
    LOCAL_ADDRESS,
    SignalServer,
    bind_local,
    idle_timeout_s,
    main,
    raise_again,
)
from processes import kill_quietly, process_alive, process_ended, runs_as
from signals import default_sighup

#: Minutes without a request after which a service that a test talks to exits: 6 s. One test has
#: lost the first request to 3 s, on a Windows runner that stood still in between.
IDLE = "0.1"


@pytest.fixture(autouse=True)
def children_allowed() -> Iterator[None]:
    """A service stopped in this process refuses its later decode children (#638): not those
    of the next test."""
    yield
    allow_children()


def wait_for(condition: object, timeout_s: float = 20.0) -> None:
    assert callable(condition)
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


class Started:
    """``main`` running in a thread, with what it printed and returned."""

    def __init__(self, argv: list[str]) -> None:
        self.output = io.StringIO()
        self.status: list[int] = []
        self.thread = threading.Thread(target=self._run, args=(argv,), daemon=True)
        self.thread.start()

    def _run(self, argv: list[str]) -> None:
        self.status.append(main(argv, out=self.output, err=self.output))


@pytest.fixture
def folders(tmp_path: Path) -> list[str]:
    return ["--config-dir", str(tmp_path / "config"), "--data-dir", str(tmp_path / "data")]


@pytest.fixture
def first(folders: list[str], tmp_path: Path) -> Iterator[ServiceInfo]:
    """A service started by ``main`` that exits after ``IDLE`` minutes."""
    started = Started([*folders, "--idle-minutes", IDLE])
    config_dir = tmp_path / "config"
    wait_for(lambda: read_service_file(config_dir) is not None)
    info = read_service_file(config_dir)
    assert info is not None
    yield info
    started.thread.join(30)
    assert started.status == [0]


def get_system(info: ServiceInfo) -> httpx2.Response:
    with httpx2.Client(trust_env=False, timeout=5) as client:
        return client.get(
            f"http://{LOCAL_ADDRESS}:{info.port}/v1/system",
            headers={"Authorization": f"Bearer {info.token}"},
        )


def test_main_writes_service_json_and_serves(first: ServiceInfo, tmp_path: Path) -> None:
    assert first.pid == os.getpid()
    assert len(first.token) == 43
    assert first.started.endswith("Z")
    response = get_system(first)
    assert response.status_code == 200
    fields = {"cores", "memory", "graphics", "tier", "workers", "remote_host"}
    fields |= {"version", "commit"}  # which build this is (#815)
    assert set(response.json()) == fields
    assert (tmp_path / "config" / "settings.json").is_file()


def test_main_exits_when_idle_and_removes_its_file(folders: list[str], tmp_path: Path) -> None:
    started = Started([*folders, "--idle-minutes", "0.005"])
    started.thread.join(30)
    assert started.status == [0]
    assert "Ithax service on 127.0.0.1:" in started.output.getvalue()
    assert not (tmp_path / "config" / SERVICE_FILE).exists()


def test_a_second_start_exits_when_the_first_answers(
    first: ServiceInfo, folders: list[str], tmp_path: Path
) -> None:
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        # Bounded, should the probe fail and this start serve instead.
        assert main([*folders, "--idle-minutes", "0.02"]) == 0
    assert f"already running on 127.0.0.1:{first.port}" in output.getvalue()
    assert read_service_file(tmp_path / "config") == first


def test_a_start_overwrites_a_file_whose_service_does_not_answer(
    folders: list[str], tmp_path: Path
) -> None:
    with bind_local() as sock:
        dead_port = sock.getsockname()[1]
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    stale = {"port": dead_port, "token": "old", "pid": 1, "started": "2026-01-01T00:00:00.000Z"}
    (config_dir / SERVICE_FILE).write_text(json.dumps(stale), encoding="utf-8")
    started = Started([*folders, "--idle-minutes", "0.01"])
    wait_for(lambda: (info := read_service_file(config_dir)) is not None and info.token != "old")
    started.thread.join(30)
    assert started.status == [0]


def test_two_starts_at_once_give_one_service(folders: list[str], tmp_path: Path) -> None:
    """Review of PR #34: two starts racing before either has written service.json must
    not both serve; the one that takes the lock serves and the other finds it."""
    starts = [Started([*folders, "--idle-minutes", IDLE]) for _ in range(2)]
    for start in starts:
        start.thread.join(60)
    assert [start.status for start in starts] == [[0], [0]]
    outputs = [start.output.getvalue() for start in starts]
    served = [output for output in outputs if "Ithax service on" in output]
    found = [output for output in outputs if "already running" in output]
    assert len(served) == 1, outputs
    assert len(found) == 1, outputs


def test_a_start_that_cannot_take_the_lock_and_finds_no_service_fails(
    folders: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import ithax.service.main as entry
    from ithax.runs.lock import take_lock

    monkeypatch.setattr(entry, "STARTUP_WAIT_S", 0.3)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    held = take_lock(config_dir / entry.SERVICE_LOCK)
    try:
        error = io.StringIO()
        assert main(folders, err=error) == 1
    finally:
        held.release()
    assert "did not answer" in error.getvalue()
    assert not (config_dir / SERVICE_FILE).exists()


def test_the_lock_is_released_when_the_service_exits(folders: list[str], tmp_path: Path) -> None:
    from ithax.runs.lock import is_held
    from ithax.service.main import SERVICE_LOCK

    started = Started([*folders, "--idle-minutes", "0.005"])
    started.thread.join(30)
    assert started.status == [0]
    assert not is_held(tmp_path / "config" / SERVICE_LOCK)


@pytest.mark.parametrize("minutes", ["-1", "nan"])
def test_idle_minutes_must_be_zero_or_above(minutes: str) -> None:
    with pytest.raises(SystemExit) as stopped, contextlib.redirect_stderr(io.StringIO()):
        main(["--idle-minutes", minutes])
    assert stopped.value.code == 2


def test_the_module_entry_point_is_main() -> None:
    import ithax.service.__main__ as entry

    assert entry.main is main


def test_bind_local_binds_127_0_0_1_on_a_chosen_port() -> None:
    with bind_local() as sock:
        address, port = sock.getsockname()
    assert address == LOCAL_ADDRESS
    assert port > 0


def test_an_accepted_connection_sends_an_answers_body_at_once() -> None:
    """asyncio turns Nagle's algorithm off only on a socket named as TCP, which on Windows an
    accepted one never is; with it on, each answer's body waited about 40 ms for its head to be
    acknowledged (#590)."""
    with bind_local() as sock:
        assert sock.proto == socket.IPPROTO_TCP

        async def nodelay() -> int:
            option: asyncio.Future[int] = asyncio.get_running_loop().create_future()

            def connected(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                accepted = writer.get_extra_info("socket")
                option.set_result(accepted.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))
                writer.close()

            async with await asyncio.start_server(connected, sock=sock):
                _reader, writer = await asyncio.open_connection(*sock.getsockname())
                writer.close()
                return await asyncio.wait_for(option, 10)

        assert asyncio.run(nodelay()) != 0


def test_bind_local_closes_its_socket_when_binding_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    closed: list[bool] = []

    class Failing(socket.socket):
        def bind(self, address: object) -> None:
            raise OSError("no address")

        def close(self) -> None:
            closed.append(True)
            super().close()

    monkeypatch.setattr(socket, "socket", Failing)
    with pytest.raises(OSError, match="no address"):
        bind_local()
    assert closed == [True]


def test_python_dash_m_ithax_service_runs_as_a_process(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "ithax.service",
            "--config-dir",
            str(config_dir),
            "--data-dir",
            str(tmp_path / "data"),
            "--idle-minutes",
            IDLE,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        wait_for(lambda: read_service_file(config_dir) is not None or process.poll() is not None)
        info = read_service_file(config_dir)
        assert info is not None, process.communicate()
        assert runs_as(process, info.pid)
        assert get_system(info).status_code == 200
        stdout, stderr = process.communicate(timeout=60)
    finally:
        if process.poll() is None:  # pragma: no cover - only when the test fails
            process.kill()
    assert process.returncode == 0, stderr
    assert f"Ithax service on 127.0.0.1:{info.port}" in stdout
    assert not (config_dir / SERVICE_FILE).exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows has no SIGTERM to send to a process")
@pytest.mark.parametrize("name", ["SIGTERM", "SIGINT", "SIGHUP"])
def test_a_service_stopped_by_a_signal_removes_its_file(tmp_path: Path, name: str) -> None:
    """Spec 3 "Discovery": the file is removed when the service exits. uvicorn raises a
    caught signal again once it has shut down, which ended the process before the file was
    removed (M7 "Left"); the service still ends by that signal, so its status says so.
    SIGHUP, which a closed terminal sends, stops it the same way (#337)."""
    stop = getattr(signal, name)  # by name: Windows has no SIGHUP to import (PR #663)
    config_dir = tmp_path / "config"
    with default_sighup():  # the service is not started under nohup's ignored SIGHUP
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "ithax.service",
                "--config-dir",
                str(config_dir),
                "--data-dir",
                str(tmp_path / "data"),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    try:
        wait_for(lambda: read_service_file(config_dir) is not None or process.poll() is not None)
        info = read_service_file(config_dir)
        assert info is not None, process.communicate()
        assert get_system(info).status_code == 200
        process.send_signal(stop)
        process.communicate(timeout=60)
    finally:
        if process.poll() is None:  # pragma: no cover - only when the test fails
            process.kill()
    assert process.returncode == -stop
    assert not (config_dir / SERVICE_FILE).exists()


def test_the_server_keeps_a_caught_signal_for_main(monkeypatch: pytest.MonkeyPatch) -> None:
    """In the main thread uvicorn installs its handlers; a signal caught while serving is
    kept in ``caught_signals`` instead of being raised as the server finishes."""
    # The traceback dump the signal arms (#158) is not wanted in the test process.
    monkeypatch.setattr(faulthandler, "dump_traceback_later", lambda *args, **options: None)
    server = SignalServer(uvicorn.Config(app=lambda: None))
    assert threading.current_thread() is threading.main_thread()
    with server.capture_signals():
        server.handle_exit(signal.SIGTERM, None)
    assert server.caught_signals == [signal.SIGTERM]
    assert server.should_exit


@pytest.mark.skipif(os.name == "nt", reason="Windows has no SIGHUP")
def test_the_server_takes_sighup_over_while_serving_and_gives_it_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#337: SIGHUP is caught as SIGTERM is, and kept for ``main``; the handler before
    serving is put back after, so ``raise_again`` ends the process by SIGHUP."""
    monkeypatch.setattr(faulthandler, "dump_traceback_later", lambda *args, **options: None)
    server = SignalServer(uvicorn.Config(app=lambda: None))
    with default_sighup():
        with server.capture_signals():
            assert signal.getsignal(signal.SIGHUP) == server.handle_exit
            server.handle_exit(signal.SIGHUP, None)
        assert signal.getsignal(signal.SIGHUP) == signal.SIG_DFL
    assert server.caught_signals == [signal.SIGHUP]
    assert server.should_exit


@pytest.mark.skipif(os.name == "nt", reason="Windows has no SIGHUP")
def test_an_ignored_sighup_stays_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    """A service started under ``nohup`` was asked to outlive its terminal: SIGHUP stays
    ignored while it serves."""
    server = SignalServer(uvicorn.Config(app=lambda: None))
    previous = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        with server.capture_signals():
            assert signal.getsignal(signal.SIGHUP) == signal.SIG_IGN
    finally:
        signal.signal(signal.SIGHUP, previous)
    assert server.caught_signals == []


def test_main_raises_a_caught_signal_again_after_cleaning_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raised: list[int] = []
    monkeypatch.setattr(signal, "raise_signal", raised.append)
    previous = signal.getsignal(signal.SIGINT)
    try:
        raise_again([signal.SIGINT, signal.SIGTERM])
        # Not a KeyboardInterrupt, whose way out waits for every thread (PR #722).
        assert signal.getsignal(signal.SIGINT) == signal.SIG_DFL
    finally:
        signal.signal(signal.SIGINT, previous)
    # Last caught first, as uvicorn does.
    assert raised == [signal.SIGTERM, signal.SIGINT]


@pytest.fixture
def stopping(monkeypatch: pytest.MonkeyPatch) -> tuple[SignalServer, list[str]]:
    """A server whose stop may take no time at all, and what its clean-up wrote. What it does
    in a real process: ``test_faults.py``, "a stop signal"."""
    monkeypatch.setattr(faulthandler, "dump_traceback_later", lambda *args, **options: None)
    monkeypatch.setattr(service_main, "STOP_LIMIT_S", 0.0)
    cleaned: list[str] = []
    return SignalServer(uvicorn.Config(app=lambda: None), lambda: cleaned.append("up")), cleaned


@pytest.mark.parametrize("when", ["before it serves", "while it serves"])
def test_serving_ends_at_the_stop_s_limit_whatever_it_waits_for(
    stopping: tuple[SignalServer, list[str]],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    when: str,
) -> None:
    server, cleaned = stopping

    async def waits_without_limit(_sockets: object) -> None:
        if when == "while it serves":
            server.handle_exit(signal.SIGTERM, None)
        await asyncio.Event().wait()

    monkeypatch.setattr(server, "_serve", waits_without_limit)
    if when == "before it serves":
        server.handle_exit(signal.SIGTERM, None)
    asyncio.run(server.serve())
    assert cleaned == ["up"]
    assert "was still stopping after 0 s" in caplog.text
    assert server.caught_signals == [signal.SIGTERM]


def test_a_timeout_that_is_not_the_stop_s_own_is_raised(
    stopping: tuple[SignalServer, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    server, cleaned = stopping

    async def times_out(_sockets: object) -> None:
        raise TimeoutError("another")

    monkeypatch.setattr(server, "_serve", times_out)
    with pytest.raises(TimeoutError, match="another"):
        asyncio.run(server.serve())
    assert cleaned == ["up"]


def test_a_signal_long_after_the_stop_began_is_not_held(
    stopping: tuple[SignalServer, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    server, cleaned = stopping
    raised: list[int] = []
    monkeypatch.setattr(signal, "raise_signal", raised.append)
    server.handle_exit(signal.SIGTERM, None)
    server.handle_exit(signal.SIGTERM, None)
    assert (cleaned, raised) == ([], [])  # held, within LET_GO_AFTER_S
    monkeypatch.setattr(server, "_let_go_at", 0.0)
    server.handle_exit(signal.SIGTERM, None)
    assert (cleaned, raised) == (["up"], [signal.SIGTERM])


@pytest.mark.parametrize("signals", [1, 2])
def test_a_second_sigint_cancels_the_requests_then_stops_the_application(
    stopping: tuple[SignalServer, list[str]], monkeypatch: pytest.MonkeyPatch, signals: int
) -> None:
    server, _ = stopping
    stopped: list[bool] = []

    async def skipped(_self: uvicorn.Server, _sockets: object = None) -> None:
        """uvicorn's own stop, which the second SIGINT cuts short."""

    async def stop_with_one_open_request() -> None:
        request = asyncio.create_task(asyncio.Event().wait())

        async def application_stops() -> None:
            await asyncio.wait({request}, timeout=30)
            stopped.append(request.cancelled())

        server.server_state.tasks.add(request)  # type: ignore[arg-type]
        server.lifespan = SimpleNamespace(shutdown=application_stops)
        await server.shutdown()
        request.cancel()

    monkeypatch.setattr(uvicorn.Server, "shutdown", skipped)
    for _ in range(signals):
        server.handle_exit(signal.SIGINT, None)
    asyncio.run(stop_with_one_open_request())
    assert stopped == ([True] if signals == 2 else [])


def test_main_serves_the_interface_folder_it_is_given(folders: list[str], tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html>", encoding="utf-8")
    started = Started([*folders, "--ui-dir", str(dist), "--idle-minutes", IDLE])
    config_dir = tmp_path / "config"
    wait_for(lambda: read_service_file(config_dir) is not None)
    info = read_service_file(config_dir)
    assert info is not None
    with httpx2.Client(trust_env=False, timeout=5) as client:
        response = client.get(f"http://{LOCAL_ADDRESS}:{info.port}/v1/ui/")
    assert response.status_code == 200
    assert response.text == "<!doctype html>"
    started.thread.join(30)
    assert started.status == [0]


def test_the_default_interface_folder_is_ui_dist_of_the_checkout() -> None:
    root = Path(__file__).resolve().parents[2]
    assert default_ui_dir() == root / "ui" / "dist"


def test_main_serves_the_templates_folder_it_is_given(folders: list[str], tmp_path: Path) -> None:
    """``--templates-dir`` (AKS-122): the service serves that folder's packages."""
    templates = tmp_path / "templates"
    root = Path(__file__).resolve().parents[2]
    shutil.copytree(root / "templates" / "coffee_shop", templates / "coffee_shop")
    started = Started([*folders, "--templates-dir", str(templates), "--idle-minutes", IDLE])
    config_dir = tmp_path / "config"
    wait_for(lambda: read_service_file(config_dir) is not None)
    info = read_service_file(config_dir)
    assert info is not None
    with httpx2.Client(trust_env=False, timeout=5) as client:
        response = client.get(
            f"http://{LOCAL_ADDRESS}:{info.port}/v1/templates",
            headers={"Authorization": f"Bearer {info.token}"},
        )
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ["coffee_shop"]
    started.thread.join(30)
    assert started.status == [0]


# --- the idle timeout as a setting (spec 3 "Lifetime"; owner decision B5, AKS-141) ----------


class FastClock:
    """``time.monotonic`` running ``factor`` times as fast, from now."""

    def __init__(self, factor: float) -> None:
        self.factor = factor
        self.start = time.monotonic()

    def __call__(self) -> float:
        return self.start + (time.monotonic() - self.start) * self.factor


def made_configs(monkeypatch: pytest.MonkeyPatch, factor: float) -> list[ServiceConfig]:
    """Record each ``ServiceConfig`` that ``main`` makes, and serve it with a clock
    ``factor`` times as fast and a check every 10 ms, so that minutes of idle time pass in
    well under a second while ``main``, the app and its lifetime run as they do in a real
    start."""
    import ithax.service.main as entry

    made: list[ServiceConfig] = []

    def fast(**options: object) -> ServiceConfig:
        config = ServiceConfig(**options)  # type: ignore[arg-type]
        made.append(config)
        return dataclasses.replace(config, clock=FastClock(factor), idle_check_s=0.01)

    monkeypatch.setattr(entry, "ServiceConfig", fast)
    return made


def write_settings(tmp_path: Path, settings: dict[str, object]) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir(exist_ok=True)
    (config_dir / SETTINGS_FILE).write_text(json.dumps(settings), encoding="utf-8")


def test_main_exits_after_the_idle_time_in_the_settings(
    folders: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_settings(tmp_path, {"idle_timeout_minutes": 1})
    made = made_configs(monkeypatch, factor=120.0)  # 1 idle minute in 0.5 s
    began = time.monotonic()
    started = Started(folders)
    started.thread.join(30)
    assert started.status == [0], started.output.getvalue()
    [config] = made
    assert config.idle_timeout_s == 60
    assert config.idle_check_s == 10
    assert time.monotonic() - began >= 0.4  # not before its minute had passed
    assert not (tmp_path / "config" / SERVICE_FILE).exists()


def test_without_the_setting_main_idles_for_30_minutes(
    folders: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = made_configs(monkeypatch, factor=3600.0)  # 30 idle minutes in 0.5 s
    started = Started(folders)
    started.thread.join(30)
    assert started.status == [0], started.output.getvalue()
    assert [config.idle_timeout_s for config in made] == [30 * 60]


def test_an_idle_time_that_cannot_be_used_is_logged_as_w220_and_30_minutes_used(
    folders: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    write_settings(tmp_path, {"idle_timeout_minutes": 10_081})
    made = made_configs(monkeypatch, factor=3600.0)
    with caplog.at_level(logging.WARNING):
        started = Started(folders)
        started.thread.join(30)
    assert started.status == [0], started.output.getvalue()
    assert [config.idle_timeout_s for config in made] == [30 * 60]
    assert "W220 at '/idle_timeout_minutes'" in caplog.text


def test_idle_minutes_given_wins_over_the_setting(
    folders: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_settings(tmp_path, {"idle_timeout_minutes": 10_080})
    made = made_configs(monkeypatch, factor=1.0)
    started = Started([*folders, "--idle-minutes", "0.005"])
    started.thread.join(30)
    assert started.status == [0], started.output.getvalue()
    assert [config.idle_timeout_s for config in made] == [pytest.approx(0.3)]


# --- a stop that a request cannot hold up (#158) ----------------------------------------------

STUCK_SERVICE = Path(__file__).resolve().parent / "stuck_service.py"


@pytest.mark.skipif(os.name == "nt", reason="Windows has no SIGTERM to send to a process")
def test_a_request_that_never_ends_does_not_keep_a_stopped_service_alive(tmp_path: Path) -> None:
    """Issue #158: uvicorn's graceful shutdown waited for every request, without limit, before
    ``main`` removed ``service.json``. With ``GRACEFUL_SHUTDOWN_S`` it cancels the request,
    logs that, and the service still ends by its signal with the file removed."""
    config_dir = tmp_path / "config"
    marker = tmp_path / "stuck"
    process = subprocess.Popen(
        [
            sys.executable,
            str(STUCK_SERVICE),
            "--config-dir",
            str(config_dir),
            "--data-dir",
            str(tmp_path / "data"),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "ITHAX_TEST_STUCK_MARKER": str(marker)},
    )
    held: socket.socket | None = None
    try:
        wait_for(lambda: read_service_file(config_dir) is not None or process.poll() is not None)
        info = read_service_file(config_dir)
        assert info is not None, process.communicate()
        held = socket.create_connection((LOCAL_ADDRESS, info.port), timeout=10)
        held.sendall(b"GET /test/stuck HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        wait_for(marker.exists)
        process.send_signal(signal.SIGTERM)
        started = time.monotonic()
        _, stderr = process.communicate(timeout=GRACEFUL_SHUTDOWN_S + 25)
        took = time.monotonic() - started
    finally:
        if held is not None:
            held.close()
        if process.poll() is None:  # pragma: no cover - only when the test fails
            process.kill()
    assert process.returncode == -signal.SIGTERM
    assert not (config_dir / SERVICE_FILE).exists()
    assert GRACEFUL_SHUTDOWN_S - 1 < took < GRACEFUL_SHUTDOWN_S + 15
    assert "timeout graceful shutdown exceeded" in stderr


DECODING_SERVICE = Path(__file__).resolve().parent / "decoding_service.py"
CHAIN = Path(__file__).resolve().parents[1] / "compat/models/0.18/chain_of_two_cafes.json"


class Decoding:
    """``decoding_service.py`` as a process, with a client of it. ``hang`` makes its later
    decode children never answer, and ``stop`` stops it while one runs."""

    def __init__(self, tmp_path: Path) -> None:
        self.config_dir, self.marker = tmp_path / "config", tmp_path / "child"
        folders = ["--config-dir", str(self.config_dir), "--data-dir", str(tmp_path / "data")]
        self.process = subprocess.Popen(
            [sys.executable, str(DECODING_SERVICE), *folders],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env={**os.environ, "ITHAX_TEST_CHILD_MARKER": str(self.marker)},
        )
        self.children: list[int] = []

    def connect(self) -> httpx2.Client:
        wait_for(lambda: self._info() is not None or self.process.poll() is not None)
        info = self._info()
        assert info is not None, self.process.communicate()
        return httpx2.Client(
            base_url=f"http://{LOCAL_ADDRESS}:{info.port}/v1",
            headers={"Authorization": f"Bearer {info.token}"},
            trust_env=False,
            timeout=60,
        )

    def _info(self) -> ServiceInfo | None:
        return read_service_file(self.config_dir)

    def hang(self) -> None:
        self.marker.with_name(self.marker.name + ".hang").touch()

    def stop(self, signals: int) -> float:
        """Sends ``signals`` SIGTERM once a child hangs; the seconds the stop took. The
        service has ended by the signal, its file and the child's processes are gone."""
        wait_for(self.marker.exists)
        self.children = [int(pid) for pid in self.marker.read_text(encoding="utf-8").split()]
        assert len(self.children) == 2 and all(process_alive(pid) for pid in self.children)
        started = time.monotonic()
        for _ in range(signals):
            self.process.send_signal(signal.SIGTERM)
            time.sleep(0.2)  # sleep: two signals sent at once are delivered as one
        self.process.communicate(timeout=60)
        took = time.monotonic() - started
        wait_for(lambda: all(process_ended(pid) for pid in self.children), 5.0)
        assert self.process.returncode == -signal.SIGTERM
        assert self._info() is None
        return took

    def clean_up(self) -> None:
        if self.process.poll() is None:  # pragma: no cover - only when the test fails
            self.process.kill()
        for pid in self.children:
            kill_quietly(pid, signal.SIGKILL)


@pytest.fixture
def decoding(tmp_path: Path) -> Iterator[Decoding]:
    service = Decoding(tmp_path)
    yield service
    service.clean_up()


@pytest.mark.skipif(os.name == "nt", reason="the child is a shell script")
@pytest.mark.parametrize("signals", [1, 2])
def test_a_stopped_service_leaves_no_decode_child(decoding: Decoding, signals: int) -> None:
    """Spec 3 "Acceptance tests" (#638): the service's own stop ends the child reading an
    upload, and what the child started, without the parent-death signal, also when a second
    signal comes (at each point of the stop: ``test_faults.py``, #703)."""
    client = decoding.connect()
    made = client.post("/projects", json={"name": "P"})
    assert made.status_code == 200, made.text
    decoding.hang()

    def upload() -> None:
        files = {"file": ("a.parquet", b"PAR1 any PAR1")}
        with contextlib.closing(client), contextlib.suppress(httpx2.HTTPError):  # it stops
            client.post(f"/projects/{made.json()['id']}/data", files=files)

    sender = threading.Thread(target=upload, daemon=True)
    sender.start()
    decoding.stop(signals)
    sender.join(10)


@pytest.mark.skipif(os.name == "nt", reason="the child is a shell script")
@pytest.mark.parametrize("signals", [1, 2])
def test_a_stop_while_a_chain_s_member_reads_its_data_is_not_held_up(
    decoding: Decoding, tmp_path: Path, signals: int
) -> None:
    """#687: the stop waited up to 30 s for the read before it ended the child. The chain is
    interrupted (E191), and its file is not called a bad one (second review of PR #685)."""
    chain = json.loads(CHAIN.read_text("utf-8"))
    chain["models"][0]["model"]["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "times.parquet", "column": "minutes"},
    }
    table = io.BytesIO()
    pq.write_table(pa.table({"minutes": [1.0, 2.0, 1.5]}), table)
    with decoding.connect() as client:
        pid = client.post("/projects", json={"name": "P"}).json()["id"]
        files = {"file": ("times.parquet", table.getvalue())}
        units = {"units": json.dumps({"minutes": "min"})}
        sent = client.post(f"/projects/{pid}/data", files=files, data=units)
        assert sent.status_code == 200, sent.text
        put = client.put(f"/projects/{pid}/model", content=json.dumps(chain))
        assert put.status_code == 200, put.text
        decoding.hang()
        made = client.post(f"/projects/{pid}/runs", json={})
        assert made.status_code == 202, made.text
    assert decoding.stop(signals) < GRACEFUL_SHUTDOWN_S + 10
    [folder] = tmp_path.glob(f"data/**/runs/{made.json()['run_id']}")
    manifest = read_manifest(folder)
    assert (manifest["state"], manifest["error"]["code"]) == ("failed", "E191"), manifest


def test_a_service_allows_children_while_it_serves_and_none_after(folders: list[str]) -> None:
    def started() -> bool:
        """Whether a child starts: no module of this name, so one that does ends at once."""
        with pytest.raises((ChildFailed, ChildrenEnded)) as caught:
            run_child("ithax.no_such_module", [], b"", ChildLimits(2**31, 20.0, 1000))
        return isinstance(caught.value, ChildFailed)

    for _ in range(2):  # a second service in one process allows them again
        service = Started([*folders, "--idle-minutes", IDLE])
        wait_for(lambda: "Ithax service on" in service.output.getvalue())  # noqa: B023
        assert started()
        # As many at once as the machine's memory takes (#655).
        assert bounded_child._allowed.most == children_for(physical_memory(), 4 * 2**30)
        service.thread.join(30)
        assert service.status == [0]
        assert not started()


def test_children_that_do_not_end_are_logged_and_do_not_hold_the_stop(
    folders: list[str], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    waits: list[float] = []

    def never(wait_s: float) -> bool:
        waits.append(wait_s)
        return False

    monkeypatch.setattr("ithax.service.main.end_children", never)
    assert main([*folders, "--idle-minutes", "0.005"], out=io.StringIO()) == 0
    # In the application's shutdown, and after it for a stop that skipped it.
    assert waits == [CHILDREN_WAIT_S] * 2
    assert "still ending" in caplog.text


def test_the_service_bounds_uvicorn_s_graceful_shutdown(
    folders: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    made: list[uvicorn.Config] = []
    real = uvicorn.Config.__init__

    def init(self: uvicorn.Config, *args: object, **options: object) -> None:
        real(self, *args, **options)  # type: ignore[arg-type]
        made.append(self)

    monkeypatch.setattr(uvicorn.Config, "__init__", init)
    thread = threading.Thread(target=main, args=([*folders, "--idle-minutes", "0.01"],))
    thread.start()
    thread.join(timeout=60)
    assert [config.timeout_graceful_shutdown for config in made] == [GRACEFUL_SHUTDOWN_S]


def test_a_stop_signal_arms_a_traceback_dump(monkeypatch: pytest.MonkeyPatch) -> None:
    """Issue #158: a service still alive ``DUMP_AFTER_S`` after a stop signal writes every
    thread's traceback to its standard error, which the launcher keeps in service.log."""
    armed: list[tuple[float, bool]] = []
    monkeypatch.setattr(
        faulthandler,
        "dump_traceback_later",
        lambda timeout, exit=False, **_: armed.append((timeout, exit)),
    )
    server = SignalServer(uvicorn.Config(lambda scope, receive, send: None))
    server.handle_exit(signal.SIGTERM, None)
    server.handle_exit(signal.SIGTERM, None)
    assert armed == [(DUMP_AFTER_S, False)]
    assert DUMP_AFTER_S > GRACEFUL_SHUTDOWN_S


@pytest.mark.skipif(os.name == "nt", reason="Windows has no SIGKILL to send to a process")
def test_a_service_killed_outright_leaves_a_file_the_next_start_replaces(tmp_path: Path) -> None:
    """#83 (Reviewer A item 12): no handler runs on SIGKILL, so ``service.json`` stays.
    The next start probes it, gets no answer, and serves in its place. The launcher
    (``tests/launcher/test_launch.py::test_a_stale_service_json_starts_a_new_service``) and
    the MCP client (``tests/mcp/test_mcp_client.py::
    test_a_service_json_whose_service_is_gone_starts_a_new_one``) do the same."""
    config_dir = tmp_path / "config"
    folders = ["--config-dir", str(config_dir), "--data-dir", str(tmp_path / "data")]
    killed = subprocess.Popen(
        [sys.executable, "-m", "ithax.service", *folders],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for(lambda: read_service_file(config_dir) is not None or killed.poll() is not None)
        gone = read_service_file(config_dir)
        assert gone is not None and gone.pid == killed.pid
    finally:
        killed.kill()
        killed.wait(timeout=30)
    assert read_service_file(config_dir) == gone  # left behind
    second = subprocess.Popen(
        [sys.executable, "-m", "ithax.service", *folders, "--idle-minutes", IDLE],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        wait_for(
            lambda: (
                ((info := read_service_file(config_dir)) is not None and info != gone)
                or second.poll() is not None
            )
        )
        info = read_service_file(config_dir)
        assert info is not None and info != gone and info.pid == second.pid, second.communicate()
        assert get_system(info).status_code == 200
        second.communicate(timeout=60)
    finally:
        if second.poll() is None:  # pragma: no cover - only when the test fails
            second.kill()
    assert second.returncode == 0
    assert not (config_dir / SERVICE_FILE).exists()


@pytest.mark.parametrize(
    ("given", "stored", "expected"),
    [
        (None, {"idle_timeout_minutes": 0}, float("inf")),
        (None, {"idle_timeout_minutes": 90}, 5400.0),
        ("0", {"idle_timeout_minutes": 90}, float("inf")),
        ("1.5", {}, 90.0),
    ],
)
def test_the_idle_timeout_0_is_never(
    tmp_path: Path, given: str | None, stored: dict[str, object], expected: float
) -> None:
    """0, from the setting or ``--idle-minutes``, is "never" (#87; owner decision D8)."""
    write_settings(tmp_path, stored)
    minutes = None if given is None else float(given)
    assert idle_timeout_s(minutes, tmp_path / "config") == expected
