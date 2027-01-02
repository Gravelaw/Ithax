"""The remote run target on this machine's side (spec 1 "Run targets"; M22, #433), with a
stand-in ``ssh`` (``fake_ssh.py``) that runs each command here: the check before a run
(E172), a run through ``python -m ithax.runs.remote_host``, a run-time issue, an engine
error, cancel, the time limit, a lost connection and a failed transfer. The same target
against a real sshd is ``test_remote_sshd.py`` (marker ``remote``)."""

import errno
import io
import json
import os
import re
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

import dummy_adapters
import pytest
from dummy_adapters import (
    STEP_RECORD,
    CollectFailingAdapter,
    DummyAdapter,
    IssueAdapter,
    PidAdapter,
    SlowAdapter,
)
from test_local_target import cancel_at, coffee_shop, file_bytes, log_text, wait_for

import ithax
from ithax.code_digest import code_sha256
from ithax.engines.adapter import EngineAdapter
from ithax.files import atomic_write
from ithax.model.issues import Issue
from ithax.runs import remote, targets
from ithax.runs.host_folders import HostFolders
from ithax.runs.limits import Limits
from ithax.runs.remote import RemoteHost, RemoteRun, RemoteTarget, Ssh, host_problem
from ithax.runs.remote_host import MAX_WORKERS, unpack
from ithax.runs.run_child import RECEIVED_ARCHIVE, RECEIVED_FOLDER
from ithax.runs.targets import LocalTarget, RunRefused
from processes import kill_quietly, process_ended, processes_naming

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
        remote=RemoteTarget(host, HostFolders(tmp_path / "remote-folders"), ssh),
        **options,
    )


@pytest.fixture(autouse=True)
def host_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    """The "host" knows the dummy adapter (``remote_site/sitecustomize.py``)."""
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "DummyAdapter")


#: The answers of checks that passed, by everything the answer depends on (#574).
CHECKED: dict[tuple[object, ...], tuple[Issue | None, int]] = {}


@pytest.fixture
def real_check() -> None:
    """Asked for by a test that counts or breaks the check's own processes and threads."""


