"""The remote host's side of the remote target (spec 1 "Run targets"; M22, #433):
``python -m ithax.runs.remote_host`` with its commands ``check``, ``run``, ``send`` and
``remove``, in this process and as a subprocess."""

import argparse
import functools
import io
import json
import os
import signal
import subprocess
import sys
import tarfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from dummy_adapters import DummyAdapter
from test_worker import coffee_shop, prepared_engine_folder

import ithax
from failing_threads import NO_THREAD, fail_thread_start
from ithax.code_digest import code_sha256
from ithax.engines.process.adapter import REPLICATIONS_FILE
from ithax.runs import remote_host
from ithax.runs.remote_host import (
    ARCHIVE_LIMIT,
    EXIT_KILLED,
    MAX_HEADER_BYTES,
    MAX_MEMBER_DEPTH,
    check_line,
    main,
    pack,
    read_archive,
    unpack,
)
from ithax.runs.worker import CANCEL_FILE, EXIT_CANCELLED, EXIT_DONE, EXIT_ERROR, EXIT_USAGE


def framed(data: bytes) -> bytes:
    return str(len(data)).encode("ascii") + b"\n" + data


def run_archive(engine: Path) -> bytes:
    """What the service sends for a run: ``manifest.json`` and ``engine/``."""
    return pack({"manifest.json": engine.parent / "manifest.json", "engine": engine})


@pytest.fixture
def pipe() -> Iterator[tuple[io.BufferedReader, io.BufferedWriter]]:
    """A pipe whose reading end stands for ``run``'s standard input."""
    read_fd, write_fd = os.pipe()
    reading = os.fdopen(read_fd, "rb")
    writing = os.fdopen(write_fd, "wb")
    yield reading, writing
    # The writing end first: the input thread may still be reading the other end.
    for stream in (writing, reading):
        if not stream.closed:
            stream.close()


def test_the_host_s_commands_start_without_the_model_layer_or_an_engine(tmp_path: Path) -> None:
    """Every run on a host starts ``run``, ``send`` and ``remove``, and a removal has 5 s when
    a run is stopped: loading the engines' interface was most of their start (#574)."""
    code = (
        "import sys\n"
        "from ithax.runs.remote_host import main\n"
        "assert main(['remove', sys.argv[1]]) == 0\n"
        "print(sorted(m for m in sys.modules if m.startswith(('ithax.model', 'ithax.engines'))\n"
        "    or m in ('numpy', 'pint', 'pyarrow')))"
    )
    folder = tmp_path / "20261224T101500-ABCDEF" / "1"
    folder.mkdir(parents=True)
    command = [sys.executable, "-c", code, str(folder)]
    found = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    assert (found.returncode, found.stdout.strip()) == (0, "[]"), found.stderr
    assert not folder.exists()


# --- check ------------------------------------------------------------------------------


def test_check_reports_the_version_engines_and_cores() -> None:
    line = json.loads(check_line({"dummy": DummyAdapter()}))
    assert line == {
        "product_version": ithax.__version__,
        "code_sha256": code_sha256(),
        "engines": {"dummy": DummyAdapter().version},
        "cores": os.cpu_count() or 1,
    }
    out = io.BytesIO()
    assert main(["check"], stdout=out) == 0
    installed = json.loads(out.getvalue())
    assert {"simpy", "highs"} <= set(installed["engines"])
    assert out.getvalue().endswith(b"\n")


# --- archives -----------------------------------------------------------------------------


def test_an_archive_is_read_by_its_length() -> None:
    assert read_archive(io.BytesIO(framed(b"abc") + b"more")) == b"abc"
    for broken in (b"", b"12", b"x\nabc", b"-1\n", b" 3\nabc", b"9999999999999\n"):
        with pytest.raises(ValueError, match="whole number"):
            read_archive(io.BytesIO(broken))
    with pytest.raises(ValueError, match="ended after 2 of 3"):
        read_archive(io.BytesIO(b"3\nab"))
    with pytest.raises(ValueError, match="longer than"):
        read_archive(io.BytesIO(str(ARCHIVE_LIMIT + 1).encode("ascii") + b"\n"))


