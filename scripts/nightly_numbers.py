"""The nightly run's numbers and its report (#576; guide "Performance measurement protocol").

``.github/workflows/nightly.yml`` runs the performance checks, the package tests and the
benchmarks on ``main``, each with ``--junitxml``. This script reads that file and

- takes its numbers: each measurement a check recorded with ``perf_record``
  (``tests/perf/conftest.py``; a time, a size or a memory peak, the median of a list), and the
  run time of each passed test that recorded none;
- compares each with its last recorded value: more than ``LIMIT`` times it fails. An increase
  smaller than its unit's ``FLOORS`` is timer or allocator noise and never fails;
- writes the numbers for the next run. A number that failed keeps its earlier value, so the
  run fails until the cause is fixed, or until a run by hand with ``--accept`` records the
  new values. A number not measured this time keeps its earlier value and is listed;
- writes the report, Markdown for the run's summary and the issue: failed tests, numbers over
  the limit, then every number beside its last value.

With several files, runs of the same tests, a number is the lowest of them: a slow moment of
the machine is in one, a slower program in all.

Usage: ``python scripts/nightly_numbers.py <junit.xml>... --name perf --report report.md
[--numbers numbers.json] [--accept]``. Without ``--numbers`` only the tests are judged. The
exit status is 1 when a test failed, a number is over the limit or there is no usable result.
"""

import argparse
import json
import re
import statistics
import sys
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

#: A number over this many times its last recorded value fails (the guide's rule).
LIMIT = 1.5
#: The units a measurement's name ends in, each with the increase below which it is noise.
FLOORS = {"_s": 0.02, "_ms": 20.0, "_us": 1.0, "_mib": 10.0, "bytes": 10_000.0}
#: The unit of a test's own run time, which holds process starts and set-up, and its floor.
TEST_UNIT = "test seconds"
TEST_FLOOR = 1.0
#: The fields that tell records of one check apart (its parameters).
PARAMETERS = ("budget", "values")
#: The content hash Vite puts in a built file's name: ``index-Bx3_f9Qa.js``.
BUILD_HASH = re.compile(r"-[A-Za-z0-9_-]{8}(?=\.(?:js|css)$)")
#: GitHub keeps at most 65,536 characters of an issue body; three reports share one.
MAX_REPORT = 20_000


def unit_of(name: str) -> str | None:
    """The unit ending ``name``, or None for a field that is no measurement (a target)."""
    if name.endswith(TEST_UNIT):
        return TEST_UNIT
    if "target" in name:
        return None
    return next((unit for unit in FLOORS if name.endswith(unit)), None)


def measurements(name: str, value: object, unit: str | None) -> Iterator[tuple[str, float]]:
    """The numbers in one field: itself, the median of a list, or those of a nested object,
    whose fields take the outer unit when they have none (``family_s``)."""
    if isinstance(value, dict):
        for key, inner in value.items():
            short = BUILD_HASH.sub("", key)
            yield from measurements(f"{name} {short}", inner, unit_of(key) or unit)
        return
    numbers = value if isinstance(value, list) else [value]
    if unit is None or not numbers:
        return
    if all(isinstance(item, int | float) and not isinstance(item, bool) for item in numbers):
        yield name, float(statistics.median(numbers))


def record_numbers(record: Mapping[str, object]) -> dict[str, float]:
    """One ``perf_record``'s measurements, named ``<check> (<parameters>): <field>``."""
    given = [f"{key}={record[key]}" for key in PARAMETERS if key in record]
    check = str(record.get("check", "?")) + (f" ({', '.join(given)})" if given else "")
    found: dict[str, float] = {}
    for key, value in record.items():
        for name, number in measurements(key, value, unit_of(key)):
            # Two built files can share a name once the hash is off: their sizes are summed.
            found[f"{check}: {name}"] = found.get(f"{check}: {name}", 0.0) + number
    return found


def read_results(path: Path) -> tuple[dict[str, float], list[str], int]:
    """The numbers, the failed tests and how many tests ran, from a JUnit file."""
    numbers: dict[str, float] = {}
    failed: list[str] = []
    ran = 0
    for case in ElementTree.parse(path).getroot().iter("testcase"):
        test = f"{case.get('classname')}::{case.get('name')}"
        if case.find("skipped") is not None:
            continue
        ran += 1
        found: dict[str, float] = {}
        for item in case.iter("property"):
            if item.get("name") == "perf":
                found.update(record_numbers(json.loads(item.get("value") or "{}")))
        if case.find("failure") is not None or case.find("error") is not None:
            failed.append(test)
        elif not found:
            found = {f"{test}: {TEST_UNIT}": float(case.get("time") or 0)}
        for name in found.keys() & numbers.keys():
            raise ValueError(f"two measurements are named {name!r}")
        numbers.update(found)
    return numbers, failed, ran