@pytest.fixture(autouse=True)
def checked_once(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """A host is checked once per worker (#574): a check that passed is answered from
    ``CHECKED`` afterwards, so each run starts two Python processes fewer. The answer
    depends on the host adapter's name and version, not on which dummy class it is. A check
    that refuses always runs, so every refusal is still the stand-in ssh's own answer."""
    if "real_check" in request.fixturenames:
        return
    check = RemoteTarget.check

    def cached(
        self: RemoteTarget, adapter: EngineAdapter, *, requested: bool = False
    ) -> tuple[Issue | None, int]:
        on_host = getattr(dummy_adapters, os.environ["ITHAX_TEST_ADAPTER"])
        key = (
            self.host.destination,
            self.ssh.program,
            on_host.name,
            on_host.version,
            os.environ.get("ITHAX_TEST_VERSION"),
            adapter.name,
            adapter.version,
        )
        if key not in CHECKED:
            answer = check(self, adapter, requested=requested)
            if answer[0] is not None:
                return answer
            CHECKED[key] = answer
        return CHECKED[key]

    monkeypatch.setattr(RemoteTarget, "check", cached)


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
    for folder in ("", "a\nb", "a\0b", 3, "-runs"):  # "-runs": an option to the host's parser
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


def refusal(target: LocalTarget, document: bytes, *, requested: str | None = None) -> str:
    """The message of the E172 refusal, at the field that chose the target."""
    with pytest.raises(RunRefused) as caught:
        target.create(document, "base", target=requested)
    [issue] = caught.value.issues
    assert issue.code == "E172"
    assert "restart the engine service" in issue.hint  # it reads the host when it starts
    assert issue.path == ("/run/target" if requested is None else "/target")
    assert list((target.runs_root).glob("*")) == []
    return issue.message


def test_a_host_that_cannot_be_reached_refuses_the_run(tmp_path: Path) -> None:
    target = remote_target(tmp_path, DummyAdapter(), "unreachable")
    assert "could not connect or log in" in refusal(target, remote_document())
    target = remote_target(tmp_path, DummyAdapter(), "garbled")
    assert "Ithax did not answer" in refusal(target, remote_document())


@pytest.mark.parametrize("destination", ["unreachable", "garbled"])
def test_a_failed_check_of_a_target_the_request_chose_is_at_target(
    tmp_path: Path, destination: str
) -> None:
    """The review of #481: the request's ``target`` chose the host, so E172 points at it,
    not at the file's ``run.target`` (which says ``local`` here)."""
    target = remote_target(tmp_path, DummyAdapter(), destination)
    refusal(target, file_bytes(coffee_shop()), requested="remote")
    refusal(target, remote_document(), requested="remote")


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
    answer = {
        "product_version": ithax.__version__,
        "code_sha256": code_sha256(),
        "engines": {"dummy": "9.9.9"},
    }
    cases = ((8, 8), (0, 1), (2.5, 1), ("8", 1), (None, 1), (4096, MAX_WORKERS))
    for cores, workers in cases:
        found = json.dumps({**answer, "cores": cores}).encode()
        read = remote._read_answer(0, found)
        assert (read.problem, read.lacks(adapter), read.cores) == (None, None, workers)
    assert "did not answer" in str(remote._read_answer(1, b"").problem)


def test_a_host_with_another_build_of_the_same_version_is_refused() -> None:
    """#1019: every build between two releases calls itself by the same version."""
    answer = {"product_version": ithax.__version__, "engines": {"dummy": "9.9.9"}, "cores": 8}
    for digest, build in (({}, "an older build"), ({"code_sha256": "0" * 64}, "another build")):
        found = remote._read_answer(0, json.dumps({**answer, **digest}).encode())
        assert f"it has {build} of Ithax {ithax.__version__}; install the same" in str(
            found.problem
        )


def test_a_remote_run_records_how_many_replications_the_host_runs_at_once(tmp_path: Path) -> None:
    """#739: the host's cores, not this machine's workers, nor the fewer runs asked for."""
    remote_run = remote_target(tmp_path, DummyAdapter()).create(
        remote_document(replications=2), "base"
    )
    assert isinstance(remote_run, RemoteRun)
    remote_run._workers = 7
    remote_run._record_progress(0.0, "")
    assert manifest(remote_run)["replicating"]["at_once"] == 7
    remote_run.cancel()


# --- runs ----------------------------------------------------------------------------------


@pytest.mark.measures_children
def test_a_run_goes_to_the_host_and_its_results_come_back(tmp_path: Path) -> None:
    run = remote_target(tmp_path, PidAdapter()).create(remote_document(), "base")
    assert isinstance(run, RemoteRun)
    assert run.execute() == "done"
    # What came back is read by the run's driver, which also translated, never here (#565).
    steps = [run.engine_folder / STEP_RECORD.format(step) for step in ("translate", "collect")]
    [driver] = {json.loads(step.read_text(encoding="utf-8")) for step in steps}
    assert driver != os.getpid() and f"driver started, process {driver}" in log_text(run)
    data = manifest(run)
    assert data["target"] == "remote" and data["host"] == "testhost" and data["fraction"] == 1
    assert (run.folder / "summary.json").is_file()
    assert (run.folder / "tables" / "replications.parquet").is_file()
    log = log_text(run)
    assert "remote host testhost" in log
    assert "memory limit is not enforced on the host, only on the run's driver" in log
    assert "remote results received" in log
    assert list((tmp_path / "host").iterdir()) == [tmp_path / "host" / run.run_id]
    assert list((tmp_path / "host" / run.run_id).iterdir()) == []


@pytest.mark.measures_children
def test_a_collect_that_fails_after_the_host_s_run_is_e190(tmp_path: Path) -> None:
    run = remote_target(tmp_path, CollectFailingAdapter()).create(remote_document(), "base")
    assert run.execute() == "failed"
    error = manifest(run)["error"]
    assert error["code"] == "E190" and "collect detail 42" not in error["message"]
    log = log_text(run)
    assert "collect raised" in log and "collect detail 42" in log
    assert not (run.folder / "summary.json").exists()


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
    assert host_folder_gone(tmp_path, run), log_text(run)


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


def test_an_issue_line_that_holds_no_issue_is_e190(tmp_path: Path) -> None:
    """The host's own line, malformed, ends the run as any other unreadable answer does, with
    the host's status and standard error in ``log.txt`` and no exception of ours (#568)."""
    run = remote_target(tmp_path, DummyAdapter(), "badissue").create(remote_document(), "base")
    assert run.execute() == "failed" and manifest(run)["error"]["code"] == "E190"
    log = log_text(run)
    assert "the remote worker ended with status 4:\nwhat the host's worker said" in log
    assert "Traceback" not in log


def host_folder_gone(tmp_path: Path, run: Any) -> bool:
    """Whether the run's folder is gone from the host once the host's own processes have ended,
    which is the signal waited for: a run being stopped waits for them only so long, and on a
    loaded machine they outlast it (#666)."""
    host_run = tmp_path / "host" / run.run_id
    return nothing_left(str(host_run)) and not (host_run / "1").exists()


def test_cancel_stops_the_host_worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "SlowAdapter")
    run = remote_target(tmp_path, SlowAdapter(), on_progress=lambda run, *_: run.cancel())
    created = run.create(remote_document(), "base")
    assert created.execute() == "cancelled"
    assert "stopping the remote worker" in log_text(created)
    assert host_folder_gone(tmp_path, created), log_text(created)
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
    for fraction in ("1.5", "-0.1", "true", "1" + "0" * 400):  # the review of #481
        text = '{"type": "progress", "fraction": ' + fraction + ', "message": "m"}\n'
        assert run._read_line(text.encode()) is None
    assert run._read_line(b'{"type": "issue", "issue": 3}\n') is None
    assert run._read_line(b'{"type": "other", "issue": {}}\n') is None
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
    target = remote_target(tmp_path / "b", DummyAdapter(), "stuck", kill_grace_s=0.5)
    run = target.create(remote_document(), "base")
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
    assert "decisions, remote, windows" in text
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


