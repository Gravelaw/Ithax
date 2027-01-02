"""Sync checks between the Build guide, CLAUDE.md, docs/STATUS.md, spec 1 and the test tree."""

import re
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from ithax.model.migration import FORMAT_VERSION

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import reflow_specs  # noqa: E402
import spec_changes  # noqa: E402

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


def test_spec_1_lists_the_49_schema_and_meaning_codes() -> None:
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
    adds W501 (an attribute no source gives), so there are 46; #803 adds W206 (a capacity and its
    shifts that do not match) and #787 W520 (numbers too far apart for a solver), so there
    are 48; #806 adds W207 (an agent step long for its rates), so there are 49;
    #809 adds W208 (a stop that never comes), so there are 50; #887 adds W209 (a scenario
    that changes a parameter no block uses), so there are 51; #627 adds E550 to E553 and W550
    (a routing model that cannot be planned), so there are 56; #810 adds W213 (a pool that can
    lock the model), so there are 57; #823 adds W214 (a run of no whole days), so there are 58;
    #853 adds W521 (a formula that reads one member for all), so there are 59;
    #1158 adds E525 (a planning word without the bound it needs), so there are 60;
    #924 adds W215 (units kept for good) and W216 (more units than a pool has), so there are 62."""
    assert len(spec_1_issue_codes()) == 62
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
    earlier one does, and the paragraph lead-ins a section repeats. ``text`` holds one
    paragraph per line, as ``reflow_specs.join`` writes it."""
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


def test_the_change_notes_of_the_specs_are_in_order() -> None:
    """A note is a file of its own, never a line in the spec's list, where each conflicts (#902)."""
    assert spec_changes.problems(SPECS) == []


def test_a_spec_gives_its_version_once() -> None:
    """The closing PR's script raises the line under the title, and no other (#902)."""
    for spec in spec_changes.specs(SPECS).values():
        head = spec.read_text(encoding="utf-8").split("\n## ", 1)[0]
        assert len(re.findall(r"\bVersion \d", head)) <= 1, spec.name


@pytest.mark.parametrize("spec", sorted(SPECS.glob("*.md")), ids=lambda path: path.name)
def test_no_spec_section_keeps_a_replaced_paragraph(spec: Path) -> None:
    assert repeated_openings(reflow_specs.join(spec.read_text(encoding="utf-8"))) == []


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


# Specs 1 to 4 go from one paragraph per line to one sentence per line, each in its own PR
# (#578), so each is wholly in one of the two forms. Once a spec has the second, a new
# paragraph written on one line fails here.
@pytest.mark.parametrize("spec", sorted(SPECS.glob("[1-4]-*.md")), ids=lambda path: path.name)
def test_specs_1_to_4_keep_one_form(spec: Path) -> None:
    text = spec.read_text(encoding="utf-8")
    joined, reflowed = reflow_specs.join(text), reflow_specs.reflow(text)
    assert reflow_specs.join(reflowed) == joined
    command = f"python scripts/reflow_specs.py {spec.relative_to(ROOT)}"
    assert text in (joined, reflowed), f"run `{command}`"


@pytest.mark.parametrize(
    "expected",
    [
        ["One.", "Two!", "Three?", "Four"],
        ["Is it e.g. This, i.e. That vs. Other?", "See No. 3.", "No.", "It is not."],
        ["Version 0.4 ends at 1.5.", "pint reads 2."],
        ["A `x. Y` b.", "(Two. Inside.)", "After [a. B](c.md) d."],
        ['It says "No runs. Start one." and stops.', '"Done."', "Next."],
        ["**Rows.** One.", "**Two.**", "Three."],
        ["Counts to 1. 2.", "Then 3. - no. # none.", "#306 keeps."],
        ["nothing ... A new one."],
    ],
)
def test_a_sentence_ends_where_a_reader_sees_it_end(expected: list[str]) -> None:
    assert reflow_specs.sentences(" ".join(expected)) == expected


JOINED = """\
# A title. Not split.

One. Two.

> - Item. More.
>   1. Inner. More.

- Item. More.

  Its second paragraph. More.
- **Rows.** First. Second.

| a. B | c. D |
| --- | --- |

```text
Code. Kept.
as it is.
```
"""
REFLOWED = """\
# A title. Not split.

One.
Two.

> - Item.
>   More.
>   1. Inner.
>      More.

- Item.
  More.

  Its second paragraph.
  More.
- **Rows.** First.
  Second.

| a. B | c. D |
| --- | --- |

```text
Code. Kept.
as it is.
```
"""


