"""``python -m ithax.launcher`` (spec 3 "Service rules", Launcher; AKS-119).

The launcher finds a running service through ``service.json``, starts one detached when none
answers (also when the file is left from a service that has gone), waits for it, and opens
or prints the interface's address with the token in its fragment.
"""

import io
import os
import shlex
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx2
import pytest

import ithax.launcher.launch as launcher
from ithax.build import this_build
from ithax.file_lock import RunLock, is_held, take_lock
from ithax.launcher.launch import (
    LOG_FILE,
    MAX_LOG_BYTES,
    PREVIOUS_LOG_FILE,
    detach_options,
    interface_url,
    main,
    rotate_log,
    service_command,
    wait_until_ready,
)
from ithax.service.discovery import SERVICE_FILE, ServiceInfo, read_service_file, write_service_file
from ithax.service_protocol import SERVICE_LOCK
from processes import kill_quietly, process_alive, runs_as


def stop(info: ServiceInfo, config_dir: Path) -> None:
    """Stop a service the launcher started, wait until its file is gone, and reap it."""
    kill_quietly(info.pid, signal.SIGTERM)
    deadline = time.monotonic() + 30
    # On Windows the signal ends the service at once, before it could remove the file.
    file = config_dir / SERVICE_FILE
    while process_alive(info.pid) if os.name == "nt" else file.exists():
        assert time.monotonic() < deadline, "the service did not stop"
        time.sleep(0.05)
    for process in [process for process in launcher.DETACHED if runs_as(process, info.pid)]:
        process.wait(timeout=30)
        launcher.DETACHED.remove(process)


class Run:
    """``main`` with its output captured."""

    def __init__(self, argv: list[str], opener: object = None) -> None:
        self.out = io.StringIO()
        self.err = io.StringIO()
        kwargs = {} if opener is None else {"opener": opener}
        self.status = main(argv, out=self.out, err=self.err, **kwargs)  # type: ignore[arg-type]


@pytest.fixture
def folders(tmp_path: Path) -> list[str]:
    return [
        "--config-dir",
        str(tmp_path / "config"),
        "--data-dir",
        str(tmp_path / "data"),
        "--idle-minutes",
        "1",
    ]


@pytest.fixture
def started(folders: list[str], tmp_path: Path) -> Iterator[tuple[Run, ServiceInfo]]:
    """A service the launcher started, stopped after the test."""
    run = Run([*folders, "--print-url"])
    config_dir = tmp_path / "config"
    info = read_service_file(config_dir)
    assert run.status == 0, run.err.getvalue()
    assert info is not None
    yield run, info
    stop(info, config_dir)


def test_the_launcher_starts_the_service_and_prints_the_interface_address(
    started: tuple[Run, ServiceInfo],
) -> None:
    run, info = started
    assert run.out.getvalue().strip() == interface_url(info)
    assert interface_url(info) == f"http://127.0.0.1:{info.port}/v1/ui/#token={info.token}"
    assert info.pid != os.getpid()
    with httpx2.Client(trust_env=False, timeout=5) as client:
        system = client.get(
            f"http://127.0.0.1:{info.port}/v1/system",
            headers={"Authorization": f"Bearer {info.token}"},
        )
    assert system.status_code == 200


@pytest.mark.skipif(os.name == "nt", reason="sessions are a POSIX notion")
def test_the_service_is_detached_from_the_launcher(started: tuple[Run, ServiceInfo]) -> None:
    _, info = started
    assert os.getsid(info.pid) == info.pid
    assert os.getsid(info.pid) != os.getsid(0)


def test_the_service_s_output_goes_to_its_log(
    started: tuple[Run, ServiceInfo], tmp_path: Path
) -> None:
    _, info = started
    log = (tmp_path / "config" / LOG_FILE).read_text(encoding="utf-8")
    assert f"Ithax service on 127.0.0.1:{info.port}" in log


