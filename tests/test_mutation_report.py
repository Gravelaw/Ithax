"""The weekly mutation-testing report (#249): ``scripts/mutation_report.py`` turns mutmut's
results into the report, and ``.github/workflows/mutation.yml`` runs weekly, publishes the
report as an artifact and gates nothing."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "mutation_report.py"
WORKFLOW = ROOT / ".github" / "workflows" / "mutation.yml"

sys.path.insert(0, str(SCRIPT.parent))
import mutation_report  # noqa: E402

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


def test_the_report_counts_and_shows_each_mutant_not_killed() -> None:
    shown: list[str] = []

    def show(name: str) -> str:
        shown.append(name)
        return f"-old {name}\n+new\n"

    body = mutation_report.report(mutation_report.statuses(RESULTS), show)
    assert "5 mutants; 2 killed." in body
    assert "| not checked | 1 |" in body
    assert "| killed | 2 |" in body and "| survived | 1 |" in body and "| no tests | 1 |" in body
    assert sorted(shown) == [
        "ithax.model.units.x_convert__mutmut_7",
        "ithax.strict_json.x_is_whole__mutmut_2",
    ]
    assert "## ithax.strict_json.x_is_whole__mutmut_2: survived" in body
    assert "-old ithax.strict_json.x_is_whole__mutmut_2\n+new\n```" in body


def test_a_failing_show_is_reported_not_raised(tmp_path: Path) -> None:
    missing = mutation_report.mutmut_show([str(tmp_path / "no-such-mutmut")])
    assert missing("m").startswith("(mutmut show failed:")
    failing = mutation_report.mutmut_show([sys.executable, "-c", "raise SystemExit(3)"])
    assert failing("m").startswith("(mutmut show exited with 3")
    echo = mutation_report.mutmut_show([sys.executable, "-c", "import sys; print(sys.argv[1:])"])
    assert echo("m") == "['show', 'm']\n"


def test_the_command_writes_the_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    results = tmp_path / "results.txt"
    results.write_text(RESULTS, encoding="utf-8")
    command = f"{sys.executable} -c 'print(1)'"
    assert mutation_report.main([str(results), "--mutmut", command]) == 0
    assert "5 mutants; 2 killed." in capsys.readouterr().out


def test_a_failed_results_read_is_reported_with_what_was_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Review of PR #334: one results file mutmut could not read made `mutmut results` fail,
    # and under `bash -e` no report was published.
    results = tmp_path / "results.txt"
    results.write_text(RESULTS.splitlines(keepends=True)[0], encoding="utf-8")
    errors = tmp_path / "errors.txt"
    errors.write_text("json.decoder.JSONDecodeError: Expecting value\n", encoding="utf-8")
    command = f"{sys.executable} -c 'print(1)'"
    arguments = [str(results), "--mutmut", command, "--status", "1", "--errors", str(errors)]
    assert mutation_report.main(arguments) == 0
    body = capsys.readouterr().out
    assert "`mutmut results` failed with exit status 1" in body
    assert "JSONDecodeError: Expecting value" in body
    assert "1 mutants; 1 killed." in body
    assert "failed with" not in mutation_report.report({}, str)


def test_the_workflow_stops_mutmut_cleanly_and_reports_whatever_happened() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "timeout --signal=INT --kill-after=5m 190m mutmut run" in text
    # The step's exit rule is checked by running it (tests/test_workflows.py, #372).
    assert '[ "$status" -eq 124 ] || [ "$elapsed" -ge 11400 ]' in text
    assert "|| status=$?" in text and '--status "$status"' in text


def test_the_workflow_runs_weekly_publishes_the_report_and_gates_nothing() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    on = text.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    assert "schedule:" in on and "workflow_dispatch:" in on
    assert "pull_request" not in on and "push" not in on
    assert "MUTMUT: mutmut==" in text
    assert "python scripts/mutation_report.py results.txt --status" in text
    assert "actions/upload-artifact@v4" in text and "name: mutation-report" in text
    checks = (ROOT / ".github" / "workflows" / "checks.yml").read_text(encoding="utf-8")
    assert "mutation" not in checks


def test_mutmut_mutates_only_the_model_and_strict_json() -> None:
    config = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'only_mutate = ["src/ithax/model/*", "src/ithax/strict_json.py"]' in config