#: How long the stand-in host's own processes may take to end after the run has: they see
#: the end of their input and stop, as a real host's helper does, but each is a Python start
#: that a loaded machine can slow.
HOST_ENDS_WITHIN_S = 15.0


def nothing_left(text: str) -> bool:
    """Whether every process whose command line holds ``text`` ends within
    ``HOST_ENDS_WITHIN_S``. The ssh stand-in itself is reaped by the run; what may linger
    briefly is the host side it started, which ends on the end of its input."""
    deadline = time.monotonic() + HOST_ENDS_WITHIN_S
    while processes_naming(text):  # bound: HOST_ENDS_WITHIN_S
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)  # sleep: polling for the processes' end, with a deadline
    return True


#: How long a proxy killed with its ssh's group may take to be gone: a SIGKILL's delivery.
PROXY_ENDS_WITHIN_S = 1.0


def gone_within(text: str, seconds: float) -> bool:
    """Whether no process whose command line holds ``text`` is left within ``seconds``."""
    deadline = time.monotonic() + seconds
    while processes_naming(text):  # bound: seconds
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)  # sleep: polling for the processes' end, with a deadline
    return True


def no_threads_left() -> bool:
    """Whether no writer is alive now, and every reader of an ssh child ends within
    ``HOST_ENDS_WITHIN_S``: a reader ends at the end of its pipe, which the stand-in host's
    own processes may hold briefly after ssh is reaped."""
    if any(thread.name == remote.SENDER for thread in threading.enumerate()):
        return False
    deadline = time.monotonic() + HOST_ENDS_WITHIN_S
    while any(thread.name == remote.READER for thread in threading.enumerate()):
        if time.monotonic() >= deadline:  # bound: HOST_ENDS_WITHIN_S
            return False
        time.sleep(0.05)  # sleep: polling for the readers' end, with a deadline
    return True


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
    assert host_folder_gone(tmp_path, run), log_text(run)
    assert not (run.folder / "worker.lock").exists()


class BigInput(DummyAdapter):
    """The dummy adapter with 1 MiB more input, more than a pipe holds."""

    def translate(self, model: Any, experiment_id: str | None, workdir: Path) -> None:
        super().translate(model, experiment_id, workdir)
        atomic_write(workdir / "big.bin", bytes(1 << 20))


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
    "issue unreadable": ("DummyAdapter", "badissue", {}, "failed", "E190"),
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
    assert not (run.folder / "received.tar").exists()
    found = manifest(run)
    assert found["state"] == state
    assert (found.get("error") or {}).get("code") == code
    assert host_folder_gone(tmp_path, run), log_text(run)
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
    assert processes_naming(str(host_run), "fake_ssh.py") == []  # ssh: reaped at once
    assert host_folder_gone(tmp_path, run), log_text(run)
    assert no_threads_left()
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
    assert nothing_left(str(tmp_path / "host" / run.run_id))
    assert no_threads_left()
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
    assert host_folder_gone(tmp_path, run), log_text(run)
    assert not (run.folder / "worker.lock").exists()


def test_a_check_that_answers_too_much_is_e172(tmp_path: Path) -> None:
    with pytest.raises(RunRefused) as refused:
        remote_target(tmp_path, DummyAdapter(), "chatty").create(remote_document(), "base")
    (issue,) = [issue for issue in refused.value.issues if issue.code == "E172"]
    assert f"it sent more than {remote.MAX_ANSWER_BYTES:,} bytes" in issue.message


