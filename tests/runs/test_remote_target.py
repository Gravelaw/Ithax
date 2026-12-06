"""The remote run target on this machine's side (spec 1 "Run targets"; M22, #433), with a
stand-in ``ssh`` (``fake_ssh.py``) that runs each command here: the check before a run
(E172), a run through ``python -m ithax.runs.remote_host``, a run-time issue, an engine
error, cancel, the time limit, a lost connection and a failed transfer. The same target
against a real sshd is ``test_remote_sshd.py`` (marker ``remote``)."""

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from dummy_adapters import DummyAdapter, IssueAdapter, SlowAdapter
from test_local_target import coffee_shop, file_bytes, log_text

import ithax
from ithax.engines.adapter import EngineAdapter
from ithax.files import atomic_write
from ithax.runs import remote
from ithax.runs.limits import Limits
from ithax.runs.remote import RemoteHost, RemoteRun, RemoteTarget, Ssh, host_problem
from ithax.runs.targets import LocalTarget, RunRefused

FAKE_SSH = Path(__file__).resolve().parent / "fake_ssh.py"


def remote_target(
    tmp_path: Path,
    adapter: EngineAdapter,
    destination: str = "testhost",
    **options: Any,
) -> LocalTarget:
    """A target whose ``remote`` runs go to ``destination`` through the stand-in ``ssh``,
    the runs' folder on the "host" being ``tmp_path/host``."""
    host = RemoteHost(destination, python=sys.executable, folder=str(tmp_path / "host"))
    ssh = Ssh(program=(sys.executable, str(FAKE_SSH)))
    return LocalTarget(
        tmp_path / "runs",
        adapters={adapter.name: adapter},
        remote=RemoteTarget(host, ssh),
        **options,
    )


@pytest.fixture(autouse=True)
def host_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    """The "host" knows the dummy adapter (``remote_site/sitecustomize.py``)."""
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "DummyAdapter")


def remote_document(**changes: Any) -> bytes:
    document = coffee_shop(**changes)
    document["run"]["target"] = "remote"
    return file_bytes(document)


def manifest(run: Any) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((run.folder / "manifest.json").read_text("utf-8"))
    return data


# --- settings and the ssh command ---------------------------------------------------------


def test_host_settings_are_checked_before_they_reach_a_shell() -> None:
    assert host_problem("me@build-1.example.org", "python3", "ithax-runs") is None
    assert host_problem("alias", "~/ithax/bin/python3", "~/runs here") is None
    assert host_problem("[::1]:22", "/usr/bin/python3.12", "/tmp/x") is None
    for destination in ("-oProxyCommand=x", "me@host;rm", "", 3, "a b"):
        assert "destination" in str(host_problem(destination, "python3", "r"))
    for python in ("python3; rm -rf ~", "py thon", "", None, "$(x)"):
        assert "Python command" in str(host_problem("host", python, "r"))
    for folder in ("", "a\nb", "a\0b", 3):
        assert "folder" in str(host_problem("host", "python3", folder))


def test_the_ssh_command_has_no_prompts_strict_host_keys_and_quoted_arguments() -> None:
    host = RemoteHost("me@host", python="~/py/bin/python3", folder="~/runs")
    command = Ssh(options=("-F", "config")).command(host, ["run", "~/runs/R 1/1", "--x"])
    cut = command.index("--")
    assert command[0] == "ssh" and command[cut + 1] == "me@host"
    assert "BatchMode=yes" in command and "StrictHostKeyChecking=yes" in command
    assert "ConnectTimeout=10" in command and command[cut - 2 : cut] == ["-F", "config"]
    assert command[cut + 2] == "~/py/bin/python3 -m ithax.runs.remote_host run '~/runs/R 1/1' --x"


# --- the check before a run (E172) ------------------------------------------------------


