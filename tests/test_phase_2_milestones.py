"""The build guide's Phase 2 milestone rows name every row of the Phase 1 review's
"Later-phase parts of accepted readings" that goes to the "Phase 2 table", and every code of
"What Phase 2 holds" (review of pull request 214: two rows had no milestone, and a catch-all
hid the rest). The proposal the rows came from is archived
(``docs/archive/phase-2-milestones.md``, 2026-12-17); the guide's table is the only plan."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVIEW = ROOT / "docs" / "research" / "phase-1-review.md"
MILESTONES = ROOT / "docs" / "archive" / "phase-2-milestones.md"
GUIDE = ROOT / "docs" / "specs" / "build-guide.md"
# A row added by the replan of 2026-12-17 takes a letter (M21a, M23h); the "Beta" row is the
# checkpoint, not a milestone, and is not matched.
MILESTONE_ROW = re.compile(r"^\| M\d+[a-z]? \|", re.MULTILINE)


def section(text: str, heading: str) -> str:
    start = text.index(f"\n## {heading}\n")
    end = text.find("\n## ", start + 1)
    return text[start : end if end >= 0 else len(text)]


def phase_2_items() -> list[str]:
    """The session items of the rows whose "Goes to" starts with "Phase 2 table"."""
    rows = section(REVIEW.read_text("utf-8"), "Later-phase parts of accepted readings (E1)")
    items = []
    for line in rows.splitlines():
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) == 4 and cells[3].startswith("Phase 2 table"):
            items.append(cells[0].strip("()"))
    return items


def milestone_number(row: str) -> int:
    """The number of a milestone row's name: 21 for ``| M21a | ...``."""
    return int(row.split("|")[1].strip()[1:].rstrip("abcdefghijklmnopqrstuvwxyz"))


def milestone_rows() -> str:
    """The guide's Phase 2 rows, M17 on."""
    lines = GUIDE.read_text("utf-8").splitlines()
    rows = [line for line in lines if MILESTONE_ROW.match(line)]
    return "\n".join(row for row in rows if milestone_number(row) >= 17)


def test_every_phase_2_table_row_has_a_milestone() -> None:
    items = phase_2_items()
    assert len(items) > 20
    rows = milestone_rows()
    missing = [item for item in items if not re.search(rf"{re.escape(item)}(?!\d)", rows)]
    assert not missing, f"name these items in a Phase 2 milestone row: {missing}"


def test_the_parser_finds_the_two_rows_of_the_finding() -> None:
    assert {'M5 "Left"', "M6-28", "M9-105"} <= set(phase_2_items())


CODE = re.compile(r"\b(?:[A-F]\d+|P\d+|M\d+-\d+)\b")


def holds_codes() -> list[str]:
    """The decision, retrospective and session codes of "What Phase 2 holds"."""
    text = MILESTONES.read_text("utf-8")
    holds = section(text, "What Phase 2 holds").split("\nNot in Phase 2:", 1)[0]
    return sorted(set(CODE.findall(holds)))


def test_every_item_phase_2_holds_has_a_milestone() -> None:
    """Review of pull request 214, second finding: the retrospective's items were covered
    by "and the rest", and could be closed by listing them."""
    codes = holds_codes()
    assert {"P12", "P25", "D10", "M5-23"} <= set(codes)
    rows = milestone_rows()
    missing = [code for code in codes if not re.search(rf"\b{re.escape(code)}(?![\d-])", rows)]
    assert not missing, f"name these codes in a Phase 2 milestone row: {missing}"


def test_no_milestone_closes_by_listing_or_a_catch_all() -> None:
    rows = milestone_rows()
    for phrase in ("and the rest", "listed for the owner", "rows of"):
        assert phrase not in rows, f'a milestone row says "{phrase}"; name each item instead'