def test_results_larger_than_the_limit_fail_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#561: the archive goes to disk, and no more of it than the limit."""
    monkeypatch.setattr(remote, "ARCHIVE_LIMIT", 2**20)
    monkeypatch.setattr(RemoteTarget, "check", lambda *_, **__: (None, 1))
    run = remote_target(tmp_path, DummyAdapter(), "chatty").create(remote_document(), "base")
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E190"
    assert "it sent more than 1,048,576 bytes" in log_text(run)
    assert not (run.folder / "received.tar").exists()
    assert not (run.folder / "received").exists()
    assert host_folder_gone(tmp_path, run), log_text(run)
    assert no_threads_left()


def test_results_the_disk_has_no_room_for_fail_the_run_with_e560(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#812: the disk of this machine, not the host's."""

    class Full(io.BytesIO):
        def write(self, _: Any) -> int:
            raise OSError(errno.ENOSPC, "No space left on device")

    real = remote._Output.read

    def read(output: remote._Output, stream: Any) -> None:
        output.file = Full()
        real(output, stream)

    monkeypatch.setattr(RemoteTarget, "check", lambda *_, **__: (None, 1))
    monkeypatch.setattr(remote._Output, "read", read)
    run = remote_target(tmp_path, DummyAdapter()).create(remote_document(), "base")
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E560"
    assert "No space left on device" in log_text(run)
    assert no_threads_left()


def test_results_that_did_not_all_arrive_fail_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An archive cut between two files unpacks without an error, so its end is checked."""

    def cut(output: remote._Output, stream: Any) -> None:
        with stream:
            output.file.write(stream.read()[:1536])  # ``engine/`` alone, with its times

    monkeypatch.setattr(RemoteTarget, "check", lambda *_, **__: (None, 1))
    monkeypatch.setattr(remote._Output, "read", cut)
    run = remote_target(tmp_path, DummyAdapter()).create(remote_document(), "base")
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E190"
    assert "its output did not" in log_text(run)


@pytest.mark.parametrize("stop", ["cancel", "time limit"])
@pytest.mark.parametrize("step", ["unpack", "move"])
def test_a_stop_while_the_results_are_put_in_place_ends_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, stop: str
) -> None:
    """Review of #721: the unpacking and the move after it look for a cancel and the limit."""
    moved: list[object] = []
    monkeypatch.setattr(remote, "_move", lambda *paths: moved.append(paths))
    run = remote_target(tmp_path, DummyAdapter()).create(remote_document(), "base")
    assert isinstance(run, RemoteRun)

    def stopping(file: Any, folder: Path, go_on: Any) -> None:
        if step == "move":
            unpack(file, folder, go_on)
        if stop == "cancel":
            assert run.cancel()
        else:
            run._target.limits = Limits(time_s=0.001)
        if step == "unpack":
            unpack(file, folder, go_on)

    monkeypatch.setattr(remote, "unpack", stopping)
    assert run.execute() == ("cancelled" if stop == "cancel" else "failed")
    if stop == "time limit":
        assert manifest(run)["error"]["code"] == "E192"
    assert "bringing the results back was stopped" in log_text(run)
    assert moved == []
    assert not (run.folder / RECEIVED_ARCHIVE).exists()
    assert not (run.folder / RECEIVED_FOLDER).exists()
    assert host_folder_gone(tmp_path, run), log_text(run)


def test_output_the_disk_does_not_take_is_a_problem_not_a_lost_thread() -> None:
    class Full(io.BytesIO):
        def write(self, _: Any) -> int:
            raise OSError("No space left on device")

    output = remote._Output(Full(), 100)
    stream = io.BytesIO(b"abc")
    output.read(stream)
    assert output.problem == "what it sent could not be kept: No space left on device"
    assert stream.closed


def test_a_flood_of_lines_waits_to_be_followed_and_none_is_too_long(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#561: what a host sends faster than it is followed stays with the host."""
    monkeypatch.setattr(remote, "MAX_LINE_BYTES", 1000)
    code = "print('y' * 2500); [print(n) for n in range(1000)]"
    connection = remote._Connection([sys.executable, "-c", code], b"")
    wait_for(connection.lines.full, 30)
    assert connection.lines.maxsize == remote.MAX_LINES_WAITING
    lines = list(iter(lambda: connection.lines.get(timeout=30), None))
    assert [len(line) for line in lines[:3]] == [1000, 1000, 501]
    assert lines[3:] == [b"%d\n" % n for n in range(1000)]
    assert connection.end(5.0) == 0
    assert no_threads_left()


def test_a_flood_nobody_follows_ends_with_the_connection() -> None:
    code = "import itertools; [print(n) for n in itertools.count()]"
    connection = remote._Connection([sys.executable, "-c", code], b"")
    wait_for(connection.lines.full, 30)
    connection.end(0.2)
    assert no_threads_left()


#: Every phase of a remote run in which the host can stall (the review of #481): the
#: stand-in host, the host's adapter, and the log line after which the stall has begun.
PHASES: dict[str, tuple[str, str, str]] = {
    "upload": ("deaf", "BigInput", "remote worker started"),
    "follow": ("deaf", "DummyAdapter", "remote worker started"),
    "download": ("slowsend", "DummyAdapter", "remote worker ended"),
    "remove": ("deafstuck", "DummyAdapter", "remote worker started"),
    # The run fails (ssh's 255) and its removal starts under the 30 s limit; the stop comes
    # during it, and the run ends as it already had: failed, E190 (the review of #481).
    "remove after a failure": ("stuck", "DummyAdapter", "remote worker ended"),
}


@pytest.mark.parametrize("stop", ["cancel", "time limit"])
@pytest.mark.parametrize("phase", list(PHASES))
def test_a_stall_in_any_phase_cannot_hold_up_a_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, stop: str
) -> None:
    """The host stalls in ``phase``; a cancel, or the time limit, ends the run within its
    stop bound (``RemoteRun.stop_bound_s``: the cancel grace, five kill graces and
    ``REMOVE_WHEN_STOPPED_S``) plus a margin for a loaded machine, with ssh reaped, the
    proxy each ssh started gone with it, and the lock released. A stalled removal leaves a
    process holding its output open past the kill (``fake_ssh.py``)."""
    destination, host_adapter, stalled = PHASES[phase]
    monkeypatch.setenv("ITHAX_TEST_ADAPTER", "DummyAdapter")
    # A short removal limit, through the constant the bound reads (#574): the stop still
    # has to come within the bound, and a stalled removal still runs into its limit.
    monkeypatch.setattr(remote, "REMOVE_WHEN_STOPPED_S", 1.0)
    proxy = f"ithax-test-proxy-{os.getpid()}-{phase}-{stop}"
    monkeypatch.setenv("ITHAX_TEST_PROXY", proxy)
    holder = f"ithax-test-holder-{os.getpid()}-{phase}-{stop}"
    monkeypatch.setenv("ITHAX_TEST_HOLDER", holder)
    adapter = BigInput() if host_adapter == "BigInput" else DummyAdapter()
    target = remote_target(tmp_path, adapter, destination, cancel_grace_s=0.5, kill_grace_s=0.5)
    run = target.create(remote_document(), "base")
    assert isinstance(run, RemoteRun)
    ending = threading.Thread(target=run.execute)
    ending.start()
    deadline = time.monotonic() + 30
    while stalled not in log_text(run):  # bound: the 30 s deadline
        assert time.monotonic() < deadline
        time.sleep(0.02)  # sleep: polling the log, with a deadline
    asked = time.monotonic()
    if stop == "cancel":
        assert run.cancel()
    else:  # the limit passes now, in the stalled phase
        target.limits = Limits(time_s=0.001)
    ending.join(30)
    assert not ending.is_alive()
    took = time.monotonic() - asked
    assert took < run.stop_bound_s() + STOP_MARGIN_S, (took, log_text(run))
    assert gone_within(proxy, PROXY_ENDS_WITHIN_S)  # the review of #481: no orphaned proxy
    # The process holding the output outlived the stop, which did not wait for it: ended here
    # rather than waited out, 10 s a test (#574).
    held = processes_naming(holder)
    assert bool(held) == phase.startswith("remove")
    for pid in held:
        kill_quietly(pid, signal.SIGKILL)
    found = manifest(run)
    if phase == "remove after a failure":
        assert (found["state"], found["error"]["code"]) == ("failed", "E190")
    else:
        assert found["state"] == ("cancelled" if stop == "cancel" else "failed")
    if stop == "time limit" and phase != "remove after a failure":
        assert found["error"]["code"] == "E192"
    assert nothing_left(str(tmp_path / "host" / run.run_id))
    assert no_threads_left()
    assert not (run.folder / "worker.lock").exists()


@pytest.mark.parametrize("how", ["grows", "dies"])
@pytest.mark.parametrize("phase", ["follow", "download", "remove after a failure"])
def test_a_driver_lost_in_any_phase_of_the_host_s_run_ends_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, how: str
) -> None:
    """The driver waits while the host's run is followed, brought back and removed: its end
    (E190), and its memory (E192), are seen in each (review of #686). A run that had already
    failed keeps its own error."""
    destination, _, stalled = PHASES[phase]
    monkeypatch.setattr(remote, "REMOVE_WHEN_STOPPED_S", 1.0)
    monkeypatch.setenv("ITHAX_TEST_HOLDER", f"ithax-test-holder-{os.getpid()}-{phase}-{how}")
    target = remote_target(tmp_path, DummyAdapter(), destination, kill_grace_s=0.5)
    target.cancel_grace_s = 0.5
    run = target.create(remote_document(), "base")
    assert isinstance(run, RemoteRun)
    ending = threading.Thread(target=run.execute)
    ending.start()
    wait_for(lambda: stalled in log_text(run))
    found_pid = re.search(r"driver started, process (\d+)", log_text(run))
    assert found_pid is not None
    asked = time.monotonic()
    if how == "dies":
        kill_quietly(int(found_pid[1]), signal.SIGKILL)
    else:  # its memory is over the limit from now on
        target.limits = Limits(memory_bytes=1)
    ending.join(30)
    assert not ending.is_alive()
    took = time.monotonic() - asked
    assert took < run.stop_bound_s() + STOP_MARGIN_S, (took, log_text(run))
    for pid in processes_naming(os.environ["ITHAX_TEST_HOLDER"]):
        kill_quietly(pid, signal.SIGKILL)
    already = phase == "remove after a failure"
    error = manifest(run)["error"]
    assert error["code"] == ("E190" if how == "dies" or already else "E192")
    assert ("the SSH connection failed" in log_text(run)) == already
    assert process_ended(int(found_pid[1]))
    assert nothing_left(str(tmp_path / "host" / run.run_id))
    assert no_threads_left()