def refusal(target: LocalTarget, document: bytes) -> str:
    with pytest.raises(RunRefused) as caught:
        target.create(document, "base")
    [issue] = caught.value.issues
    assert issue.code == "E172" and issue.path == "/run/target"
    assert list((target.runs_root).glob("*")) == []
    return issue.message


def test_a_host_that_cannot_be_reached_refuses_the_run(tmp_path: Path) -> None:
    target = remote_target(tmp_path, DummyAdapter(), "unreachable")
    assert "could not connect or log in" in refusal(target, remote_document())
    target = remote_target(tmp_path, DummyAdapter(), "garbled")
    assert "Ithax did not answer" in refusal(target, remote_document())


def test_a_missing_ssh_or_a_silent_host_refuses_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = remote_target(tmp_path, DummyAdapter())
    assert target.remote is not None
    target.remote.ssh = Ssh(program=(str(tmp_path / "no-ssh"),))
    assert "ssh could not be started" in refusal(target, remote_document())
    monkeypatch.setattr(remote, "CHECK_TIMEOUT_S", 0.5)
    target = remote_target(tmp_path, DummyAdapter(), "silent")
    assert "did not answer in time" in refusal(target, remote_document())


def test_another_version_on_the_host_refuses_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Newer(DummyAdapter):
        version = "10.0.0"

    message = refusal(remote_target(tmp_path, Newer()), remote_document())
    assert "engine 'dummy' is 9.9.9, not 10.0.0" in message
    monkeypatch.setenv("ITHAX_TEST_VERSION", "0.0.1")
    message = refusal(remote_target(tmp_path, DummyAdapter()), remote_document())
    assert f"Ithax 0.0.1, not {ithax.__version__}" in message


def test_the_hosts_cores_are_the_runs_workers() -> None:
    adapter = DummyAdapter()
    host = RemoteHost("h")
    answer = {"product_version": ithax.__version__, "engines": {"dummy": "9.9.9"}}
    for cores, workers in ((8, 8), (0, 1), (2.5, 1), ("8", 1), (None, 1)):
        found = json.dumps({**answer, "cores": cores}).encode()
        assert remote._compare(host, 0, found, adapter) == (None, workers)
    issue, _ = remote._compare(host, 1, b"", adapter)
    assert issue is not None and "did not answer" in issue.message


# --- runs ----------------------------------------------------------------------------------


def test_a_run_goes_to_the_host_and_its_results_come_back(tmp_path: Path) -> None:
    run = remote_target(tmp_path, DummyAdapter()).create(remote_document(), "base")
    assert isinstance(run, RemoteRun)
    assert run.execute() == "done"
    data = manifest(run)
    assert data["target"] == "remote" and data["host"] == "testhost" and data["fraction"] == 1
    assert (run.folder / "summary.json").is_file()
    assert (run.folder / "tables" / "replications.parquet").is_file()
    log = log_text(run)
    assert "remote host testhost" in log and "memory limit is not enforced" in log
    assert "remote results received" in log
    assert list((tmp_path / "host").iterdir()) == [tmp_path / "host" / run.run_id]
    assert list((tmp_path / "host" / run.run_id).iterdir()) == []


def test_the_request_can_choose_remote_for_a_local_file(tmp_path: Path) -> None:
    run = remote_target(tmp_path, DummyAdapter()).create(
        file_bytes(coffee_shop()), "base", target="remote"
    )
    assert isinstance(run, RemoteRun)
    run.cancel()


def test_a_run_time_issue_crosses_ssh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "IssueAdapter")
    run = remote_target(tmp_path, IssueAdapter()).create(remote_document(), "base")
    assert run.execute() == "failed"
    error = manifest(run)["error"]
    assert error["code"] == "E196" and error["component"] == "loop"
    assert "run stopped with E196" in log_text(run)
    assert not (tmp_path / "host" / run.run_id / "1").exists()


