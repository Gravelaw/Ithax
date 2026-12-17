"""Sync checks between the Build guide, CLAUDE.md, docs/STATUS.md, spec 1 and the test tree."""

import re
import tomllib
from pathlib import Path

import pytest

from ithax.model.migration import FORMAT_VERSION

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_MD = ROOT / "CLAUDE.md"
BUILD_GUIDE = ROOT / "docs" / "specs" / "build-guide.md"
SPEC_1 = ROOT / "docs" / "specs" / "1-model-format.md"
PYPROJECT = ROOT / "pyproject.toml"
ISSUE_FIXTURES = ROOT / "tests" / "model" / "fixtures" / "issues"
TESTS = ROOT / "tests"

ISSUE_ROW = re.compile(r"^\| ([EW]\d{3}) \| (schema|meaning) \|", re.MULTILINE)
MARK_USE = re.compile(r"pytest\.mark\.([A-Za-z_][A-Za-z0-9_]*)")
# Markers pytest itself defines; they are never registered in pyproject.toml.
BUILTIN_MARKERS = frozenset(
    {"parametrize", "skip", "skipif", "xfail", "usefixtures", "filterwarnings"}
)


# CLAUDE.md is a map of the build guide, not a copy of it (retrospective P8, #99): it stays
# short, and every path it names exists. Status is in docs/STATUS.md.
MAX_CLAUDE_MD_LINES = 120
CODE_SPAN = re.compile(r"`([^`\s]+)`")
FILE_SUFFIXES = (".md", ".py", ".sh", ".json", ".toml", ".yml")
STATUS = ROOT / "docs" / "STATUS.md"
SKILLS = ROOT / ".claude" / "skills"
SKILL_LINE = re.compile(r"^- `([a-z-]+)`: ", re.MULTILINE)
MILESTONE_ROW = re.compile(r"^\| (M\d+[a-z]?) ", re.MULTILINE)


def named_paths(text: str) -> list[str]:
    """The repository paths in ``text``'s code spans: a span with a ``/`` before its end, or
    a file name with a known suffix. Placeholders (``<name>``), API routes (``/v1``), dotted
    Python names and the local ``.venv`` are not paths."""
    paths = []
    for span in CODE_SPAN.findall(text):
        if "<" in span or span.startswith(("/", ".venv")):
            continue
        if "/" in span.rstrip("/") or span.endswith(FILE_SUFFIXES):
            paths.append(span)
    return paths


def test_claude_md_is_a_short_map() -> None:
    lines = CLAUDE_MD.read_text(encoding="utf-8").splitlines()
    assert len(lines) < MAX_CLAUDE_MD_LINES, f"CLAUDE.md has {len(lines)} lines"


def test_every_path_claude_md_names_exists() -> None:
    paths = named_paths(CLAUDE_MD.read_text(encoding="utf-8"))
    assert "docs/specs/build-guide.md" in paths and "docs/STATUS.md" in paths
    missing = [path for path in paths if not (ROOT / path).exists()]
    assert not missing, f"CLAUDE.md names paths that do not exist: {missing}"


def test_the_path_finder_skips_what_is_not_a_path() -> None:
    text = (
        "`docs/x.md` `AGENTS.md` `model/` `ithax.files` `docs/<n>.md` `.venv/bin/python` "
        "`/v1` `a b`"
    )
    assert named_paths(text) == ["docs/x.md", "AGENTS.md"]


def test_every_skill_is_listed_and_named_as_its_folder() -> None:
    listed = set(SKILL_LINE.findall(CLAUDE_MD.read_text(encoding="utf-8")))
    folders = {path.name for path in SKILLS.iterdir() if path.is_dir()}
    assert listed == folders
    for name in folders:
        text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
        front = text.split("---\n")[1]
        assert f"name: {name}\n" in front
        assert "\ndescription: " in f"\n{front}"


def test_status_rows_are_milestones_of_the_guide() -> None:
    guide = set(MILESTONE_ROW.findall(BUILD_GUIDE.read_text(encoding="utf-8")))
    status = MILESTONE_ROW.findall(STATUS.read_text(encoding="utf-8"))
    assert status, "docs/STATUS.md has no milestone rows"
    assert set(status) <= guide