def test_a_cancel_after_ssh_has_ended_does_not_hide_the_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A CI failure of the test above (job 158892836091): the cancel came between the line
    "remote worker ended" and the reading of what that end meant."""
    run = remote_target(tmp_path, DummyAdapter(), "dropping").create(remote_document(), "base")
    cancel_at(monkeypatch, run, "remote worker ended")
    assert run.execute() == "failed"
    assert manifest(run)["error"]["code"] == "E190"


def _stalled_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> tuple[LocalTarget, RemoteRun, threading.Thread, str]:
    """A remote run whose host has stalled in ``phase``: its target, the run, the thread that
    executes it and the name each ssh's proxy carries."""
    destination, _, stalled = PHASES[phase]
    monkeypatch.setattr(remote, "REMOVE_WHEN_STOPPED_S", 1.0)
    proxy = f"ithax-test-proxy-{os.getpid()}-{tmp_path.name}"
    monkeypatch.setenv("ITHAX_TEST_PROXY", proxy)
    monkeypatch.setenv("ITHAX_TEST_HOLDER", f"ithax-test-holder-{os.getpid()}-{tmp_path.name}")
    target = remote_target(tmp_path, DummyAdapter(), destination, kill_grace_s=0.5)
    target.cancel_grace_s = 0.5
    run = target.create(remote_document(), "base")
    assert isinstance(run, RemoteRun)
    ending = threading.Thread(target=run.execute)
    ending.start()
    wait_for(lambda: stalled in log_text(run) and processes_naming(proxy))
    return target, run, ending, proxy


