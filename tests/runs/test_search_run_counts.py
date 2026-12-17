"""The runs an experiment plans and takes, as the service plans and runs them, for the
interface's run count (#111; reviews of PR #635, rule 8: the interface's count and the
service's must not drift; `docs/decisions/2026-12-17-the-run-count-is-the-plan.md`).

Each case is a model file run through the experiment manager with ``SearchAdapter``, whose
``translate`` is counted by stage, from the evaluation's folder (``search-``, ``select-``
for KN, ``confirm-``; the run's own folder for a plain experiment).
``tests/fixtures/run_counts.json`` holds each case's model, the plan
(``search.planned_replications`` for each scenario searched, or scenarios x replications)
and the runs taken, by stage. The interface's test (``ui/src/experiment/runCount.test.ts``)
reads the same file: its plan must equal the service's in every case, a front's "up to" no
fewer than the runs, and its caveats must name every stage whose runs differ from the plan.
This test fails when the file is stale; ``ITHAX_WRITE_FIXTURES=1`` writes it.
"""

import copy
import json
import os
from pathlib import Path
from typing import Any

from dummy_adapters import SearchAdapter

from ithax.engines.system_dynamics.adapter import PysdAdapter
from ithax.files import atomic_write
from ithax.model.loading import load_document
from ithax.model.migration import FORMAT_VERSION
from ithax.model.model import Model
from ithax.runs.fidelity import sketched
from ithax.runs.manager import run_experiment
from ithax.runs.search import planned_replications
from ithax.strict_json import encode_json, read_json

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "run_counts.json"
EXAMPLE = ROOT / "examples" / "coffee_shop.json"


#: A search's stages, and a plain experiment's one.
STAGES = ("search", "selection", "confirmation", "plain")
#: The folder of each stage's evaluations (``search.py``).
FOLDERS = {"search-": "search", "select-": "selection", "confirm-": "confirmation"}


def stage_of(workdir: Path) -> str:
    for start, stage in FOLDERS.items():
        if start in workdir.name:
            return stage
    return "plain"


def count(runs: dict[str, int], model: Model, experiment_id: str | None, workdir: Path) -> None:
    """Adds one evaluation's replications, of every scenario it runs, to its stage."""
    [experiment] = [item for item in model.experiments if item.id == experiment_id]
    runs[stage_of(workdir)] += experiment.replications * len(experiment.scenarios)


class Counting(SearchAdapter):
    """``SearchAdapter`` that adds up the replications of every evaluation it translates,
    by stage."""

    def __init__(self) -> None:
        super().__init__()
        self.runs = dict.fromkeys(STAGES, 0)

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        count(self.runs, model, experiment_id, workdir)
        super().translate(model, experiment_id, workdir)


class CountingPysd(PysdAdapter):
    """The system dynamics adapter, counted the same way (review r635e: a deterministic
    domain runs one replication, not spec 1's 30)."""

    def __init__(self) -> None:
        self.runs = dict.fromkeys(STAGES, 0)

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        count(self.runs, model, experiment_id, workdir)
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


def constrained(found: dict[str, Any], limit: float = 0.2) -> dict[str, Any]:
    """Utilization at least ``limit``: with ``bowl``, tills up to 1 / ``limit`` feasible."""
    found["constraints"] = [
        {"id": "busy", "metric": "till.utilization", "op": ">=", "value": limit}
    ]
    return found


def lean(found: dict[str, Any]) -> dict[str, Any]:
    """Two replications at each stage, so that hundreds of candidates stay fast."""
    found["experiments"][0]["replications"] = 2
    found["experiments"][0]["search"]["replications"] = 2
    return found


def drug_infusion() -> dict[str, Any]:
    """A system dynamics model: one replication, whatever spec 1's default."""
    found: dict[str, Any] = json.loads(
        (ROOT / "templates" / "drug_infusion" / "model.json").read_text(encoding="utf-8")
    )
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


