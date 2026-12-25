"""The weekly mutation-testing report (#249): ``scripts/mutation_report.py`` turns mutmut's
results into the report, and ``.github/workflows/mutation.yml`` runs weekly, publishes the
report as an artifact and gates nothing."""

import re
import shlex
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "mutation_report.py"
WORKFLOW = ROOT / ".github" / "workflows" / "mutation.yml"

sys.path.insert(0, str(SCRIPT.parent))
import mutation_report  # noqa: E402
import mutation_run  # noqa: E402

#: ``mutmut results --all true`` as mutmut 3.8.1 prints it.
RESULTS = """\
    ithax.strict_json.x_is_whole__mutmut_1: killed
    ithax.strict_json.x_is_whole__mutmut_2: survived
    ithax.model.units.x_convert__mutmut_7: no tests
    ithax.model.units.x_convert__mutmut_8: killed
    ithax.model.units.x_convert__mutmut_9: not checked
"""


def test_results_are_read_by_mutant() -> None:
    assert mutation_report.statuses("noise\n" + RESULTS) == {
        "ithax.strict_json.x_is_whole__mutmut_1": "killed",
        "ithax.strict_json.x_is_whole__mutmut_2": "survived",
        "ithax.model.units.x_convert__mutmut_7": "no tests",
        "ithax.model.units.x_convert__mutmut_8": "killed",
        "ithax.model.units.x_convert__mutmut_9": "not checked",
    }


def _record(
    part: int, tried: dict[str, str], *, failure: dict[str, Any] | None = None, **run: Any
) -> dict[str, Any]:
    """The part's record: RESULTS' five changes, those not in ``tried`` "not checked"."""
    names = mutation_report.statuses(RESULTS)
    return {
        "part": part,
        "run": {"status": 0, "ended": "finished", "seconds": 600} | run,
        "failure": failure,
        "statuses": {name: tried.get(name, "not checked") for name in names},
        "diffs": {name: f"-old {name}\n+new\n" for name in tried if tried[name] != "killed"},
    }


def _whole() -> dict[int, dict[str, Any]]:
    """Every part, each having tried its own changes with the status RESULTS gives, or killed."""
    found: dict[int, dict[str, Any]] = {
        part: _record(part, {}) for part in range(1, len(mutation_run.PARTS) + 1)
    }
    for name, state in mutation_report.statuses(RESULTS).items():
        part = mutation_run.part_of(name)
        state = "killed" if state == "not checked" else state
        tried = {k: v for k, v in found[part]["statuses"].items() if v != "not checked"}
        found[part] = _record(part, tried | {name: state})
    return found


def test_the_parts_make_one_report_that_counts_and_shows_each_change_not_killed() -> None:
    head, diffs = mutation_report.report(_whole())
    assert "5 changes; 3 killed, 0 not checked." in head
    assert "Not complete" not in head
    assert "| killed | 3 |" in head and "| survived | 1 |" in head and "| no tests | 1 |" in head
    assert re.findall("^## (.*)$", diffs, re.MULTILINE) == [
        "ithax.model.units.x_convert__mutmut_7: no tests",
        "ithax.strict_json.x_is_whole__mutmut_2: survived",
    ]
    assert "-old ithax.strict_json.x_is_whole__mutmut_2\n+new\n```" in diffs


def test_the_changes_of_a_lost_part_are_counted_as_not_checked() -> None:
    parts = _whole()
    lost = mutation_run.part_of("x__mutmut_2")
    del parts[lost]
    head, _ = mutation_report.report(parts)
    assert "5 changes; 3 killed, 1 not checked." in head
    assert "**Not complete:**" in head
    assert f"| {lost} | lost: nothing arrived | 1 | 1 |" in head


def test_the_report_says_how_each_part_ended() -> None:
    parts = _whole()
    parts[1] = _record(1, {}, ended="limit", status=1, seconds=18000, peak_bytes=2**33, killed=2)
    parts[2] = _record(2, {}, status=1)
    parts[3]["run"] = None
    parts[4]["failure"] = {"status": 1, "errors": "JSONDecodeError: Expecting value\n"}
    head, _ = mutation_report.report(parts)
    assert "| 1 | stopped at its time limit | 1 | 1 | 300 | 8.0 GiB | 2 |" in head
    assert "| 2 | mutmut failed, status 1 | 1 | 1 | 10 | not measured |" in head
    assert "| 3 | stopped without a record | 0 | 0 |" in head
    assert "`mutmut results` failed in part 4 with exit status 1" in head
    assert "JSONDecodeError: Expecting value" in head


def test_no_part_at_all_is_still_a_report() -> None:
    head, diffs = mutation_report.report({})
    assert "0 changes; 0 killed" in head and "**Not complete:**" in head
    assert head.count("lost: nothing arrived") == len(mutation_run.PARTS)
    assert diffs == ""


def test_a_failing_show_is_reported_not_raised(tmp_path: Path) -> None:
    missing = mutation_report.mutmut_show([str(tmp_path / "no-such-mutmut")])
    assert missing("m").startswith("(mutmut show failed:")
    failing = mutation_report.mutmut_show([sys.executable, "-c", "raise SystemExit(3)"])
    assert failing("m").startswith("(mutmut show exited with 3")
    echo = mutation_report.mutmut_show([sys.executable, "-c", "import sys; print(sys.argv[1:])"])
    assert echo("m") == "['show', 'm']\n"


