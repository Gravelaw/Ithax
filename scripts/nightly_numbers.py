"""The nightly run's numbers and its report (#576; guide "Performance measurement protocol").

``.github/workflows/nightly.yml`` runs the performance checks, the package tests and the
benchmarks on ``main``, each with ``--junitxml``. This script reads that file and

- takes its numbers: each measurement a check recorded with ``perf_record``
  (``tests/perf/conftest.py``; a time, a size or a memory peak, the median of a list), and the
  run time of each passed test that recorded none;
- with ``--reference``, puts its times on one footing: each is multiplied by ``REFERENCE_S``
  over the time a fixed loop takes on this machine now, since GitHub's runners differ by 1.3
  times (``docs/decisions/2026-12-22-nightly-numbers.md``);
- compares each with its recorded value, the median of its last ``NIGHTS`` nights, so one fast
  or slow night does not set it: more than ``LIMIT`` times it is over the limit. A number is
  compared from its ``ENOUGH``-th night on. An increase smaller than its unit's ``FLOORS`` is
  timer or allocator noise and never fails, and the numbers of ``NOT_COMPARED`` are only
  recorded;
- fails for a number that was over the limit in the run before too. Over it for the first time,
  the number is listed and does not fail: one job measures on one machine, and GitHub's differ,
  for some of the numbers by more than the limit (#1011);
- writes the numbers for the next run. A number over the limit is held: it is not added until it
  is within ``BACK`` times its recorded value again, so a slowdown never becomes the recorded
  value by itself. A run by hand with ``--accept`` starts every held number again from what it
  measures. A number not measured this time keeps its nights and is listed;
- writes the report, Markdown for the run's summary and the issue: failed tests, numbers over
  the limit, then every number beside its recorded value.

Usage: ``python scripts/nightly_numbers.py <junit.xml> --name perf --report report.md
[--numbers numbers.json] [--reference] [--accept]``. Without ``--numbers`` only the tests are
judged. The exit status is 1 when a test failed, a number is over the limit a second time in a
row or there is no usable result.
"""

import argparse
import heapq
import json
import re
import statistics
import sys
import time
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

#: A number over this many times its recorded value is too slow (the guide's rule).
LIMIT = 1.5
#: A number that was over it is held until it is at most this many times its recorded value.
BACK = 1.25
#: The recorded value is the median of this many nights, once there are ``ENOUGH``.
NIGHTS = 7
ENOUGH = 3
PACKAGE_TESTS = "tests.linux_package.test_linux_package"
#: Numbers recorded and not compared, by how their name starts and ends: between two runs of
#: one commit they differed by more than ``LIMIT`` (the decision record has the figures).
NOT_COMPARED = (
    ("fit_column on a triangular column", "_s"),
    (f"{PACKAGE_TESTS}::test_the_install_and_first_result_work_offline:", ""),
    (
        f"{PACKAGE_TESTS}::test_the_appimage_reaches_a_first_result_offline_in_a_clean_container:",
        "",
    ),
)
#: What the reference loop is taken to need: about its time on the machine it was written on.
REFERENCE_S = 0.1
#: The units a measurement's name ends in, each with the increase below which it is noise.
FLOORS = {"_s": 0.02, "_ms": 20.0, "_us": 1.0, "_mib": 10.0, "bytes": 10_000.0}
#: The unit of a test's own run time, which holds process starts and set-up, and its floor.
TEST_UNIT = "test seconds"
TEST_FLOOR = 1.0
#: The units that are times, which the reference loop puts on one footing.
TIMES = ("_s", "_ms", "_us", TEST_UNIT)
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
    real = [
        item for item in numbers if isinstance(item, int | float) and not isinstance(item, bool)
    ]
    if len(real) == len(numbers):
        yield name, float(statistics.median(real))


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


def reference_s() -> float:
    """The best of nine runs of a fixed loop of plain Python, none of it Ithax's own code."""
    best = float("inf")
    for _ in range(9):
        started = time.perf_counter()
        waiting: list[float] = []
        served: dict[int, float] = {}
        for number in range(280_000):
            heapq.heappush(waiting, (number * 7919) % 10_007 / 3)
            if number % 2:
                served[number % 512] = served.get(number % 512, 0.0) + heapq.heappop(waiting)
        best = min(best, time.perf_counter() - started)
    return best


def unit_named(name: str) -> str:
    """The unit of a number: the last one its field names (``family_s norm`` is seconds)."""
    if name.endswith(TEST_UNIT):
        return TEST_UNIT
    return [unit for word in name.rsplit(": ", 1)[-1].split() if (unit := unit_of(word))][-1]


def on_one_footing(numbers: Mapping[str, float], reference: float) -> dict[str, float]:
    """``numbers`` with each time multiplied by ``REFERENCE_S / reference``."""
    scale = REFERENCE_S / reference
    return {
        name: number * scale if unit_named(name) in TIMES else number
        for name, number in numbers.items()
    }