def test_a_second_launch_finds_the_running_service(
    started: tuple[Run, ServiceInfo], folders: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, info = started

    def no_start(*_args: object, **_kwargs: object) -> None:  # pragma: no cover - a failure
        raise AssertionError("a service was started although one answers")

    monkeypatch.setattr(launcher, "start_service", no_start)
    again = Run([*folders, "--print-url"])
    assert again.status == 0
    assert again.out.getvalue().strip() == interface_url(info)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
    return port


def test_a_stale_service_json_starts_a_new_service(folders: list[str], tmp_path: Path) -> None:
    """Spec 3 "Launcher": a file left by a service that has gone does not answer the probe,
    so it is never taken as a running service."""
    config_dir = tmp_path / "config"
    stale = ServiceInfo(
        port=free_port(), token="gone", pid=2**22 + 1, started="2026-01-01T00:00:00Z"
    )
    write_service_file(config_dir, stale)
    run = Run([*folders, "--print-url"])
    info = read_service_file(config_dir)
    try:
        assert run.status == 0, run.err.getvalue()
        assert info is not None and info != stale
        assert run.out.getvalue().strip() == interface_url(info)
    finally:
        if info is not None and info != stale:
            stop(info, config_dir)


def test_the_launcher_opens_the_browser_without_printing_the_token(
    started: tuple[Run, ServiceInfo], folders: list[str]
) -> None:
    _, info = started
    opened: list[str] = []

    def opener(url: str) -> bool:
        opened.append(url)
        return True

    run = Run(folders, opener)
    assert run.status == 0
    page = f"http://127.0.0.1:{info.port}/v1/ui/#code="
    assert [address[: len(page)] for address in opened] == [page]
    assert info.token not in run.out.getvalue() + opened[0]
    assert "--print-url" in run.out.getvalue()  # the way in for a page that is refused
    assert f"http://127.0.0.1:{info.port}/v1/ui/" in run.out.getvalue()


def test_the_browser_s_command_line_holds_a_code_and_never_the_token(
    started: tuple[Run, ServiceInfo], folders: list[str], tmp_path: Path
) -> None:
    """Acceptance row (#832): every user of the computer can read the arguments that a program
    was started with, so the token is in none of them. The browser is a program that writes
    down its own; what it was given opens the page once."""
    _, info = started
    script, seen = tmp_path / "browser.py", tmp_path / "seen"
    script.write_text(
        "import pathlib, sys\n"
        f"pathlib.Path({str(seen)!r}).write_text('\\n'.join(sys.orig_argv), 'utf-8')\n",
        encoding="utf-8",
    )
    browser = f"{shlex.quote(Path(sys.executable).as_posix())} {shlex.quote(script.as_posix())} %s"
    done = subprocess.run(
        [sys.executable, "-m", "ithax.launcher", *folders],
        env={**os.environ, "BROWSER": browser},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    arguments = seen.read_text(encoding="utf-8")
    assert info.token not in arguments + done.stdout + done.stderr
    address, _, code = arguments.splitlines()[-1].partition("#code=")
    assert address == f"http://127.0.0.1:{info.port}/v1/ui/"
    origin = f"http://127.0.0.1:{info.port}"
    with httpx2.Client(base_url=origin, trust_env=False, timeout=5) as page:
        answers = [page.post("/v1/page-codes/take", json={"code": code}) for _ in range(2)]
    assert [answer.status_code for answer in answers] == [200, 401]
    assert answers[0].json() == {"token": info.token}


def test_a_service_that_gives_no_code_opens_no_browser(
    started: tuple[Run, ServiceInfo], folders: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, info = started
    monkeypatch.setattr(launcher, "page_code", lambda _info: None)
    opened: list[str] = []
    run = Run(folders, opened.append)
    assert (run.status, opened) == (0, [])
    assert interface_url(info) in run.out.getvalue()


def test_without_a_browser_the_launcher_prints_the_whole_address(
    started: tuple[Run, ServiceInfo], folders: list[str]
) -> None:
    _, info = started
    run = Run(folders, lambda _url: False)
    assert run.status == 0
    assert interface_url(info) in run.out.getvalue()


def fake_command(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_a_service_that_fails_to_start_is_reported_with_its_log(
    folders: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        launcher, "service_command", lambda *_a: fake_command("print('broken'); exit(3)")
    )
    run = Run([*folders, "--print-url"])
    assert run.status == 1
    log = tmp_path / "config" / LOG_FILE
    assert str(log) in run.err.getvalue()
    assert "broken" in log.read_text(encoding="utf-8")
    assert run.out.getvalue() == ""


def test_the_log_limit_is_spec_3_s() -> None:
    assert MAX_LOG_BYTES == 8 * 2**20
    assert PREVIOUS_LOG_FILE == "service.log.1"


def test_a_log_over_the_limit_is_rotated_and_the_earlier_one_replaced(tmp_path: Path) -> None:
    """Acceptance row (M23h): ``service.log`` over the limit becomes ``service.log.1``,
    replacing an earlier one, and a new ``service.log`` is started."""
    log = tmp_path / LOG_FILE
    log.write_bytes(b"x" * (MAX_LOG_BYTES + 1))
    (tmp_path / PREVIOUS_LOG_FILE).write_bytes(b"older")
    rotate_log(log)
    assert not log.exists()
    assert (tmp_path / PREVIOUS_LOG_FILE).read_bytes() == b"x" * (MAX_LOG_BYTES + 1)


def test_a_log_within_the_limit_or_missing_is_kept(tmp_path: Path) -> None:
    log = tmp_path / LOG_FILE
    rotate_log(log)
    assert not log.exists() and not (tmp_path / PREVIOUS_LOG_FILE).exists()
    log.write_bytes(b"x" * MAX_LOG_BYTES)
    rotate_log(log)
    assert log.stat().st_size == MAX_LOG_BYTES
    assert not (tmp_path / PREVIOUS_LOG_FILE).exists()


def test_a_log_that_cannot_be_rotated_is_appended_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rotation is housekeeping: a failure keeps the old log rather than the service from
    starting."""
    log = tmp_path / LOG_FILE
    log.write_bytes(b"x" * (MAX_LOG_BYTES + 1))

    def refused(*_args: object) -> None:
        raise PermissionError

    monkeypatch.setattr(os, "replace", refused)
    rotate_log(log)
    assert log.stat().st_size == MAX_LOG_BYTES + 1


def test_a_held_service_lock_leaves_the_log_in_place(tmp_path: Path) -> None:
    """Finding 1 of the review of PR #663: a service that is starting, or running without
    answering, writes to this file, so it is not moved from under it."""
    log = tmp_path / LOG_FILE
    log.write_bytes(b"x" * (MAX_LOG_BYTES + 1))
    lock = take_lock(tmp_path / SERVICE_LOCK)
    try:
        rotate_log(log)
    finally:
        lock.release()
    assert log.stat().st_size == MAX_LOG_BYTES + 1
    assert not (tmp_path / PREVIOUS_LOG_FILE).exists()
    rotate_log(log)
    assert not log.exists()
    assert not is_held(tmp_path / SERVICE_LOCK)  # free again for the service


def test_a_second_launcher_rotating_at_the_same_moment_keeps_the_old_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Finding 1: the other launcher rotates, and its service writes a first line, between
    this one's look at the size and its rename; the old log must not be replaced by that."""
    old = b"x" * (MAX_LOG_BYTES + 1)
    log = tmp_path / LOG_FILE
    log.write_bytes(old)
    replace = os.replace
    others = [True]

    def raced(source: Path, target: Path) -> None:
        if others:
            others.clear()
            rotate_log(log)
            if not log.exists():
                log.write_bytes(b"new")
        replace(source, target)

    monkeypatch.setattr(os, "replace", raced)
    rotate_log(log)
    assert (tmp_path / PREVIOUS_LOG_FILE).read_bytes() == old


def test_a_launcher_waits_for_another_s_rotation_and_opens_the_new_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Second review of PR #663: the other launcher holds the lock and has not renamed the
    log yet; this one's service must not write to the file about to be renamed."""
    old = b"x" * (MAX_LOG_BYTES + 1)
    log = tmp_path / LOG_FILE
    log.write_bytes(old)
    lock = take_lock(tmp_path / SERVICE_LOCK)

    def the_other_finishes(_seconds: float) -> None:
        log.rename(tmp_path / PREVIOUS_LOG_FILE)
        lock.release()

    monkeypatch.setattr(time, "sleep", the_other_finishes)
    try:
        rotate_log(log)
    finally:
        lock.release()  # a second release does nothing
    with log.open("ab") as output:  # as ``start_service`` opens it
        output.write(b"new")
    assert log.read_bytes() == b"new"
    assert (tmp_path / PREVIOUS_LOG_FILE).read_bytes() == old


def test_a_log_rotated_while_the_lock_was_awaited_is_not_rotated_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The size is looked at again once the lock is held."""
    old = b"x" * (MAX_LOG_BYTES + 1)
    log = tmp_path / LOG_FILE
    log.write_bytes(old)

    def after_another(path: Path) -> RunLock:
        log.rename(tmp_path / PREVIOUS_LOG_FILE)
        log.write_bytes(b"new")
        return take_lock(path)

    monkeypatch.setattr(launcher, "take_lock", after_another)
    rotate_log(log)
    assert log.read_bytes() == b"new"
    assert (tmp_path / PREVIOUS_LOG_FILE).read_bytes() == old


def test_the_launcher_rotates_the_log_before_it_starts_a_service(
    folders: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / LOG_FILE).write_bytes(b"old\n" * (MAX_LOG_BYTES // 4 + 1))
    monkeypatch.setattr(launcher, "service_command", lambda *_a: fake_command("print('new')"))
    monkeypatch.setattr(launcher, "READY_WAIT_S", 0.5)  # the fake never answers
    run = Run([*folders, "--print-url"])
    assert run.status == 1
    launcher.DETACHED[-1].wait(30)  # its line is in the log once it has ended
    assert (config_dir / PREVIOUS_LOG_FILE).read_bytes().startswith(b"old\n")
    assert (config_dir / LOG_FILE).read_text(encoding="utf-8").strip() == "new"


@pytest.mark.parametrize("comes_back", [1, 5])
def test_another_build_that_was_first_after_the_wait_is_replaced_or_named(
    folders: list[str], monkeypatch: pytest.MonkeyPatch, comes_back: int
) -> None:
    """Review of #815: two builds started at once shared one service in silence."""
    other = ServiceInfo(41234, "other-token", 77, "now", "0.1.0", "f" * 40)
    build = this_build()
    own = ServiceInfo(41235, "own-token", 78, "now", build.version, build.commit)
    starts = iter([*[other] * comes_back, own])
    asked: list[int] = []
    monkeypatch.setattr(launcher, "running_service", lambda _folder: None)
    monkeypatch.setattr(launcher, "start_service", lambda *_args: None)
    monkeypatch.setattr(launcher, "wait_until_ready", lambda *_args: next(starts))

    def gone(_folder: Path, info: ServiceInfo, *, tries: int) -> str | None:
        assert info == other
        asked.append(tries)
        return "named" if tries == 2 else None

    monkeypatch.setattr(launcher, "replace_other_build", gone)
    run = Run([*folders, "--print-url"])
    if comes_back == 1:
        assert (run.status, asked) == (0, [0])
        assert run.out.getvalue().strip() == interface_url(own)
    else:
        assert (run.status, asked, run.out.getvalue()) == (1, [0, 1, 2], "")
        assert run.err.getvalue() == "named\n"


@pytest.mark.parametrize("code", ["exit(0)", "import time; time.sleep(60)"], ids=["exits", "hangs"])
def test_a_service_that_never_answers_is_given_up_after_the_wait(
    folders: list[str], monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    """A start that exits 0 may have found another service starting: the launcher keeps
    waiting for one to answer, up to the wait."""
    children: list[subprocess.Popen[bytes]] = []
    real_start = launcher.start_service

    def recording_start(*args: object, **kwargs: object) -> subprocess.Popen[bytes]:
        child = real_start(*args, **kwargs)  # type: ignore[arg-type]
        children.append(child)
        return child

    monkeypatch.setattr(launcher, "service_command", lambda *_a: fake_command(code))
    monkeypatch.setattr(launcher, "start_service", recording_start)
    monkeypatch.setattr(launcher, "READY_WAIT_S", 0.5)
    try:
        run = Run([*folders, "--print-url"])
    finally:
        for child in children:
            child.kill()
            child.wait()
    assert run.status == 1
    assert "did not answer within 0.5 s" in run.err.getvalue()


def test_the_service_command_passes_the_options_on(tmp_path: Path) -> None:
    command = service_command(tmp_path / "c", tmp_path / "d", tmp_path / "u", 5.0)
    assert command[:3] == [sys.executable, "-m", "ithax.service"]
    assert command[3:] == [
        "--config-dir",
        str(tmp_path / "c"),
        "--data-dir",
        str(tmp_path / "d"),
        "--ui-dir",
        str(tmp_path / "u"),
        "--idle-minutes",
        "5.0",
    ]
    assert service_command(tmp_path / "c", None, None, None)[3:] == [
        "--config-dir",
        str(tmp_path / "c"),
    ]


def test_detaching_differs_by_platform() -> None:
    assert detach_options("linux") == {"start_new_session": True}
    assert detach_options("darwin") == {"start_new_session": True}
    # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP: no console, and no Ctrl+C from ours.
    assert detach_options("win32") == {"creationflags": 0x00000008 | 0x00000200}


def test_waiting_ends_as_soon_as_the_service_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    info = ServiceInfo(port=1, token="t", pid=1, started="2026-01-01T00:00:00Z")
    answers = iter([None, None, info])
    monkeypatch.setattr(launcher, "running_service", lambda _dir: next(answers))
    child = subprocess.Popen(fake_command("import time; time.sleep(60)"))
    try:
        assert wait_until_ready(tmp_path, child, 30.0) == info
    finally:
        child.kill()
        child.wait()


def test_idle_minutes_must_be_zero_or_above() -> None:
    with pytest.raises(SystemExit) as refused:
        main(["--idle-minutes", "-1"])
    assert refused.value.code == 2


def test_the_module_entry_point_is_main() -> None:
    import ithax.launcher.__main__ as entry

    assert entry.main is main
