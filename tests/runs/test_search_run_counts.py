"""The runs an experiment plans and takes, as the service plans and runs them, for the
interface's run count (#111; reviews of PR #635, rule 8: the interface's count and the
service's must not drift; `docs/decisions/2026-12-17-the-run-count-is-the-plan.md`).

Each case is a model file run through the experiment manager with ``SearchAdapter``, whose
``translate`` is counted by stage, from the evaluation's folder (``search-``, ``select-``
for KN, ``confirm-``; the run's own folder for a plain experiment).
``tests/fixtures/run_counts.json`` holds each case's model, the plan
(``search.planned_replications`` for each scenario searched, or scenarios x replications)
and the runs taken, by stage. The interface's test (``ui/src/experiment/runCount.test.ts``)
reads the same file: its plan and departures must equal the service's in every case, a
front's "up to" no fewer than the runs, and its caveats must name every stage whose runs
differ from the plan.
This test fails when the file is stale; ``ITHAX_WRITE_FIXTURES=1`` writes it.
"""

import copy
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest
from dummy_adapters import SearchAdapter

from ithax.engines.system_dynamics.adapter import PysdAdapter
from ithax.files import atomic_write
from ithax.model.domain import domains
from ithax.model.loading import load_document
from ithax.model.loading._common import _REPLICATIONS, _SEARCH_BUDGET, _SEARCH_REPLICATIONS
from ithax.model.migration import FORMAT_VERSION
from ithax.model.model import Model
from ithax.runs.fidelity import SKETCH_REPLICATIONS, sketched
from ithax.runs.manager import run_experiment
from ithax.runs.pareto import CONFIRM_LIMIT
from ithax.runs.ranking import KN_REPLICATION_CAP, MAX_COMPARED
from ithax.runs.search import CONFIRM_GROUP, DEPARTURES, planned_replications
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
    "kn after optuna stops short": bigger_mixed(501, **KN),
    # Review r635f: every combination of 501, one with an undefined objective, so KN compares
    # 500 and runs though the plan leaves it out.
    "kn after an undefined objective": lean(shop("nan", high=501, budget=501, **KN)),
    "kn with constraints": constrained(shop("bowl", budget=50, **KN)),
    "kn in a sketch": sketch(shop("bowl", budget=50, **KN)),
    "kn with one candidate": shop("bowl", high=1, budget=50, **KN),
    "few feasible": constrained(shop("bowl", budget=10), limit=0.5),
    "budget 500": lean(shop("bowl", high=500, budget=500, **KN)),
    "budget 501": lean(shop("bowl", high=501, budget=501, **KN)),
    # KN's rule at more than 500 candidates: not with constraints, not in a sketch.
    "budget 501 with constraints": lean(constrained(shop("bowl", high=501, budget=501, **KN))),
    "budget 501 in a sketch": lean(sketch(shop("bowl", high=501, budget=501, **KN))),
    # Review r635g: one candidate, the baseline, can depart in no way but KN's.
    "budget 1": constrained(shop("bowl", budget=1)),
}


def loaded(found: dict[str, Any]) -> Model:
    result = load_document(copy.deepcopy(found))
    assert result.errors == (), [issue.as_dict() for issue in result.errors]
    assert result.model is not None
    return result.model


def taken(summary: dict[str, Any], model: Model) -> list[str]:
    """The departures a run took, read from its search's own result (review r635g): KN's
    later rounds, KN confirming the baseline alone, KN run though planned out, further
    confirmation groups, Optuna stopping short, and candidates left out as undefined or as
    infeasible."""
    if "search" not in summary and "searches" not in summary:
        return []
    run = sketched(model, "base")
    [experiment] = [item for item in run.experiments if item.id == "base"]
    each = planned_replications(run, "base")
    assert experiment.search is not None
    planned = each.search // experiment.search.replications
    confirmed_first = each.confirmation // experiment.replications
    searches = [summary["search"]] if "search" in summary else list(summary["searches"].values())
    found: set[str] = set()
    for search in searches:
        found |= _taken_in(search, model, each.selection > 0, planned, confirmed_first)
    return sorted(found)


def _taken_in(
    search: dict[str, Any], model: Model, kn_planned: bool, planned: int, confirmed_first: int
) -> set[str]:
    candidates = search["candidates"]
    selection = search.get("selection") or {}
    objectives = {objective.id: objective.metric for objective in model.objectives}
    metric = objectives[model.experiments[0].search.objective]  # type: ignore[union-attr]
    undefined = [c for c in candidates if c["metrics"].get(metric, {}).get("mean") is None]
    rounds = sum(1 for c in candidates for e in c["evaluations"] if e["stage"] == "selection")
    confirmed = sum(1 for c in candidates if c["confirmed"])
    found = {
        "kn_more": rounds > selection.get("compared", rounds),
        "baseline_only": kn_planned and selection.get("procedure") == "kn" and confirmed == 1,
        "kn_if_short": rounds > 0 and not kn_planned,
        "groups_more": confirmed > confirmed_first,
        "optuna_short": len(candidates) < planned,
        "undefined_fewer": bool(undefined),
        "constraint_fewer": any(not c["feasible"] and c not in undefined for c in candidates),
    }
    return {key for key, happened in found.items() if happened}


