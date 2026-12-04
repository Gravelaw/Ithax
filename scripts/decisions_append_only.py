"""Fail when a branch changes or removes a line of a decision record held at its merge base.

``docs/DECISIONS.md`` is the Phase 1 log, frozen from Phase 2 (retrospective P15; #244, #289):
until its freeze line reaches the base a pull request may only append to it, and once it has,
the file may not change at all. Lines were lost from it in two merges, #189 and #213, both
times from a conflict resolved by hand, so CI checks it. Each record under
``docs/decisions/`` (one file per decision, ``YYYY-MM-DD-<slug>.md``) may likewise only be
appended to, and never removed; ``docs/decisions/README.md``, which describes the layout,
is not a record.

Usage: ``python scripts/decisions_append_only.py <base> [--repo <path>]``. ``<base>`` is the
branch or commit the change goes into (``origin/main`` for a pull request into main); the
check compares the working tree's files with the files at the merge base of ``HEAD`` and
``<base>``. Forty zeros, GitHub's "before" of a push that creates a branch, means no base.
"""

import argparse
import subprocess
import sys
from pathlib import Path

RECORD = "docs/DECISIONS.md"
RECORDS = "docs/decisions"
INDEX = "README.md"
NO_BASE = "0" * 40
#: The line that freezes ``RECORD``: once the base holds it, the file may not change.
FROZEN = "<!-- frozen: Phase 2 decisions are files under docs/decisions/ (#244) -->"


def problems(base: str, head: str) -> list[str]:
    """Where ``head`` does not start with ``base``, line by line; trailing newlines aside."""
    old = base.rstrip("\n").splitlines()
    new = head.rstrip("\n").splitlines()
    for number, line in enumerate(old, start=1):
        if number > len(new) or new[number - 1] != line:
            return [f"line {number} of the base was changed or removed: {line!r}"]
    return []


def frozen_problems(base: str, head: str) -> list[str]:
    """``problems``, and once ``base`` holds the freeze line, any line added after it."""
    found = problems(base, head)
    if found or FROZEN not in base.splitlines():
        return found
    kept = len(base.rstrip("\n").splitlines())
    added = head.rstrip("\n").splitlines()[kept:]
    if added:
        return [f"line {kept + 1} was added to the frozen file: {added[0]!r}"]
    return []


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def merge_base(repo: Path, base: str) -> str:
    found = git(repo, "merge-base", "HEAD", base)
    if found.returncode != 0:
        raise SystemExit(f"no merge base of HEAD and {base}: {found.stderr.strip()}")
    return found.stdout.strip()


def shown(repo: Path, commit: str, path: str) -> str | None:
    """``path`` at ``commit``, or None if it has none."""
    result = git(repo, "show", f"{commit}:{path}")
    return result.stdout if result.returncode == 0 else None


def base_text(repo: Path, base: str) -> str | None:
    """The record at the merge base of ``HEAD`` and ``base``, or None if it has none."""
    return shown(repo, merge_base(repo, base), RECORD)


def base_records(repo: Path, commit: str) -> list[str]:
    """The decision records under ``RECORDS`` at ``commit``, by path."""
    listed = git(repo, "ls-tree", "--name-only", f"{commit}:{RECORDS}")
    if listed.returncode != 0:
        return []
    names = sorted(n for n in listed.stdout.splitlines() if n.endswith(".md") and n != INDEX)
    return [f"{RECORDS}/{name}" for name in names]


def report(path: str, found: list[str], rule: str) -> None:
    for problem in found:
        line = problem.split()[1]
        print(f"::error file={path},line={line}::{problem}. {rule}", file=sys.stderr)


def check_log(repo: Path, commit: str) -> bool:
    """The Phase 1 log: append-only until frozen, then unchanged."""
    base = shown(repo, commit, RECORD)
    if base is None:
        print(f"{RECORD}: no {RECORD} at the base; nothing to compare")
        return True
    head = (repo / RECORD).read_text(encoding="utf-8")
    found = frozen_problems(base, head)
    rule = (
        f"{RECORD} is frozen: record a new decision as a file under {RECORDS}/."
        if FROZEN in base.splitlines()
        else f"{RECORD} is append-only: restore the base's lines and add the new entry after them."
    )
    report(RECORD, found, rule)
    if not found:
        print(f"{RECORD} only appends to the base ({len(base.splitlines())} lines kept)")
    return not found


def check_records(repo: Path, commit: str) -> bool:
    """Every record at the base is still there, and only appended to."""
    ok = True
    paths = base_records(repo, commit)
    for path in paths:
        base = shown(repo, commit, path) or ""
        current = repo / path
        if not current.is_file():
            print(
                f"::error file={path}::{path} was removed. Decision records are never "
                "removed: a later record supersedes it.",
                file=sys.stderr,
            )
            ok = False
            continue
        found = problems(base, current.read_text(encoding="utf-8"))
        report(path, found, "A decision record only grows: a later record supersedes it.")
        ok = ok and not found
    if ok:
        print(f"{RECORDS}: {len(paths)} records at the base kept")
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    if args.base == NO_BASE:
        print(f"{RECORD}: no base to compare with (a new branch)")
        return 0
    commit = merge_base(args.repo, args.base)
    log_ok = check_log(args.repo, commit)
    records_ok = check_records(args.repo, commit)
    return 0 if log_ok and records_ok else 1


if __name__ == "__main__":
    sys.exit(main())
