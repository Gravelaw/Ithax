"""``scripts/knowledge_tree.py`` reads every page of issues, and only issues (#748)."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import knowledge_tree


def _pages(total: int) -> dict[int, list[dict[str, Any]]]:
    size = knowledge_tree.PER_PAGE
    items: list[dict[str, Any]] = [{"number": number} for number in range(total)]
    return {page + 1: items[page * size : (page + 1) * size] for page in range(total // size + 1)}


@pytest.mark.parametrize("total", [0, 1, 100, 101, 250])
def test_every_page_is_read(total: int, monkeypatch: pytest.MonkeyPatch) -> None:
    pages = _pages(total)
    monkeypatch.setattr(
        knowledge_tree, "gh_json", lambda _, url: pages[int(url.rsplit("page=", 1)[1])]
    )
    assert len(knowledge_tree.listed("issues")) == total


def test_a_repository_past_the_last_page_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    full = [{"number": 1}] * knowledge_tree.PER_PAGE
    monkeypatch.setattr(knowledge_tree, "gh_json", lambda *_: full)
    with pytest.raises(SystemExit, match="raise MAX_PAGES"):
        knowledge_tree.listed("issues")


def test_a_pull_request_is_not_an_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    found = [{"number": 1}, {"number": 2, "pull_request": {}}]
    monkeypatch.setattr(knowledge_tree, "gh_json", lambda *_: found)
    assert knowledge_tree.fetch()[1] == [{"number": 1}]
