"""Research trials leave no process behind (review of #303; ``AGENTS.md``: "A process,
worker or lock left behind after a stop, cancel or failure" is P1).

The spec 6 and 7 trial scripts start engines through one helper,
``docs/research/trial_children.py``. This test checks that no trial script starts a
process another way (``subprocess`` and its functions, ``os.system``, ``os.popen``, the
``os.exec*``, ``os.spawn*``, ``os.posix_spawn*`` and ``os.fork*`` families, ``os.wait4``,
``pty``, ``multiprocessing``), and that the helper stops and reaps every child when its
driver gets SIGTERM, when a deadline passes, and when one child fails. A blocking launch
is in the class too (review of #303, fourth finding): SIGTERM to the driver alone never
reached the engine of a plain ``subprocess.run``. For the same reason every trial's entry
point is a Python driver: no shell or make script, no executable non-Python file but a
one-line ``exec`` wrapper, and no JavaScript launch that no Python driver supervises (fifth
finding)."""

import ast
import importlib.util
import os
import re
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
RESEARCH = ROOT / "docs" / "research"
HELPER = RESEARCH / "trial_children.py"
TRIALS = [RESEARCH / "spec-6-trials", RESEARCH / "spec-7-trials"]
OTHER_WAYS = re.compile(
    r"\bsubprocess\b|\bPopen\b|\bcheck_(?:output|call)\b|\bos\.(?:system|popen|fork\w*|exec\w*"
    r"|spawn\w*|posix_spawn\w*|wait4|startfile)\b|\bpty\b|\bmultiprocessing\b"
    r"|\bconcurrent\.futures\b|\bProcessPoolExecutor\b|\bcreate_subprocess_\w+|\bctypes\b|\bpexpect\b"
)
TIMEOUT_S = 30.0


def helper() -> ModuleType:
    spec = importlib.util.spec_from_file_location("trial_children", HELPER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["trial_children"] = module
    spec.loader.exec_module(module)
    return module


def wait_until(condition: Callable[[], object], timeout_s: float = TIMEOUT_S) -> None:
    end = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.02)