def test_unpacking_refuses_a_member_outside_the_folder(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:") as archive:
        member = tarfile.TarInfo("../escaped.txt")
        member.size = 1
        archive.addfile(member, io.BytesIO(b"x"))
    with pytest.raises(tarfile.TarError):
        unpack(io.BytesIO(buffer.getvalue()), tmp_path / "folder")
    assert not (tmp_path / "escaped.txt").exists()


@pytest.mark.parametrize(
    ("archive", "why"),
    [
        ("a sparse file", "'engine/sparse' is a sparse file"),
        ("a real size over what follows", "'engine/x' states a size that is not its own"),
        ("a real size below its data", "'engine/x' states a size that is not its own"),
        ("a negative real size", "'engine/x' states a size that is not its own"),
        ("a folder with a size", "'engine/d' states a size that is not its own"),
        ("a last member past the end", "unexpected end of data"),
        # Which one depends on the release of Python.
        ("a negative size in an extended header", "states a size|does not end after its last"),
        ("a member after a header that cannot be read", "does not end after its last member"),
        ("a header for every member", "a header for every member"),
        ("folders nested too deep to be removed", f"nested deeper than {MAX_MEMBER_DEPTH} names"),
        ("one name more than the limit", f"nested deeper than {MAX_MEMBER_DEPTH} names"),
        ("a header over the limit", f"headers take more than {MAX_HEADER_BYTES:,} bytes"),
        ("more members than the limit", f"headers take more than {MAX_HEADER_BYTES:,} bytes"),
    ],
)
def test_an_archive_that_costs_more_than_its_size_writes_nothing(
    tmp_path: Path, archive: str, why: str
) -> None:
    raw = MALFORMED[archive].partition(b"\n")[2]
    with pytest.raises(tarfile.TarError, match=why):
        unpack(io.BytesIO(raw), tmp_path / "folder")
    assert not (tmp_path / "folder").exists()


def test_what_pack_writes_is_unpacked_down_to_the_deepest_member_allowed(tmp_path: Path) -> None:
    deepest = tmp_path.joinpath("run", *["name" * 20] * (MAX_MEMBER_DEPTH - 2))
    deepest.mkdir(parents=True)
    (deepest / "file.txt").write_text("42", encoding="utf-8")
    raw = pack({"engine": tmp_path / "run"})
    unpack(io.BytesIO(raw), tmp_path / "back")
    back = tmp_path / "back" / "engine" / deepest.relative_to(tmp_path / "run")
    assert (back / "file.txt").read_text(encoding="utf-8") == "42"


def test_a_member_s_data_is_never_read_as_members_too(tmp_path: Path) -> None:
    """Python's releases differ on where the header after such a member is; where it is put
    inside the member's data, the archive is refused."""
    folder = tmp_path / "folder"
    try:
        unpack(io.BytesIO(renamed_between()), folder)
    except tarfile.TarError as refused:
        assert "'engine/long' states a size that is not its own" in str(refused)
        assert not folder.exists()
    else:
        assert (folder / "engine/long").stat().st_size == 1024
        assert not (folder / "engine/inside").exists()


def test_what_is_unpacked_is_asked_to_go_on_between_reads_and_members(tmp_path: Path) -> None:
    (tmp_path / "big").write_bytes(b"x" * 2**20)
    raw = pack({"engine/big": tmp_path / "big"})
    asked: list[int] = []
    unpack(io.BytesIO(raw), tmp_path / "whole", lambda: asked.append(1))
    assert len(asked) > 2**20 // tarfile.RECORDSIZE // 10

    def stop() -> None:
        asked.pop()
        if not asked:
            raise InterruptedError

    del asked[-5:]  # stopped five looks before the end: inside the file
    with pytest.raises(InterruptedError):
        unpack(io.BytesIO(raw), tmp_path / "part", stop)
    assert (tmp_path / "part/engine/big").stat().st_size < 2**20


def test_the_contents_of_the_files_are_not_counted_as_headers(tmp_path: Path) -> None:
    (tmp_path / "big").write_bytes(b"x" * (MAX_HEADER_BYTES + 1))
    unpack(io.BytesIO(pack({"engine/big": tmp_path / "big"})), tmp_path / "folder")
    assert (tmp_path / "folder/engine/big").stat().st_size == MAX_HEADER_BYTES + 1


# --- run ----------------------------------------------------------------------------------


def test_run_receives_the_run_and_passes_the_worker_through(
    tmp_path: Path,
    pipe: tuple[io.BufferedReader, io.BufferedWriter],
    capfd: pytest.CaptureFixture[str],
) -> None:
    engine = prepared_engine_folder(tmp_path, coffee_shop())
    reading, writing = pipe
    writing.write(framed(run_archive(engine)))
    writing.flush()  # kept open: the connection stays up while the worker runs
    folder = tmp_path / "host" / "RUN" / "1"
    assert main(["run", str(folder), "--workers", "1"], stdin=reading) == EXIT_DONE
    lines = [json.loads(line) for line in capfd.readouterr().out.splitlines()]
    assert [line["fraction"] for line in lines] == [0.0, 0.5, 1.0]
    assert (folder / "engine" / REPLICATIONS_FILE).is_file()
    assert (folder / "manifest.json").is_file()


#: The longest grace. A stop that comes before the worker has started waits out its imports,
#: 1.3 s to 7.9 s with the machine's load (#527), and one that outlasts the grace is a kill
#: (137), as ``test_a_stop_that_outlasts_the_grace_is_a_kill`` shows. So a test of a stop that
#: is not a kill gives the grace no part in it (#633).
NO_KILL_S = str(remote_host.MAX_WAIT_S)


def test_an_end_of_input_cancels_the_worker(
    tmp_path: Path, pipe: tuple[io.BufferedReader, io.BufferedWriter]
) -> None:
    """The end of input cancels the worker, which ends ``cancelled``, although it came before
    the worker started. Nobody fetches its results, so its folder is removed here (#666)."""
    engine = prepared_engine_folder(tmp_path, coffee_shop(length="2000 h", replications=30))
    reading, writing = pipe
    writing.write(framed(run_archive(engine)))
    writing.close()  # the connection went: the run is cancelled
    folder = tmp_path / "host"
    assert main(["run", str(folder), "--grace", NO_KILL_S], stdin=reading) == EXIT_CANCELLED
    assert not folder.exists()


def test_an_input_that_cannot_be_watched_leaves_no_worker_and_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#698: the worker had started, and nothing owned it yet."""
    engine = prepared_engine_folder(tmp_path, coffee_shop(length="2000 h", replications=30))
    folder = tmp_path / "host"
    workers: list[subprocess.Popen[bytes]] = []
    start = remote_host._start_worker

    def starting(engine: Path, count: int) -> subprocess.Popen[bytes]:
        workers.append(start(engine, count))
        return workers[-1]

    monkeypatch.setattr(remote_host, "_start_worker", starting)
    picked = fail_thread_start(monkeypatch, lambda thread: thread.name == "ithax-remote-input")
    with pytest.raises(RuntimeError, match=NO_THREAD):
        main(["run", str(folder)], stdin=io.BytesIO(framed(run_archive(engine))))
    assert len(picked) == 1
    [worker] = workers
    assert worker.returncode is not None  # ended and reaped
    assert run_folder_processes(folder) == []
    assert not folder.exists()


@pytest.mark.parametrize(
    ("ended", "status"), [(EXIT_CANCELLED, EXIT_CANCELLED), (EXIT_USAGE, EXIT_ERROR)]
)
def test_a_run_s_folder_that_stays_is_said_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ended: int, status: int
) -> None:
    """Status 2 tells the service that nothing of the run is on the host, so it is not the
    status of a run whose folder stays; any other is the worker's own."""
    engine = prepared_engine_folder(tmp_path, coffee_shop())
    monkeypatch.setattr(remote_host, "run_worker", lambda *_: ended)
    monkeypatch.setattr(remote_host, "remove_tree", lambda _: False)
    err = io.StringIO()
    archive = io.BytesIO(framed(run_archive(engine)))
    assert main(["run", str(tmp_path / "host")], stdin=archive, stderr=err) == status
    assert err.getvalue() == f"{tmp_path / 'host'} could not be removed\n"