def _assert_nothing_outlives(tmp_path: Path, run: RemoteRun, proxy: str) -> None:
    """The run has ended: no ssh, proxy, reader, host process or lock is left. What the
    stand-in host leaves holding ssh's output is ended here (``fake_ssh.py``)."""
    left = processes_naming(str(tmp_path / "host" / run.run_id), "fake_ssh.py")
    gone = gone_within(proxy, PROXY_ENDS_WITHIN_S)
    for pid in (
        *left,
        *processes_naming(proxy),
        *processes_naming(os.environ["ITHAX_TEST_HOLDER"]),
    ):
        kill_quietly(pid, signal.SIGKILL)
    assert left == []  # ssh: reaped before the run ended
    assert gone
    assert nothing_left(str(tmp_path / "host" / run.run_id))
    assert no_threads_left()
    assert not (run.folder / "worker.lock").exists()


@pytest.mark.parametrize("phase", ["follow", "download", "remove after a failure"])
def test_a_look_at_the_driver_that_raises_leaves_no_ssh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    """Second review of #686: ``/proc`` cannot be read while the host's run is followed, its
    results are brought back or its folder is removed. The error ends the wait for ssh, and
    ssh, its proxy and its readers end with it."""
    _, run, ending, proxy = _stalled_run(tmp_path, monkeypatch, phase)
    monkeypatch.setattr(targets, "process_tree_memory", _raises)
    ending.join(30)
    assert not ending.is_alive()
    _assert_nothing_outlives(tmp_path, run, proxy)
    assert manifest(run)["error"]["code"] == "E190"


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="needs /dev/full")
@pytest.mark.parametrize("phase", ["follow", "download", "remove after a failure"])
def test_a_log_that_cannot_be_written_ends_no_supervision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    """Second review of #686: ``log.txt`` is on a full disk when the driver passes the memory
    limit. The run ends as it would have, only its log lines are lost."""
    target, run, ending, proxy = _stalled_run(tmp_path, monkeypatch, phase)
    log = run.folder / "log.txt"
    log.rename(run.folder / "log-before.txt")
    log.symlink_to("/dev/full")
    target.limits = Limits(memory_bytes=1)
    ending.join(30)
    assert not ending.is_alive()
    _assert_nothing_outlives(tmp_path, run, proxy)
    already = phase == "remove after a failure"
    assert manifest(run)["error"]["code"] == ("E190" if already else "E192")


