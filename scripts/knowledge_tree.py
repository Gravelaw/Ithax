"""Write docs/TREE.md: the project as a tree, so agents trace work without the GitHub API.

Project > phase > milestone > kind of work (fixes, features, chores, research, decisions) >
issues, then the backlog (open issues with no milestone) by the same kinds. Each issue shows
its state, so a closed branch can be followed back; closed issues with no milestone are left
out. A fix sub-milestone is a GitHub milestone
titled ``M<n>f ...``; it sits under its phase like any other milestone.

    python scripts/knowledge_tree.py            write docs/TREE.md from GitHub (needs gh)
    python scripts/knowledge_tree.py --stdout   print it instead

Owner request of 2026-12-21 (docs/decisions/2026-12-21-summaries-on-github.md).
"""

import json
import re
import subprocess
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TREE = ROOT / "docs" / "TREE.md"
REPO = "Gravelaw/Ithax"
PHASES = (
    ("Phase 1: the first release", 0, 11),
    ("Phase 1a: hardening the first release", 12, 16),
    ("Phase 2: Spec 5 domains, the app's gaps and the beta", 17, 29),
    ("Planning workbench", 30, 34),
)
KINDS = (
    ("Fixes and bugs", ("type:bug",)),
    ("Features", ("type:feature", "type:epic")),
    ("Chores", ("type:chore",)),
    ("Research", ("type:research",)),
)
DONE_BEFORE_GITHUB = "Done before GitHub milestones: M0 to M20 and M22 (`docs/STATUS.md`)"
MILESTONE_NUMBER = re.compile(r"^M(\d+)")
ISSUE_LIMIT = 5000
OTHER = "Other milestones"

Issue = dict[str, Any]


def gh_json(*args: str) -> Any:  # noqa: ANN401 (gh's JSON, checked by the callers)
    """Run ``gh`` and parse its JSON output."""
    out = subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def fetch() -> tuple[list[dict[str, Any]], list[Issue]]:
    """All milestones and all issues of the repository."""
    url = f"repos/{REPO}/milestones?state=all&per_page=100"
    pages: list[list[dict[str, Any]]] = gh_json("api", "--paginate", "--slurp", url)
    milestones = [milestone for page in pages for milestone in page]
    fields = "number,title,state,labels,milestone"
    limit = str(ISSUE_LIMIT)
    issues: list[Issue] = gh_json(
        "issue", "list", "-R", REPO, "--state", "all", "--limit", limit, "--json", fields
    )
    if len(issues) >= ISSUE_LIMIT:
        raise SystemExit(f"{len(issues)} issues reach the limit {ISSUE_LIMIT}: raise ISSUE_LIMIT")
    return milestones, issues


def phase_of(title: str) -> str:
    """The phase a milestone belongs to, by its number; the beta checkpoint is Phase 2."""
    found = MILESTONE_NUMBER.match(title)
    if found is None:
        return PHASES[2][0] if title.startswith("Beta") else OTHER
    number = int(found.group(1))
    for name, low, high in PHASES:
        if low <= number <= high:
            return name
    return "Later phases"


def kind_of(issue: Issue) -> str:
    """The kind of work an issue is, from its labels and title."""
    if issue["title"].startswith("Owner decision"):
        return "Decisions and change requests"
    labels = {label["name"] for label in issue["labels"]}
    for name, wanted in KINDS:
        if labels & set(wanted):
            return name
    return "Other"


def issue_line(issue: Issue, indent: str) -> str:
    """One issue as a tree leaf: a check mark when closed."""
    mark = "x" if issue["state"] == "CLOSED" else " "
    return f"{indent}- [{mark}] #{issue['number']} {issue['title']}"


def kind_block(issues: list[Issue], indent: str) -> list[str]:
    """Issues grouped by kind, open first, each kind with its open and closed counts."""
    by_kind: dict[str, list[Issue]] = defaultdict(list)
    for issue in issues:
        by_kind[kind_of(issue)].append(issue)
    lines = []
    for kind in sorted(by_kind):
        group = sorted(by_kind[kind], key=lambda i: (i["state"] != "OPEN", i["number"]))
        open_count = sum(i["state"] == "OPEN" for i in group)
        lines.append(f"{indent}- {kind} ({open_count} open, {len(group) - open_count} closed)")
        lines.extend(issue_line(issue, indent + "  ") for issue in group)
    return lines


def milestone_block(milestone: dict[str, Any], issues: list[Issue]) -> list[str]:
    """One milestone: its state and issue counts (PRs not counted), then its issues by kind."""
    state = "closed" if milestone["state"] == "closed" else "open"
    open_count = sum(issue["state"] == "OPEN" for issue in issues)
    closed_count = len(issues) - open_count
    head = (
        f"  - **{milestone['title']}** ({state}; {open_count} open, {closed_count} closed issues)"
    )
    return [head, *kind_block(issues, "    ")]


def render(milestones: list[dict[str, Any]], issues: list[Issue], today: str) -> str:
    """The whole tree as Markdown."""
    by_milestone: dict[int, list[Issue]] = defaultdict(list)
    backlog = []
    for issue in issues:
        if issue["milestone"]:
            by_milestone[issue["milestone"]["number"]].append(issue)
        elif issue["state"] == "OPEN":
            backlog.append(issue)
    by_phase: dict[str, list[str]] = defaultdict(list)
    for milestone in sorted(milestones, key=lambda m: m["number"]):
        block = milestone_block(milestone, by_milestone[milestone["number"]])
        by_phase[phase_of(milestone["title"])].extend(block)
    lines = [
        "# Ithax project tree",
        "",
        f"Generated on {today} by `python scripts/knowledge_tree.py` from GitHub ({REPO});",
        "do not edit by hand. Status detail: `docs/STATUS.md`; order: `docs/specs/build-guide.md`.",
        "",
        "- **Ithax**",
        f"  - {DONE_BEFORE_GITHUB}",
    ]
    for name, _, _ in (*PHASES, ("Later phases", 0, 0), (OTHER, 0, 0)):
        if name in by_phase:
            lines.append(f"  - **{name}**")
            lines.extend("  " + line for line in by_phase[name])
    lines.append(f"  - **Backlog** ({len(backlog)} open issues with no milestone)")
    lines.extend(kind_block(backlog, "    "))
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    """Write or print the tree."""
    milestones, issues = fetch()
    text = render(milestones, issues, datetime.now(UTC).date().isoformat())
    if "--stdout" in argv:
        sys.stdout.write(text)
    else:
        TREE.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {TREE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
