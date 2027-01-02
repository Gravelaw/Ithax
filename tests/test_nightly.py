"""The nightly run (#576): ``scripts/nightly_numbers.py`` compares each number with its recorded
value, and ``.github/workflows/nightly.yml`` runs the performance checks, the package
tests and every benchmark on a schedule, and files an issue when one fails."""

import json
import re
import sys
from itertools import product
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


def compare(
    tmp_path: Path, results: Path, *options: str
) -> tuple[int, str, dict[str, list[float]]]:
    numbers, text = tmp_path / "numbers.json", tmp_path / "report.md"
    command = [str(results), "--name", "perf", "--report", str(text), "--numbers", str(numbers)]
    status = nightly_numbers.main([*command, *options])
    kept = json.loads(numbers.read_text("utf-8"))["nights"] if numbers.is_file() else {}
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


def fit(tmp_path: Path, wall_s: float, *options: str) -> tuple[int, str, list[float]]:
    """One night whose only number is ``wall_s``; the exit status, report and kept nights."""
    status, text, kept = compare(
        tmp_path, junit(tmp_path, {"check": "fit", "wall_s": wall_s}), *options
    )
    return status, text, kept["fit: wall_s"]


def test_a_number_is_compared_from_its_fourth_night_and_fails_the_second_time_until_accepted(
    tmp_path: Path,
) -> None:
    for night in range(3):  # three nights are recorded before anything is compared
        status, text, kept = fit(tmp_path, 2.0)
        assert (status, kept) == (0, [2.0] * (night + 1))
    assert fit(tmp_path, 3.0)[0] == 0  # 1.5 times is not over
    for status_then in (0, 1, 1):  # it is not added, so each night from the second on fails
        status, text, kept = fit(tmp_path, 3.2)
        assert (status, kept) == (status_then, [2.0, 2.0, 2.0, 3.0])
        when = ", twice in a row" if status else " for the first time"
        assert f"Over 1.5 times the recorded value{when}" in text and "| 2 | 3.2 | 1.60 |" in text
        assert "no number is over the limit" not in text
    status, _, kept = fit(tmp_path, 3.2, "--accept")
    assert (status, kept) == (0, [3.2] * 3)
    assert [fit(tmp_path, 5.0)[0] for _ in range(2)] == [0, 1]  # compared again from the next night


def test_accept_starts_a_held_number_again_though_it_is_under_the_limit(tmp_path: Path) -> None:
    """The second review of #668: a number that had failed measured 1.45 times on the night of
    ``--accept``, kept its old nights and failed again the night after."""
    for _ in range(4):
        fit(tmp_path, 10.0)
    assert [fit(tmp_path, 16.0)[0] for _ in range(2)] == [0, 1]
    assert fit(tmp_path, 14.5, "--accept")[::2] == (0, [14.5] * 3)
    assert fit(tmp_path, 16.0)[::2] == (0, [14.5] * 3 + [16.0])


def test_accept_leaves_a_number_that_did_not_fail(tmp_path: Path) -> None:
    for _ in range(4):
        fit(tmp_path, 10.0)
    assert fit(tmp_path, 12.0, "--accept")[::2] == (0, [10.0] * 4 + [12.0])


def test_a_slowdown_near_the_limit_is_not_taken_in_without_accept(tmp_path: Path) -> None:
    """The second review of #668: the nights just under the limit moved the median until 16
    passed. A held number's night is added only once it is near its recorded value again."""
    for _ in range(7):
        fit(tmp_path, 10.0)
    nights = (16.0, 14.5, 16.0, 14.5, 14.5, 14.5, 16.0, 16.0)
    assert [fit(tmp_path, night)[0] for night in nights] == [0, 0, 0, 0, 0, 0, 0, 1]
    status, text, kept = fit(tmp_path, 14.5)
    assert (status, kept) == (0, [10.0] * 7)
    assert "Held since it was over the limit" in text and "| 10 | 14.5 | 1.45 |" in text
    status, text, kept = fit(tmp_path, 11.0)  # fixed: added, and held no longer
    assert (status, kept) == (0, [10.0] * 6 + [11.0]) and "Held" not in text
    assert fit(tmp_path, 14.5)[2] == [10.0] * 5 + [11.0, 14.5]


def test_a_held_number_that_was_not_measured_stays_held(tmp_path: Path) -> None:
    for _ in range(4):
        fit(tmp_path, 10.0)
    fit(tmp_path, 16.0)
    compare(tmp_path, junit(tmp_path, body='<failure message="m"/>'), "--accept")
    assert fit(tmp_path, 14.5)[2] == [10.0] * 4


