"""The agent hooks and the fast gate (#99; docs/retrospective/proposed-agent-setup.md, P2)."""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from coverage import Coverage, CoverageData

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "scripts" / "hooks" / "format_edited.py"
FAST = ROOT / "scripts" / "fast.sh"
SETTINGS = ROOT / ".claude" / "settings.json"

sys.path.insert(0, str(HOOK.parent))
import format_edited  # noqa: E402


def excluded_markers(expression: str) -> set[str]:
    return set(re.findall(r"not ([a-z_]+)", expression))


def test_fast_sh_keeps_every_exclusion_of_addopts() -> None:
    """fast.sh's -m replaces the one in addopts, so it must repeat each exclusion."""
    with (ROOT / "pyproject.toml").open("rb") as handle:
        addopts = tomllib.load(handle)["tool"]["pytest"]["ini_options"]["addopts"]
    configured = excluded_markers(addopts.split("-m", 1)[1])
    fast = excluded_markers(FAST.read_text(encoding="utf-8").split(" -m ", 1)[1])
    assert configured <= fast, f"fast.sh would run: {sorted(configured - fast)}"
    assert {"benchmark", "template"} <= fast


def test_the_settings_run_the_hook_and_the_fast_lint() -> None:
    hooks = json.loads(SETTINGS.read_text(encoding="utf-8"))["hooks"]
    (post,) = hooks["PostToolUse"]
    assert post["matcher"] == "Edit|Write"
    assert "scripts/hooks/format_edited.py" in post["hooks"][0]["command"]
    (stop,) = hooks["Stop"]
    assert "bash scripts/fast.sh --lint" in stop["hooks"][0]["command"]
    assert stop["hooks"][0]["command"].endswith("|| exit 2")


def test_the_hook_reads_the_edited_path() -> None:
    event = json.dumps({"tool_input": {"file_path": "/x/y.py"}})
    assert format_edited.edited_path(event) == "/x/y.py"
    assert format_edited.edited_path("not json") == ""
    assert format_edited.edited_path("[]") == ""
    assert format_edited.edited_path(json.dumps({"tool_input": {"file_path": 3}})) == ""
    assert format_edited.edited_path(json.dumps({})) == ""


def test_the_hook_prefers_the_repository_venv(tmp_path: Path) -> None:
    assert format_edited.interpreter(tmp_path) == sys.executable
    venv = tmp_path / ".venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text("", encoding="utf-8")
    assert format_edited.interpreter(tmp_path) == str(venv / "python")


def run_hook(event: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HOOK)], input=event, text=True, capture_output=True, check=False
    )


def test_the_hook_formats_and_fixes_an_edited_python_file(tmp_path: Path) -> None:
    edited = tmp_path / "edited.py"
    edited.write_text("import sys\nimport os\nx=[1,2 ,3]\n", encoding="utf-8")
    finished = run_hook(json.dumps({"tool_input": {"file_path": str(edited)}}))
    assert finished.returncode == 0, finished.stderr
    # Formatted, and the unused imports removed by ruff check --fix (F401).
    assert edited.read_text(encoding="utf-8") == "x = [1, 2, 3]\n"


def test_the_hook_leaves_other_files_and_bad_events_alone(tmp_path: Path) -> None:
    other = tmp_path / "notes.md"
    other.write_text("x=[1,2 ,3]\n", encoding="utf-8")
    assert run_hook(json.dumps({"tool_input": {"file_path": str(other)}})).returncode == 0
    assert other.read_text(encoding="utf-8") == "x=[1,2 ,3]\n"
    assert run_hook("not json").returncode == 0