def test_a_refused_run_that_stays_is_no_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(remote_host, "remove_tree", lambda _: False)
    with pytest.raises(OSError, match="could not be removed, after: ReadError"):
        main(["run", str(tmp_path / "b")], stdin=io.BytesIO(framed(b"not a tar archive")))


def test_a_stop_that_outlasts_the_grace_is_a_kill(
    tmp_path: Path, pipe: tuple[io.BufferedReader, io.BufferedWriter]
) -> None:
    """#633: what a slow host reports. The worker has not read ``CANCEL`` when the grace ends,
    so it is killed, and the status says so."""
    engine = prepared_engine_folder(tmp_path, coffee_shop(length="2000 h", replications=30))
    reading, writing = pipe
    writing.write(framed(run_archive(engine)))
    writing.close()
    folder = tmp_path / "host"
    assert main(["run", str(folder), "--grace", "0"], stdin=reading) == EXIT_KILLED
    assert run_folder_processes(folder) == []


def test_a_worker_that_ignores_cancel_is_killed_after_the_grace(tmp_path: Path) -> None:
    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        remote_host._cancel(worker, tmp_path, 0.1)
        assert worker.returncode == -9
        assert (tmp_path / CANCEL_FILE).exists()
    finally:
        worker.kill()
        worker.wait(5)
    assert remote_host._status(-9) == 137 == EXIT_KILLED
    assert remote_host._status(None) == EXIT_KILLED
    assert remote_host._status(3) == 3


