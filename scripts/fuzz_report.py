"""The body of the issue a failed nightly fuzz run opens or updates (#248, retrospective P23).

``.github/workflows/fuzz.yml`` runs the property tests (``tests/properties/``) with the
``nightly`` Hypothesis profile and keeps pytest's output. When the run fails, this script
reads that output and writes a Markdown report: the run's address, each failing test from
pytest's short summary, and each failing example Hypothesis printed, with the
``@reproduce_failure`` line that replays it, also from an exception group (several distinct
failures in one test). When a failing test has no example in the output (an error, a hang
stopped by the time limit, or output this script cannot read), it is named and the output's
last lines are added, so a failure never goes unreported.

Usage: ``python scripts/fuzz_report.py <pytest log> <run address>``; the report goes to
standard output.
"""

import argparse
import re
import sys
from pathlib import Path

#: How Hypothesis opens a failing example: "Failing test case" from 6.150 or so, before
#: that "Falsifying example".
EXAMPLE_START = re.compile(r"^(Failing test case|Falsifying example)\b")
#: A line of pytest's exception text: "E" and its indentation, or, in an exception group
#: (Hypothesis's report of several distinct failures in one test), the "|" that marks a
#: sub-exception and its indentation.
EXCEPTION_LINE = re.compile(r"^(?:E(?: {1,7}|$)| *\| ?)")
#: A test's section header in pytest's failures, e.g. "____ test_small ____".
SECTION = re.compile(r"^_{3,} (.+?) _{3,}$")
#: The line pytest's ``faulthandler_timeout`` writes before every thread's stack, when a
#: test runs longer than the limit.
HANG_START = re.compile(r"^\.*Timeout \(\d+:\d\d:\d\d\)!$")
#: A line of such a dump: a thread's heading, a frame, an elision, or the blank line between
#: two threads.
HANG_LINE = re.compile(r'^(?:(?:Current thread|Thread) 0x[0-9a-f]+ |  File "|  \.\.\.|$)')
#: How many lines of one such dump the report shows.
HANG_LINES = 80
#: How many of the log's last lines the report shows when it finds no failing example.
TAIL_LINES = 60
#: GitHub keeps at most 65,536 characters of an issue body or comment.
MAX_BODY = 60_000


def failed_tests(log: str) -> list[str]:
    """The ``FAILED`` and ``ERROR`` lines of pytest's short summary, in order."""
    return [line for line in log.splitlines() if line.startswith(("FAILED ", "ERROR "))]


def failing_examples(log: str) -> list[tuple[str, str]]:
    """Each failing example Hypothesis printed, with the test section it is in: from its
    first line to the end of that exception text, the "E" or "|" taken off."""
    examples: list[tuple[str, str]] = []
    section = "(no test named)"
    block: list[str] | None = None
    for line in [*log.splitlines(), ""]:
        heading = SECTION.match(line)
        if heading:
            section = heading.group(1)
        if EXCEPTION_LINE.match(line):
            text = EXCEPTION_LINE.sub("", line, count=1)
            if block is None and EXAMPLE_START.match(text):
                block = []
            if block is not None:
                block.append(text)
            continue
        if block is not None:
            examples.append((section, "\n".join(block).rstrip()))
            block = None
    return examples


def hang_dumps(log: str) -> list[str]:
    """Each stack dump ``faulthandler_timeout`` wrote for a test that ran too long: from its
    ``Timeout`` line to the first line that is not part of it, at most ``HANG_LINES``."""
    dumps: list[str] = []
    block: list[str] | None = None
    for line in [*log.splitlines(), "(end)"]:
        if block is not None and HANG_LINE.match(line):
            if len(block) < HANG_LINES:
                block.append(line)
            continue
        if block is not None:
            dumps.append("\n".join(block).rstrip())
            block = None
        if HANG_START.match(line):
            block = [line.lstrip(".")]
    return dumps


def test_name(summary: str) -> str:
    """The test a ``FAILED`` or ``ERROR`` summary line names, as its section header does:
    the part of the node id after the last ``::``."""
    node = summary.split(" ", 1)[1].split(" - ", 1)[0]
    return node.rsplit("::", 1)[-1]


def report(log: str, run_url: str) -> str:
    """The issue body for a failed fuzz run whose pytest output is ``log``."""
    parts = [f"The nightly fuzz run failed: {run_url}", ""]
    failed = failed_tests(log)
    if failed:
        parts += ["Failing tests:", "", "```", *failed, "```", ""]
    examples = failing_examples(log)
    for section, example in examples:
        parts += [f"Failing example in `{section}`:", "", "```", example, "```", ""]
    for dump in hang_dumps(log):
        parts += [
            "A test ran past the time limit; every thread's stack:",
            "",
            "```",
            dump,
            "```",
            "",
        ]
    unexplained = sorted(
        {test_name(line) for line in failed} - {section for section, _ in examples}
    )
    if unexplained:
        parts += [f"No failing example was found for: {', '.join(unexplained)}.", ""]
    if not examples or unexplained:
        tail = log.rstrip("\n").splitlines()[-TAIL_LINES:]
        parts += [
            f"The output's last {len(tail)} lines:",
            "",
            "```",
            *tail,
            "```",
            "",
        ]
    body = "\n".join(parts)
    if len(body) > MAX_BODY:
        body = (
            body[:MAX_BODY]
            + f"\n```\n\n(Cut at {MAX_BODY} characters; the run's log has the rest.)\n"
        )
    return body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("log", type=Path)
    parser.add_argument("run_url")
    args = parser.parse_args(argv)
    log = args.log.read_text(encoding="utf-8", errors="replace")
    sys.stdout.write(report(log, args.run_url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
