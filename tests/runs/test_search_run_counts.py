"""The runs an experiment takes, as the service runs them, for the interface's run count
(#111; reviews of PR #635, rule 8: the interface's count and the service's must not drift).

Each case is a model file run through the experiment manager with ``SearchAdapter``, whose
``translate`` is counted: one evaluation's replications (its one scenario) at a time, so a
search's stages (search, KN, confirmation) all count. ``tests/fixtures/run_counts.json``
holds each case's model and the runs the service took; the interface's test
(``ui/src/experiment/runCount.test.ts``) reads the same file and checks that its figure for
each case keeps its word ("up to" no fewer, "about" within a factor of two, a plain count
exactly). This test fails when the file is stale; ``ITHAX_WRITE_FIXTURES=1`` writes it.
"""

import copy
import json
import os
from pathlib import Path
from typing import Any

from dummy_adapters import SearchAdapter

from ithax.files import atomic_write
from ithax.model.loading import load_document
from ithax.model.migration import FORMAT_VERSION
from ithax.model.model import Model
from ithax.runs.manager import run_experiment
from ithax.strict_json import encode_json, read_json

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "run_counts.json"
EXAMPLE = ROOT / "examples" / "coffee_shop.json"


class Counting(SearchAdapter):
    """``SearchAdapter`` that adds up the replications of every evaluation it translates."""

    def __init__(self) -> None:
        super().__init__()
        self.runs = 0

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        [experiment] = [item for item in model.experiments if item.id == experiment_id]
        self.runs += experiment.replications * len(experiment.scenarios)
        super().translate(model, experiment_id, workdir)


def shop(recipe: str, *, high: int = 5, value: int = 1, **search: Any) -> dict[str, Any]:
    """The coffee shop named ``recipe`` (``search_metrics``), tills 1 to ``high`` at
    ``value``, minimizing the wait, with ``search`` when one is given."""
    found: dict[str, Any] = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    found["format_version"] = FORMAT_VERSION
    found["meta"]["name"] = recipe
    found["parameters"]["tills"].update({"value": value, "max": high})
    found["objectives"] = [{"id": "wait", "metric": "till.wait.mean", "sense": "minimize"}]
    if search:
        found["experiments"][0]["search"] = {"objective": "wait", **search}
    return found


def constrained(found: dict[str, Any]) -> dict[str, Any]:
    found["constraints"] = [{"id": "busy", "metric": "till.utilization", "op": ">=", "value": 0.2}]
    return found


def scenarios(found: dict[str, Any], count: int) -> dict[str, Any]:
    found["experiments"][0]["scenarios"] = [{"id": f"s{n}", "set": {}} for n in range(count)]
    return found


def sketch(found: dict[str, Any]) -> dict[str, Any]:
    found["run"]["fidelity"] = "sketch"
    return found


def pareto() -> dict[str, Any]:
    found = shop("pareto", budget=10)
    found["objectives"].append({"id": "busy", "metric": "till.utilization", "sense": "maximize"})
    found["experiments"][0]["search"] = {"objectives": ["wait", "busy"], "budget": 10}
    return found


def mixed() -> dict[str, Any]:
    """Optuna can only ever propose two distinct candidates: it stops at 10 x budget asks."""
    found = shop("mixed", high=2, budget=3)
    found["parameters"]["rate"] = {"value": 1, "type": "number", "min": 1, "max": 1}
    found["parameters"]["delay"] = {
        "value": "2 min",
        "type": "quantity",
        "min": "2 min",
        "max": "2 min",
    }
    return found


KN: dict[str, Any] = {"indifference_zone": "1 s"}

#: The reviewers' cases (reviews r635a to r635c).
CASES: dict[str, dict[str, Any]] = {
    "plain": shop("bowl"),
    "top three": constrained(shop("bowl", budget=10)),
    "sketch": sketch(constrained(shop("bowl", budget=10))),
    "two scenarios": scenarios(constrained(shop("bowl", budget=10)), 2),
    "pareto": pareto(),
    "late": constrained(shop("late", high=9, budget=10)),
    "kn default": shop("bowl", budget=50, **KN),
    "kn baseline best": shop("bowl", value=4, budget=50, **KN),
    "kn three scenarios": scenarios(shop("bowl", budget=50, **KN), 3),
    "kn exhaustive": shop("bowl", high=2, budget=50, **KN),
    "kn optuna": shop("bowl", high=60, budget=20, **KN),
    "optuna stops early": mixed(),
    "nan candidate": shop("nan", budget=50, **KN),
}


def service_runs(found: dict[str, Any], workdir: Path) -> int:
    loaded = load_document(copy.deepcopy(found))
    assert loaded.errors == (), [issue.as_dict() for issue in loaded.errors]
    assert loaded.model is not None
    adapter = Counting()
    outcome = run_experiment(adapter, loaded.model, "base", workdir)
    assert outcome.state == "done", outcome
    return adapter.runs


def counted(workdir: Path) -> list[dict[str, Any]]:
    cases = []
    for name, found in CASES.items():
        folder = workdir / name.replace(" ", "-")
        folder.mkdir()
        runs = service_runs(found, folder)
        cases.append({"case": name, "model": found, "experiment": "base", "runs": runs})
    return cases


def test_the_run_counts_fixture_is_what_the_service_runs(tmp_path: Path) -> None:
    cases = counted(tmp_path)
    if os.environ.get("ITHAX_WRITE_FIXTURES") == "1":
        atomic_write(FIXTURE, encode_json({"cases": cases}))
    found = read_json(FIXTURE.read_bytes())
    assert found == {"cases": cases}, (
        "tests/fixtures/run_counts.json is stale: run this test with ITHAX_WRITE_FIXTURES=1"
    )


def test_the_cases_are_the_reviewers_list() -> None:
    assert len(CASES) == 13
    assert all(name in CASES for name in ("kn optuna", "optuna stops early", "nan candidate"))
