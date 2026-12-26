"""The change notes of the specs, one file each until a milestone's closing PR folds them in.

A pull request that changes a spec writes its dated lines in
``docs/specs/changes/<spec>/<issue>.md`` (``<issue>-<slug>.md`` for an issue with several pull
requests), where ``<spec>`` is the spec's file name without ``.md``. Two pull requests then
never write the same line, which half of the conflicted merges of December 2026 did (#902).

Usage: ``python scripts/spec_changes.py "M35 closed (#901)"``, in the closing PR only. For each
spec with notes it raises the version once, puts the notes under a heading with that version at
the head of "Changes in this version", and removes their files. Without an argument it prints
what is wrong with the notes, as ``tests/test_docs.py`` does.
"""

import argparse
import re
from datetime import UTC, datetime
from pathlib import Path

import reflow_specs

ROOT = Path(__file__).resolve().parents[1]
NOTES = Path("changes")
HEADING = "## Changes in this version\n\n"
#: A line in a spec's own list that gives no version yet: what the note files replaced.
UNRELEASED = re.compile(r"\W*unreleased\W*", re.IGNORECASE)
FILE_NAME = re.compile(r"[1-9][0-9]*(?:-[a-z0-9]+)*\.md")
NOTE = re.compile(r"- (\d{4}-\d{2}-\d{2})\b")
#: Only the line under a spec's title gives its version; the guide's line has its date too.
VERSION = re.compile(r"^((?:> )?Version )(\d+)\.(\d+)(, \d{4}-\d{2}-\d{2})?", re.MULTILINE)


def specs(folder: Path) -> dict[str, Path]:
    """Every spec under ``folder`` (``docs/specs``) by its name in ``changes/``."""
    found = [*folder.glob("*.md"), *(folder / "domains").glob("*.md")]
    return {path.stem: path for path in sorted(found)}


def problems(folder: Path) -> list[str]:
    """What is wrong with the notes under ``folder``, and each spec that lists its own."""
    known = specs(folder)
    found = []
    for path in known.values():
        changes = path.read_text(encoding="utf-8").partition(HEADING)[2]
        if any(UNRELEASED.fullmatch(line) for line in changes.splitlines()):
            found.append(f"{path.name}: write the change in {NOTES}/{path.stem}/<issue>.md")
    for path in sorted((folder / NOTES).rglob("*")):
        name = path.relative_to(folder).as_posix()
        if path.is_dir():
            continue
        if path.parent.parent != folder / NOTES or path.parent.name not in known:
            found.append(f"{name}: no spec has this name")
        elif FILE_NAME.fullmatch(path.name) is None:
            found.append(f"{name}: name the file <issue>.md or <issue>-<slug>.md")
        elif not _is_notes(path.read_text(encoding="utf-8")):
            found.append(f"{name}: each line starts '- YYYY-MM-DD', or with spaces to go on")
    return found


def _is_notes(text: str) -> bool:
    lines = text.splitlines()
    return bool(lines and NOTE.match(lines[0])) and all(
        NOTE.match(line) or (line.startswith("  ") and line.strip()) for line in lines
    )


def _notes(files: list[Path]) -> str:
    """The notes of ``files``, the newest first."""
    notes: list[str] = []
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            if NOTE.match(line):
                notes.append(line)
            else:
                notes[-1] += "\n" + line
    return "\n".join(sorted(notes, key=lambda note: note[: len("- YYYY-MM-DD")], reverse=True))


def folded(text: str, notes: str, title: str, date: str) -> str:
    """A spec's ``text`` at its next version, with ``notes`` at the head of its changes."""
    before, heading, changes = text.partition(HEADING)
    if not heading:
        raise SystemExit("a spec with change notes has no 'Changes in this version'")
    version = VERSION.search(before)
    label = f"{date}, {title}:"
    if version is not None:
        number = f"{version[2]}.{int(version[3]) + 1}"
        dated = f", {date}" if version[4] else ""
        before = before[: version.start()] + version[1] + number + dated + before[version.end() :]
        label = f"{date}, version {number}, {title}:"
    # A list whose lines stood under no heading would read as part of the new version.
    earlier = "Earlier:\n\n" if changes.startswith("- ") else ""
    new = f"{before}{heading}{label}\n\n{notes}\n\n{earlier}{changes}"
    return reflow_specs.reflow(new) if text == reflow_specs.reflow(text) else new


def fold(folder: Path, title: str, date: str) -> list[str]:
    """Fold every note under ``folder`` into its spec; the names of the specs changed."""
    if found := problems(folder):
        raise SystemExit("\n".join(found))
    changed = []
    for name, spec in specs(folder).items():
        files = sorted((folder / NOTES / name).glob("*.md"))
        if not files:
            continue
        text = spec.read_text(encoding="utf-8")
        spec.write_text(folded(text, _notes(files), title, date), encoding="utf-8", newline="\n")
        for path in files:
            path.unlink()
        changed.append(name)
    return changed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0] if __doc__ else None)
    parser.add_argument("title", nargs="?", help='the close, as in "M35 closed (#901)"')
    title: str | None = parser.parse_args().title
    folder = ROOT / "docs" / "specs"
    if title is None:
        found = problems(folder)
        print("\n".join(found) or "The change notes are in order.")
        raise SystemExit(1 if found else 0)
    for name in fold(folder, title, datetime.now(UTC).date().isoformat()):
        print(f"{name}: version raised, notes folded in")


if __name__ == "__main__":
    main()
