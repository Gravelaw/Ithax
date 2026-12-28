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


def test_only_the_last_runs_are_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recent_findings, "TICK_NS", -1)  # the file is written this moment
    file = tmp_path / "summary.json"
    file.write_text("{}", encoding="utf-8")
    recent, made = RecentFindings(), list[int]()

    def ask(run: int) -> None:
        def make() -> Found:
            made.append(run)
            return {}, []

        recent.of((file,), run, make=make)

    for run in (*range(KEPT), 0, KEPT, 0, 1):  # the first is asked again, so the second goes
        ask(run)
    assert made == [*range(KEPT), KEPT, 1]
