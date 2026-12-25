"""The weekly mutation-testing report (#249, retrospective P18): what ``mutmut`` changed in
``src/ithax/model/`` and ``src/ithax/strict_json.py`` that the tests did not notice.

``.github/workflows/mutation.yml`` tries the changes in parts, one job each
(``scripts/mutation_run.py``, #769). This script has two commands:

- ``part`` runs in each job after its mutmut, however that ended. It reads ``mutmut results
  --all true`` and the run's own record, and writes one JSON file, which the job uploads: every
  change's status, and the diff ``mutmut show`` prints for each change that was tried and not
  killed. When ``mutmut results`` failed (a file it could not read, as a run cut short can
  leave), its exit status and error output are kept beside what it listed (review of PR #334).
- ``combine`` runs in the last job, whatever became of the parts, and writes the report in
  Markdown: how each part ended and what it left unchecked, the counts by status, then each
  change with a diff. Every job lists all the changes, so those of a part whose file never
  arrived are counted as "not checked", not left out.

The report is published as an artifact; nothing gates on it.

Usage: ``python scripts/mutation_report.py part --part <n> [--run mutation-run.json]
[--output mutation-part.json] [--mutmut <command>]``;
``python scripts/mutation_report.py combine <folder of parts> [--summary <file>]``, the report
going to standard output and its part before the diffs to the end of ``--summary``.
"""

import argparse
import json
import re
import shlex
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from mutation_run import PARTS, part_of

#: A line of ``mutmut results``: four spaces, the mutant's name, a colon and its status.
RESULT = re.compile(r"^ {4}(\S+): (.+)$")
#: Statuses the report counts but does not show one by one: the tests caught the mutant, or
#: the run ended before trying it.
NOT_SHOWN = frozenset({"killed", "not checked"})
#: How long ``mutmut show`` may take for one mutant.
SHOW_TIMEOUT_S = 60.0
#: How long ``mutmut results`` may take.
RESULTS_TIMEOUT_S = 300.0
#: ``mutmut show`` starts a Python process for each change, so some run side by side.
SHOWN_AT_ONCE = 4


def statuses(results: str) -> dict[str, str]:
    """Each mutant's status, by name, from the output of ``mutmut results --all true``."""
    found: dict[str, str] = {}
    for line in results.splitlines():
        match = RESULT.match(line)
        if match:
            found[match.group(1)] = match.group(2).strip()
    return found