def test_an_engine_error_on_the_host_is_e190(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "FailingAdapter")
    run = remote_target(tmp_path, DummyAdapter()).create(remote_document(), "base")
    assert run.execute() == "failed"
    error = manifest(run)["error"]
    assert error["code"] == "E190" and "4711" not in error["message"]
    assert "secret engine detail 4711" in log_text(run)


def test_a_lost_connection_or_a_failed_transfer_is_e190(tmp_path: Path) -> None:
    run = remote_target(tmp_path / "a", DummyAdapter(), "dropping").create(
        remote_document(), "base"
    )
    assert run.execute() == "failed" and manifest(run)["error"]["code"] == "E190"
    assert "the SSH connection failed" in log_text(run)
    run = remote_target(tmp_path / "b", DummyAdapter(), "nosend").create(remote_document(), "base")
    assert run.execute() == "failed" and manifest(run)["error"]["code"] == "E190"
    assert "bringing the results back failed" in log_text(run)
    run = remote_target(tmp_path / "c", DummyAdapter(), "badsend").create(remote_document(), "base")
    assert run.execute() == "failed" and "bringing the results back failed" in log_text(run)
    assert not (run.folder / "received").exists()


def test_cancel_stops_the_host_worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "SlowAdapter")
    run = remote_target(tmp_path, SlowAdapter(), on_progress=lambda run, *_: run.cancel())
    created = run.create(remote_document(), "base")
    assert created.execute() == "cancelled"
    assert "stopping the remote worker" in log_text(created)
    assert not (tmp_path / "host" / created.run_id / "1").exists()
    assert not (created.folder / "summary.json").exists()


def test_a_worker_that_ignores_cancel_is_ended_after_the_grace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "StubbornAdapter")
    target = remote_target(
        tmp_path, DummyAdapter(), cancel_grace_s=0.5, on_progress=lambda run, *_: run.cancel()
    )
    run = target.create(remote_document(), "base")
    assert run.execute() == "cancelled"


def test_the_time_limit_is_e192(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "SlowAdapter")
    target = remote_target(tmp_path, SlowAdapter(), limits=Limits(time_s=1.0))
    run = target.create(remote_document(), "base")
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E192"
    assert "time limit exceeded" in log_text(run)


def test_lines_that_are_not_reports_are_left_out(tmp_path: Path) -> None:
    run = remote_target(tmp_path, DummyAdapter()).create(remote_document(), "base")
    assert isinstance(run, RemoteRun)
    for line in (b"\n", b"not json\n", b"[1]\n", b'{"type": "progress"}\n'):
        assert run._read_line(line) is None
    assert run._read_line(b'{"type": "issue", "issue": 3}\n') is None
    assert run._read_line(b'{"type": "other", "issue": {}}\n') is None
    assert not remote._is_issue({"code": "E196", "path": "", "message": "m", "hint": 3})
    assert not remote._is_issue(
        {"code": "E196", "component": 3, "path": "", "message": "m", "hint": "h"}
    )
    assert manifest(run)["fraction"] == 0
    run.cancel()


def test_ssh_gone_after_the_check_or_a_stuck_host_fails_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = remote_target(tmp_path / "a", DummyAdapter())
    run = target.create(remote_document(), "base")
    assert target.remote is not None
    target.remote.ssh = Ssh(program=(str(tmp_path / "no-ssh"),))
    assert run.execute() == "failed" and manifest(run)["error"]["code"] == "E190"
    assert "ssh could not be started" in log_text(run)
    monkeypatch.setattr(remote, "REMOVE_TIMEOUT_S", 0.5)
    run = remote_target(tmp_path / "b", DummyAdapter(), "stuck").create(remote_document(), "base")
    assert run.execute() == "failed"
    assert "was not removed" in log_text(run)


def test_a_connection_that_does_not_end_is_killed() -> None:
    sleeper = [sys.executable, "-c", "import time; time.sleep(30)"]
    connection = remote._Connection(sleeper, b"")
    assert connection.end(0.2) == -9