@pytest.mark.skipif(
    os.environ.get("ITHAX_CHECK_SH") == "1",
    reason="check.sh runs fast.sh --lint itself before the tests (#573)",
)
def test_fast_sh_lint_mode_passes_on_the_repository() -> None:
    bash = shutil.which("bash")
    assert bash is not None
    finished = subprocess.run(
        [bash, str(FAST), "--lint"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert finished.returncode == 0, finished.stdout[-2000:] + finished.stderr[-2000:]


CHECK = ROOT / "scripts" / "check.sh"


def check_dry(*stage: str, system: str = "") -> str:
    """The commands ``check.sh`` would run for ``stage``, printed, not run (``ITHAX_CHECK_DRY``);
    ``system`` is ``Windows_NT`` for native Windows, which sets it in ``OS``."""
    bash = shutil.which("bash")
    assert bash is not None
    finished = subprocess.run(
        [bash, str(CHECK), *stage],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "ITHAX_CHECK_DRY": "1", "OS": system},
    )
    assert finished.returncode == 0, finished.stdout + finished.stderr
    return finished.stdout


def pytest_line(printed: str) -> list[str]:
    """The first pytest command of ``printed``, split into its words."""
    line = next(line for line in printed.splitlines() if " -m pytest " in line)
    return shlex.split(line)


def marker_of(words: list[str]) -> str:
    return words[words.index("-m", words.index("pytest")) + 1]


def test_check_sh_shards_keep_every_exclusion_of_addopts() -> None:
    """A shard's -m replaces the one in addopts too (#573)."""
    with (ROOT / "pyproject.toml").open("rb") as handle:
        addopts = tomllib.load(handle)["tool"]["pytest"]["ini_options"]["addopts"]
    configured = excluded_markers(addopts.split("-m", 1)[1])
    for shard in ("unit", "service", "statistical"):
        expression = marker_of(pytest_line(check_dry("shard", shard)))
        assert configured <= excluded_markers(expression), shard


def test_the_shards_together_run_the_whole_suite_once() -> None:
    """unit leaves out exactly the folders service runs, both leave out what statistical
    runs, and statistical keeps every benchmark and template unless told they are verified."""
    unit, service, statistical = (
        pytest_line(check_dry("shard", name)) for name in ("unit", "service", "statistical")
    )
    folders = [word for word in service if word.startswith("tests/")]
    ignored = [word.split("=", 1)[1] for word in unit if word.startswith("--ignore=")]
    assert folders and sorted(folders) == sorted(ignored)
    assert marker_of(unit) == marker_of(service)
    assert marker_of(unit).startswith("not (benchmark or template) and ")
    assert marker_of(statistical).startswith("(benchmark or template) and ")
    assert marker_of(unit).split(" and ", 1)[1] == marker_of(statistical).split(" and ", 1)[1]
    assert not any(word.startswith(("tests/", "--ignore")) for word in statistical)


def test_on_windows_the_shards_leave_out_only_tests_that_are_there() -> None:
    for name in ("unit", "service"):
        usual = pytest_line(check_dry("shard", name))
        windows = pytest_line(check_dry("shard", name, system="Windows_NT"))
        assert windows[: len(usual)] == usual
        left_out = [word.split("=", 1)[1] for word in windows[len(usual) :]]
        assert left_out and all((ROOT / path.split("::")[0]).exists() for path in left_out)


def test_verified_benchmarks_leave_only_the_templates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ITHAX_BENCHMARKS_VERIFIED", "1")
    printed = check_dry("shard", "statistical")
    assert marker_of(pytest_line(printed)).startswith("template and not benchmark and ")
    assert "benchmarks: SKIPPED" in printed


def test_a_shard_measures_coverage_only_when_asked() -> None:
    assert not any(w.startswith("--cov") for w in pytest_line(check_dry("shard", "unit")))
    covered = pytest_line(check_dry("shard", "unit", "--cov"))
    assert "--cov=ithax" in covered and "--cov-fail-under=99" not in " ".join(covered)


def test_check_sh_without_a_stage_runs_everything() -> None:
    printed = check_dry()
    assert "scripts/fast.sh --lint" in printed and "lint_imports_command" in printed
    assert "--cov-fail-under=99" in " ".join(pytest_line(printed))
    assert "coverage_packages.py" in printed


def report_command(printed: str) -> list[str]:
    """The arguments of the ``coverage report`` among the commands of ``printed``."""
    (line,) = [line for line in printed.splitlines() if " -m coverage report " in line]
    return shlex.split(line)[3:]


@pytest.mark.parametrize(("missed", "status"), [(300, 0), (301, 2)])
def test_the_gate_takes_no_total_under_99_percent(tmp_path: Path, missed: int, status: int) -> None:
    """#748: 98.57% passed, rounded to 99. Here 300 of 30,000 lines missed are 99% and one
    more is not, though 98.997% is 99.00% to two decimals. CI's job runs the same stage."""
    module = tmp_path / "module.py"
    module.write_text("x = 1\n" * 30_000, "utf-8")
    data = CoverageData(str(tmp_path / ".coverage"))
    data.add_lines({module.name: range(1, 30_001 - missed)})
    data.write()
    data.close()
    command = [*report_command(check_dry("coverage")), f"--rcfile={ROOT / 'pyproject.toml'}"]
    done = subprocess.run(
        [sys.executable, "-m", "coverage", *command],
        cwd=tmp_path,
        env={**os.environ, "COVERAGE_FILE": str(tmp_path / ".coverage")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == status, done.stdout + done.stderr


def test_every_gate_reads_the_decimals_of_pyproject() -> None:
    """pytest-cov, in the run without a stage, takes ``precision`` from there as coverage does,
    unless an option gives another."""
    assert Coverage(config_file=str(ROOT / "pyproject.toml")).get_option("report:precision") == 3
    assert "--cov-precision" not in CHECK.read_text("utf-8")
    assert "--precision" not in CHECK.read_text("utf-8")
    checks = (ROOT / ".github" / "workflows" / "checks.yml").read_text("utf-8")
    assert "run: bash scripts/check.sh coverage\n" in checks and "fail-under" not in checks


@pytest.mark.parametrize("mark", ["@pytest.mark.measures_children", ""], ids=["marked", "not"])
def test_the_children_of_a_marked_test_are_measured(tmp_path: Path, mark: str) -> None:
    """``tests/child_coverage.py`` (#748): a line only a child runs counts as covered."""
    (tmp_path / "test_it.py").write_text(
        "import subprocess, sys, pytest\n"
        f"{mark}\n"
        "def test_a(tmp_path):\n"
        "    code = 'import ithax.runs.exit_codes'\n"
        "    subprocess.run([sys.executable, '-I', '-c', code], cwd=tmp_path, check=True)\n",
        "utf-8",
    )
    data_file = tmp_path / ".coverage"
    options = ["-p", "child_coverage", "-p", "no:cacheprovider", "-o", "markers=measures_children"]
    options += ["--cov=ithax", "--cov-report=", f"--cov-config={ROOT / 'pyproject.toml'}"]
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *options, "test_it.py"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(ROOT / "tests"), "COVERAGE_FILE": ".coverage"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    data = CoverageData(str(data_file))
    data.read()
    measured = [name for name in data.measured_files() if data.lines(name)]
    data.close()
    assert any(name.endswith("exit_codes.py") for name in measured) == bool(mark), measured


def test_an_unknown_stage_fails() -> None:
    bash = shutil.which("bash")
    assert bash is not None
    finished = subprocess.run(
        [bash, str(CHECK), "shard", "nowhere"], cwd=ROOT, capture_output=True, text=True
    )
    assert finished.returncode == 2 and "unknown" in finished.stderr


sys.path.insert(0, str(ROOT / "scripts"))
import coverage_packages  # noqa: E402


def test_coverage_is_reported_by_package() -> None:
    def summary(lines: int, of: int, branches: int, among: int) -> dict[str, dict[str, int]]:
        counts = (lines, of, branches, among)
        return {"summary": dict(zip(coverage_packages.COUNTS, counts, strict=True))}

    files = {
        "src/ithax/model/loading.py": summary(9, 10, 1, 2),
        "src/ithax/model/validation/units.py": summary(10, 10, 2, 2),
        "src/ithax/strict_json.py": summary(4, 4, 0, 0),
        "elsewhere.py": summary(0, 1, 0, 0),
    }
    rows = coverage_packages.by_package(files)
    assert sorted(rows) == ["(other)", "ithax", "ithax.model"]
    assert rows["ithax.model"] == dict(zip(coverage_packages.COUNTS, (19, 20, 3, 4), strict=True))
    assert coverage_packages.percent(rows["ithax.model"]) == pytest.approx(100 * 22 / 24)
    assert coverage_packages.percent(dict.fromkeys(coverage_packages.COUNTS, 0)) == 100.0
    text = coverage_packages.table(rows)
    assert text.splitlines()[0].startswith("package") and "91.67%" in text