def bigger_mixed(budget: int = 30, **search: Any) -> dict[str, Any]:
    """The same two settings with a larger budget: Optuna runs 2 of those planned."""
    found = mixed()
    found["experiments"][0]["search"].update({"budget": budget, **search})
    return found


KN: dict[str, Any] = {"indifference_zone": "1 s"}

#: The reviewers' cases (reviews r635a to r635d).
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
    # Review r635d's large cases, kept fast: candidates inside the zone run KN to its cap
    # (two of them), more confirmation groups, and Optuna short of a larger budget.
    "kn to its cap": shop("flat", high=2, budget=50, indifference_zone="0.01 s"),
    "late, many groups": constrained(shop("late", high=15, budget=15)),
    "optuna far short": bigger_mixed(),
    # Review r635e: a deterministic domain, KN out of the plan for a budget over 500 but run
    # when Optuna stops short, the rule of KN at its edges, and few feasible candidates.
    "system dynamics": drug_infusion(),
    "kn after optuna stops short": bigger_mixed(600, **KN),
    "kn with constraints": constrained(shop("bowl", budget=50, **KN)),
    "kn in a sketch": sketch(shop("bowl", budget=50, **KN)),
    "kn with one candidate": shop("bowl", high=1, budget=50, **KN),
    "few feasible": constrained(shop("bowl", budget=10), limit=0.5),
    "budget 500": lean(shop("bowl", high=500, budget=500, **KN)),
    "budget 501": lean(shop("bowl", high=501, budget=501, **KN)),
}


def loaded(found: dict[str, Any]) -> Model:
    result = load_document(copy.deepcopy(found))
    assert result.errors == (), [issue.as_dict() for issue in result.errors]
    assert result.model is not None
    return result.model


def plan(model: Model) -> dict[str, int]:
    """The service's plan by stage: ``planned_replications`` for each scenario searched,
    on the model as it is run (a sketch's replications cut)."""
    run = sketched(model, "base")
    [experiment] = [item for item in run.experiments if item.id == "base"]
    planned = dict.fromkeys(STAGES, 0)
    if experiment.search is None:
        planned["plain"] = experiment.replications * len(experiment.scenarios)
        return planned
    each = planned_replications(run, "base")
    scenarios = len(experiment.scenarios)
    planned.update(
        search=scenarios * each.search,
        selection=scenarios * each.selection,
        confirmation=scenarios * each.confirmation,
    )
    return planned


def service_runs(model: Model, workdir: Path) -> dict[str, int]:
    adapter: Counting | CountingPysd = (
        CountingPysd() if model.domain == "system_dynamics" else Counting()
    )
    outcome = run_experiment(adapter, model, "base", workdir)
    assert outcome.state == "done", outcome
    return adapter.runs


def counted(workdir: Path) -> list[dict[str, Any]]:
    cases = []
    for name, found in CASES.items():
        folder = workdir / name.replace(" ", "-").replace(",", "")
        folder.mkdir()
        model = loaded(found)
        cases.append(
            {
                "case": name,
                "model": found,
                "experiment": "base",
                "plan": plan(model),
                "runs": service_runs(model, folder),
            }
        )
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
    assert len(CASES) == 24
    assert all(name in CASES for name in ("kn optuna", "optuna stops early", "nan candidate"))


def test_the_progress_bar_counts_the_same_plan(tmp_path: Path) -> None:
    """The progress of a search is weighed against ``planned_replications``: a KN search's
    total holds KN's first stage, so its first evaluation is 50 of 160 replications."""
    model = loaded(CASES["kn default"])
    assert planned_replications(model, "base").total == 160
    fractions: list[float] = []
    outcome = run_experiment(
        Counting(),
        model,
        "base",
        tmp_path,
        on_progress=lambda progress: fractions.append(progress.fraction),
    )
    assert outcome.state == "done"
    assert fractions and max(fractions) < 1
    assert any(abs(fraction - 10 / 160) < 1e-9 for fraction in fractions)