def test_ci_runs_the_remote_tests_against_an_sshd() -> None:
    """Spec 1's acceptance row for ``remote`` runs in CI: the job ``remote`` installs
    ``openssh-server`` and runs the marker, and all-green needs it (M22, #433)."""
    workflow = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "checks.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "openssh-server" in text and "python -m pytest -m remote tests/runs" in text
    assert "decisions, remote]" in text
    assert 'ITHAX_REQUIRE_REMOTE: "1"' in text  # there a missing sshd fails, not skips
    script = (workflow.parents[2] / "scripts" / "check.sh").read_text(encoding="utf-8")
    assert "pytest -m remote tests/runs" in script and "remote target: SKIPPED" in script


def test_the_run_connection_sends_a_line_every_heartbeat(monkeypatch: pytest.MonkeyPatch) -> None:
    """The host's lease stops a run whose input goes silent (the review of #448), so the
    connection writes a line every ``HEARTBEAT_S`` after the archive."""
    monkeypatch.setattr(remote, "HEARTBEAT_S", 0.05)
    echo = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read(8))"]
    connection = remote._Connection(echo, b"abc")
    received = b"".join(iter(lambda: connection.lines.get(timeout=10), None))
    assert received == b"3\nabc\n\n\n"
    assert connection.end(5) == 0


# --- the run's teardown, on every way out (the review of #481) ----------------------------


