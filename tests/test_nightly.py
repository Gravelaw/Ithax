"""The nightly run (#576): ``scripts/nightly_numbers.py`` compares each number with its last
recorded value, and ``.github/workflows/nightly.yml`` runs the performance checks, the package
tests and every benchmark on a schedule, and files an issue when one fails."""

import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "nightly.yml"

sys.path.insert(0, str(ROOT / "scripts"))
import nightly_numbers  # noqa: E402

RECORD = {
    "check": "fit",
    "values": 1000,
    "whole_fit_s": 1.0,
    "target_s": 5.0,
    "ready_s": [1.0, 9.0, 2.0],
    "family_s": {"norm": 0.5},
    "bundles": {"assets/index-Bx3_f9Qa.js": {"bytes": 50_000}, "index-Zx3_f9Qa.js": {"bytes": 1}},
    "ok_s": True,
    "python": "3.13",
}
NUMBERS = {
    "fit (values=1000): whole_fit_s": 1.0,
    "fit (values=1000): ready_s": 2.0,
    "fit (values=1000): family_s norm": 0.5,
    "fit (values=1000): bundles assets/index.js bytes": 50_000.0,
    "fit (values=1000): bundles index.js bytes": 1.0,
}


def junit(folder: Path, record: dict[str, object] | None = None, body: str = "") -> Path:
    """A JUnit file of one test, with ``record`` as its measurement and ``body`` inside it."""
    given = "" if record is None else quoteattr(json.dumps(record))
    held = f'<properties><property name="perf" value={given}/></properties>' if given else ""
    path = folder / "results.xml"
    path.write_text(
        '<testsuites><testsuite><testcase classname="perf.test_a" name="test_x" time="3.5">'
        f"{held}{body}</testcase></testsuite></testsuites>",
        encoding="utf-8",
    )
    return path


def compare(tmp_path: Path, results: Path, *options: str) -> tuple[int, str, dict[str, float]]:
    numbers, text = tmp_path / "numbers.json", tmp_path / "report.md"
    command = [str(results), "--name", "perf", "--report", str(text), "--numbers", str(numbers)]
    status = nightly_numbers.main([*command, *options])
    kept = json.loads(numbers.read_text("utf-8")) if numbers.is_file() else {}
    return status, text.read_text("utf-8"), kept


def test_a_records_measurements_are_read_without_its_targets(tmp_path: Path) -> None:
    assert nightly_numbers.read_results(junit(tmp_path, RECORD)) == (NUMBERS, [], 1)


def test_a_test_that_records_nothing_gives_its_own_time(tmp_path: Path) -> None:
    numbers, failed, ran = nightly_numbers.read_results(junit(tmp_path))
    assert (numbers, failed, ran) == ({"perf.test_a::test_x: test seconds": 3.5}, [], 1)


def test_two_measurements_of_one_name_are_refused(tmp_path: Path) -> None:
    path = junit(tmp_path, RECORD)
    text = path.read_text("utf-8")
    case = text[text.index("<testcase") : text.index("</testsuite>")]
    path.write_text(text.replace(case, case + case), encoding="utf-8")
    with pytest.raises(ValueError, match="two measurements are named"):
        nightly_numbers.read_results(path)


def test_the_first_run_records_and_a_number_over_the_limit_fails_until_accepted(
    tmp_path: Path,
) -> None:
    key = "fit: wall_s"
    status, text, kept = compare(tmp_path, junit(tmp_path, {"check": "fit", "wall_s": 2.0}))
    assert (status, kept) == (0, {key: 2.0}) and "| new |" in text
    assert compare(tmp_path, junit(tmp_path, {"check": "fit", "wall_s": 3.0}))[0] == 0  # 1.5 times
    for _ in range(2):  # the value before stays recorded, so the next night fails too
        status, text, kept = compare(tmp_path, junit(tmp_path, {"check": "fit", "wall_s": 4.6}))
        assert (status, kept) == (1, {key: 3.0})
        assert "Over 1.5 times the last recorded value" in text and "| 3 | 4.6 | 1.53 |" in text
    slow = junit(tmp_path, {"check": "fit", "wall_s": 4.6})
    assert compare(tmp_path, slow, "--accept")[::2] == (0, {key: 4.6})


