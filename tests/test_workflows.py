"""Scheduled workflows stop their long work cleanly and still report (review of PR #331).

A workflow's ``timeout-minutes`` cancels a job, and a cancelled job runs no step on
``failure()``: the fuzz run's hang filed no issue. A step's limit signals the shell, not the
tool, which kept running while the report read its files (review of PR #334). So in a
workflow that runs on a schedule, each long tool (``pytest``, ``mutmut run``) is run under
``timeout --signal=INT`` with a time below its step's and its job's limits, and each step that
reports a failure also runs when the job was cancelled.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"

#: Commands that run long enough to meet a time limit.
LONG_TOOLS = re.compile(r"(?<![\w.-])(?:pytest|mutmut run)\b")
#: The wrapper that stops one cleanly: SIGINT at the limit, SIGKILL some time later.
WRAPPED = re.compile(r"timeout --signal=INT --kill-after=\d+m (\d+)m\b")
LIMIT = re.compile(r"^\s*(?:- )?timeout-minutes: (\d+)\s*$")


def scheduled(text: str) -> bool:
    return re.search(r"^on:\n(?:\s.*\n)*?\s+schedule:", text, re.MULTILINE) is not None


def problems(text: str) -> list[str]:
    """What a scheduled workflow's text does against the rule, by line."""
    found: list[str] = []
    limits: list[int] = []
    lines = text.splitlines()
    for number, line in enumerate(lines, start=1):
        limit = LIMIT.match(line)
        if limit:
            limits.append(int(limit.group(1)))
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if LONG_TOOLS.search(stripped) and not stripped.startswith(("- name:", "name:")):
            # The wrapper may end the line before (a continued command).
            command = (lines[number - 2].strip() + " " + stripped) if number > 1 else stripped
            wrapped = WRAPPED.search(command)
            if wrapped is None:
                found.append(f"{number}: a long tool not under timeout --signal=INT")
            elif limits and int(wrapped.group(1)) >= min(limits[-2:]):
                found.append(f"{number}: its timeout is not below the step's and job's limits")
        if re.match(r"^\s*(?:- )?if: .*\bfailure\(\)", line) and "cancelled()" not in line:
            found.append(f"{number}: a report on failure() that a cancelled job skips")
    return found


def test_scheduled_workflows_stop_long_tools_cleanly_and_report() -> None:
    found = {
        path.name: problems(path.read_text(encoding="utf-8"))
        for path in sorted(WORKFLOWS.glob("*.yml"))
        if scheduled(path.read_text(encoding="utf-8"))
    }
    assert found and all(not lines for lines in found.values()), found


def test_problems_finds_each_way_out() -> None:
    job = "on:\n  schedule:\n    - cron: x\njobs:\n  a:\n    timeout-minutes: 30\n    steps:\n"
    assert scheduled(job) and not scheduled("on:\n  push:\n")
    bare = job + "      - timeout-minutes: 25\n        run: pytest tests\n"
    assert problems(bare) == ["9: a long tool not under timeout --signal=INT"]
    good = (
        job
        + "      - timeout-minutes: 25\n"
        + "        run: timeout --signal=INT --kill-after=2m 20m pytest\n"
    )
    assert problems(good) == []
    late = good.replace(" 20m pytest", " 25m pytest")
    assert problems(late) == ["9: its timeout is not below the step's and job's limits"]
    continued = (
        job
        + "      - run: |\n"
        + "          timeout --signal=INT --kill-after=2m 20m \\\n"
        + "            mutmut run\n"
    )
    assert problems(continued) == []
    assert problems(job + "      - if: failure()\n") == [
        "8: a report on failure() that a cancelled job skips"
    ]
    assert problems(job + "      - if: failure() || cancelled()\n") == []


