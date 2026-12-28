"""The last runs' findings, kept while nothing they are made from changes (#1107); through the
service, ``test_summary_findings.py``."""

import os
from pathlib import Path

import pytest

from ithax.service import recent_findings
from ithax.service.recent_findings import KEPT, Found, RecentFindings, mark_of


def test_a_file_that_changed_this_moment_or_is_gone_has_no_mark(tmp_path: Path) -> None:
    file = tmp_path / "summary.json"
    assert mark_of(file) is None
    file.write_text("{}", encoding="utf-8")
    now = file.stat().st_mtime
    os.utime(file, (now + 60, now + 60))
    assert mark_of(file) is None


class Asked:
    """A ``RecentFindings`` and the runs whose findings it had made."""

    def __init__(self) -> None:
        self.recent = RecentFindings()
        self.made: list[str] = []

    def of(self, file: Path, *made_from: int) -> None:
        def make() -> Found:
            self.made.append(file.name)
            return {}, []

        self.recent.of((file,), *made_from, make=make)


def written(folder: Path, name: str, size: int = 2) -> Path:
    file = folder / name
    file.write_bytes(b" " * size)
    return file


@pytest.fixture
def _settled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recent_findings, "TICK_NS", -1)  # the files are written this moment


def test_nothing_is_kept_of_a_file_that_changed_this_moment(tmp_path: Path) -> None:
    asked, file = Asked(), written(tmp_path, "a")
    asked.of(file)
    asked.of(file)
    assert asked.made == ["a", "a"]


@pytest.mark.usefixtures("_settled")
def test_only_the_last_runs_are_kept_and_one_answer_of_each(tmp_path: Path) -> None:
    asked = Asked()
    files = [written(tmp_path, str(at)) for at in range(KEPT + 1)]
    for file in files[:KEPT]:
        asked.of(file)
    asked.of(files[0], 1)  # made from something else: in place of its first answer
    asked.of(files[1])
    assert asked.made == ["0", "1", "2", "3", "0"]
    for at in (4, 1, 0, 2):  # the run asked for longest ago, 2, has gone
        asked.of(files[at], *([1] if at == 0 else []))
    assert asked.made == ["0", "1", "2", "3", "0", "4", "2"]


@pytest.mark.usefixtures("_settled")
def test_what_is_kept_has_a_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recent_findings, "MOST_BYTES", 100)
    asked = Asked()
    small, other, large = (
        written(tmp_path, name, size) for name, size in (("a", 60), ("b", 50), ("c", 101))
    )
    for file in (small, large, large, small, other, other, small):
        asked.of(file)
    assert asked.made == ["a", "c", "c", "b", "a"]