def numeric_options() -> list[str]:
    """The numeric options of ``run``, read from the helper's own parser: every option that
    takes a value, other than the folder."""
    commands = next(
        action
        for action in remote_host._parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    )
    run_parser = commands.choices["run"]
    found = []
    for action in run_parser._actions:
        assert action.type not in (int, float), f"{action.dest}: argparse takes nan and inf"
        if action.option_strings and action.nargs is None:
            found.append(action.option_strings[0])
    return found


HOSTILE = [
    "nan",
    "inf",
    "-inf",
    "-1",
    "0",
    "1e309",
    "",
    "1e400",
    "2.5e9",
    # The review of #453 at 14816de: text that str.isdigit() or float() takes, or that
    # int() refuses with an exception.
    "\u00b2",
    "\u0661\u0662",
    "9" * 5000,
    " 4",
    "4\n",
    "+4",
    "0x10",
    "1_0",
    "4.",
]


@pytest.mark.parametrize("value", HOSTILE)
def test_every_numeric_option_refuses_what_is_not_a_finite_number_in_range(
    tmp_path: Path, value: str
) -> None:
    """The review of #453: each numeric option, read from the parser so a new one is
    covered too, refuses NaN, infinities, out-of-range values and text with status 2,
    before anything is received or created."""
    options = numeric_options()
    assert set(options) == {f"--{name}" for name in remote_host.NUMBER_OPTIONS}
    for option in options:
        if value == "0" and option == "--grace":
            continue  # a grace of 0 s is allowed: kill at once
        err = io.StringIO()
        given = ["run", str(tmp_path / "a"), f"{option}={value}"]
        assert main(given, stdin=io.BytesIO(), stderr=err) == EXIT_USAGE, (option, value)
        assert option in err.getvalue()
    assert not (tmp_path / "a").exists()


def test_run_refuses_what_it_cannot_use(tmp_path: Path) -> None:
    err = io.StringIO()
    assert main(["run", str(tmp_path / "a")], stdin=io.BytesIO(b"x\n"), stderr=err) == 2
    assert "cannot receive the run" in err.getvalue()
    (tmp_path / "taken").mkdir()
    err = io.StringIO()
    taken = io.BytesIO(framed(pack({})))
    assert main(["run", str(tmp_path / "taken")], stdin=taken, stderr=err) == EXIT_USAGE
    err = io.StringIO()
    garbled = io.BytesIO(framed(b"not a tar archive"))
    assert main(["run", str(tmp_path / "b")], stdin=garbled, stderr=err) == EXIT_USAGE


