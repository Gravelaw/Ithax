"""A search's ``objectives`` (format 0.10; #350; docs/research/m20-pareto-search.md).

``objectives`` names two or more objectives in place of ``objective``, for a Pareto search.
Giving both, or neither, naming fewer than two, naming one twice, or adding an
``indifference_zone`` (KN ranks one objective) is E522; an id that is not an objective is
E171 at it, as for ``objective``. The key in a file whose ``format_version`` is below 0.10 is
E100 with a hint.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
CASE: dict[str, Any] = json.loads(
    (ROOT / "benchmarks" / "pareto_tills" / "model.json").read_text(encoding="utf-8")
)
SEARCH = "/experiments/0/search"


def pareto(**search: Any) -> dict[str, Any]:
    """The Pareto benchmark (objectives ``wait`` and ``busy``) with its search changed."""
    document = copy.deepcopy(CASE)
    document["experiments"][0]["search"].update(search)
    return document


def issues_of(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in load_document(document).issues]


def test_objectives_load_with_the_first_as_the_objective() -> None:
    model = load_document(pareto()).model
    assert model is not None
    search = model.experiments[0].search
    assert search is not None
    assert search.objectives == ("wait", "busy")
    assert search.objective == "wait"


def test_a_single_objective_search_has_no_objectives() -> None:
    document = pareto(objective="wait")
    del document["experiments"][0]["search"]["objectives"]
    model = load_document(document).model
    assert model is not None and model.experiments[0].search is not None
    assert model.experiments[0].search.objectives == ()


@pytest.mark.parametrize(
    ("change", "path"),
    [
        ({"objective": "wait"}, f"{SEARCH}/objectives"),
        ({"objectives": ["wait"]}, f"{SEARCH}/objectives"),
        ({"objectives": ["wait", "busy", "wait"]}, f"{SEARCH}/objectives/2"),
        ({"indifference_zone": "30 s"}, f"{SEARCH}/indifference_zone"),
    ],
)
def test_a_wrong_pair_of_objectives_is_e522(change: dict[str, Any], path: str) -> None:
    assert issues_of(pareto(**change)) == [("E522", path)]


def test_an_unknown_objective_is_e171_at_it() -> None:
    assert issues_of(pareto(objectives=["wait", "cost"])) == [("E171", f"{SEARCH}/objectives/1")]


def test_a_search_with_neither_is_e100_at_objective() -> None:
    document = pareto()
    del document["experiments"][0]["search"]["objectives"]
    assert issues_of(document) == [("E100", f"{SEARCH}/objective")]


@pytest.mark.parametrize("version", ["0.0", "0.1", "0.5", "0.9"])
def test_objectives_in_an_older_minor_are_e100(version: str) -> None:
    document = pareto()
    document["format_version"] = version
    issues = [i for i in load_document(document).issues if i.path == f"{SEARCH}/objectives"]
    assert [issue.code for issue in issues] == ["E100"]
    assert "Set 'format_version' to \"0.10\"" in (issues[0].hint or "")
