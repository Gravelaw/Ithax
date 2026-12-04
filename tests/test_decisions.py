"""Decision records under ``docs/decisions/`` (retrospective P15; #244; judge decision on
#289): one file per decision, named ``YYYY-MM-DD-<slug>.md`` by the day it was made, with
MADR-style headings in order, and no slug used twice. ``docs/DECISIONS.md`` is frozen."""

import datetime
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import decisions_append_only  # noqa: E402

RECORDS = ROOT / "docs" / "decisions"
LOG = ROOT / "docs" / "DECISIONS.md"
NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
HEADINGS = ("Status", "Context", "Decision", "Consequences", "Dependencies added")
#: Phase 2 began with M17; no record is dated before the layout existed.
FIRST_DAY = datetime.date(2026, 12, 3)


def records() -> list[Path]:
    return sorted(p for p in RECORDS.iterdir() if p.name != "README.md")


def name_problems(names: list[str]) -> list[str]:
    """What is wrong with ``names``: a name not ``YYYY-MM-DD-<slug>.md``, a date that is not
    a real day or is before ``FIRST_DAY``, or a slug used by two records."""
    found: list[str] = []
    slugs: dict[str, str] = {}
    for name in names:
        match = NAME.match(name)
        if match is None:
            found.append(f"{name}: not YYYY-MM-DD-<slug>.md")
            continue
        try:
            day = datetime.date.fromisoformat(match.group(1))
        except ValueError:
            found.append(f"{name}: {match.group(1)} is not a date")
            continue
        if day < FIRST_DAY:
            found.append(f"{name}: dated before {FIRST_DAY}")
        slug = match.group(2)
        if slug in slugs:
            found.append(f"{name}: slug {slug!r} is also {slugs[slug]}")
        slugs[slug] = name
    return found


def heading_problems(text: str) -> list[str]:
    """What is wrong with a record's text: no ``# `` title first, or the ``## `` headings not
    exactly ``HEADINGS`` in order."""
    lines = text.splitlines()
    found = [] if lines and lines[0].startswith("# ") else ["the first line is not a # title"]
    headings = tuple(line[3:].strip() for line in lines if line.startswith("## "))
    if headings != HEADINGS:
        found.append(f"headings {list(headings)}, not {list(HEADINGS)}")
    return found


def test_every_record_is_named_by_date_and_slug_with_no_slug_twice() -> None:
    assert records(), "docs/decisions/ holds no record"
    assert name_problems([p.name for p in records()]) == []


@pytest.mark.parametrize("path", records(), ids=lambda p: p.name)
def test_every_record_has_the_headings_in_order(path: Path) -> None:
    assert heading_problems(path.read_text(encoding="utf-8")) == []


def test_only_markdown_records_and_the_readme_are_in_the_folder() -> None:
    assert sorted(p.name for p in RECORDS.iterdir() if not p.name.endswith(".md")) == []
    assert (RECORDS / "README.md").is_file()


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["2026-12-03-a-b.md"], []),
        (["0001-a.md"], ["0001-a.md: not YYYY-MM-DD-<slug>.md"]),
        (["2026-12-03-A.md"], ["2026-12-03-A.md: not YYYY-MM-DD-<slug>.md"]),
        (["2026-12-03-a-.md"], ["2026-12-03-a-.md: not YYYY-MM-DD-<slug>.md"]),
        (["2026-13-03-a.md"], ["2026-13-03-a.md: 2026-13-03 is not a date"]),
        (["2026-11-30-a.md"], ["2026-11-30-a.md: dated before 2026-12-03"]),
        (
            ["2026-12-03-a.md", "2026-12-04-a.md"],
            ["2026-12-04-a.md: slug 'a' is also 2026-12-03-a.md"],
        ),
    ],
)
def test_name_problems_finds_each_kind(names: list[str], expected: list[str]) -> None:
    assert name_problems(names) == expected


def test_heading_problems_finds_a_missing_or_misordered_heading() -> None:
    good = "# T\n\n" + "".join(f"## {h}\n\nx\n\n" for h in HEADINGS)
    assert heading_problems(good) == []
    assert heading_problems(good.replace("## Consequences\n", "")) != []
    assert heading_problems("## Status\n") != []
    swapped = good.replace("## Status", "## X").replace("## Context", "## Status")
    assert heading_problems(swapped.replace("## X", "## Context")) != []


def test_the_phase_1_log_ends_with_its_freeze_line() -> None:
    lines = LOG.read_text(encoding="utf-8").rstrip("\n").splitlines()
    assert lines[-1] == decisions_append_only.FROZEN