def processes_naming(text: str) -> list[int]:
    """The live processes whose command line holds ``text``."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry / "cmdline").read_bytes()
            state = (entry / "stat").read_text().rsplit(")", 1)[1].split()[0]
        except OSError:
            continue
        if text.encode() in command and state != "Z":
            found.append(int(entry.name))
    return found


def test_a_hook_that_raises_ends_the_connection_and_removes_the_host_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "SlowAdapter")

    def raising(run: Any, *_: object) -> None:
        raise RuntimeError("a progress hook failed")

    run = remote_target(tmp_path, SlowAdapter(), on_progress=raising).create(
        remote_document(), "base"
    )
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E190"
    host_run = tmp_path / "host" / run.run_id
    assert not (host_run / "1").exists()
    assert processes_naming(str(host_run)) == []
    assert not (run.folder / "worker.lock").exists()


class BigInput(DummyAdapter):
    """The dummy adapter with 1 MiB more input, more than a pipe holds."""

    def translate(self, model: Any, experiment_id: str | None, workdir: Path) -> None:
        super().translate(model, experiment_id, workdir)
        atomic_write(workdir / "big.bin", bytes(1 << 20))


@pytest.mark.parametrize("stop", ["cancel", "time limit"])
def test_a_host_that_never_reads_cannot_hold_up_a_stop(tmp_path: Path, stop: str) -> None:
    """The review of #481: the archive's write blocks on a host that does not read, and a
    stop must not wait for it: the run ends within the graces and a margin."""
    limits = Limits(time_s=1.0) if stop == "time limit" else Limits()
    target = remote_target(
        tmp_path, BigInput(), "deaf", cancel_grace_s=0.5, kill_grace_s=0.5, limits=limits
    )
    run = target.create(remote_document(), "base")
    ending = threading.Thread(target=run.execute)
    ending.start()
    deadline = time.monotonic() + 30
    while "remote worker started" not in log_text(run):  # bound: the 30 s deadline
        assert time.monotonic() < deadline
        time.sleep(0.02)  # sleep: polling the log, with a deadline
    asked = time.monotonic()
    if stop == "cancel":
        assert run.cancel()
    ending.join(15)
    assert not ending.is_alive()
    took = time.monotonic() - asked
    # The graces (0.5 s each), up to three bounded joins of 0.5 s and one `remove` round
    # trip through the Python stand-in, with room for a loaded machine.
    assert took < (3.0 if stop == "time limit" else 1.0) + 5.0, took
    assert manifest(run)["state"] == ("cancelled" if stop == "cancel" else "failed")
    assert not (run.folder / "worker.lock").exists()


def test_stop_never_waits_for_a_blocked_write() -> None:
    deaf = [sys.executable, "-c", "import time; time.sleep(60)"]
    connection = remote._Connection(deaf, bytes(1 << 20))
    time.sleep(0.2)  # sleep: lets the writer block on the full pipe, not a wait
    started = time.monotonic()
    connection.stop()
    assert time.monotonic() - started < 0.5
    assert connection.end(0.5) == -9


def test_nothing_is_written_once_stopped() -> None:
    reader = [sys.executable, "-c", "import sys; sys.stdin.buffer.read()"]
    connection = remote._Connection(reader, b"")
    connection.stop()
    assert connection._write(b"late") is False
    assert connection.end(5) == 0


def _raising(run: Any, *_: object) -> None:
    raise RuntimeError("a progress hook failed")


def _cancelling(run: Any, *_: object) -> None:
    run.cancel()


#: Every way a remote run ends: the host adapter, the destination, the target's options,
#: the final state and the error code (None when done or cancelled). A new way out is one
#: more row (the reviews of #481: the host's folder was left behind on two of them).
ENDINGS: dict[str, tuple[str, str, dict[str, Any], str, str | None]] = {
    "finished": ("DummyAdapter", "testhost", {}, "done", None),
    "send fails": ("DummyAdapter", "nosend", {}, "failed", "E190"),
    "results unusable": ("DummyAdapter", "badsend", {}, "failed", "E190"),
    "connection lost": ("DummyAdapter", "dropping", {}, "failed", "E190"),
    "engine error": ("FailingAdapter", "testhost", {}, "failed", "E190"),
    "run-time issue": ("IssueAdapter", "testhost", {}, "failed", "E196"),
    "hook raises": ("SlowAdapter", "testhost", {"on_progress": _raising}, "failed", "E190"),
    "cancel": ("SlowAdapter", "testhost", {"on_progress": _cancelling}, "cancelled", None),
    "time limit": ("SlowAdapter", "testhost", {"limits": Limits(time_s=1.0)}, "failed", "E192"),
}


@pytest.mark.parametrize("ending", list(ENDINGS))
def test_every_ending_removes_the_host_folder_and_releases_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    host_adapter, destination, options, state, code = ENDINGS[ending]
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", host_adapter)
    adapter = IssueAdapter() if host_adapter == "IssueAdapter" else DummyAdapter()
    run = remote_target(tmp_path, adapter, destination, **options).create(remote_document(), "base")
    assert run.execute() == state
    found = manifest(run)
    assert found["state"] == state
    assert (found.get("error") or {}).get("code") == code
    host_run = tmp_path / "host" / run.run_id
    assert not (host_run / "1").exists(), log_text(run)
    assert processes_naming(str(host_run)) == []
    assert not (run.folder / "worker.lock").exists()


def _fails_when(prefix: str) -> Any:
    """A ``log`` that raises ``OSError`` for a line starting with ``prefix``."""
    original = RemoteRun.log

    def log(self: RemoteRun, text: str) -> None:
        if text.startswith(prefix):
            raise OSError(f"log.txt could not be written: {prefix}")
        original(self, text)

    return log


def _raises(*_: object, **__: object) -> Any:
    raise OSError("injected")


#: Every step a remote run takes after ssh starts, each made to raise OSError in turn (the
#: reviews of #481): what is patched, and its replacement. A new step is one more row.
STEPS: dict[str, tuple[Any, str, Any]] = {
    "startup log": (RemoteRun, "log", _fails_when("remote worker started")),
    "progress and manifest": (RemoteRun, "_record_progress", _raises),
    "reading a line": (RemoteRun, "_read_line", _raises),
    "end log": (RemoteRun, "log", _fails_when("remote worker ended")),
    "outcome": (RemoteRun, "_outcome", _raises),
    "standard error": (remote._Connection, "error_text", _raises),
    "send": (RemoteRun, "_fetch", _raises),
    "unpack": (remote, "unpack", _raises),
    "results log": (RemoteRun, "log", _fails_when("remote results received")),
}


@pytest.mark.parametrize("step", list(STEPS))
def test_a_step_that_raises_leaves_no_ssh_no_writer_and_no_host_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    owner, name, replacement = STEPS[step]
    monkeypatch.setattr(owner, name, replacement)
    run = remote_target(tmp_path, DummyAdapter()).create(remote_document(), "base")
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E190"
    host_run = tmp_path / "host" / run.run_id
    assert not (host_run / "1").exists(), log_text(run)
    assert processes_naming(str(host_run)) == []
    assert not [thread for thread in threading.enumerate() if thread.name == remote.SENDER]
    assert not (run.folder / "worker.lock").exists()


def test_a_removal_that_raises_hides_nothing_of_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The one step whose failure leaves the host's folder: removing it. The run still ends,
    ssh and its writer are gone, and the lock is released."""
    monkeypatch.setattr(RemoteRun, "_remove", _raises)
    run = remote_target(tmp_path, DummyAdapter(), "dropping").create(remote_document(), "base")
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E190"
    assert processes_naming(str(tmp_path / "host" / run.run_id)) == []
    assert not [thread for thread in threading.enumerate() if thread.name == remote.SENDER]
    assert not (run.folder / "worker.lock").exists()