def test_the_reflow_and_the_join_undo_each_other() -> None:
    assert reflow_specs.reflow(JOINED) == REFLOWED
    assert reflow_specs.reflow(REFLOWED) == REFLOWED
    assert reflow_specs.join(REFLOWED) == JOINED
    assert reflow_specs.join(JOINED) == JOINED


# A replaced statement left beside its replacement, in two more forms (#578; the plan review of
# 2026-12-17, F6). Both read what a spec says now, not its change log, and a whole paragraph,
# since two sentences that contradict each other stand on two lines once a spec is reflowed.
def paragraphs(text: str) -> list[str]:
    """Each paragraph, list item and table row of ``text`` on one line, without the change log."""
    return reflow_specs.join(text.split("\n## Changes in this version", 1)[0]).splitlines()


# Both checks match a few exact forms and pass everything else: a contradiction they miss is
# better than a correct sentence they refuse. Here a clause is one of these and nothing more:
# "`x` is built at M22 (#433)", "`x` is still refused with E172", and spec 1's "A file naming
# `x` still loads; starting it is refused ... until that target is built".
SUBJECT = r"(?:The )?(`[^`]+`(?:(?:,|,? and|,? or) `[^`]+`)*)(?: targets?)?"
BUILT = re.compile(rf"{SUBJECT} (?:is|are) built at M\d+(?: \(#\d+\))?(?:[.:].*)?")
REFUSED = re.compile(
    rf"(?:{SUBJECT}|starting it) (?:is|are) (?:still )?refused(?: with E\d+)?"
    r"(?: and no run is created(?: \([^()]*\))?)?(?: until (?:it|that target) is built)?\.?"
)
FILE_NAMING = re.compile(rf"A file naming {SUBJECT} still loads")
CONDITION = re.compile(r"\b(?:when|unless|if|while|where|without|with no)\b", re.IGNORECASE)


def built_and_refused(text: str) -> list[str]:
    """Each name in a code span that one paragraph of ``text`` says is built at a milestone and,
    in a sentence without a condition, that it is refused."""
    found: list[str] = []
    for paragraph in paragraphs(text):
        built: set[str] = set()
        refused: set[str] = set()
        for sentence in reflow_specs.sentences(LIST_ITEM.sub("", paragraph, count=1)):
            named = ""
            for clause in sentence.split("; "):
                if match := BUILT.fullmatch(clause):
                    built.update(CODE_SPAN.findall(match[1]))
                match = REFUSED.fullmatch(clause)
                if match and not CONDITION.search(sentence):
                    refused.update(CODE_SPAN.findall(match[1] or named))
                match = FILE_NAMING.fullmatch(clause)
                named = match[1] if match else ""
        found.extend(f"{name}: {paragraph[:OPENING]}" for name in sorted(built & refused))
    return found


