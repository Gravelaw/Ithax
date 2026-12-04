"""The weekly mutation-testing report (#249, retrospective P18): what ``mutmut`` changed in
``src/ithax/model/`` and ``src/ithax/strict_json.py`` that the tests did not notice.

``.github/workflows/mutation.yml`` runs ``mutmut run`` (configured under ``[tool.mutmut]`` in
``pyproject.toml``), then this script. It reads ``mutmut results --all true``, counts the
mutants by status, and writes a Markdown report: the counts, then each mutant that was
neither killed nor left unchecked by a run cut short, with its status and the diff
``mutmut show`` prints for it. The report is published as an artifact; nothing gates on it.

When ``mutmut results`` failed (a results file it could not read, as a run cut short can
leave), its exit status and error output are given with ``--status`` and ``--errors``; the
report says so first and counts what was read, so it is still published (review of PR #334).

Usage: ``python scripts/mutation_report.py <results file> [--mutmut <command>]
[--status <n>] [--errors <file>]``; the report goes to standard output.
"""

import argparse
import re
import shlex
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

#: A line of ``mutmut results``: four spaces, the mutant's name, a colon and its status.
RESULT = re.compile(r"^ {4}(\S+): (.+)$")
#: Statuses the report counts but does not show one by one: the tests caught the mutant, or
#: the run ended before trying it.
NOT_SHOWN = frozenset({"killed", "not checked"})
#: How long ``mutmut show`` may take for one mutant.
SHOW_TIMEOUT_S = 60.0


def statuses(results: str) -> dict[str, str]:
    """Each mutant's status, by name, from the output of ``mutmut results --all true``."""
    found: dict[str, str] = {}
    for line in results.splitlines():
        match = RESULT.match(line)
        if match:
            found[match.group(1)] = match.group(2).strip()
    return found


def report(
    by_name: dict[str, str], show: Callable[[str], str], *, status: int = 0, errors: str = ""
) -> str:
    """The report: a note when ``mutmut results`` exited with ``status`` other than 0, then
    counts by status, then each mutant not in ``NOT_SHOWN`` with ``show(name)``."""
    counts = Counter(by_name.values())
    killed = counts.get("killed", 0)
    lines = ["# Mutation testing: src/ithax/model/ and src/ithax/strict_json.py", ""]
    if status != 0:
        lines += [
            f"`mutmut results` failed with exit status {status}; the counts below are what it",
            "listed before it stopped. Its error output:",
            "",
            "```",
            errors.rstrip("\n")[-4000:] or "(none)",
            "```",
            "",
        ]
    lines += [
        f"{len(by_name)} mutants; {killed} killed.",
        "",
        "| Status | Mutants |",
        "|---|---|",
        *(f"| {state} | {count} |" for state, count in sorted(counts.items())),
        "",
    ]
    for name, state in sorted(by_name.items()):
        if state in NOT_SHOWN:
            continue
        lines += [f"## {name}: {state}", "", "```diff", show(name).rstrip("\n"), "```", ""]
    return "\n".join(lines)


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
    parser.add_argument("results", type=Path)
    parser.add_argument("--mutmut", default="mutmut", help="the command that runs mutmut")
    parser.add_argument("--status", type=int, default=0, help="mutmut results' exit status")
    parser.add_argument("--errors", type=Path, help="mutmut results' error output")
    args = parser.parse_args(argv)
    by_name = statuses(args.results.read_text(encoding="utf-8", errors="replace"))
    errors = ""
    if args.errors is not None and args.errors.exists():
        errors = args.errors.read_text(encoding="utf-8", errors="replace")
    show = mutmut_show(shlex.split(args.mutmut))
    sys.stdout.write(report(by_name, show, status=args.status, errors=errors))
    return 0


if __name__ == "__main__":
    sys.exit(main())