@pytest.mark.parametrize("raised", [OSError, KeyboardInterrupt])
def test_whatever_ends_the_wait_for_ssh_kills_and_reaps_it(raised: type[BaseException]) -> None:
    def stop() -> str | None:
        raise raised("looking failed")

    sleeper = [sys.executable, "-c", "import time; time.sleep(30)"]
    output = remote._Output(io.BytesIO(), 0)
    process, _, readers = remote._start(sleeper, lambda child: remote._collect(child, output))
    with pytest.raises(raised, match="looking failed"):
        remote._supervise(process, limit_s=20.0, stop=stop)
    assert process.returncode == -signal.SIGKILL
    remote._join_all(readers, 5.0)
    assert not any(reader.is_alive() for reader in readers)


#: Room for a loaded machine above a stop's bound: the stand-in ssh is a Python process
#: (one start-up, about 0.3 s alone and several times that under ``-n auto``).
STOP_MARGIN_S = 3.0


#: How many threads a finished remote run starts: two readers for the check, two readers
#: and a writer for the run connection, two readers for the download.
THREAD_STARTS = 7


@pytest.mark.parametrize("failing", range(1, THREAD_STARTS + 1))
@pytest.mark.usefixtures("real_check")
def test_a_thread_that_cannot_start_leaves_no_ssh_no_writer_and_no_host_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: int
) -> None:
    """The review of #481: the n-th thread of a remote run cannot start ("can't start new
    thread"). The check or the run fails, and nothing is left: no ssh, no writer, no reader,
    no host folder."""
    # The check runs each time here, on a host whose one engine is the dummy (#574).
    monkeypatch.setenv("ITHAX_TEST_ONLY_DUMMY", "1")
    original = remote._thread
    calls = []

    def thread(target: Any, *arguments: object, name: str | None = None) -> threading.Thread:
        calls.append(name)
        if len(calls) == failing:
            raise RuntimeError("can't start new thread")
        return original(target, *arguments, name=name)

    monkeypatch.setattr(remote, "_thread", thread)
    target = remote_target(tmp_path, DummyAdapter())
    if failing <= 2:  # the check's readers
        assert "ssh could not be started" in refusal(target, remote_document())
    else:
        run = target.create(remote_document(), "base")
        assert run.execute() == "failed"
        assert manifest(run)["error"]["code"] == "E190"
        assert host_folder_gone(tmp_path, run), log_text(run)
        assert not (run.folder / "worker.lock").exists()
    assert len(calls) >= failing
    assert processes_naming(str(tmp_path / "host"), "fake_ssh.py") == []  # ssh: reaped
    assert nothing_left(str(tmp_path / "host"))
    assert no_threads_left()


# --- what a removal that failed leaves on the host (#666) ----------------------------------


def _left_on_the_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[LocalTarget, Path]:
    """A run stopped once its worker had finished, whose removal took longer than a stop gives
    it, and the folder it left on the host."""
    with monkeypatch.context() as patched:
        patched.setenv("ITHAX_TEST_REMOVE_STALLS", "1")
        patched.setattr(remote, "REMOVE_WHEN_STOPPED_S", 0.2)
        target = remote_target(tmp_path, DummyAdapter(), "slowremove", kill_grace_s=0.5)
        run = target.create(remote_document(), "base")
        cancel_at(patched, run, "remote worker ended")
        assert run.execute() == "cancelled"
    left = tmp_path / "host" / run.run_id / "1"
    assert left.is_dir()
    log = log_text(run)
    assert f"the remote folder {left} was not removed: timeout" in log
    assert "the next run on this host removes it" in log
    return target, left