@pytest.mark.parametrize(
    ("name", "last", "now", "over"),
    [
        ("c: wall_s", 0.001, 0.02, False),  # 20 times, by less than the timer's noise
        ("c: wall_s", 0.03, 0.06, True),
        ("c: family_s norm", 0.001, 0.02, False),
        ("c: family_s norm", 1.0, 1.6, True),
        ("c: max_ms", 16.0, 33.0, False),  # one frame more
        ("c: max_ms", 40.0, 70.0, True),
        ("c: per_step_us", 2.0, 3.5, True),
        ("c: peak_mib", 100.0, 160.0, True),
        ("c: bundles index.js gzip_bytes", 100_000.0, 160_000.0, True),
        ("t::x: test seconds", 0.2, 1.1, False),
        ("t::x: test seconds", 10.0, 16.0, True),
    ],
)
def test_the_limit_leaves_out_each_units_noise(
    name: str, last: float, now: float, over: bool
) -> None:
    assert nightly_numbers.over_limit(name, now, last) is over


def test_a_failed_test_fails_the_run_and_loses_no_number(tmp_path: Path) -> None:
    compare(tmp_path, junit(tmp_path, {"check": "fit", "wall_s": 2.0}))
    status, text, kept = compare(tmp_path, junit(tmp_path, body='<failure message="m"/>'))
    assert status == 1 and "- `perf.test_a::test_x`" in text
    assert "Recorded earlier, not measured now" in text and kept == {"fit: wall_s": 2.0}


def test_the_lowest_of_two_runs_counts_and_a_failure_in_either_does(tmp_path: Path) -> None:
    folders = [tmp_path / "1", tmp_path / "2"]
    for folder in folders:
        folder.mkdir()
    slow = junit(folders[0], {"check": "fit", "wall_s": 9.0, "ready_s": 1.0})
    runs = [slow, junit(folders[1], {"check": "fit", "wall_s": 2.0, "ready_s": 3.0})]
    lowest = {"fit: wall_s": 2.0, "fit: ready_s": 1.0}
    assert nightly_numbers.read_runs(runs) == (lowest, [], 1)
    runs[1] = junit(folders[1], body='<failure message="m"/>')
    assert nightly_numbers.read_runs(runs)[1:] == (["perf.test_a::test_x"], 1)


def test_no_results_or_no_test_fails(tmp_path: Path) -> None:
    assert compare(tmp_path, tmp_path / "absent.xml")[0] == 1
    (tmp_path / "cut.xml").write_text("<testsuites><testsuite>", encoding="utf-8")
    status, text, _ = compare(tmp_path, tmp_path / "cut.xml")
    assert status == 1 and "No usable test results" in text
    assert compare(tmp_path, junit(tmp_path, body="<skipped/>"))[0] == 1


def test_without_a_numbers_file_only_the_tests_are_judged(tmp_path: Path) -> None:
    out = tmp_path / "report.md"
    command = [str(junit(tmp_path)), "--name", "benchmarks", "--report", str(out)]
    assert nightly_numbers.main(command) == 0
    assert "test seconds" not in out.read_text("utf-8")


def test_a_long_report_is_cut(tmp_path: Path) -> None:
    now = {f"c: a{number}_s": 1.0 for number in range(2000)}
    text, _ = nightly_numbers.report("perf", now, {}, [])
    assert len(text) < nightly_numbers.MAX_REPORT + 100 and "(Cut;" in text


def test_the_workflow_runs_all_three_on_a_schedule_and_never_gates_a_pr() -> None:
    text = WORKFLOW.read_text("utf-8")
    on = text.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert "schedule:" in on and "workflow_dispatch:" in on
    assert "pull_request" not in on and "push" not in on
    assert "taskset -c 0-3 pytest -m perf" in text and "pytest -m package" in text
    assert "scripts/check.sh shard statistical" in text
    assert "ITHAX_BENCHMARKS_VERIFIED" not in text  # every benchmark, whatever main passed
    checks = (ROOT / ".github" / "workflows" / "checks.yml").read_text("utf-8")
    assert "nightly" not in checks


def test_the_workflow_files_one_issue_for_any_job_that_did_not_pass() -> None:
    text = WORKFLOW.read_text("utf-8")
    jobs = re.findall(r"^  (\w+):\n    runs-on", text, re.MULTILINE)
    assert jobs == ["perf", "package", "benchmarks"]
    report = text.split("\n  report:\n", 1)[1]
    assert f"needs: [{', '.join(jobs)}]" in report and "if: always()" in report
    assert all(f"needs.{job}.result != 'success'" in report for job in jobs)
    assert "issues: write" in report and "/comments" in report