def alive(pid: int) -> bool:
    """True while ``pid`` runs; a zombie waiting for its new parent to reap it has ended."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except FileNotFoundError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


SCRIPTS = {".sh", ".bash", ".zsh", ".ksh", ".fish", ".ps1", ".bat", ".cmd", ".ipynb", ".mk"}
MAKEFILES = {"Makefile", "makefile", "GNUmakefile"}
#: The one form a non-Python entry point may take: it starts nothing but the Python driver.
WRAPPER = re.compile(r'#!/bin/sh\nexec python3? -I [\w./-]+\.py "\$@"\n')
JS = {".js", ".mjs", ".cjs", ".ts"}
JS_LAUNCH = re.compile(r"child_process|\.launch\(|\bspawn\(|\bexecFile|\bfork\(")


def entry_point_problems(folder: Path) -> list[Path]:
    """Files that could start a process other than through a Python driver: a script or
    Makefile, or any file but Python with a ``#!`` line or the executable bit, unless it is
    exactly the one-line ``exec python3 -I driver.py "$@"`` wrapper."""
    found = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if path.suffix in SCRIPTS or path.name in MAKEFILES:
            found.append(path)
        elif path.suffix != ".py":
            with path.open("rb") as handle:
                head = handle.read(300)
            if (head.startswith(b"#!") or path.stat().st_mode & 0o111) and not WRAPPER.fullmatch(
                head.decode("utf-8", "replace")
            ):
                found.append(path)
    return found


def unsupervised_js(folder: Path) -> list[Path]:
    """JavaScript that starts a process (a browser, a child) and that no Python driver
    under ``trial_children`` names."""
    drivers = [p.read_text("utf-8") for p in folder.rglob("*.py")]
    drivers = [text for text in drivers if "trial_children" in text]
    return [
        path
        for path in sorted(folder.rglob("*"))
        if path.suffix in JS
        and "node_modules" not in path.parts
        and JS_LAUNCH.search(path.read_text("utf-8", "replace"))
        and not any(path.name in text for text in drivers)
    ]


def test_every_trial_entry_point_is_a_python_driver() -> None:
    """A shell, make or JavaScript driver passes no stop on to what it started (review of
    #303, fifth finding): every trial starts from Python, through ``trial_children``."""
    found = [
        str(path.relative_to(ROOT))
        for folder in TRIALS
        for path in entry_point_problems(folder) + unsupervised_js(folder)
    ]
    assert not found, f"start these from a Python driver through trial_children: {found}"


def test_the_entry_point_check_finds_each_kind(tmp_path: Path) -> None:
    files = {
        "run.sh": "ccx -i job\n",
        "run": "#!/usr/bin/env bash\nccx -i job\n",
        "Makefile": "all:\n\tccx -i job\n",
        "trial.ipynb": "{}\n",
        "run.ps1": "ccx -i job\n",
        "data.bin": "x",
        "wrapper": '#!/bin/sh\nexec python3 -I driver.py "$@"\n',
        "wrapper_plus": '#!/bin/sh\nexec python3 -I driver.py "$@"\nccx -i job\n',
        "driver.py": "#!/usr/bin/env python3\n",
        "output.txt": "plain\n",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    (tmp_path / "data.bin").chmod(0o755)
    (tmp_path / "wrapper").chmod(0o755)
    found = [p.name for p in entry_point_problems(tmp_path)]
    assert found == [
        "Makefile",
        "data.bin",
        "run",
        "run.ps1",
        "run.sh",
        "trial.ipynb",
        "wrapper_plus",
    ]


def test_the_js_check_wants_a_python_driver(tmp_path: Path) -> None:
    (tmp_path / "run.mjs").write_text("const browser = await chromium.launch();\n")
    (tmp_path / "page.js").write_text("draw();\n")
    assert [p.name for p in unsupervised_js(tmp_path)] == ["run.mjs"]
    (tmp_path / "run_web.py").write_text("from trial_children import run_supervised  # run.mjs\n")
    assert unsupervised_js(tmp_path) == []


def test_no_trial_starts_a_process_outside_the_helper() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{n}"
        for folder in TRIALS
        for path in sorted(folder.rglob("*.py"))
        for n, line in enumerate(path.read_text("utf-8").splitlines(), 1)
        if OTHER_WAYS.search(line)
    ]
    assert not found, f"start these through docs/research/trial_children.py: {found}"


@pytest.mark.parametrize(
    "line",
    [
        "p = subprocess.Popen(cmd)",
        "subprocess.run(cmd, check=True)",
        "import subprocess",
        "from subprocess import check_output",
        "out = check_output(cmd)",
        "os.system('ccx -i job')",
        "os.popen('ccx -v').read()",
        "os.execvp('ccx', args)",
        "os.spawnlp(os.P_WAIT, 'ccx', 'ccx')",
        "os.posix_spawnp('ccx', args, env)",
        "os.forkpty()",
        "import pty",
        "from multiprocessing import Pool",
    ],
)
def test_the_check_finds_every_other_way(line: str) -> None:
    assert OTHER_WAYS.search(line)


def raw_reads(source: str) -> list[int]:
    """Lines that read the command line or environment directly: ``sys.argv``,
    ``os.environ[...]``, ``os.environ.get`` or ``os.getenv``. ``dict(os.environ, ...)``,
    a copy for a child, is not a read."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        name = ast.unparse(node) if isinstance(node, ast.Attribute | ast.Subscript) else ""
        if (
            name == "sys.argv"
            or name in ("os.environ.get", "os.getenv")
            or (isinstance(node, ast.Subscript) and ast.unparse(node.value) == "os.environ")
        ):
            lines.append(getattr(node, "lineno", 0))
    return sorted(set(lines))


def test_no_trial_reads_its_arguments_but_through_the_helper() -> None:
    """A relative path handed to a child that runs in another folder names the wrong file
    (review of #303, seventh finding); the helper's readers make paths absolute."""
    found = [
        f"{path.relative_to(ROOT)}:{n}"
        for folder in TRIALS
        for path in sorted(folder.rglob("*.py"))
        for n in raw_reads(path.read_text("utf-8"))
    ]
    assert not found, f"read these through trial_children's path_arg, env_path and so on: {found}"


def test_the_read_check_finds_each_kind() -> None:
    source = (
        "a = sys.argv[1]\nb = os.environ['X']\nc = os.environ.get('Y')\nd = os.getenv('Z')\n"
        "e = dict(os.environ, Q='1')\nf = path_arg(1)\n"
    )
    assert raw_reads(source) == [1, 2, 3, 4]


def test_the_readers_make_paths_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tc = helper()
    monkeypatch.chdir(tmp_path)
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").symlink_to(sys.executable)
    argv = ["driver.py", "scratch", "venv/bin/python", "lmp", "--threads", "4", "label"]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setenv("TRIAL_DIR", "runs")
    monkeypatch.setenv("TRIAL_EXE", "bin/ccx")
    assert tc.path_arg(1) == tmp_path / "scratch"
    assert tc.command_arg(2) == str(venv / "python")  # absolute, the venv link kept
    assert tc.command_arg(3) == "lmp"  # a bare name is looked up on PATH
    assert tc.path_args(1)[0].is_absolute()
    assert tc.command_args(2) == [str(venv / "python"), "lmp", "--threads", "4", "label"]
    assert tc.flag_value("--threads", "1") == "4"
    assert tc.has_flag("--threads") and not tc.has_flag("--other")
    assert tc.text_arg(6) == "label" and tc.text_arg(9, "x") == "x"
    assert tc.env_path("TRIAL_DIR") == tmp_path / "runs"
    assert tc.env_path("TRIAL_MISSING", "default") == tmp_path / "default"
    assert tc.env_command("TRIAL_EXE") == str(tmp_path / "bin" / "ccx")
    assert tc.env_command("TRIAL_MISSING") is None


IMPORTER = Path(__file__).resolve().parent / "research_trial_import.py"
ALL_TRIALS = [RESEARCH / "spec-5-trials", *TRIALS]
TRIAL_MODULES = sorted(p for folder in ALL_TRIALS for p in folder.rglob("*.py"))


@pytest.mark.parametrize("path", TRIAL_MODULES, ids=lambda p: str(p.relative_to(RESEARCH)))
def test_every_trial_module_imports(path: Path) -> None:
    """Each trial imports in a fresh interpreter, from its own folder, with engines that are
    not installed stubbed; work happens only under ``main()`` (review of #303, eighth
    finding: five CalculiX trials failed at import after a refactor)."""
    done = import_trial(path)
    assert done.returncode == 0, done.stderr[-2000:]


def import_trial(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(IMPORTER), str(path)],
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S * 2,
        check=False,
    )


def test_the_import_check_never_stubs_our_own_code(tmp_path: Path) -> None:
    """A missing name in the helper or in a sibling module fails; an engine that is not
    installed is still stubbed (review of #303, ninth finding)."""
    header = f"import sys\nsys.path.insert(0, {str(RESEARCH)!r})\n"
    (tmp_path / "helper.py").write_text("def present() -> int:\n    return 1\n")
    trial = tmp_path / "trial.py"
    trial.write_text(header + "from trial_children import no_such_name\n")
    assert "ImportError" in import_trial(trial).stderr
    trial.write_text(header + "import helper\nX = helper.absent()\n")
    assert "AttributeError" in import_trial(trial).stderr
    trial.write_text(header + "from helper import absent\n")
    assert "ImportError" in import_trial(trial).stderr
    trial.write_text(header + "import helper\nimport no_such_engine\nX = helper.present()\n")
    done = import_trial(trial)
    assert done.returncode == 0, done.stderr


def unexplained_check_false(source: str) -> list[int]:
    """Calls that pass ``check=False`` with no ``# exit:`` comment on any of their lines."""
    lines = source.splitlines()
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and any(
            k.arg == "check" and isinstance(k.value, ast.Constant) and k.value.value is False
            for k in node.keywords
        ):
            span = lines[node.lineno - 1 : (node.end_lineno or node.lineno)]
            if not any("# exit:" in line for line in span):
                found.append(node.lineno)
    return found


def test_every_expected_failure_says_why() -> None:
    """Runs fail on a non-zero exit by default, so no result is read from a failed run
    (review of #303, tenth finding); a run expected to fail says why."""
    found = [
        f"{path.relative_to(ROOT)}:{n}"
        for path in [HELPER, *TRIAL_MODULES]
        for n in unexplained_check_false(path.read_text("utf-8"))
    ]
    assert not found, f"add an '# exit:' comment saying why the failure is expected: {found}"


def test_the_exit_check_finds_an_unexplained_one() -> None:
    source = (
        "run(a, check=False)\nrun(b, check=False)  # exit: expected\n"
        "run(\n    c,\n    check=False,\n)  # exit: on the closing line\nrun(d, check=True)\n"
    )
    assert unexplained_check_false(source) == [1]


def test_the_check_passes_the_helper() -> None:
    assert not OTHER_WAYS.search("done = run_supervised(cmd, 600.0, cwd=folder, check=True)")


DRIVER = """
import sys
sys.path.insert(0, {research!r})
from trial_children import Child, supervise
supervise([Child(["sh", "-c", c]) for c in {commands!r}], **{options!r})
"""
SLEEPER = "echo $$ > {pid}; exec sleep 300"
# Traps SIGTERM, notes it in a file and keeps running, so only SIGKILL ends it; the note
# tells the test that cleanup has begun.
STAYER = "trap 'echo term >> {note}' TERM; echo $$ > {pid}; while :; do sleep 0.1; done"


def start_driver(tmp_path: Path, commands: list[str], **options: float) -> subprocess.Popen[bytes]:
    script = tmp_path / "driver.py"
    options.setdefault("deadline_s", 600.0)
    script.write_text(
        DRIVER.format(research=str(RESEARCH), commands=commands, options=options), "utf-8"
    )
    return subprocess.Popen([sys.executable, str(script)], start_new_session=True)


def written(path: Path) -> bool:
    return path.exists() and path.read_text().strip() != ""


def check_none_left(driver: subprocess.Popen[bytes], pid_files: list[Path], status: int) -> None:
    """The driver ends with ``status``, and no child whose pid file exists outlives it."""
    try:
        assert driver.wait(timeout=TIMEOUT_S) == status
        children = [int(p.read_text()) for p in pid_files if written(p)]
        wait_until(lambda: not any(alive(pid) for pid in children), timeout_s=5.0)
    finally:
        if driver.poll() is None:
            os.killpg(driver.pid, signal.SIGKILL)
            driver.wait()


BLOCKING_DRIVER = """
import sys
sys.path.insert(0, {research!r})
from trial_children import run_supervised
run_supervised(["sh", "-c", {command!r}], 600.0)
"""


def test_a_terminated_driver_of_a_blocking_run_leaves_no_child(tmp_path: Path) -> None:
    """SIGTERM to the driver alone, not its group, while a blocking engine stand-in runs."""
    pid = tmp_path / "engine.pid"
    script = tmp_path / "blocking.py"
    command = SLEEPER.format(pid=pid)
    script.write_text(BLOCKING_DRIVER.format(research=str(RESEARCH), command=command), "utf-8")
    driver = subprocess.Popen([sys.executable, str(script)], start_new_session=True)
    wait_until(lambda: written(pid))
    driver.send_signal(signal.SIGTERM)
    check_none_left(driver, [pid], -signal.SIGTERM)


def test_a_terminated_viewer_trial_leaves_no_child(tmp_path: Path) -> None:
    """SIGTERM to run_offscreen.py alone while its render step (a stand-in for the venv's
    Python, which writes its pid and sleeps) is running."""
    pid = tmp_path / "render.pid"
    stand_in = tmp_path / "python"
    stand_in.write_text(f"#!/bin/sh\necho $$ > {pid}\nexec sleep 300\n")
    stand_in.chmod(0o755)
    trial = RESEARCH / "spec-6-trials" / "viewer" / "run_offscreen.py"
    driver = subprocess.Popen([sys.executable, str(trial), str(stand_in)], start_new_session=True)
    wait_until(lambda: written(pid))
    driver.send_signal(signal.SIGTERM)
    check_none_left(driver, [pid], -signal.SIGTERM)


def test_a_terminated_outer_driver_of_a_nested_supervisor_leaves_no_child(tmp_path: Path) -> None:
    """Two levels, default graces: the outer driver supervises an inner driver that
    supervises an engine stand-in ignoring SIGTERM. SIGTERM to the outer driver alone
    (review of #303, sixth finding)."""
    pid, note = tmp_path / "engine.pid", tmp_path / "engine.note"
    inner = tmp_path / "inner.py"
    inner.write_text(
        DRIVER.format(
            research=str(RESEARCH),
            commands=[STAYER.format(pid=pid, note=note)],
            options={"deadline_s": 600.0},
        ),
        "utf-8",
    )
    driver = start_driver(tmp_path, [f"exec {sys.executable} {inner}"])
    wait_until(lambda: written(pid))
    driver.send_signal(signal.SIGTERM)
    check_none_left(driver, [pid], -signal.SIGTERM)
    assert written(note), "the engine got SIGTERM from the inner supervisor first"


def test_a_nested_supervisor_caps_its_grace_at_a_quarter_of_its_parent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tc = helper()
    assert tc._nested_limit(5.0) == 5.0
    monkeypatch.setenv(tc.GRACE_ENV, "5.0")
    assert tc._nested_limit(5.0) == 1.25
    assert tc._nested_limit(0.5) == 0.5
    monkeypatch.setenv(tc.GRACE_ENV, "not a number")
    assert tc._nested_limit(5.0) == 5.0


def test_a_terminated_driver_leaves_no_child(tmp_path: Path) -> None:
    pids = [tmp_path / f"pid.{n}" for n in (1, 2)]
    driver = start_driver(tmp_path, [SLEEPER.format(pid=p) for p in pids])
    wait_until(lambda: all(written(p) for p in pids))
    assert all(alive(int(p.read_text())) for p in pids)
    driver.send_signal(signal.SIGTERM)
    check_none_left(driver, pids, -signal.SIGTERM)


def test_a_hangup_leaves_no_child(tmp_path: Path) -> None:
    pid = tmp_path / "pid"
    driver = start_driver(tmp_path, [SLEEPER.format(pid=pid)])
    wait_until(lambda: written(pid))
    driver.send_signal(signal.SIGHUP)
    check_none_left(driver, [pid], -signal.SIGHUP)


def test_a_second_sigterm_during_cleanup_still_kills(tmp_path: Path) -> None:
    pid, note = tmp_path / "pid", tmp_path / "note"
    driver = start_driver(tmp_path, [STAYER.format(pid=pid, note=note)], grace_s=3.0)
    wait_until(lambda: written(pid))
    driver.send_signal(signal.SIGTERM)
    wait_until(lambda: written(note))  # cleanup has sent SIGTERM; it is in its grace period
    driver.send_signal(signal.SIGTERM)
    check_none_left(driver, [pid], -signal.SIGTERM)


def test_a_signal_during_deadline_cleanup_still_kills(tmp_path: Path) -> None:
    pid, note = tmp_path / "pid", tmp_path / "note"
    command = STAYER.format(pid=pid, note=note)
    driver = start_driver(tmp_path, [command], deadline_s=0.5, grace_s=3.0)
    wait_until(lambda: written(note))  # the deadline passed and cleanup began
    driver.send_signal(signal.SIGINT)
    check_none_left(driver, [pid], -signal.SIGINT)  # Python ends an uncaught Ctrl-C by SIGINT


def test_a_signal_during_spawn_leaves_no_child(tmp_path: Path) -> None:
    pids = [tmp_path / f"pid.{n}" for n in range(4)]
    first = f"echo $$ > {pids[0]}; kill -TERM $PPID; exec sleep 300"
    commands = [first] + [SLEEPER.format(pid=p) for p in pids[1:]]
    driver = start_driver(tmp_path, commands)
    check_none_left(driver, pids, -signal.SIGTERM)


def test_a_deadline_stops_and_reaps_every_child() -> None:
    tc = helper()
    outcomes = tc.supervise(
        [tc.Child(["sleep", "300"]) for _ in range(2)], deadline_s=0.2, check=False
    )
    assert [o.returncode for o in outcomes] == [-signal.SIGTERM, -signal.SIGTERM]
    assert all(o.stopped for o in outcomes)


def test_a_failed_run_raises_by_default_with_its_output(tmp_path: Path) -> None:
    """No result is read from a failed run (review of #303, tenth finding)."""
    tc = helper()
    with pytest.raises(tc.TrialFailed, match="boom"):
        tc.run_supervised(["sh", "-c", "echo boom; exit 4"], 60.0)
    log = tmp_path / "log"
    with pytest.raises(tc.TrialFailed, match="bang"):
        tc.run_one(tc.Child(["sh", "-c", "echo bang; exit 5"], log=log), 60.0)
    assert tc.run_supervised(["sh", "-c", "exit 6"], 60.0, check=False).returncode == 6


def test_fresh_folder_and_remove_outputs_leave_nothing_from_before(tmp_path: Path) -> None:
    tc = helper()
    (tmp_path / "case").mkdir()
    (tmp_path / "case" / "old.dat").write_text("old")
    assert list(tc.fresh_folder(tmp_path / "case").iterdir()) == []
    (tmp_path / "job.dat").write_text("old")
    (tmp_path / "job.inp").write_text("keep")
    tc.remove_outputs(tmp_path, "job.dat", "job.frd")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["case", "job.inp"]


#: Traps SIGTERM and exits 0, as a solver that saves and quits on a stop would.
QUITTER = "trap 'exit 0' TERM; touch {ready}; while :; do sleep 0.05; done"
#: Long enough for the shell to install its trap on a loaded machine.
TRAP_DEADLINE_S = 2.0


def test_a_child_that_exits_0_after_the_deadline_has_not_succeeded(tmp_path: Path) -> None:
    """Review of #303, eleventh finding: a run stopped at its deadline is never a finished
    run, whatever its exit code."""
    tc = helper()
    quitter = ["sh", "-c", QUITTER.format(ready=tmp_path / "ready")]
    with pytest.raises(tc.TrialTimedOut):
        tc.supervise([tc.Child(quitter)], deadline_s=TRAP_DEADLINE_S)
    with pytest.raises(tc.TrialTimedOut):
        tc.run_supervised(quitter, TRAP_DEADLINE_S)
    (outcome,) = tc.supervise([tc.Child(quitter)], deadline_s=TRAP_DEADLINE_S, check=False)
    assert (outcome.returncode, outcome.timed_out, outcome.stopped) == (0, True, True)
    assert not tc.succeeded(outcome)
    assert tc.exit_status(outcome) == "0 after the deadline"
    done = tc.run_supervised(quitter, TRAP_DEADLINE_S, check=False)
    assert done.outcome.timed_out and not tc.succeeded(done)


def test_a_peer_stopped_after_a_failure_has_not_succeeded(tmp_path: Path) -> None:
    tc = helper()
    ready = tmp_path / "ready"
    fail_once_ready = f"while [ ! -f {ready} ]; do sleep 0.02; done; exit 3"
    failing, peer = tc.supervise(
        [
            tc.Child(["sh", "-c", fail_once_ready]),
            tc.Child(["sh", "-c", QUITTER.format(ready=ready)]),
        ],
        deadline_s=60.0,
        check=False,
    )
    assert failing.returncode == 3 and not failing.stopped
    assert peer.returncode == 0 and peer.stopped and not peer.timed_out
    assert not tc.succeeded(peer)


def test_a_nested_run_that_times_out_fails_its_parent(tmp_path: Path) -> None:
    tc = helper()
    inner = tmp_path / "inner.py"
    inner.write_text(
        f"import sys\nsys.path.insert(0, {str(RESEARCH)!r})\n"
        "from trial_children import run_supervised\n"
        f"run_supervised(['sh', '-c', {QUITTER.format(ready=tmp_path / 'ready')!r}], 2.0)\n",
        "utf-8",
    )
    with pytest.raises(tc.TrialFailed, match="timed out"):
        tc.run_supervised([sys.executable, str(inner)], 60.0)


def returncode_reads(source: str) -> list[int]:
    """Lines that read ``.returncode`` themselves instead of through ``succeeded`` or
    ``exit_status``."""
    return sorted(
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute) and node.attr == "returncode"
    )