def mutmut_results(command: list[str]) -> tuple[str, int, str]:
    """What ``<command> results`` listed, its exit status and its error output."""
    try:
        done = subprocess.run(
            [*command, "results", "--all", "true"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=RESULTS_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as failure:
        return "", 1, str(failure)
    return done.stdout, done.returncode, done.stderr


def part_record(part: int, run: Mapping[str, Any] | None, command: list[str]) -> dict[str, Any]:
    """What one job's mutmut found; ``run`` is what ``mutation_run.py`` wrote, if it did."""
    listed, status, errors = mutmut_results(command)
    by_name = statuses(listed)
    shown = [name for name, state in by_name.items() if state not in NOT_SHOWN]
    with ThreadPoolExecutor(SHOWN_AT_ONCE) as pool:
        diffs = dict(zip(shown, pool.map(mutmut_show(command), shown), strict=True))
    failure = {"status": status, "errors": errors[-4000:]} if status else None
    return {"part": part, "run": run, "failure": failure, "statuses": by_name, "diffs": diffs}


def read_parts(folder: Path) -> dict[int, dict[str, Any]]:
    """The parts' files under ``folder``, by part. One that cannot be read did not arrive."""
    found: dict[int, dict[str, Any]] = {}
    for path in sorted(folder.rglob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            found[record["part"]] = record
        except (OSError, ValueError, KeyError, TypeError) as failure:
            print(f"{path} cannot be read: {failure}", file=sys.stderr)
    return found


def ending(record: Mapping[str, Any] | None) -> str:
    """How a part ended, in words."""
    if record is None:
        return "lost: nothing arrived"
    run = record["run"]
    if run is None:
        return "stopped without a record"
    if run["ended"] == "limit":
        return "stopped at its time limit"
    if run["ended"] == "cancelled":
        return "cancelled"
    return "finished" if run["status"] == 0 else f"mutmut failed, status {run['status']}"


def _part_row(part: int, record: Mapping[str, Any] | None, states: list[str]) -> str:
    run = (record or {}).get("run") or {}
    minutes = f"{run['seconds'] / 60:.0f}" if "seconds" in run else ""
    peak = f"{run['peak_bytes'] / 1024**3:.1f} GiB" if "peak_bytes" in run else "not measured"
    killed = run.get("killed", "")
    left = states.count("not checked")
    cells = (part, ending(record), len(states), left, minutes, peak, killed)
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def combined(parts: Mapping[int, Mapping[str, Any]]) -> dict[str, str]:
    """Each change's status from the part that tried it, by name."""
    by_name: dict[str, str] = {}
    for record in parts.values():
        for name, state in record["statuses"].items():
            if state != "not checked" or name not in by_name:
                by_name[name] = state
    return dict(sorted(by_name.items()))


def report(parts: Mapping[int, Mapping[str, Any]]) -> tuple[str, str]:
    """The report's head (what was checked, by part and by status) and its diffs."""
    by_name = combined(parts)
    counts = Counter(by_name.values())
    left = counts["not checked"]
    lines = ["# Mutation testing: src/ithax/model/ and src/ithax/strict_json.py", ""]
    lines += [f"{len(by_name)} changes; {counts['killed']} killed, {left} not checked.", ""]
    ended = {part: ending(parts.get(part)) for part in range(1, len(PARTS) + 1)}
    if left or not by_name or set(ended.values()) != {"finished"}:
        lines += ["**Not complete:** the changes not checked are not known to be caught.", ""]
    lines += [
        "| Part | How it ended | Changes | Not checked | Minutes | Peak memory "
        "| Killed at the step's memory limit |",
        "|---|---|---|---|---|---|---|",
    ]
    own: dict[int, list[str]] = {part: [] for part in ended}
    for name, state in by_name.items():
        own[part_of(name)].append(state)
    lines += [_part_row(part, parts.get(part), states) for part, states in own.items()]
    lines += ["", "| Status | Changes |", "|---|---|"]
    lines += [*(f"| {state} | {count} |" for state, count in sorted(counts.items())), ""]
    for part, record in sorted(parts.items()):
        failure = record["failure"]
        if failure:
            lines += [
                f"`mutmut results` failed in part {part} with exit status {failure['status']};",
                "what it had not listed yet is counted as not checked. Its error output:",
                *("", "```", failure["errors"].rstrip("\n") or "(none)", "```", ""),
            ]
    diffs = {name: diff for record in parts.values() for name, diff in record["diffs"].items()}
    shown: list[str] = []
    for name, diff in sorted(diffs.items()):
        shown += [f"## {name}: {by_name[name]}", "", "```diff", diff.rstrip("\n"), "```", ""]
    return "\n".join(lines) + "\n", "\n".join(shown)


def mutmut_show(command: list[str]) -> Callable[[str], str]:
    """``show`` through ``<command> show <name>``; a failure is reported in the text."""

    def show(name: str) -> str:
        try:
            done = subprocess.run(
                [*command, "show", name],
                capture_output=True,
                text=True,
                timeout=SHOW_TIMEOUT_S,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as failure:
            return f"(mutmut show failed: {failure})"
        if done.returncode != 0:
            return f"(mutmut show exited with {done.returncode}: {done.stderr.strip()})"
        return done.stdout

    return show


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    part = commands.add_parser("part")
    part.add_argument("--part", type=int, required=True, choices=range(1, len(PARTS) + 1))
    part.add_argument("--run", type=Path, default=Path("mutation-run.json"))
    part.add_argument("--output", type=Path, default=Path("mutation-part.json"))
    part.add_argument("--mutmut", default="mutmut", help="the command that runs mutmut")
    combine = commands.add_parser("combine")
    combine.add_argument("folder", type=Path)
    combine.add_argument("--summary", type=Path, help="where to add the part before the diffs")
    args = parser.parse_args(argv)
    if args.command == "part":
        run = json.loads(args.run.read_text(encoding="utf-8")) if args.run.exists() else None
        record = part_record(args.part, run, shlex.split(args.mutmut))
        args.output.write_text(json.dumps(record, indent=0) + "\n", encoding="utf-8")
        return 0
    head, diffs = report(read_parts(args.folder))
    if args.summary is not None:
        with args.summary.open("a", encoding="utf-8") as summary:
            summary.write(head)
    sys.stdout.write(head + diffs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
