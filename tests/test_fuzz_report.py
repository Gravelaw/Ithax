"""The nightly fuzz run (#248): ``scripts/fuzz_report.py`` turns a failed run's pytest output
into the issue body, and ``.github/workflows/fuzz.yml`` runs on its schedule only, at length,
within a time limit, and opens or updates an issue on failure."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "fuzz_report.py"
WORKFLOW = ROOT / ".github" / "workflows" / "fuzz.yml"

sys.path.insert(0, str(SCRIPT.parent))
import fuzz_report  # noqa: E402

RUN = "https://github.com/o/r/actions/runs/1"

REPRODUCE = (
    "You can reproduce this test case by temporarily adding"
    " @reproduce_failure('6.170.15', b'AEEygA==') as a decorator on your test function"
)

#: pytest's output for a Hypothesis failure, as printed with Hypothesis 6.170 and xdist.
LOG = """\
=================================== FAILURES ===================================
__________________________________ test_small __________________________________
[gw0] linux -- Python 3.13.18 /home/user/Ithax/.venv/bin/python

n = 50, s = ''

    @settings(print_blob=True)
    @given(st.integers(), st.text())
    def test_small(n, s):
>       assert n < 50, s
E       AssertionError:
E       assert 50 < 50
E       Failing test case: test_small(
E           n=50,
E           s='',  # or any other generated value
E       )
E
E       {REPRODUCE}

test_f.py:5: AssertionError
=========================== short test summary info ============================
FAILED test_f.py::test_small - AssertionError:
1 failed in 3.07s
""".replace("{REPRODUCE}", REPRODUCE)


def test_a_failing_example_is_reported_with_its_test_and_replay_line() -> None:
    examples = fuzz_report.failing_examples(LOG)
    assert examples == [
        (
            "test_small",
            "Failing test case: test_small(\n    n=50,\n    s='',  # or any other generated"
            " value\n)\n\nYou can reproduce this test case by temporarily adding"
            " @reproduce_failure('6.170.15', b'AEEygA==') as a decorator on your test function",
        )
    ]
    body = fuzz_report.report(LOG, RUN)
    assert body.startswith(f"The nightly fuzz run failed: {RUN}\n")
    assert "FAILED test_f.py::test_small - AssertionError:" in body
    assert "Failing example in `test_small`:" in body
    assert "@reproduce_failure('6.170.15', b'AEEygA==')" in body
    assert "No failing example" not in body and "The output's last" not in body


def test_the_older_falsifying_example_wording_is_read_too() -> None:
    log = LOG.replace("Failing test case", "Falsifying example")
    [(section, example)] = fuzz_report.failing_examples(log)
    assert section == "test_small"
    assert example.startswith("Falsifying example: test_small(")


def test_output_without_an_example_is_reported_by_its_last_lines() -> None:
    log = "\n".join(f"line {n}" for n in range(100)) + "\nERROR tests/properties - boom\n"
    body = fuzz_report.report(log, RUN)
    assert "ERROR tests/properties - boom" in body
    assert "No failing example was found for: tests/properties." in body
    assert f"The output's last {fuzz_report.TAIL_LINES} lines:" in body
    assert "line 41\n" in body and "line 40\n" not in body


#: pytest's output for two tests, as Hypothesis 6.170.15 printed it: ``test_two_bugs`` found
#: two distinct failures, reported as an exception group, and ``test_one_bug`` one.
GROUP_LOG = (ROOT / "tests" / "fuzz_fixtures" / "exception-group.log").read_text(encoding="utf-8")


def test_each_failure_of_an_exception_group_is_reported() -> None:
    examples = fuzz_report.failing_examples(GROUP_LOG)
    assert [section for section, _ in examples] == [
        "test_two_bugs",
        "test_two_bugs",
        "test_one_bug",
    ]
    small, big, one = (example for _, example in examples)
    assert small.startswith("Failing test case: test_two_bugs(\n    n=-11,\n)")
    assert small.endswith(
        "@reproduce_failure('6.170.15', b'AEH1') as a decorator on your test function"
    )
    assert big.startswith("Failing test case: test_two_bugs(\n    n=11,\n)")
    assert "b'AEEL'" in big and "+----" not in big
    assert one.startswith("Failing test case: test_one_bug(\n    n=50,\n)")
    body = fuzz_report.report(GROUP_LOG, RUN)
    assert body.count("Failing example in `test_two_bugs`:") == 2
    assert "No failing example" not in body and "The output's last" not in body


def test_a_failing_test_without_an_example_beside_others_is_named_with_the_tail() -> None:
    # Review of PR #331: the tail was added only when no example at all was found, so a
    # hang or an error beside a found example went unreported.
    log = GROUP_LOG.replace(
        "2 failed in 0.19s",
        "ERROR tests/properties/test_h.py::test_hangs - Failed: Timeout\n3 failed in 0.19s",
    )
    body = fuzz_report.report(log, RUN)
    assert body.count("Failing example in") == 3
    assert "No failing example was found for: test_hangs." in body
    assert (
        "ERROR tests/properties/test_h.py::test_hangs - Failed: Timeout"
        in body.split("The output's last")[1]
    )


def test_a_hang_stopped_by_the_time_limit_is_reported_with_the_hung_tests_stack() -> None:
    # Review of PR #331: a hang reached the job's limit and no issue was filed. Now
    # `timeout --signal=INT` stops pytest first; this is its output, with the stack that
    # `-o faulthandler_timeout` wrote (pytest 9.2, xdist, 2026-12-04).
    log = (ROOT / "tests" / "fuzz_fixtures" / "hang.log").read_text(encoding="utf-8")
    [dump] = fuzz_report.hang_dumps(log)
    assert dump.startswith("Timeout (0:00:04)!\nThread 0x")
    assert 'tests/properties/test_hang.py", line 7 in test_hangs' in dump
    assert "KeyboardInterrupt" not in dump
    body = fuzz_report.report(log, RUN)
    assert "A test ran past the time limit; every thread's stack:" in body
    assert "KeyboardInterrupt" in body.split("The output's last")[1]


#: A test whose second example kills its worker.
DEADLY = """\
import os, signal
from hypothesis import example, given, settings, strategies as st
@settings(database=None, max_examples=2)
@example(b'harmless')
@example(b'deadly')
@given(st.just(b'harmless'))
def test_reads(raw):
    if raw == b'deadly':
        os.kill(os.getpid(), signal.SIGKILL)