def test_no_trial_reads_a_return_code_itself() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{n}"
        for folder in TRIALS
        for path in sorted(folder.rglob("*.py"))
        for n in returncode_reads(path.read_text("utf-8"))
    ]
    assert not found, f"use trial_children.succeeded or exit_status: {found}"


def test_the_return_code_check_finds_a_read() -> None:
    assert returncode_reads("if p.returncode != 0:\n    pass\nok = succeeded(p)\n") == [1]


def test_a_failing_child_stops_its_peer() -> None:
    tc = helper()
    outcomes = tc.supervise(
        [tc.Child(["sh", "-c", "exit 3"]), tc.Child(["sleep", "300"])], deadline_s=60.0, check=False
    )
    assert outcomes[0].returncode == 3
    assert outcomes[1].returncode == -signal.SIGTERM
    assert outcomes[1].stopped


def test_children_that_finish_are_reported_as_they_ended(tmp_path: Path) -> None:
    tc = helper()
    log = tmp_path / "log.echo"
    outcome = tc.run_one(tc.Child(["sh", "-c", "echo hello"], log=log), deadline_s=60.0)
    assert (outcome.returncode, outcome.stopped) == (0, False)
    assert log.read_text() == "hello\n"


# The leader exits on SIGTERM; its child ignores SIGTERM (an ignored signal stays ignored
# across exec), so only a SIGKILL to the whole group ends it (review of #303).
STUBBORN = 'sh -c "trap \\"\\" TERM; echo \\$\\$ > {}; exec sleep 300" & wait'