def spec_1_issue_codes() -> list[tuple[str, str]]:
    return ISSUE_ROW.findall(SPEC_1.read_text(encoding="utf-8"))


def test_spec_1_lists_validation_issue_codes() -> None:
    assert spec_1_issue_codes(), "spec 1 issue table has no schema or meaning rows"


# Every schema and meaning code has its fixture from M1 on (spec 1 acceptance table; guide M1
# "Done when"). The map of codes whose fixture was still pending (AKS-87 to AKS-90) was
# emptied by AKS-91 and then removed, so a code added to spec 1 later must arrive with its
# fixture. Design: docs/DECISIONS.md, 2026-11-06 · M1, "Warnings W200, W201 and W202 and
# the complete fixture set (AKS-91)".
@pytest.mark.parametrize(("code", "issue_pass"), spec_1_issue_codes())
def test_every_validation_issue_code_has_a_fixture(code: str, issue_pass: str) -> None:
    assert ISSUE_FIXTURES.is_dir(), f"{ISSUE_FIXTURES} is missing; it exists from M1 on"
    matches = list(ISSUE_FIXTURES.glob(f"{code}_*.json"))
    assert matches, f"no fixture for {code} ({issue_pass} pass) under {ISSUE_FIXTURES}"


def test_spec_1_lists_the_46_schema_and_meaning_codes() -> None:
    """AKS-91 acceptance: the fixture check covers all 29 schema and meaning codes of M1;
    AKS-108 adds E175 (a coefficient that names no variable), so there are 30; AKS-123 adds
    E176 to E178 (sets and tables of an indexed optimization model), so there are 33; #84
    adds W203 (a failure on a server of capacity above 1) and #80 E179 (a plan with nothing
    to decide), so there are 35; #95 adds W204 (a process model with no blocks), so there are
    36; #256 adds E198 (overlapping shifts), so there are 37; #348 adds E520 (an expression node
    of no known form), so there are 38; #259 adds E197 (a whole number a float
    cannot hold exactly), so there are 39; #352 adds W500 (a source whose rates are
    all zero), so there are 40; #349 adds E521 (a trade-off that cannot be run), so there
    are 41; #350 adds E522 (a search's objectives given wrongly), so there are 42; #355
    adds E500, E501 (a store's order_up_to beside a fixed quantity, or not above its
    reorder point), and E502 (a reachable stock beyond the floats), so there are 45; #358
    adds W501 (an attribute no source gives), so there are 46."""
    assert len(spec_1_issue_codes()) == 46
    assert ("E175", "meaning") in spec_1_issue_codes()


def registered_markers() -> set[str]:
    with PYPROJECT.open("rb") as handle:
        config = tomllib.load(handle)
    entries: list[str] = config["tool"]["pytest"]["ini_options"]["markers"]
    return {entry.split(":", 1)[0].strip() for entry in entries}


def used_markers() -> set[str]:
    names: set[str] = set()
    for path in TESTS.rglob("*.py"):
        names.update(MARK_USE.findall(path.read_text(encoding="utf-8")))
    return names - BUILTIN_MARKERS


def test_every_marker_used_in_tests_is_registered() -> None:
    unregistered = used_markers() - registered_markers()
    assert not unregistered, f"markers used but not registered in pyproject.toml: {unregistered}"


# Every milestone entry of docs/DECISIONS.md records its dependencies (guide "Session
# procedure"). A merge that resolves a conflict there has lost that closing line three times
# (PR #189), and the diff against main showed no deletion each time, since git pairs the lost
# line with the same line closing the next entry. So each entry is checked on its own.
# Entries before 2026-11-13, when the records moved to GitHub, and the owner-decision records,
# which add no dependency, are not milestone entries of this form.
DECISIONS = ROOT / "docs" / "DECISIONS.md"
FIRST_CHECKED = "2026-11-13"
MILESTONE_ENTRY = re.compile(r"^## (\d{4}-\d{2}-\d{2}) · M\d+ · ", re.MULTILINE)
DEPENDENCIES = "\n- **Dependencies added:**"