@pytest.mark.parametrize("restarted", [False, True])
def test_the_next_run_on_the_host_removes_what_a_slow_removal_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, restarted: bool
) -> None:
    target, left = _left_on_the_host(tmp_path, monkeypatch)
    if restarted:  # nothing of the service that made it is left but its records
        target = remote_target(tmp_path, DummyAdapter(), "slowremove")
    run = target.create(remote_document(), "base")
    assert run.execute() == "done"
    assert not left.exists()
    assert f"removed the remote folder {left}, which an earlier run left" in log_text(run)
    assert list((tmp_path / "remote-folders").iterdir()) == []


def test_a_run_removes_no_folder_but_what_an_earlier_run_left_on_its_host(
    tmp_path: Path,
) -> None:
    """Not another host's, not that of a run that goes on, and none that a record does not
    prove to be the service's own."""
    target = remote_target(tmp_path, DummyAdapter())
    assert target.remote is not None
    folders = target.remote.folders
    names = [f"20261224T101500-{letter * 6}" for letter in "ABC"]
    kept = [tmp_path / "host" / name / "1" for name in names[:2]]
    kept.append(tmp_path / "mine")
    for folder in kept:
        folder.mkdir(parents=True)
    folders.use("another", str(kept[0]))
    folders.leave(str(kept[0]), removed=False)
    folders.use("testhost", str(kept[1]))  # its run goes on
    record = json.dumps({"destination": "testhost", "folder": str(kept[2])})
    atomic_write(tmp_path / "remote-folders" / f"{names[2]}-1.json", record.encode())
    assert target.create(remote_document(), "base").execute() == "done"
    assert all(folder.is_dir() for folder in kept)
    assert len(list((tmp_path / "remote-folders").iterdir())) == 3


def test_a_folder_that_was_on_the_host_already_is_left_as_it_was(tmp_path: Path) -> None:
    """The host refuses the run, so that folder is not the run's, and is never removed."""
    run = remote_target(tmp_path, DummyAdapter()).create(remote_document(), "base")
    another = tmp_path / "host" / run.run_id / "1" / "another's.txt"
    another.parent.mkdir(parents=True)
    another.touch()
    assert run.execute() == "failed" and "FileExistsError" in log_text(run)
    assert another.exists()
    assert list((tmp_path / "remote-folders").iterdir()) == []


def test_a_leftover_that_stays_is_said_so_and_fails_no_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The removal ends at its own limit or with an error; the run goes on, and the record
    stays for the next."""
    target, left = _left_on_the_host(tmp_path, monkeypatch)
    assert target.remote is not None
    with monkeypatch.context() as patched:
        patched.setattr(RemoteRun, "_ask_to_remove", lambda *_: "timeout")
        run = target.create(remote_document(), "base")
        assert run.execute() == "done"
        assert f"the remote folder {left} of an earlier run stays: timeout" in log_text(run)
        patched.setattr(RemoteRun, "_ask_to_remove", _raises)
        run = target.create(remote_document(), "base")
        assert run.execute() == "done"
        assert "were not removed: OSError('injected')" in log_text(run)
        patched.setattr(remote, "REMOVE_TIMEOUT_S", 0.0)  # no time for any
        assert target.create(remote_document(), "base").execute() == "done"
    assert left.is_dir()
    assert target.remote.folders.leftovers("slowremove") == [str(left)]


def test_a_host_that_cannot_be_reached_keeps_the_record(tmp_path: Path) -> None:
    """``ssh`` ends in time, with 255: that was taken for a removal."""
    target = remote_target(tmp_path, DummyAdapter())
    run = target.create(remote_document(), "base")
    assert isinstance(run, RemoteRun) and target.remote is not None
    target.remote.host = RemoteHost("unreachable", folder=str(tmp_path / "host"))
    assert run.execute() == "failed"
    assert "was not removed: status 255: ssh: connect to host" in log_text(run)
    folder = str(tmp_path / "host" / run.run_id / "1")
    assert target.remote.folders.leftovers("unreachable") == [folder]


def test_a_cancel_ends_a_run_that_removes_what_another_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is still ``queued``: the cancel ends it at once, and its thread soon after."""
    target, left = _left_on_the_host(tmp_path, monkeypatch)
    monkeypatch.setenv("ITHAX_TEST_REMOVE_STALLS", "1")
    run = target.create(remote_document(), "base")
    ending = threading.Thread(target=run.execute)
    ending.start()
    wait_for(lambda: processes_naming(str(left), "fake_ssh.py"))
    assert manifest(run)["state"] == "queued"
    assert run.cancel()
    assert manifest(run)["state"] == "cancelled"
    ending.join(30)
    assert not ending.is_alive()
    assert processes_naming(str(left), "fake_ssh.py") == []
    assert no_threads_left()
    assert left.is_dir() and not (run.folder / "worker.lock").exists()