def test_a_home_folder_is_the_remote_users(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    assert remote_host._host_folder("~/ithax-runs/X") == tmp_path / "ithax-runs" / "X"


# --- send and remove ----------------------------------------------------------------------


def test_send_writes_engine_and_removes_the_folder(tmp_path: Path) -> None:
    folder = tmp_path / "RUN" / "1"
    (folder / "engine" / "output").mkdir(parents=True)
    (folder / "engine" / "output" / "result.txt").write_text("42", encoding="utf-8")
    (folder / "manifest.json").write_text("{}", encoding="utf-8")
    out = io.BytesIO()
    assert main(["send", str(folder)], stdout=out) == 0
    assert not folder.exists()
    unpack(io.BytesIO(out.getvalue()), tmp_path / "back")
    assert (tmp_path / "back" / "engine" / "output" / "result.txt").read_text() == "42"
    assert not (tmp_path / "back" / "manifest.json").exists()
    err = io.StringIO()
    assert main(["send", str(folder)], stdout=io.BytesIO(), stderr=err) == EXIT_USAGE
    assert "is not a folder" in err.getvalue()


def test_send_fails_when_the_folder_stays(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The service then asks for the folder's removal itself."""
    (tmp_path / "engine").mkdir()
    monkeypatch.setattr(remote_host, "remove_tree", lambda _: False)
    with pytest.raises(OSError, match="could not be removed"):
        main(["send", str(tmp_path)], stdout=io.BytesIO())


def test_a_folder_that_is_not_removed_is_status_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#666: ``remove`` said 0 whatever was left."""
    monkeypatch.setattr(remote_host, "remove_tree", lambda _: False)
    err = io.StringIO()
    assert main(["remove", str(tmp_path / "RUN")], stderr=err) == EXIT_ERROR
    assert err.getvalue() == f"{tmp_path / 'RUN'} could not be removed\n"


def test_remove_removes_a_run_folder_and_ignores_a_missing_one(tmp_path: Path) -> None:
    (tmp_path / "RUN" / "1").mkdir(parents=True)
    assert main(["remove", str(tmp_path / "RUN")]) == 0
    assert not (tmp_path / "RUN").exists()
    assert main(["remove", str(tmp_path / "RUN")]) == 0


# --- as a subprocess ---------------------------------------------------------------------


def test_the_module_runs_as_a_subprocess_and_guards_its_entry_point() -> None:
    finished = subprocess.run(
        [sys.executable, "-m", "ithax.runs.remote_host", "check"],
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert finished.returncode == 0, finished.stderr
    assert json.loads(finished.stdout)["product_version"] == ithax.__version__
    source = Path(remote_host.__file__).read_text(encoding="utf-8")
    assert 'if __name__ == "__main__":\n    raise SystemExit(main())\n' in source


def test_a_finished_run_exits_cleanly_while_its_input_is_open(tmp_path: Path) -> None:
    """The run's helper ends with the worker's status, not an abort, although its input
    is still open and being read (seen as status 134 before the watch read the
    descriptor)."""
    engine = prepared_engine_folder(tmp_path, coffee_shop())
    helper = subprocess.Popen(
        [sys.executable, "-m", "ithax.runs.remote_host", "run", str(tmp_path / "host")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert helper.stdin is not None
    helper.stdin.write(framed(run_archive(engine)))
    helper.stdin.flush()
    try:
        # Not communicate(): it would close standard input, which cancels the run.
        assert helper.wait(timeout=120) == EXIT_DONE
    finally:
        helper.kill()
    assert helper.stdout is not None and helper.stderr is not None
    out, err = helper.stdout.read(), helper.stderr.read()
    helper.stdin.close()
    helper.stdout.close()
    helper.stderr.close()
    assert b"Fatal Python error" not in err
    assert [json.loads(line)["fraction"] for line in out.splitlines()] == [0.0, 0.5, 1.0]


# --- every way a run is stopped (the review of #453: one stop path, checked as a table) ----


def run_folder_processes(folder: Path) -> list[int]:
    """The live processes whose command line names ``folder``: the run's worker."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry / "cmdline").read_bytes()
            state = (entry / "stat").read_text().rsplit(")", 1)[1].split()[0]
        except OSError:
            continue
        if str(folder).encode() in command and state != "Z":
            found.append(int(entry.name))
    return found


STOPS = ["end of input", "SIGTERM", "SIGINT", "SIGHUP"]


@pytest.mark.parametrize("stop", STOPS)
def test_every_stop_ends_the_worker_and_leaves_no_process(tmp_path: Path, stop: str) -> None:
    """``run`` stops its worker, and nothing of the run is left, however it is stopped:
    the input ends, or the helper gets TERM, INT or HUP (the review of #453). The stops by
    the clock are the next test's."""
    engine = prepared_engine_folder(tmp_path, coffee_shop(length="2000 h", replications=30))
    folder = tmp_path / "host"
    command = [sys.executable, "-m", "ithax.runs.remote_host", "run", str(folder)]
    helper = subprocess.Popen(
        [*command, "--lease", "600", "--deadline", "600", "--grace", NO_KILL_S],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert helper.stdin is not None and helper.stdout is not None and helper.stderr is not None
    try:
        helper.stdin.write(framed(run_archive(engine)))
        helper.stdin.flush()
        first = json.loads(helper.stdout.readline())  # the worker is running
        assert first["type"] == "progress" and first["fraction"] < 1
        if stop == "end of input":
            helper.stdin.close()
        elif stop.startswith("SIG"):
            helper.send_signal(getattr(signal, stop))
        assert helper.wait(timeout=60) == EXIT_CANCELLED
        errors = helper.stderr.read().decode()
    finally:
        helper.kill()
        helper.wait(10)
        for stream in (helper.stdin, helper.stdout, helper.stderr):
            stream.close()
    assert "stopping the worker" in errors
    assert run_folder_processes(folder) == []
    assert not folder.exists()


def test_a_stop_signal_waits_for_no_lock_and_is_seen_at_the_next_look() -> None:
    """A signal is handled on the thread that waits for the stop, maybe while that holds the
    event's lock: setting the event there would wait for ever, and the run would go on
    (issue 1130; run 52277954231)."""
    stop = remote_host._Stop(lease_s=600)
    with stop.on_signals():
        signal.raise_signal(signal.SIGTERM)
        assert not stop.event.is_set()  # not in the handler
        assert stop.due()
    assert stop.reason == "signal SIGTERM"


@pytest.mark.parametrize(
    ("option", "reason"),
    [("--lease", "no input for 600 s"), ("--deadline", "the deadline of 600 s passed")],
)
def test_a_stop_by_the_clock_ends_the_worker_and_leaves_no_process(
    tmp_path: Path,
    pipe: tuple[io.BufferedReader, io.BufferedWriter],
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    option: str,
    reason: str,
) -> None:
    """The input goes silent past the lease (a dropped connection, the review of #448), or the
    deadline passes (the review of #453). The clock is the test's and passes both only once
    the worker has reported, so how fast the machine is decides nothing (#633)."""
    engine = prepared_engine_folder(tmp_path, coffee_shop(length="2000 h", replications=30))
    reported: list[str] = []

    def clock() -> float:
        if not reported:
            reported.extend(capfd.readouterr().out.splitlines())
        return 1000.0 if reported else 0.0

    monkeypatch.setattr(remote_host, "_Stop", functools.partial(remote_host._Stop, clock=clock))
    reading, writing = pipe
    writing.write(framed(run_archive(engine)))
    writing.flush()  # kept open
    folder, err = tmp_path / "host", io.StringIO()
    limits = [option, "600", "--grace", NO_KILL_S]
    if option == "--deadline":
        limits += ["--lease", "2000"]
    assert main(["run", str(folder), *limits], stdin=reading, stderr=err) == EXIT_CANCELLED
    assert json.loads(reported[0])["type"] == "progress"
    assert f"stopping the worker: {reason}" in err.getvalue()
    assert run_folder_processes(folder) == []
    assert not folder.exists()


def test_reads_renew_the_lease_and_silence_past_it_stops() -> None:
    now = [0.0]
    stop = remote_host._Stop(10.0, clock=lambda: now[0])
    reading, writing = os.pipe()
    with os.fdopen(writing, "wb") as sink, os.fdopen(reading, "rb") as source:
        thread = stop.watch(source)
        now[0] = 8.0
        sink.write(b"\n")
        sink.flush()
        deadline = time.monotonic() + 5
        while stop._heard != 8.0 and time.monotonic() < deadline:  # bound: 5 s
            time.sleep(0.01)  # sleep: polling for the watch thread, with a deadline
        now[0] = 17.0
        assert not stop.due()  # 9 s since the last read
        now[0] = 18.5
        assert stop.due() and stop.reason == "no input for 10 s"
        sink.close()
        thread.join(5)
    stop.set("the input ended")
    assert stop.reason == "no input for 10 s"  # the first reason stays


def test_an_in_memory_input_is_read_to_its_end() -> None:
    stop = remote_host._Stop(60.0)
    stop.watch(io.BytesIO(b"x" * 10_000)).join(5)
    assert stop.event.is_set() and stop.reason == "the input ended"
    closed = io.BytesIO(b"left over")
    closed.close()
    stop = remote_host._Stop(60.0)
    stop.watch(closed).join(5)
    assert stop.reason == "the input ended"


def test_signals_are_set_only_from_the_main_thread_and_restored() -> None:
    stop = remote_host._Stop(60.0)
    before = signal.getsignal(signal.SIGTERM)
    with stop.on_signals():
        assert signal.getsignal(signal.SIGTERM) == stop._on_signal
        stop._on_signal(signal.SIGHUP, None)
    assert signal.getsignal(signal.SIGTERM) == before
    assert stop.due() and stop.reason == "signal SIGHUP"

    def elsewhere() -> None:
        with remote_host._Stop(60.0).on_signals():
            pass

    thread = threading.Thread(target=elsewhere)
    thread.start()
    thread.join(5)
    assert signal.getsignal(signal.SIGTERM) == before


def test_the_deadline_stops_a_run_whose_input_keeps_coming() -> None:
    now = [0.0]
    stop = remote_host._Stop(10.0, 25.0, clock=lambda: now[0])
    for second in range(5, 26, 5):  # a line every 5 s keeps the lease
        now[0] = float(second)
        stop._heard = now[0]
        assert not stop.due()
    now[0] = 25.5
    stop._heard = now[0]
    assert stop.due() and stop.reason == "the deadline of 25 s passed"
    assert remote_host._Stop(10.0)._deadline_s == remote_host.MAX_DEADLINE_S


@pytest.mark.parametrize(
    ("name", "text", "value"),
    [
        ("workers", "8", 8.0),
        ("grace", "0", 0.0),
        ("grace", "2.5", 2.5),
        ("lease", "6e1", 60.0),
        ("deadline", "1E3", 1000.0),
    ],
)
def test_a_plain_number_is_taken(name: str, text: str, value: float) -> None:
    assert remote_host._number(name, text) == value


# --- a received run that cannot be used (the review of #453 at 47fcf64) -------------------


def tar_of(*members: tuple[str, bytes | str | None]) -> bytes:
    """A tar archive: each member a file (bytes), a link to the text, or a folder (None)."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:") as archive:
        for name, content in members:
            member = tarfile.TarInfo(name)
            if content is None:
                member.type = tarfile.DIRTYPE
                archive.addfile(member)
            elif isinstance(content, str):
                member.type = tarfile.SYMTYPE
                member.linkname = content
                archive.addfile(member)
            else:
                member.size = len(content)
                archive.addfile(member, io.BytesIO(content))
    return buffer.getvalue()


def without_end(archive: bytes) -> bytes:
    """``archive`` without the empty blocks after its last member, whose data is not empty."""
    held = archive.rstrip(b"\0")
    return held + bytes(-len(held) % tarfile.BLOCKSIZE)


MANIFEST = ("manifest.json", b'{"engine": {"name": "simpy"}}')
WHOLE = tar_of(MANIFEST, ("engine", None), ("engine/input.json", b"{}"))
MALFORMED = {
    "no engine folder": framed(tar_of(MANIFEST)),
    "engine is a file": framed(tar_of(MANIFEST, ("engine", b"x"))),
    "engine is a link": framed(tar_of(MANIFEST, ("real", None), ("engine", "real"))),
    "no manifest": framed(tar_of(("engine", None))),
    "manifest is a folder": framed(tar_of(("manifest.json", None), ("engine", None))),
    "an empty archive": framed(tar_of()),
    "a truncated archive": framed(WHOLE[:700]),
    "a length longer than the bytes": b"100000\n" + WHOLE,
}


def tar_with(member: tarfile.TarInfo, data: bytes = b"", *, cut: int = 0) -> bytes:
    """The whole run (manifest and engine/) with one more ``member``, in PAX format; the
    archive ``cut`` bytes short when asked."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:", format=tarfile.PAX_FORMAT) as archive:
        for name, content in (MANIFEST, ("engine", None)):
            info = tarfile.TarInfo(name)
            if content is None:
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            else:
                info.size = len(content)
                archive.addfile(info, io.BytesIO(content))
        archive.addfile(member, io.BytesIO(data) if member.isfile() else None)
    whole = buffer.getvalue()
    return whole[: len(whole) - cut] if cut else whole


def member(name: str, kind: bytes = tarfile.REGTYPE, link: str = "", **pax: str) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = link
    info.pax_headers = dict(pax)
    return info


def oversized() -> bytes:
    """A member whose header says 4,096 bytes, and only 10 of them after it."""
    info = member("engine/big.bin")
    info.size = 4096
    whole = tar_with(info, b"7" * 4096)
    data_at = whole.index(b"7" * 4096)
    return whole[: data_at + 10]


def non_utf8_name() -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(
        fileobj=buffer, mode="w:", format=tarfile.GNU_FORMAT, encoding="latin-1"
    ) as archive:
        for name, content in (MANIFEST, ("engine/\xff\xfe.txt", b"x")):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def sparse() -> tarfile.TarInfo:
    """A file of no bytes in the archive that says it is 1 EiB large."""
    info = member("engine/sparse")
    info.pax_headers = {"GNU.sparse.map": "0,0", "GNU.sparse.size": str(2**60)}
    return info


def followed(info: tarfile.TarInfo, data: bytes = b"") -> bytes:
    """The whole run with ``info``, stored as ``data``, and a file of 4,096 bytes after it."""
    info.size = len(data)
    after = tarfile.TarInfo("engine/after")
    after.size = 4096
    return without_end(tar_with(info, data)) + after.tobuf() + b"7" * 4096 + bytes(1024)


def real_size(size: int, data: bytes = b"") -> bytes:
    """A member that states ``size`` as a sparse file's, without being one to ``tarfile``."""
    info = member("engine/x")
    info.pax_headers = {"GNU.sparse.realsize": str(size)}
    return followed(info, data)


def renamed_between() -> bytes:
    """A member whose extended header states its size with a long name after it: Python
    3.13's ``tarfile`` then looks for the next header inside the member's data; 3.12's does
    not."""
    header = tarfile.TarInfo("engine/x")
    header.size = 1024
    size = tarfile.TarInfo("size")
    size.type, record = tarfile.XHDTYPE, b"13 size=1024\n"
    size.size = len(record)
    longer = tarfile.TarInfo("././@LongLink")
    longer.type, name = tarfile.GNUTYPE_LONGNAME, b"engine/long\0"
    longer.size = len(name)
    parts = [size.tobuf(), record.ljust(512, b"\0"), longer.tobuf(), name.ljust(512, b"\0")]
    inside = tarfile.TarInfo("engine/inside").tobuf()
    return without_end(WHOLE) + b"".join([*parts, header.tobuf(), inside * 2, bytes(1024)])


def folder_with_a_size() -> bytes:
    info = member("engine/d", tarfile.DIRTYPE)
    info.size = 512
    return without_end(WHOLE) + info.tobuf() + bytes(1024)


def unreadable_header() -> bytes:
    """A file, a header with a wrong checksum, and what ``tarfile`` would leave out."""
    first = followed(member("engine/x"))
    at = first.index(b"engine/after")
    return first[:at] + b"X" + first[at + 1 :]


#: Archives whose stated sizes differ from what they hold (review of #721), each accepted by
#: ``tarfile``, which would write the size stated.
MISSTATED = {
    "a real size over what follows": real_size(4096),
    "a real size below its data": real_size(1, b"8" * 1024),
    "a negative real size": real_size(-1),
    "a folder with a size": folder_with_a_size(),
}


def nested(levels: int) -> bytes:
    """The whole run with folders inside each other under ``engine/``, to a path of ``levels``
    names, in as many members as let ``tarfile`` make them without a call too deep."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:", format=tarfile.PAX_FORMAT) as archive:
        for deep in [*range(300, levels, 300), levels]:
            archive.addfile(member("engine" + "/d" * (deep - 1), tarfile.DIRTYPE))
    return without_end(WHOLE) + buffer.getvalue()


def headed_for_all() -> bytes:
    """The whole run after a header that speaks for every member (``XGLTYPE``)."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:", pax_headers={"comment": "all"}):
        pass
    head = buffer.getvalue()
    return head[: head.index(b"comment=all") // 512 * 512 + 512] + WHOLE


# The review of #453 at 72e936e: archives that make tarfile raise something other than a
# TarError or OSError, and the rest of a hostile archive's ways.
MALFORMED.update(
    {
        "a PAX path with NUL": framed(tar_with(member("engine/x", path="engine/a\x00b"))),
        "a hard link to a missing member": framed(
            tar_with(member("engine/h", tarfile.LNKTYPE, "engine/missing"))
        ),
        "an absolute path": framed(tar_with(member("/tmp/ithax-escape.txt"))),
        "a .. path": framed(tar_with(member("engine/../../escape.txt"))),
        "a link pointing outside": framed(tar_with(member("engine/l", tarfile.SYMTYPE, "/etc"))),
        "a device": framed(tar_with(member("engine/dev", tarfile.CHRTYPE))),
        "a FIFO": framed(tar_with(member("engine/fifo", tarfile.FIFOTYPE))),
        "a size header beyond the data": framed(oversized()),
        "a name that is not UTF-8": framed(non_utf8_name()),
        # #561: what takes more memory or disk than the archive's own size says.
        "a sparse file": framed(tar_with(sparse())),
        **{case: framed(archive) for case, archive in MISSTATED.items()},
        "a last member past the end": framed(tar_with(member("engine/x", size=str(2**40)))),
        "a negative size in an extended header": framed(tar_with(member("engine/x", size="-1"))),
        "a member after a header that cannot be read": framed(unreadable_header()),
        "a header for every member": framed(headed_for_all()),
        "folders nested too deep to be removed": framed(nested(1500)),
        "one name more than the limit": framed(nested(MAX_MEMBER_DEPTH + 1)),
        "a header over the limit": framed(
            tar_with(member("engine/x", comment="c" * MAX_HEADER_BYTES))
        ),
        "more members than the limit": framed(
            without_end(WHOLE) + tarfile.TarInfo("engine/x").tobuf() * (MAX_HEADER_BYTES // 512)
        ),
    }
)


@pytest.mark.parametrize("case", list(MALFORMED))
def test_a_received_run_that_cannot_be_used_is_status_2_and_starts_nothing(
    tmp_path: Path, case: str
) -> None:
    """Every received layout is checked before the worker or the input watch starts: a
    run that cannot be used is status 2 with a diagnostic, its folder is removed, and no
    process of it is left."""
    folder = tmp_path / "host" / "RUN" / "1"
    err = io.StringIO()
    code = main(["run", str(folder)], stdin=io.BytesIO(MALFORMED[case]), stderr=err)
    assert code == EXIT_USAGE, (case, err.getvalue())
    assert "cannot receive the run" in err.getvalue() and "Traceback" not in err.getvalue()
    assert not folder.exists()
    assert run_folder_processes(folder) == []


def test_a_folder_that_was_there_already_is_left_as_it_was(tmp_path: Path) -> None:
    (tmp_path / "taken").mkdir()
    (tmp_path / "taken" / "theirs.txt").write_text("kept", encoding="utf-8")
    err = io.StringIO()
    code = main(["run", str(tmp_path / "taken")], stdin=io.BytesIO(framed(WHOLE)), stderr=err)
    assert code == EXIT_USAGE
    assert (tmp_path / "taken" / "theirs.txt").read_text(encoding="utf-8") == "kept"


def test_cancel_does_not_raise_when_the_workdir_is_gone(tmp_path: Path) -> None:
    worker = subprocess.Popen([sys.executable, "-c", "pass"])
    worker.wait(30)
    remote_host._cancel(worker, tmp_path / "gone" / "engine", 0.1)