def plan(model: Model) -> tuple[dict[str, int], list[str]]:
    """The service's plan by stage, ``planned_replications`` for each scenario searched on
    the model as it is run (a sketch's replications cut), and the ways its runs can depart
    from it."""
    run = sketched(model, "base")
    [experiment] = [item for item in run.experiments if item.id == "base"]
    planned = dict.fromkeys(STAGES, 0)
    if experiment.search is None:
        planned["plain"] = experiment.replications * len(experiment.scenarios)
        return planned, []
    each = planned_replications(run, "base")
    scenarios = len(experiment.scenarios)
    planned.update(
        search=scenarios * each.search,
        selection=scenarios * each.selection,
        confirmation=scenarios * each.confirmation,
    )
    return planned, sorted(each.departures)


def service_runs(model: Model, workdir: Path) -> tuple[dict[str, int], list[str]]:
    """The runs the service took by stage, and the departures it took."""
    adapter: Counting | CountingPysd = (
        CountingPysd() if model.domain == "system_dynamics" else Counting()
    )
    outcome = run_experiment(adapter, model, "base", workdir)
    assert outcome.state == "done" and outcome.summary is not None, outcome
    return adapter.runs, taken(outcome.summary, model)


def counted(name: str, workdir: Path) -> dict[str, Any]:
    """Case ``name`` as the fixture holds it: its model, the service's plan and departures,
    and the runs the service took."""
    found = CASES[name]
    model = loaded(found)
    planned, departures = plan(model)
    runs, took = service_runs(model, workdir)
    return {
        "case": name,
        "model": found,
        "experiment": "base",
        "plan": planned,
        "departures": departures,
        "runs": runs,
        "taken": took,
    }


def fixture_cases() -> list[Any]:
    found = read_json(FIXTURE.read_bytes())
    assert isinstance(found, dict) and isinstance(found["cases"], list)
    return found["cases"]


STALE = "tests/fixtures/run_counts.json is stale: run its tests with ITHAX_WRITE_FIXTURES=1"


@pytest.mark.parametrize("name", list(CASES))
def test_each_case_is_what_the_service_plans_and_runs(name: str, tmp_path: Path) -> None:
    """One test a case (review r635f), so that the cases spread over the workers and a
    stale one is named."""
    if os.environ.get("ITHAX_WRITE_FIXTURES") == "1":
        pytest.skip("the fixture is being written")
    by_name = {case["case"]: case for case in fixture_cases()}
    assert by_name.get(name) == counted(name, tmp_path), STALE


@pytest.mark.skipif(os.environ.get("ITHAX_WRITE_FIXTURES") != "1", reason="writes the fixture")
def test_write_the_fixture(tmp_path: Path) -> None:
    cases = []
    for name in CASES:
        folder = tmp_path / name.replace(" ", "-").replace(",", "")
        folder.mkdir()
        cases.append(counted(name, folder))
    atomic_write(FIXTURE, encode_json({"cases": cases}))


def test_the_fixture_holds_the_cases_in_order() -> None:
    assert [case["case"] for case in fixture_cases()] == list(CASES), STALE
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


UI_RUN_COUNT = ROOT / "ui" / "src" / "experiment" / "runCount.ts"
UI_REGISTRY = ROOT / "ui" / "src" / "canvas" / "notations" / "registry.ts"


def ui_constant(name: str, source: Path = UI_RUN_COUNT) -> str:
    """The text after ``export const <name>`` in ``source``, up to its closing ``;``."""
    text = source.read_text(encoding="utf-8")
    start = text.index(f"export const {name}")
    return text[text.index("=", start) + 1 : text.index(";", start)]


STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')


def strings_of(literal: str) -> list[str]:
    """The string literals of an array literal, failing when an entry is not one (review
    r635g: a pattern that skipped "agent-based" let the copy drift)."""
    body = literal[literal.index("[") + 1 : literal.rindex("]")]
    entries = [entry.strip() for entry in body.split(",") if entry.strip()]
    strings = STRING.findall(body)
    assert len(strings) == len(entries), entries
    return strings


def ui_strings(name: str, source: Path = UI_RUN_COUNT) -> list[str]:
    return strings_of(ui_constant(name, source))


def ui_number(name: str) -> int:
    return int(ui_constant(name).replace("_", "").strip())


def test_the_interface_mirrors_the_search_s_rules() -> None:
    """Review r635f: every rule the interface copies from the service is held equal here,
    so that a change on one side fails until the other follows."""
    assert ui_strings("DETERMINISTIC_DOMAINS", UI_REGISTRY) == [
        name for name, domain in domains().items() if domain.deterministic
    ]
    assert tuple(ui_strings("DEPARTURES")) == DEPARTURES
    numbers = {
        "CONFIRM_GROUP": CONFIRM_GROUP,
        "MAX_COMPARED": MAX_COMPARED,
        "FRONT_CONFIRMED": CONFIRM_LIMIT,
        "KN_REPLICATION_CAP": KN_REPLICATION_CAP,
        "SKETCH_REPLICATIONS": SKETCH_REPLICATIONS,
        "DEFAULT_REPLICATIONS": _REPLICATIONS,
        "DEFAULT_BUDGET": _SEARCH_BUDGET,
        "DEFAULT_SEARCH_REPLICATIONS": _SEARCH_REPLICATIONS,
    }
    for name, value in numbers.items():
        assert ui_number(name) == value, name


def test_the_sync_reads_every_entry_of_an_array() -> None:
    assert strings_of('["agent-based", "Sd2"]') == ["agent-based", "Sd2"]
    with pytest.raises(AssertionError):
        strings_of('["a", agent_based, "b"]')