#: What two numbers were in the runs of 2026-12-23 to 2027-01-02 (issue 1011): the seconds of a
#: package test, slow on two machines, and of a queue that was timed with the garbage of other
#: tests until #1096.
INSTALL_S = [
    float(number)
    for number in (
        "10.26 12.68 10.49 8.396 7.413 8.213 10.61 8.214 8.28 7.97 11.68 8.853 "
        "11.62 9.441 9.645 8.914 15.26 11.42 8.95 11.55 11.87 10.16 11.71 8.875 "
        "9.011 9.652 8.795 8.886 8.945 14.72 8.842 "
    ).split()
]
PRIORITY_S = [
    float(number)
    for number in (
        "0.6 0.546 0.6156 0.6846 0.3735 0.3711 0.3838 0.6788 0.3679 0.4095 0.3656 0.3847 "
        "0.6924 0.3918 0.3871 0.6857 0.4113 0.4069 0.3888 0.4056 0.4253 0.6693 0.8109 0.6922 "
        "0.4331 0.3459 0.4173 0.3678 0.4183 0.4216 0.4203 0.4319 0.3693 0.3844 "
    ).split()
]


def test_a_number_that_was_not_measured_keeps_what_the_run_before_said(tmp_path: Path) -> None:
    for _ in range(4):
        fit(tmp_path, 10.0)
    assert fit(tmp_path, 16.0)[0] == 0
    compare(tmp_path, junit(tmp_path, {"check": "other", "wall_s": 1.0}))
    assert fit(tmp_path, 16.0)[0] == 1


def test_accept_leaves_a_number_that_it_did_not_measure(tmp_path: Path) -> None:
    """The second review of #1011: the next slow run passed."""
    for _ in range(4):
        fit(tmp_path, 10.0)
    fit(tmp_path, 16.0)
    compare(tmp_path, junit(tmp_path, {"check": "other", "wall_s": 1.0}), "--accept")
    assert fit(tmp_path, 16.0)[0] == 1


def test_a_record_from_before_this_rule_fails_what_it_held(tmp_path: Path) -> None:
    record = {"held": ["fit: wall_s"], "nights": {"fit: wall_s": [10.0] * 4}}
    (tmp_path / "numbers.json").write_text(json.dumps(record), encoding="utf-8")
    assert fit(tmp_path, 16.0)[0] == 1


@pytest.mark.parametrize(
    ("nights", "over", "failed"),
    [
        (INSTALL_S, 2, 0),
        (PRIORITY_S, 5, 2),
    ],
)
def test_on_the_runs_of_december_a_slow_machine_raises_no_alarm_and_two_slow_runs_do(
    tmp_path: Path, nights: list[float], over: int, failed: int
) -> None:
    """Issue 1011: most nights that failed for a number were one slow machine or click."""
    runs = [fit(tmp_path, night)[:2] for night in nights]
    assert sum("Over 1.5 times" in text for _, text in runs) == over
    assert sum(status for status, _ in runs) == failed


def test_only_the_last_seven_nights_are_kept(tmp_path: Path) -> None:
    for night in range(10):
        kept = fit(tmp_path, 10.0 + night)[2]
    assert kept == [13.0, 14.0, 15.0, 16.0, 17.0, 18.0, 19.0]


def test_one_fast_night_does_not_fail_the_nights_after_it(tmp_path: Path) -> None:
    """The review of #668: slow, fast, slow, slow failed from the third night on."""
    for wall_s in (17.83, 9.643, 17.83, 17.0, 17.83, 9.643, 17.83):
        assert fit(tmp_path, wall_s)[0] == 0


#: The numbers of two runs of one commit on GitHub, on machines about 1.3 times apart.
TRIAL = json.loads((ROOT / "tests" / "nightly_trial.json").read_text("utf-8"))
#: Pure Python in the trial: it stands for the reference loop, which the trial did not have.
PURE_PYTHON = "steps at one instant, to E196: per_step_us"


def trial_nights() -> dict[str, tuple[float, float]]:
    """Each number of the trial's two nights as the script compares it."""
    perf = [{name: each[night] for name, each in TRIAL["perf"].items()} for night in (0, 1)]
    loop = [nightly_numbers.REFERENCE_S * n[PURE_PYTHON] / perf[1][PURE_PYTHON] for n in perf]
    first, second = map(nightly_numbers.on_one_footing, perf, loop)
    found = {name: (first[name], second[name]) for name in first}
    return found | {name: (one, two) for name, (one, two) in TRIAL["package"].items()}


def recorded_nights(one: float, two: float) -> list[list[float]]:
    """Every record of seven nights of the two kinds that has another median, or fewer."""
    return [[one] * 7, [two] * 7, [one, two, one], [two, one, two]]