def _mutmut_step() -> str:
    """The script of mutation.yml's "Run mutmut" step, dedented."""
    lines = (WORKFLOWS / "mutation.yml").read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "- name: Run mutmut")
    run = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run + 1]) - len(lines[run + 1].lstrip())
    body = []
    for line in lines[run + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        body.append(line[indent:])
    return "\n".join(body) + "\n"


@pytest.mark.parametrize(
    ("status", "elapsed", "passes"),
    [
        (0, 600, True),  # finished before the limit
        (124, 11400, True),  # timeout's own status for a run it cut short
        (1, 11403, True),  # run 47279855811: cut at 190 minutes, status 1 (#372)
        (1, 600, False),  # a failure before the limit
        (2, 11399, False),  # a failure just before the limit
        (137, 600, False),
    ],
)
def test_the_mutmut_step_passes_only_a_run_finished_or_cut_short(
    tmp_path: Path, status: int, elapsed: int, passes: bool
) -> None:
    """#372: the step's own script, with ``timeout`` and ``date`` replaced by stubs."""
    stubs = tmp_path / "bin"
    stubs.mkdir()
    (stubs / "timeout").write_text(f"#!/bin/sh\nexit {status}\n", encoding="utf-8")
    clock = tmp_path / "clock"
    (stubs / "date").write_text(
        "#!/bin/sh\n"
        f'if [ -e "{clock}" ]; then echo {1_000_000 + elapsed}; '
        f'else : > "{clock}"; echo 1000000; fi\n',
        encoding="utf-8",
    )
    for stub in stubs.iterdir():
        stub.chmod(0o755)
    env = {**os.environ, "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}"}
    done = subprocess.run(
        ["bash", "-e", "-c", _mutmut_step()], env=env, capture_output=True, timeout=30
    )
    assert (done.returncode == 0) is passes, done.stdout
    if not passes:
        assert done.returncode == status


CHECKS = WORKFLOWS / "checks.yml"
#: A path a test names: ``"docs" / "x"`` or ``"docs/x``, an agent folder, a root Markdown file.
NAMED = re.compile(
    r'"(docs)"\s*/\s*"([^"]+)"|(?<!")"(docs/[^"\s]+)"|"\.claude"\s*/\s*"([^"]+)"|ROOT\s*/\s*"([^"/]+\.md)"'
)


def _filter(name: str) -> re.Pattern[str]:
    """The path filter's ``light`` or ``heavy`` pattern, as the job ``changes`` holds it."""
    found = re.search(rf"^\s*{name}='([^']+)'$", CHECKS.read_text("utf-8"), re.MULTILINE)
    assert found is not None, name
    return re.compile(found.group(1))


def docs_lane_tests() -> set[str]:
    """The test files the job ``docs`` runs."""
    text = CHECKS.read_text("utf-8")
    job = text.split("\n  docs:\n", 1)[1].split("\n\n", 1)[0]
    return set(re.findall(r"tests/[\w/]+\.py", job))


def named_paths(source: str) -> list[str]:
    paths = []
    for match in NAMED.finditer(source):
        docs, below, joined, agents, root = match.groups()
        if docs:
            paths.append(f"docs/{below}/")
        elif joined:
            paths.append(joined)
        elif agents:
            paths.append(f".claude/{agents}/")
        else:
            paths.append(root)
    return paths


def importers(files: dict[str, str], helper: str) -> set[str]:
    """The files that import the helper module ``helper`` (a path in ``files``)."""
    stem = Path(helper).stem
    pattern = re.compile(rf"^\s*(?:import|from) {stem}\b", re.MULTILINE)
    return {name for name, source in files.items() if pattern.search(source)}


def outside_the_lane(files: dict[str, str], lane: set[str]) -> list[str]:
    """Each test file outside ``lane`` that names a path a docs-only change may change, itself
    or through a helper it imports: such a change runs the lane only, so that test would not
    see it (#573)."""
    light, heavy = _filter("light"), _filter("heavy")
    found = []
    for name, source in sorted(files.items()):
        readers = {name} if Path(name).name.startswith("test_") else importers(files, name)
        if readers <= lane:
            continue
        for path in named_paths(source):
            if light.match(path) and not heavy.match(path):
                found.append(f"{name}: {path}")
    return found


def test_every_test_that_reads_documents_runs_in_the_docs_lane() -> None:
    lane = docs_lane_tests()
    assert "tests/test_docs.py" in lane and "tests/test_decisions.py" in lane
    assert all((ROOT / name).is_file() for name in lane), lane
    files = {
        path.relative_to(ROOT).as_posix(): path.read_text("utf-8")
        for path in (ROOT / "tests").rglob("*.py")
    }
    assert outside_the_lane(files, lane) == []


def test_outside_the_lane_finds_each_way_of_naming_a_document() -> None:
    lane = {"tests/test_docs.py"}
    files = {
        "tests/test_docs.py": 'ROOT / "docs" / "research"\nimport helper_in\n',
        "tests/helper_in.py": 'ROOT / "docs" / "research"',
        "tests/helper_out.py": 'ROOT / "docs" / "decisions"',
        "tests/test_f.py": "from helper_out import x\n",
        "tests/test_a.py": 'ROOT / "docs" / "research" / "x.md"',
        "tests/test_b.py": '"docs/decisions/x.md"',
        "tests/test_c.py": 'ROOT / ".claude" / "skills"',
        "tests/test_d.py": 'ROOT / "AGENTS.md"',
        "tests/test_e.py": 'ROOT / "docs" / "specs" / "1.md", ROOT / ".claude" / "settings.json"',
    }
    assert outside_the_lane(files, lane) == [
        "tests/helper_out.py: docs/decisions/",
        "tests/test_a.py: docs/research/",
        "tests/test_b.py: docs/decisions/x.md",
        "tests/test_c.py: .claude/skills/",
        "tests/test_d.py: AGENTS.md",
    ]
