"""``scripts/spec_changes.py`` checks the specs' change notes and folds them in (#902)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import spec_changes  # noqa: E402

SPEC = """# Spec 1: A

> Version 1.9 · version 0.2 is the draft.

Text.

## Changes in this version

2026-12-01, version 1.9, M1 closed (#1):

- 2026-11-30, an old line.
"""
GUIDE = """# Guide

Version 2.4, 2026-12-01. The version is raised once.

## Changes in this version

- 2026-11-30, version 2.4: an old line.
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "domains").mkdir()
    (tmp_path / "1-a.md").write_text(SPEC, encoding="utf-8")
    (tmp_path / "guide.md").write_text(GUIDE, encoding="utf-8")
    (tmp_path / "domains" / "routing.md").write_text(SPEC, encoding="utf-8")
    return tmp_path


def note(folder: Path, name: str, text: str) -> Path:
    path = folder / "changes" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_close_folds_each_note_in_under_a_new_version(folder: Path) -> None:
    files = [
        note(
            folder, "1-a/7.md", "- 2026-12-02, seven.\n  It goes on.\n- 2026-12-05, seven again.\n"
        ),
        note(folder, "1-a/12-second.md", "- 2026-12-03, twelve.\n"),
        note(folder, "guide/7.md", "- 2026-12-02, the guide.\n"),
    ]
    changed = spec_changes.fold(folder, "M2 closed (#9)", "2026-12-06")
    assert changed == ["1-a", "guide"]
    assert not any(path.exists() for path in files)
    assert (folder / "1-a.md").read_text(encoding="utf-8") == SPEC.replace(
        "> Version 1.9", "> Version 1.10"
    ).replace(
        "version\n\n2026-12-01",
        "version\n\n2026-12-06, version 1.10, M2 closed (#9):\n\n- 2026-12-05, seven again.\n"
        "- 2026-12-03, twelve.\n- 2026-12-02, seven.\n  It goes on.\n\n2026-12-01",
    )
    assert (folder / "guide.md").read_text(encoding="utf-8") == GUIDE.replace(
        "Version 2.4, 2026-12-01.", "Version 2.5, 2026-12-06."
    ).replace(
        "version\n\n- 2026",
        "version\n\n2026-12-06, version 2.5, M2 closed (#9):\n\n- 2026-12-02, the guide.\n\n"
        "Earlier:\n\n- 2026",
    )
    assert (folder / "domains" / "routing.md").read_text(encoding="utf-8") == SPEC
    assert spec_changes.fold(folder, "M3 closed (#10)", "2026-12-07") == []


def test_a_spec_with_no_version_gets_a_dated_heading() -> None:
    text = "# A\n\n## Changes in this version\n\n- 2026-11-30: old.\n"
    new = spec_changes.folded(text, "- 2026-12-02: new.", "M2 closed (#9)", "2026-12-06")
    assert "\n\n2026-12-06, M2 closed (#9):\n\n- 2026-12-02: new.\n\nEarlier:\n\n- 2026" in new


@pytest.mark.parametrize("line", ["Unreleased:", "### Unreleased", "**unreleased**"])
def test_a_spec_that_lists_its_own_changes_is_refused(folder: Path, line: str) -> None:
    text = SPEC.replace("version\n\n2026", f"version\n\n{line}\n\n- 2026-12-02, new.\n\n2026")
    (folder / "1-a.md").write_text(text, encoding="utf-8")
    assert spec_changes.problems(folder) == ["1-a.md: write the change in changes/1-a/<issue>.md"]
    with pytest.raises(SystemExit, match="1-a"):
        spec_changes.fold(folder, "M2 closed (#9)", "2026-12-06")


@pytest.mark.parametrize(
    ("name", "text", "problem"),
    [
        ("1-b/7.md", "- 2026-12-02, new.\n", "no spec has this name"),
        ("7.md", "- 2026-12-02, new.\n", "no spec has this name"),
        ("1-a/new.md", "- 2026-12-02, new.\n", "name the file"),
        ("1-a/7.md", "", "each line starts"),
        ("1-a/7.md", "new.\n", "each line starts"),
        ("1-a/7.md", "- 2026-12-02, new.\n\n- 2026-12-02, new.\n", "each line starts"),
    ],
)
def test_a_note_out_of_place_or_form_is_refused(
    folder: Path, name: str, text: str, problem: str
) -> None:
    note(folder, name, text)
    (found,) = spec_changes.problems(folder)
    assert found.startswith(f"changes/{name}: ") and problem in found