"""
#: A test that keeps its input and passes, then one that keeps none and kills the worker.
DEADLY_AND_NOT_KEPT = """\
import os, signal
from hypothesis import given, settings, strategies as st
@settings(database=None, max_examples=2)
@given(st.just(b'innocent'))
def test_a_passes(raw):
    pass
def test_b_keeps_nothing():
    os.kill(os.getpid(), signal.SIGKILL)
"""


def _run_with_a_crash(folder: Path, tests: str) -> tuple[str, Path]:
    """The output of a real run of ``tests``, which kill their worker, and the kept inputs."""
    (folder / "properties").symlink_to(ROOT / "tests" / "properties")
    (folder / "conftest.py").write_text(
        "from properties.conftest import pytest_collection_modifyitems\n", encoding="utf-8"
    )
    (folder / "test_crash.py").write_text(tests, encoding="utf-8")
    inputs = folder / "inputs"
    inputs.mkdir()
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-n", "1"]
    done = subprocess.run(
        [*command, "--rootdir", str(folder), "-c", os.devnull, "test_crash.py"],
        cwd=folder,
        env={**os.environ, "FUZZ_INPUTS": str(inputs), "PYTHONPATH": str(folder)},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 1, done.stdout + done.stderr
    return done.stdout, inputs


@pytest.mark.skipif(sys.platform == "win32", reason="SIGKILL and symlinks: POSIX only")
def test_a_worker_that_dies_is_reported_with_the_input_that_killed_it(tmp_path: Path) -> None:
    log, inputs = _run_with_a_crash(tmp_path, DEADLY)
    body = fuzz_report.report(log, RUN, inputs)
    assert "The worker `gw0` died (aborted or killed) while running" in body
    assert "test_crash.py::test_reads" in body
    assert "The input it was trying:\n\n```\n{'raw': b'deadly'}\n```" in body
    assert "before its closing line" not in body
    assert "was not kept" in fuzz_report.report(log, RUN)


@pytest.mark.skipif(sys.platform == "win32", reason="SIGKILL and symlinks: POSIX only")
def test_the_input_of_another_test_is_never_shown(tmp_path: Path) -> None:
    log, inputs = _run_with_a_crash(tmp_path, DEADLY_AND_NOT_KEPT)
    assert "innocent" in (inputs / "gw0.txt").read_text(encoding="utf-8")
    body = fuzz_report.report(log, RUN, inputs)
    assert "while running `test_crash.py::test_b_keeps_nothing`" in body
    assert "The input it was trying was not kept." in body and "innocent" not in body


def test_a_run_killed_before_its_end_is_reported_as_killed() -> None:
    assert "stopped or killed before its closing line" in fuzz_report.report("....", RUN)
    assert "before its closing line" not in fuzz_report.report(LOG, RUN)


def test_a_test_is_named_from_its_summary_line() -> None:
    assert fuzz_report.test_name("FAILED a/b.py::test_x[SIGINT] - boom") == "test_x[SIGINT]"
    assert fuzz_report.test_name("ERROR a/b.py::C::test_y") == "test_y"
    assert fuzz_report.test_name("ERROR a/b.py - collection") == "a/b.py"


def test_a_long_report_is_cut_below_githubs_limit() -> None:
    log = LOG.replace("n=50,", "n=50,\nE           " + "x" * 100_000 + ",")
    body = fuzz_report.report(log, RUN)
    assert len(body) < 65_536
    assert body.endswith("the run's log has the rest.)\n")


def test_the_command_writes_the_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log = tmp_path / "fuzz.log"
    log.write_text(LOG, encoding="utf-8")
    assert fuzz_report.main([str(log), RUN]) == 0
    assert capsys.readouterr().out == fuzz_report.report(LOG, RUN)


def test_the_workflow_runs_on_schedule_at_length_and_never_gates_a_pr() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    on = text.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    assert "schedule:" in on and "workflow_dispatch:" in on
    assert "pull_request" not in on and "push" not in on
    assert "timeout-minutes: 30" in text
    assert "HYPOTHESIS_PROFILE: nightly" in text
    assert "fuzz" not in (ROOT / ".github" / "workflows" / "checks.yml").read_text("utf-8")


def test_the_parts_of_the_workflow_hold_every_property_test() -> None:
    """The step's own lines, run for each part (#891)."""
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "part: [0, 1, 2, 3]" in text and "PART: ${{ matrix.part }}" in text
    lines = text.split("          mine=()\n", 1)[1].split("          timeout ", 1)[0]
    script = "mine=()\n" + lines + 'printf "%s\\n" "${mine[@]}"'
    parts = [
        subprocess.run(
            ["bash", "-euo", "pipefail", "-c", script],
            cwd=ROOT,
            env={**os.environ, "PART": part, "LC_ALL": "C"},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        for part in ("0", "1", "2", "3")
    ]
    every = {
        f"tests/properties/{path.name}" for path in (ROOT / "tests/properties").rglob("test_*.py")
    }
    assert sum(map(len, parts)) == len(every)
    assert set().union(*parts) == every
    assert parts[3] == ["tests/properties/test_calculators_never_raise.py"]


def test_the_workflow_files_the_report_on_failure() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "issues: write" in text
    assert "if: failure() || cancelled()" in text
    assert 'python scripts/fuzz_report.py "$RUNNER_TEMP/fuzz.log" "$RUN_URL"' in text
    assert "/comments" in text and 'repos/$GITHUB_REPOSITORY/issues" -f "title=' in text


def test_the_nightly_profile_is_much_larger_than_a_pr_run() -> None:
    profiles = (ROOT / "tests" / "properties" / "profiles.py").read_text(encoding="utf-8")
    assert (
        'settings.register_profile("nightly", max_examples=20_000, deadline=None, print_blob=True)'
        in profiles
    )


def test_a_tests_own_count_gives_way_to_a_long_profile() -> None:
    script = (
        "import sys; sys.path.insert(0, 'tests');"
        "from properties.profiles import examples;"
        "print(examples(60), examples(30_000), examples(60, at_most=2000))"
    )

    def run(profile: str) -> str:
        env = {**os.environ, "HYPOTHESIS_PROFILE": profile}
        done = subprocess.run(
            [sys.executable, "-c", script],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    assert run("ci") == "60 30000 60"
    assert run("nightly") == "20000 30000 2000"
    assert run("thorough") == "2000 30000 2000"