#: Phase 2's milestones in build order: M17 to M23 as approved on 2026-11-16 and 2026-11-18,
#: then the order the owner accepted on 2026-12-17
#: (``docs/decisions/2026-12-17-replan-milestone-order.md``), with M23i added on 2026-12-23
#: (``docs/decisions/2026-12-23-interface-feel.md``) and M23f, M24a, M26a, M23b, M26b and M26c
#: on 2026-12-25 (``docs/decisions/2026-12-25-expert-council.md``). M21c moved before M21b on
#: 2026-12-26 (``docs/decisions/2026-12-26-adversarial-council.md``), and M35 to
#: follow M21a the same day (``docs/decisions/2026-12-26-m35-before-the-beta.md``).
PHASE_2 = (
    "M17 M18 M19 M20 M21 M22 M23 M23h M23i M23f M23a M21a M35 M21c M21b "
    "M24 M24a M24b M26a M30 M23b M26b M26 M26c M31 M27 M28 M29"
).split()
#: What follows release 1.0, which M29 closes (owner decision, 2026-12-25,
#: ``docs/decisions/2026-12-25-what-release-1-0-holds.md``), lane by lane, with the domains
#: of ``docs/decisions/2026-12-25-every-domain-planned.md``.
AFTER_1_0 = (
    "M36 M37 M38 M34 M40 M33 M41 M39 M32 M43 M25a M44 M51 M25 M42 M45 M46 M47 M48 M49 M50"
).split()


def test_the_guide_holds_the_phase_2_milestones_in_build_order() -> None:
    """The owner approved the table on 2026-11-16 (D18), #240's default split spec 5's row
    on 2026-11-18, and the owner's replan of 2026-12-17 cut, split and reordered it. A row
    added, dropped or moved changes ``PHASE_2`` here, with a decision record."""
    names = [line.split("|")[1].strip() for line in milestone_rows().splitlines()]
    assert names == PHASE_2 + AFTER_1_0


#: The parent issue of each row the replan of 2026-12-17 cut or added, of M23i, of the rows the
#: expert council added on 2026-12-25 (M23f has none), and of the beta checkpoint
#: (``docs/decisions/2026-12-17-replan-tracking.md``). These rows carry no code of
#: "What Phase 2 holds", so nothing else here would notice one emptied or dropped.
PARENTS = {
    "M21": 551,
    "M23h": 552,
    "M23i": 716,
    "M23a": 538,
    "M21a": 553,
    "M21b": 554,
    "M21c": 555,
    "Beta": 556,
    "M25a": 557,
    "M23b": 850,
    "M24a": 851,
    "M26a": 852,
    "M26b": 855,
    "M26c": 857,
    "M35": 901,
    "M24b": 904,
    "M36": 905,
    "M37": 906,
    "M38": 907,
    "M39": 908,
    "M40": 909,
    "M41": 910,
    "M42": 911,
    "M43": 912,
    "M44": 913,
    "M45": 914,
    "M46": 915,
    "M47": 916,
    "M48": 917,
    "M49": 918,
    "M50": 919,
    "M51": 920,
}


def test_each_row_of_the_replan_names_its_parent_issue() -> None:
    """Review of pull request 621: the Beta row, or what M21a holds, could be deleted from
    the guide and every other test here still passed."""
    lines = GUIDE.read_text("utf-8").splitlines()
    rows = {line.split("|")[1].strip(): line for line in lines if line.startswith("| ")}
    wrong = [
        name
        for name, issue in PARENTS.items()
        if f"Parent issue: #{issue}." not in rows.get(name, "")
    ]
    assert not wrong, f"these rows of the guide must name their parent issue: {wrong}"


def test_the_archived_proposal_says_where_the_plan_is() -> None:
    assert "Archived on 2026-12-17" in MILESTONES.read_text("utf-8")


def test_a_lettered_row_is_read_by_its_number() -> None:
    assert milestone_number("| M21a | Run monitor | 3 | ... |") == 21
    assert milestone_number("| M9 | Interface | 3 | ... |") == 9
    assert MILESTONE_ROW.match("| M23h | Hardening | 1 | ... |")
    assert not MILESTONE_ROW.match("| Beta | Beta checkpoint | 0 | ... |")