def test_the_trials_normal_nights_pass_in_every_order() -> None:
    flagged = {
        name
        for name, (one, two) in trial_nights().items()
        for nights in recorded_nights(one, two)
        for now in (one, two)
        if nightly_numbers.over_limit(name, now, nights)
    }
    assert flagged == set()


def test_a_slowdown_fails_on_the_trials_numbers() -> None:
    """On the machine the record is from, just over 1.5 times fails. From one machine to the
    other the least that always fails is higher, by how far the two differ."""
    compared = {k: v for k, v in trial_nights().items() if nightly_numbers.compared(k)}
    large = {  # half of it is more than its unit's noise
        name: each
        for name, each in compared.items()
        if nightly_numbers.over_limit(name, min(each) * 1.51, [min(each)] * 7)
    }
    assert (len(trial_nights()), len(compared), len(large)) == (134, 104, 96)
    always = [
        name
        for name, each in large.items()
        if nightly_numbers.over_limit(name, min(each) * 1.75, [max(each)] * 7)
    ]
    assert len(always) == 95


def three_machines(footing: bool) -> dict[str, list[float]]:
    """Each number of three runs of one commit, the times of ``perf`` on one footing by the
    reference loop of each run, or as they were measured."""
    runs = json.loads((ROOT / "tests" / "nightly_three_machines.json").read_text("utf-8"))
    found: dict[str, list[float]] = {**runs["perf"], **runs["package"]}
    if not footing:
        for name in runs["perf"].keys() & {
            name for name in found if nightly_numbers.unit_named(name) in nightly_numbers.TIMES
        }:
            found[name] = [
                number * loop / nightly_numbers.REFERENCE_S
                for number, loop in zip(found[name], runs["reference_s"], strict=True)
            ]
    return found


def false_alarms(numbers: dict[str, list[float]]) -> set[str]:
    """The numbers over the limit on one machine after three nights on any of them."""
    return {
        name
        for name, each in numbers.items()
        for nights in product(each, repeat=3)
        for now in each
        if nightly_numbers.over_limit(name, now, nights)
    }


def test_machines_half_again_as_fast_raise_no_alarm_on_one_footing() -> None:
    """The reference loop took 0.083 s, 0.126 s and 0.101 s in these runs."""
    assert false_alarms(three_machines(footing=True)) == set()
    assert len(false_alarms(three_machines(footing=False))) == 23


def test_twice_as_slow_fails_on_each_of_the_three_machines() -> None:
    compared = {k: v for k, v in three_machines(True).items() if nightly_numbers.compared(k)}
    caught = [
        name
        for name, each in compared.items()
        if all(nightly_numbers.over_limit(name, 2 * now, each) for now in each)
    ]
    assert (len(caught), len(compared)) == (98, 104)


def test_the_numbers_not_compared_are_the_ones_that_differed_more_than_the_limit() -> None:
    """Each rule covers a number of the trial that the limit would have failed."""
    left_out = {k for k in trial_nights() if not nightly_numbers.compared(k)}
    raw = {**TRIAL["perf"], **TRIAL["package"]}
    for start, _ in nightly_numbers.NOT_COMPARED:
        assert any(max(raw[k]) > 1.5 * min(raw[k]) for k in left_out if k.startswith(start)), start
    assert not [k for k in raw if k not in left_out and max(raw[k]) > 1.5 * min(raw[k])]
    assert nightly_numbers.compared(
        "fit_column on a triangular column (values=1000): peak_rss_self_mib"
    )


def test_times_are_put_on_one_footing_and_sizes_are_not(tmp_path: Path) -> None:
    numbers = {"c: wall_s": 2.0, "c: family_s norm": 4.0, "c: peak_mib": 8.0}
    assert nightly_numbers.on_one_footing(numbers, 2 * nightly_numbers.REFERENCE_S) == {
        "c: wall_s": 1.0,
        "c: family_s norm": 2.0,
        "c: peak_mib": 8.0,
    }
    results = junit(tmp_path, {"check": "fit", "wall_s": 2.0, "peak_mib": 8.0})
    _, _, kept = compare(tmp_path, results, "--reference")
    assert kept["fit: peak_mib"] == [8.0] and kept["fit: wall_s"][0] > 0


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
    assert nightly_numbers.over_limit(name, now, [last] * 3) is over


def test_a_failed_test_fails_the_run_and_loses_no_number(tmp_path: Path) -> None:
    compare(tmp_path, junit(tmp_path, {"check": "fit", "wall_s": 2.0}))
    status, text, kept = compare(tmp_path, junit(tmp_path, body='<failure message="m"/>'))
    assert status == 1 and "- `perf.test_a::test_x`" in text
    assert "Recorded earlier, not measured now" in text and kept == {"fit: wall_s": [2.0]}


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
    text, _ = nightly_numbers.report("perf", now, {}, set(), set(), [])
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