def read_runs(paths: Sequence[Path]) -> tuple[dict[str, float], list[str], int]:
    """``read_results`` of several runs of the same tests: each number the lowest of them, a
    test failed when it failed in any, and the fewest that ran."""
    runs = [read_results(path) for path in paths]
    lowest: dict[str, float] = {}
    for numbers, _, _ in runs:
        for name, number in numbers.items():
            lowest[name] = min(number, lowest.get(name, number))
    failed = list(dict.fromkeys(test for _, tests, _ in runs for test in tests))
    return lowest, failed, min(ran for _, _, ran in runs)


def over_limit(name: str, now: float, last: float) -> bool:
    """Whether ``now`` is over ``LIMIT`` times ``last``, by more than the unit's floor. The
    unit is the last one its field names: ``family_s norm`` is in seconds."""
    if name.endswith(TEST_UNIT):
        floor = TEST_FLOOR
    else:
        units = [unit for word in name.rsplit(": ", 1)[-1].split() if (unit := unit_of(word))]
        floor = FLOORS[units[-1]] if units else 0.0
    return now > LIMIT * last and now - last > floor


def report(
    name: str, now: Mapping[str, float], last: Mapping[str, float], failed: list[str]
) -> tuple[str, list[str]]:
    """The Markdown report and the numbers over the limit."""
    slow = [key for key in now if key in last and over_limit(key, now[key], last[key])]

    def row(key: str) -> str:
        before = last.get(key)
        ratio = "new" if before is None else f"{now[key] / before:.2f}" if before else "-"
        shown = "-" if before is None else f"{before:g}"
        return f"| {key.replace('|', '/')} | {shown} | {now[key]:g} | {ratio} |"

    head = ["| Number | Last | Now | Ratio |", "|---|---|---|---|"]
    lines = [f"## {name}", ""]
    if failed:
        lines += ["Failed tests:", "", *(f"- `{test}`" for test in failed), ""]
    if slow:
        lines += [f"Over {LIMIT} times the last recorded value:", "", *head, *map(row, slow), ""]
    if not failed and not slow:
        lines += ["All tests passed and no number is over the limit.", ""]
    missing = sorted(last.keys() - now.keys())
    if missing:
        lines += ["Recorded earlier, not measured now:", "", *(f"- {key}" for key in missing), ""]
    if now:
        lines += [f"All {len(now)} numbers:", "", *head, *map(row, sorted(now)), ""]
    text = "\n".join(lines)
    if len(text) > MAX_REPORT:
        text = (
            text[:MAX_REPORT].rsplit("\n", 1)[0] + "\n\n(Cut; the run's artifact has the rest.)\n"
        )
    return text, slow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("junit", type=Path, nargs="+")
    parser.add_argument("--name", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--numbers", type=Path)
    parser.add_argument("--accept", action="store_true")
    args = parser.parse_args(argv)
    try:
        now, failed, ran = read_runs(args.junit)
    except (OSError, ElementTree.ParseError) as problem:
        text = (
            f"## {args.name}\n\nNo usable test results ({type(problem).__name__}): see the log.\n"
        )
        args.report.write_text(text, encoding="utf-8")
        print(text)
        return 1
    if args.numbers is None:
        now = {}
    last: dict[str, float] = {}
    if args.numbers is not None and args.numbers.is_file():
        last = json.loads(args.numbers.read_text(encoding="utf-8"))
    text, slow = report(args.name, now, last, failed)
    if ran == 0:
        text += "\nNo test ran.\n"
    args.report.write_text(text, encoding="utf-8")
    print(text)
    if args.numbers is not None:
        held = [] if args.accept else slow
        kept = {**last, **{key: now[key] for key in now if key not in held}}
        args.numbers.write_text(json.dumps(kept, indent=1, sort_keys=True) + "\n", "utf-8")
    return 1 if failed or ran == 0 or (slow and not args.accept) else 0


if __name__ == "__main__":
    sys.exit(main())