def entries_without_dependencies(text: str) -> list[str]:
    """The headings of milestone entries from ``FIRST_CHECKED`` on with no dependencies line."""
    parts = re.split(r"(?m)^(## .*)$", text)
    missing = []
    for heading, body in zip(parts[1::2], parts[2::2], strict=True):
        dated = MILESTONE_ENTRY.match(heading)
        if dated and dated.group(1) >= FIRST_CHECKED and DEPENDENCIES not in "\n" + body:
            missing.append(heading)
    return missing


def test_every_milestone_decision_records_its_dependencies() -> None:
    text = DECISIONS.read_text(encoding="utf-8")
    assert MILESTONE_ENTRY.search(text)
    assert entries_without_dependencies(text) == []


def test_the_dependencies_check_finds_an_entry_that_lost_its_line() -> None:
    text = (
        "## 2026-11-12 · M11 · Before the check\n\n- **Decision:** a.\n\n"
        "## 2026-11-15 · M15 · Lost\n\n- **Decision:** b.\n- **Spec sections updated:** none.\n\n"
        "## 2026-11-15 · Owner decisions\n\n- **Decision:** c.\n\n"
        "## 2026-11-15 · M14 · Kept\n\n- **Decision:** d.\n- **Dependencies added:** none.\n"
    )
    assert entries_without_dependencies(text) == ["## 2026-11-15 · M15 · Lost"]


# The summary headings and the PR body carry "Not verified" (retrospective P25; #251, #252):
# the guide's "Session summary" names the headings, and CLAUDE.md, the close-milestone skill
# and the PR template follow it.
SUMMARY_HEADINGS = (
    "Built",
    "Checks passing",
    "Not verified",
    "Decisions logged",
    "Awaiting owner",
    "Readings",
    "Left",
)
PR_TEMPLATE = ROOT / ".github" / "pull_request_template.md"
CLOSE_MILESTONE = SKILLS / "close-milestone" / "SKILL.md"


def test_the_guide_names_the_summary_headings_in_order() -> None:
    """The guide's "Session summary" lists the headings, "Not verified" among them."""
    text = BUILD_GUIDE.read_text(encoding="utf-8")
    assert "with the headings " + ", ".join(SUMMARY_HEADINGS) + "." in text


def test_claude_md_names_the_summary_headings_in_order() -> None:
    """CLAUDE.md's rule 10 lists the same headings, in the same order."""
    text = " ".join(CLAUDE_MD.read_text(encoding="utf-8").split())
    assert ": " + ", ".join(SUMMARY_HEADINGS) + ")" in text


def test_the_close_milestone_skill_writes_the_summary_headings_in_order() -> None:
    """The skill's summary step has one bullet per heading, in the guide's order."""
    text = CLOSE_MILESTONE.read_text(encoding="utf-8")
    bullets = re.findall(r"^   - ([A-Z][a-z]+(?: [a-z]+)?)[.:]", text, re.MULTILINE)
    assert tuple(b for b in bullets if b in SUMMARY_HEADINGS) == SUMMARY_HEADINGS


def test_the_pr_template_has_a_not_verified_line() -> None:
    """Every PR body says what was not run or not checked (P25)."""
    lines = PR_TEMPLATE.read_text(encoding="utf-8").splitlines()
    assert any(line.startswith("Not verified: ") for line in lines)


# Spec 1 "Versioning" names the reader's format version in a few fixed phrases; a merge of
# main across a format bump left a second, stale copy of the paragraph (review of #380). Every
# such phrase names migration.FORMAT_VERSION, and the paragraph appears once.
READER_PHRASES = (
    re.compile(r"[Tt]his reader is version (\d+\.\d+)"),
    re.compile(r"so it opens 0\.0 to (\d+\.\d+)"),
    re.compile(r"new project\) gets the reader's version, (\d+\.\d+)"),
)


def reader_versions(text: str) -> list[tuple[str, str]]:
    """Each (phrase, version) a reader-version phrase in ``text`` names."""
    return [
        (match.group(0), match.group(1))
        for phrase in READER_PHRASES
        for match in phrase.finditer(text)
    ]


def test_spec_1_names_the_reader_version_once_and_as_built() -> None:
    found = reader_versions(SPEC_1.read_text(encoding="utf-8"))
    assert len(found) == len(READER_PHRASES), found
    assert [phrase for phrase, version in found if version != FORMAT_VERSION] == []