def test_a_descendant_that_ignores_sigterm_is_killed(tmp_path: Path) -> None:
    tc = helper()
    pid_file = tmp_path / "pid"
    child = tc.Child(["sh", "-c", STUBBORN.format(pid_file)])
    outcomes = tc.supervise([child], deadline_s=2.0, grace_s=0.5, check=False)
    descendant = int(pid_file.read_text())
    try:
        assert outcomes[0].stopped
        wait_until(lambda: not alive(descendant), timeout_s=5.0)
    finally:
        if alive(descendant):
            os.kill(descendant, signal.SIGKILL)


def test_an_error_in_cleanup_still_sends_sigkill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tc = helper()
    pid, note = tmp_path / "pid", tmp_path / "note"
    real = tc._signal_groups

    def failing(groups: list[int], sig: int) -> None:
        if sig == signal.SIGTERM:
            raise PermissionError("cleanup failed")
        real(groups, sig)

    monkeypatch.setattr(tc, "_signal_groups", failing)
    child = tc.Child(["sh", "-c", STAYER.format(pid=pid, note=note)])
    with pytest.raises(PermissionError):
        tc.supervise([child], deadline_s=1.0)
    wait_until(lambda: not alive(int(pid.read_text())), timeout_s=5.0)


def test_a_child_that_cannot_be_reaped_is_reported_not_waited_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tc = helper()
    pid = tmp_path / "pid"
    monkeypatch.setattr(tc, "_poll", lambda runs: None)  # as uninterruptible sleep looks
    child = tc.Child(["sh", "-c", SLEEPER.format(pid=pid)])
    start = time.monotonic()
    outcomes = tc.supervise([child], deadline_s=0.3, grace_s=0.2, kill_wait_s=0.5, check=False)
    assert time.monotonic() - start < 5.0
    assert outcomes[0].stopped
    assert outcomes[0].returncode == -signal.SIGKILL
    os.waitpid(int(pid.read_text()), 0)  # reap the killed child the test hid from the helper