@pytest.mark.parametrize("spec", sorted(SPECS.glob("*.md")), ids=lambda path: path.name)
def test_no_spec_calls_one_target_both_built_and_refused(spec: Path) -> None:
    assert built_and_refused(spec.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("form", [reflow_specs.join, reflow_specs.reflow])
def test_the_built_and_refused_check_finds_the_contradiction(form: Callable[[str], str]) -> None:
    # Spec 1 "Run targets" as the plan review of 2026-12-17 found it, shortened.
    wrong = (
        "At M3 only `local` can run. A file naming `remote` or `cluster` still loads; starting "
        "it is refused with E172 and no run is created (spec 3: `POST .../runs` returns 422) "
        "until that target is built. The `remote` target is built at M22 (#433): see below; "
        "`cluster` is still refused with E172.\n"
    )
    assert built_and_refused(form(wrong)) == [f"remote: {wrong[:OPENING]}"]
    short = "- `remote` is refused. The `local` and `remote` targets are built at M22.\n"
    assert built_and_refused(form(short)) == [f"remote: {short.strip()[:OPENING]}"]
    apart = "`remote` is built at M22.\n\nElsewhere:\n\n`remote` is refused.\n"
    assert built_and_refused(form(apart + "\n## Changes in this version\n\n" + wrong)) == []


@pytest.mark.parametrize(
    "right",
    [
        "`cluster` is refused with E172 until it is built at M31.",
        "`cluster` is refused with E172 until it is built at M31. A file naming `cluster` still "
        "loads; starting it is refused and no run is created.",
        "`search` is built at M5. A `search` in an experiment that lists scenarios is refused "
        "(E171).",
        "`search` is built at M5. `search` is refused in an experiment that lists scenarios.",
        "`search` is built at M5. An experiment whose `search` names no variable is refused.",
        "The `remote` target is built at M22 (#433), and is refused with E172 when no host is set.",
        "`remote` is built at M22. When no host is set, the check fails; `remote` is refused.",
        "`remote` is built at M22. Before M22, `remote` is refused.",
        "`remote` is built at M22; `cluster` is refused until it is built.",
    ],
)
@pytest.mark.parametrize("form", [reflow_specs.join, reflow_specs.reflow])
def test_the_built_and_refused_check_passes_correct_text(
    form: Callable[[str], str], right: str
) -> None:
    assert built_and_refused(form(right + "\n")) == []


# "Proposed (#n)", "Proposed, decided when M26 starts (#n" or ": #n", and "**Proposed** for its
# home (#n", each where a label or "is" stands before it, and "(#n, proposed)". The issue is the
# first one named. Any other "proposed" near an issue is not read.
PROPOSED = re.compile(
    r"(?:^\s*(?:- )?|[.:] |\(|\| |\*\*|\b(?:is|are) )"
    r"(Proposed(?:(?:\*\*)? \(|, decided when M\d+ starts(?: \(|: )|\*\* for [^.,;:|#()]* \()"
    r"(#\d+))|(\((#\d+), proposed\))"
)
RECORDS = ROOT / "docs" / "decisions"
# Specs whose "Proposed" is a section's state, not an open question: with its decision made, a
# section stays Proposed until its Phase 3 milestone starts (guide "Known gaps"; #121).
PROPOSED_IS_A_STATE = frozenset({"6-physics-platform.md", "7-physics-catalogue.md"})


def decided_issues() -> set[str]:
    """The issues with a decision record: those a record's "Status" section names."""
    found: set[str] = set()
    for record in RECORDS.glob("2*.md"):
        text = record.read_text(encoding="utf-8")
        found.update(re.findall(r"#\d+", text.split("## Status", 1)[1].split("\n## ", 1)[0]))
    return found


def proposed_though_decided(text: str, decided: set[str]) -> list[str]:
    """Each phrase of ``text`` that calls an issue of ``decided`` proposed."""
    return [
        match[1] or match[3]
        for paragraph in paragraphs(text)
        for match in PROPOSED.finditer(paragraph)
        if (match[2] or match[4]) in decided
    ]


@pytest.mark.parametrize(
    "name", sorted({path.name for path in SPECS.glob("[0-9]-*.md")} - PROPOSED_IS_A_STATE)
)
def test_no_spec_calls_a_decided_issue_proposed(name: str) -> None:
    spec = SPECS / name
    assert proposed_though_decided(spec.read_text(encoding="utf-8"), decided_issues()) == []


@pytest.mark.parametrize("form", [reflow_specs.join, reflow_specs.reflow])
def test_the_proposed_check_finds_each_form(form: Callable[[str], str]) -> None:
    # The second line on is spec 5 as the plan review of 2026-12-17 found it, shortened; the
    # last form is how spec 1 called the limit of #702 proposed.
    text = (
        "Proposed (#7). Proposed (#8).\n\n"
        "Their home in a project is Proposed (#7, item 6):\n\n"
        "M24. **Proposed** for the calculators' home and entry point (#7, item 6: where).\n\n"
        "- **Proposed, decided when M26 starts (#7, item 6):** where a study lives.\n"
        "- **Portable and safe** (Proposed, decided when M26 starts: #7, item 6). Saved.\n\n"
        "All are bounded together (#7, proposed): their paths.\n"
        "\n## Changes in this version\n\n- Proposed (#7).\n"
    )
    assert proposed_though_decided(form(text), {"#7"}) == [
        "Proposed (#7",
        "Proposed (#7",
        "Proposed** for the calculators' home and entry point (#7",
        "Proposed, decided when M26 starts (#7",
        "Proposed, decided when M26 starts: #7",
        "(#7, proposed)",
    ]


@pytest.mark.parametrize(
    "right",
    [
        "An E100 for the first 100 (proposed), and the others are counted as #7 says.",
        "It tries again for 0.5 seconds (proposed) and stops at the limit of #7.",
        "The limit is no longer Proposed (#7).",
        "The limit was proposed (#7) and is now decided.",
        "Proposed (#8), which leaves the limit of #7 as it is.",
        "Proposed values stand beside the decided one (#7).",
        "It is proposed. See #7.",
    ],
)
@pytest.mark.parametrize("form", [reflow_specs.join, reflow_specs.reflow])
def test_the_proposed_check_passes_correct_text(form: Callable[[str], str], right: str) -> None:
    assert proposed_though_decided(form(right + "\n"), {"#7"}) == []


def test_the_decided_issues_are_read_from_the_records() -> None:
    assert {"#313", "#702"} <= decided_issues()