def test_the_reader_version_check_finds_a_stale_copy() -> None:
    text = (
        "This reader is version 0.9, so it opens 0.0 to 0.9 (a). "
        "This reader is version 0.6, so it opens 0.0 to 0.6 (b). "
        "A file written by the service (a new project) gets the reader's version, 0.6;"
    )
    assert [version for _, version in reader_versions(text)] == ["0.9", "0.6", "0.9", "0.6", "0.6"]


# A spec paragraph replaced in a PR must not stay beside its replacement (reviews of #380:
# a merge of main left the old "Versioning" paragraph and the old `search.objective`
# paragraph next to their new text). Within a section, no two paragraphs or list items open
# with the same text, and a paragraph's bold lead-in (`**Topic**` starting the line, not a
# list item, whose lead-ins repeat by design, such as each benchmark's "Rows.") appears once.
SPECS = ROOT / "docs" / "specs"
OPENING = 80
LEAD_IN = re.compile(r"\*\*([^*]+)\*\*")
LIST_ITEM = re.compile(r"\s*(?:- |\d+\. )")


def repeated_openings(text: str) -> list[str]:
    """The paragraphs and list items of ``text`` that open, within their section, as an
    earlier one does, and the paragraph lead-ins a section repeats."""
    found: list[str] = []
    openings: set[str] = set()
    lead_ins: set[str] = set()
    in_code = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        if in_code or line.startswith("```"):
            continue
        if line.startswith("#"):
            openings, lead_ins = set(), set()
            continue
        if not line.strip() or line.startswith(("|", ">")):
            continue
        item = LIST_ITEM.match(line)
        body = line[item.end() :] if item else line
        if len(body) >= OPENING:
            if body[:OPENING] in openings:
                found.append(body[:OPENING])
            openings.add(body[:OPENING])
        lead = None if item else LEAD_IN.match(line)
        if lead is not None:
            if lead.group(1) in lead_ins:
                found.append(lead.group(0))
            lead_ins.add(lead.group(1))
    return found


@pytest.mark.parametrize("spec", sorted(SPECS.glob("*.md")), ids=lambda path: path.name)
def test_no_spec_section_keeps_a_replaced_paragraph(spec: Path) -> None:
    assert repeated_openings(spec.read_text(encoding="utf-8")) == []


def test_the_replaced_paragraph_check_finds_both_kinds() -> None:
    opening = "`search.objective` (required) names an id in top-level `objectives` and so on, "
    old = opening + "the old text."
    new = opening + "the new text."
    text = "\n".join(
        [
            "## A",
            old,
            new,
            "**Topic.** One.",
            "**Topic.** Two.",
            "- **Rows.** a list item's lead-in may repeat.",
            "- **Rows.** a list item's lead-in may repeat, again.",
            "## B",
            old,
            "**Topic.** Another section.",
        ]
    )
    assert repeated_openings(text) == [new[:OPENING], "**Topic.**"]


# Every hint in spec 1 that sets a version names a well-formed MAJOR.MINOR (review of PR
# #388: a merge spliced a sentence into a hint, leaving `"0. Format 0.13 adds ….12"`).
_VERSION_HINT = 'set `format_version` to `"'
_WELL_FORMED = re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"`')


def malformed_version_hints(text: str) -> list[str]:
    """The text after each version hint of ``text`` that does not start with a version."""
    found: list[str] = []
    start = text.find(_VERSION_HINT)
    while start != -1:  # bound: each pass moves past one occurrence
        after = text[start + len(_VERSION_HINT) :]
        if _WELL_FORMED.match(after) is None:
            found.append(after[:60])
        start = text.find(_VERSION_HINT, start + 1)
    return found


def test_every_version_hint_of_spec_1_names_a_version() -> None:
    assert malformed_version_hints(SPEC_1.read_text(encoding="utf-8")) == []


def test_the_version_hint_check_finds_a_spliced_hint() -> None:
    good = 'with a hint to set `format_version` to `"0.12"` or use another type.'
    bad = 'set `format_version` to `"0. Format 0.13 adds a setting.12"` or use another type.'
    assert malformed_version_hints(good) == []
    assert malformed_version_hints(bad) == [bad[len(_VERSION_HINT) :][:60]]
