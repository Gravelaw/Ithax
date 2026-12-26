"""The ``sketch`` preview fidelity (#253; judge decision on #364,
``docs/decisions/2026-12-04-sketch-fidelity.md``)."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from test_search import load, run, searching

from ithax.engines.process.adapter import ProcessAdapter
from ithax.findings.rules import find
from ithax.runs.manager import run_experiment

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def shop(fidelity: str, replications: int = 8) -> dict[str, Any]:
    """The coffee shop, short, at ``fidelity``."""
    document: dict[str, Any] = json.loads(
        (EXAMPLES / "coffee_shop.json").read_text(encoding="utf-8")
    )
    document = copy.deepcopy(document)
    document["run"]["fidelity"] = fidelity
    document["experiments"][0].update(
        {"length": "20 h", "warmup": "1 h", "replications": replications}
    )
    return document


def rows(outcome: Any) -> list[tuple[Any, ...]]:
    table = outcome.results.tables["replications"]
    columns = [table.column(name).to_pylist() for name in ("scenario", "replication", "metric")]
    values = table.column("value").to_pylist()
    return sorted(zip(*columns, values, strict=True))


def test_a_sketch_is_the_first_five_replications_of_the_standard_run(tmp_path: Path) -> None:
    standard = run_experiment(ProcessAdapter(), load(shop("standard")), "base", tmp_path / "s")
    sketch = run_experiment(ProcessAdapter(), load(shop("sketch")), "base", tmp_path / "k")
    assert standard.state == sketch.state == "done"
    first_five = [row for row in rows(standard) if row[1] < 5]
    assert rows(sketch) == first_five
    assert sketch.summary is not None and standard.summary is not None
    assert sketch.summary["fidelity"] == "sketch"
    assert sketch.summary["fidelity_label"] == (
        "Sketch (preview): 5 replications of 20 h, 95% confidence"
    )
    assert sketch.summary["replications"] == 5
    assert sketch.summary["replications_requested"] == 8
    assert "replications_requested" not in standard.summary


def test_a_sketch_of_few_replications_runs_them_all_and_still_says_preview(
    tmp_path: Path,
) -> None:
    standard = run_experiment(ProcessAdapter(), load(shop("standard", 3)), "base", tmp_path / "s")
    document = shop("sketch", 3)
    sketch = run_experiment(ProcessAdapter(), load(document), "base", tmp_path / "k")
    assert rows(sketch) == rows(standard)
    assert sketch.summary is not None
    assert sketch.summary["replications"] == sketch.summary["replications_requested"] == 3
    [preview] = [
        item for item in find(sketch.summary, load(document)) if item.rule == "sketch_preview"
    ]
    assert preview.text.startswith("A sketch preview: 3 replications of the 3 asked for")


def test_a_sketch_stopped_early_says_how_many_finished() -> None:
    """Review of #1036: it named the planned count as the count it ran."""
    document = shop("sketch")
    summary = {
        "fidelity": "sketch",
        "replications": 5,
        "replications_requested": 30,
        "partial": {"finished": {"default": 2}},
        "scenarios": {},
        "differences": [],
        "warnings": [],
    }
    first = find(summary, load(document))[0]
    assert first.text.startswith("A sketch preview: 2 replications of the 30 asked for")


def test_every_scenario_runs_the_same_replication_numbers(tmp_path: Path) -> None:
    document = shop("sketch")
    document["experiments"][0]["scenarios"] = [
        {"id": "one", "set": {"tills": 1}},
        {"id": "two", "set": {"tills": 2}},
    ]
    outcome = run_experiment(ProcessAdapter(), load(document), "base", tmp_path)
    assert outcome.summary is not None
    numbers = {(row[0], row[1]) for row in rows(outcome)}
    assert numbers == {(s, r) for s in ("one", "two") for r in range(5)}
    [difference] = outcome.summary["differences"]
    assert all(item["n"] == 5 for item in difference["metrics"].values())


def test_a_sketch_search_keeps_its_budget_numbering_and_states_no_guarantee(
    tmp_path: Path,
) -> None:
    document = searching("bowl", indifference_zone="0.5 s")
    document["format_version"] = "0.6"
    document["constraints"] = []
    document["run"]["fidelity"] = "sketch"
    outcome = run(document, tmp_path)
    assert outcome.summary is not None
    found = outcome.summary["search"]
    assert found["best"] == {"set": {"tills": 4}}
    assert found["tried"] == 5
    assert found["selection"]["procedure"] == "top_three"
    assert found["selection"]["reason"] == "sketch_preview"
    assert found["selection"]["statement"] == (
        "No correct-selection guarantee: this is a sketch preview; run at Standard fidelity "
        "for one."
    )
    stages = {
        (item["stage"], item["first_replication"], item["replications"])
        for candidate in found["candidates"]
        for item in candidate["evaluations"]
    }
    # Search stage 0 to 4; confirmation 5 replications numbered from the requested 10.
    assert stages == {("search", 0, 5), ("confirmation", 10, 5)}
    assert outcome.summary["replications"] == 5
    assert outcome.summary["replications_requested"] == 30


@pytest.mark.benchmark
def test_a_sketch_is_faster_and_labelled_a_preview(tmp_path: Path) -> None:
    """#253's benchmark: the coffee shop at its 30 replications of 200 h runs 6 times fewer
    replications as a sketch, every one of them the standard run's, and says so."""
    document: dict[str, Any] = json.loads(
        (EXAMPLES / "coffee_shop.json").read_text(encoding="utf-8")
    )
    standard = run_experiment(ProcessAdapter(), load(document), "base", tmp_path / "s", workers=4)
    document["run"]["fidelity"] = "sketch"
    sketch = run_experiment(ProcessAdapter(), load(document), "base", tmp_path / "k", workers=4)
    assert standard.summary is not None and sketch.summary is not None
    assert standard.summary["replications"] == 30 and sketch.summary["replications"] == 5
    assert rows(sketch) == [row for row in rows(standard) if row[1] < 5]
    assert sketch.summary["fidelity_label"].startswith("Sketch (preview): 5 replications")
    first = find(sketch.summary, load(document))[0]
    assert first.rule == "sketch_preview"


@pytest.mark.parametrize("zone", [None, "0.5 s"])
@pytest.mark.parametrize("constrained", [False, True])
def test_every_sketch_search_gives_the_sketch_reason(
    tmp_path: Path, zone: str | None, constrained: bool
) -> None:
    # Review of #382: without a zone, or with constraints, another reason applied first.
    document = searching("bowl")
    if zone is not None:
        document["experiments"][0]["search"]["indifference_zone"] = zone
    document["format_version"] = "0.6"
    if not constrained:
        document["constraints"] = []
    document["run"]["fidelity"] = "sketch"
    found = run(document, tmp_path).summary
    assert found is not None
    assert found["search"]["selection"]["reason"] == "sketch_preview"