#: A stand-in for mutmut: ``results`` lists RESULTS and exits with ``{status}``.
MUTMUT = """
import sys
if sys.argv[1] == "results":
    print({results!r}, end="")
    print("JSONDecodeError: Expecting value", file=sys.stderr)
    raise SystemExit({status})
print("diff of", sys.argv[2])
"""


@pytest.mark.parametrize("status", [0, 1])
def test_the_commands_write_a_part_and_the_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    # Review of PR #334: one results file mutmut could not read made `mutmut results` fail,
    # and under `bash -e` no report was published.
    fake = tmp_path / "mutmut.py"
    fake.write_text(MUTMUT.format(results=RESULTS, status=status), encoding="utf-8")
    run = tmp_path / "mutation-run.json"
    run.write_text('{"status": 0, "ended": "finished", "seconds": 60}', encoding="utf-8")
    parts = tmp_path / "parts"
    for number in range(1, len(mutation_run.PARTS) + 1):
        output = parts / f"mutation-part-{number}" / "mutation-part.json"
        output.parent.mkdir(parents=True)
        arguments = ["part", "--part", str(number), "--run", str(run), "--output", str(output)]
        mutmut = shlex.join([sys.executable, str(fake)])
        assert mutation_report.main([*arguments, "--mutmut", mutmut]) == 0
    (parts / "broken.json").write_text("{", encoding="utf-8")
    summary = tmp_path / "summary.md"
    assert mutation_report.main(["combine", str(parts), "--summary", str(summary)]) == 0
    printed = capsys.readouterr()
    assert "5 changes; 2 killed, 1 not checked." in printed.out
    assert "diff of ithax.strict_json.x_is_whole__mutmut_2\n```" in printed.out
    assert "broken.json cannot be read" in printed.err
    assert printed.out.startswith(summary.read_text(encoding="utf-8"))
    assert "diff of" not in summary.read_text(encoding="utf-8")
    assert printed.out.count("JSONDecodeError") == (0 if status == 0 else len(mutation_run.PARTS))


def _job(name: str) -> str:
    """The text of one job of the workflow."""
    text = WORKFLOW.read_text(encoding="utf-8").split("\njobs:\n", 1)[1]
    return re.split(r"^  (?=\w+:$)", text, flags=re.MULTILINE)[["", "part", "report"].index(name)]


def test_the_workflow_tries_every_part_and_reports_whatever_happened() -> None:
    part, last = _job("part"), _job("report")
    listed = re.search(r"part: \[([\d, ]+)\]", part)
    assert listed is not None
    numbers = [int(number) for number in listed.group(1).split(",")]
    assert numbers == list(range(1, len(mutation_run.PARTS) + 1))
    # One lost part does not cancel the others, and each uploads whatever it found.
    assert "fail-fast: false" in part
    assert part.count("if: always()") == 2 and "if: always()" in last
    assert "needs: part" in last
    assert "name: mutation-part-${{ matrix.part }}" in part
    assert "pattern: mutation-part-*" in last


def test_a_part_is_stopped_below_its_step_s_and_its_job_s_limits() -> None:
    part = _job("part")
    limits = [int(minutes) for minutes in re.findall(r"timeout-minutes: (\d+)", part)]
    job, run, record = limits
    own = re.search(r"mutation_run\.py .*--minutes (\d+)", part)
    assert own is not None
    # GitHub ends a hosted job at 360 minutes.
    assert int(own.group(1)) + mutation_run.GRACE_S / 60 < run
    assert run + record < job <= 360


def test_the_workflow_runs_weekly_publishes_the_report_and_gates_nothing() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    on = text.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    assert "schedule:" in on and "workflow_dispatch:" in on
    assert "pull_request" not in on and "push" not in on
    assert "MUTMUT: mutmut==" in text
    assert re.search(r"^permissions:\n  contents: read\n\n", text, re.MULTILINE)
    assert text.count("permissions:") == 1
    assert "actions/upload-artifact@v4" in _job("report") and "name: mutation-report" in text
    checks = (ROOT / ".github" / "workflows" / "checks.yml").read_text(encoding="utf-8")
    assert "mutation" not in checks


def test_mutmut_mutates_only_the_model_and_strict_json() -> None:
    config = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'only_mutate = ["src/ithax/model/*", "src/ithax/strict_json.py"]' in config


def test_a_cancelled_part_is_not_one_that_ran_out_of_time() -> None:
    assert mutation_report.ending(_record(1, {}, ended="limit")) == "stopped at its time limit"
    assert mutation_report.ending(_record(1, {}, ended="cancelled")) == "cancelled"


def test_a_cancel_reaches_the_script_not_its_shell() -> None:
    # GitHub signals the step's own process, and bash ends without passing SIGTERM on.
    workflow = (ROOT / ".github" / "workflows" / "mutation.yml").read_text(encoding="utf-8")
    assert "exec python scripts/mutation_run.py" in workflow