@pytest.mark.parametrize("stop", ["cancel", "time limit"])
def test_a_stalled_download_cannot_hold_up_a_stop(tmp_path: Path, stop: str) -> None:
    """The review of #481: bringing the results back is supervised like the run itself,
    so a cancel or the time limit ends a stalled download within the kill grace."""
    target = remote_target(tmp_path, DummyAdapter(), "slowsend", kill_grace_s=0.5)
    run = target.create(remote_document(), "base")
    ending = threading.Thread(target=run.execute)
    ending.start()
    deadline = time.monotonic() + 30
    while "remote worker ended" not in log_text(run):  # bound: the 30 s deadline
        assert time.monotonic() < deadline
        time.sleep(0.02)  # sleep: polling the log, with a deadline
    asked = time.monotonic()
    if stop == "cancel":
        assert run.cancel()
    else:  # the limit passes during the download, not before it
        target.limits = Limits(time_s=0.001)
    ending.join(20)
    assert not ending.is_alive()
    assert time.monotonic() - asked < 3.0
    found = manifest(run)
    assert found["state"] == ("cancelled" if stop == "cancel" else "failed")
    if stop == "time limit":
        assert found["error"]["code"] == "E192"
    host_run = tmp_path / "host" / run.run_id
    assert not (host_run / "1").exists()
    assert processes_naming(str(host_run)) == []
    assert not (run.folder / "worker.lock").exists()


def test_a_connection_that_fails_to_set_up_kills_its_ssh(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_descriptor(_: int) -> int:
        raise OSError("no descriptor left")

    monkeypatch.setattr(os, "dup", no_descriptor)
    sleeper = [sys.executable, "-c", "import time; time.sleep(30)  # ithax-setup-4711"]
    with pytest.raises(OSError, match="no descriptor"):
        remote._Connection(sleeper, b"")
    deadline = time.monotonic() + 5
    while processes_naming("ithax-setup-4711"):  # bound: the 5 s deadline
        assert time.monotonic() < deadline
        time.sleep(0.02)  # sleep: polling for the killed process, with a deadline


def test_a_download_past_its_timeout_fails_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(remote, "TRANSFER_TIMEOUT_S", 0.5)
    run = remote_target(tmp_path, DummyAdapter(), "slowsend", kill_grace_s=0.5).create(
        remote_document(), "base"
    )
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E190"
    assert "the download took more than 0.5 s" in log_text(run)
    assert not (tmp_path / "host" / run.run_id / "1").exists()
    assert not (run.folder / "worker.lock").exists()
