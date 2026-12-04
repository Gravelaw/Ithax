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
    assert "No failing example" not in body


def test_the_older_falsifying_example_wording_is_read_too() -> None:
    log = LOG.replace("Failing test case", "Falsifying example")
    [(section, example)] = fuzz_report.failing_examples(log)
    assert section == "test_small"
    assert example.startswith("Falsifying example: test_small(")


def test_output_without_an_example_is_reported_by_its_last_lines() -> None:
    log = "\n".join(f"line {n}" for n in range(100)) + "\nERROR tests/properties - boom\n"
    body = fuzz_report.report(log, RUN)
    assert "ERROR tests/properties - boom" in body
    assert f"its last {fuzz_report.TAIL_LINES} lines" in body
    assert "line 41\n" in body and "line 40\n" not in body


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


def test_the_workflow_files_the_report_on_failure() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "issues: write" in text
    assert "if: failure()" in text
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
        "from properties.profiles import examples; print(examples(60), examples(30_000))"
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

    assert run("ci") == "60 30000"
    assert run("nightly") == "20000 30000"
    assert run("thorough") == "2000 30000"