def compared(name: str) -> bool:
    field = name.split(": ", 1)[-1].split(" ")[0]
    return not any(name.startswith(start) and field.endswith(end) for start, end in NOT_COMPARED)


def over_limit(name: str, now: float, nights: Sequence[float], limit: float = LIMIT) -> bool:
    """Whether ``now`` is over ``limit`` times the median of ``nights``, by more than noise."""
    if len(nights) < ENOUGH or not compared(name):
        return False
    unit = unit_named(name)
    last = statistics.median(nights)
    return now > limit * last and now - last > (TEST_FLOOR if unit == TEST_UNIT else FLOORS[unit])


def next_nights(
    now: Mapping[str, float], nights: dict[str, list[float]], held: set[str], accept: bool
) -> None:
    """Put ``now`` into the record: ``nights``, and ``held``, the numbers that were over the
    limit."""
    for key, number in now.items():
        kept = nights.get(key, [])
        if over_limit(key, number, kept):
            held.add(key)
        if key in held and accept:
            nights[key] = [number] * ENOUGH
        elif key in held and over_limit(key, number, kept, BACK):
            continue
        else:
            nights[key] = [*kept, number][-NIGHTS:]
        held.discard(key)


def report(
    name: str,
    now: Mapping[str, float],
    nights: Mapping[str, Sequence[float]],
    held: set[str],
    over_before: set[str],
    failed: list[str],
) -> tuple[str, list[str]]:
    """The Markdown report and the numbers that fail: over the limit now and the time before."""
    over = [key for key in now if over_limit(key, now[key], nights.get(key, []))]
    slow = [key for key in over if key in over_before]
    once = [key for key in over if key not in over_before]
    near = [
        key
        for key in sorted(held & now.keys())
        if key not in over and over_limit(key, now[key], nights[key], BACK)
    ]
    last = {key: statistics.median(values) for key, values in nights.items()}

    def row(key: str) -> str:
        before = last.get(key)
        ratio = "new" if before is None else f"{now[key] / before:.2f}" if before else "-"
        ratio += "" if compared(key) else ", not compared"
        shown = "-" if before is None else f"{before:.4g}"
        return f"| {key.replace('|', '/')} | {shown} | {now[key]:.4g} | {ratio} |"

    head = ["| Number | Recorded | Now | Ratio |", "|---|---|---|---|"]
    lines = [f"## {name}", ""]
    if failed:
        lines += ["Failed tests:", "", *(f"- `{test}`" for test in failed), ""]
    if slow:
        title = f"Over {LIMIT} times the recorded value, twice in a row:"
        lines += [title, "", *head, *map(row, slow), ""]
    if once:
        title = f"Over {LIMIT} times the recorded value for the first time"
        title += " (the next run fails if it is over the limit too):"
        lines += [title, "", *head, *map(row, once), ""]
    if near:
        title = f"Held since it was over the limit, and still over {BACK} times the recorded value:"
        lines += [title, "", *head, *map(row, near), ""]
    if not failed and not over:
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
    parser.add_argument("junit", type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--numbers", type=Path)
    parser.add_argument("--reference", action="store_true")
    parser.add_argument("--accept", action="store_true")
    args = parser.parse_args(argv)
    try:
        now, failed, ran = read_results(args.junit)
    except (OSError, ElementTree.ParseError) as problem:
        text = (
            f"## {args.name}\n\nNo usable test results ({type(problem).__name__}): see the log.\n"
        )
        args.report.write_text(text, encoding="utf-8")
        print(text)
        return 1
    if args.numbers is None:
        now = {}
    if args.reference:
        now = on_one_footing(now, reference := reference_s())
        print(f"reference loop: {reference:.4f} s; times are given for {REFERENCE_S} s")
    nights: dict[str, list[float]] = {}
    held: set[str] = set()
    over_before: set[str] = set()
    if args.numbers is not None and args.numbers.is_file():
        record = json.loads(args.numbers.read_text(encoding="utf-8"))
        nights, held = record["nights"], set(record["held"])
        over_before = set(record.get("over", record["held"]))
    text, slow = report(args.name, now, nights, held, over_before, failed)
    if ran == 0:
        text += "\nNo test ran.\n"
    args.report.write_text(text, encoding="utf-8")
    print(text)
    if args.numbers is not None:
        over = [key for key in now if over_limit(key, now[key], nights.get(key, []))]
        # One that was not measured keeps what the last run said of it.
        over = sorted({*([] if args.accept else over), *(over_before - now.keys())})
        next_nights(now, nights, held, args.accept)
        record = {"held": sorted(held), "nights": nights, "over": over}
        args.numbers.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", "utf-8")
    return 1 if failed or ran == 0 or (slow and not args.accept) else 0


if __name__ == "__main__":
    sys.exit(main())
