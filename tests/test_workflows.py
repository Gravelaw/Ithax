"""Scheduled workflows stop their long work cleanly and still report (review of PR #331).

A workflow's ``timeout-minutes`` cancels a job, and a cancelled job runs no step on
``failure()``: the fuzz run's hang filed no issue. A step's limit signals the shell, not the
tool, which kept running while the report read its files (review of PR #334). So in a
workflow that runs on a schedule, each long tool (``pytest``, ``mutmut run``) is run under
``timeout --signal=INT`` with a time below its step's and its job's limits, and each step that
reports a failure also runs when the job was cancelled.
"""

import re
from pathlib import Path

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
