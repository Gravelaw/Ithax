"""Each optimization adapter refuses the features it does not solve (review of PR #381; spec 2
"Features an engine supports"; ``ithax.engines.features``).

One model per feature is walked against every optimization adapter: an adapter whose
``SUPPORTED`` holds the feature takes it, any other refuses it with E523 at its place, its
hint naming an engine that solves it. Every key the schema allows an ``optimization`` model
is either a core key or brings a declared feature, so a feature added later must be declared.
"""

from __future__ import annotations

import copy
import json
import threading
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.features import (
    CORE_KEYS,
    FEATURE_KEYS,
    FEATURES,
    SUPPORTED,
    features_used,
)
from ithax.engines.nonlinear.adapter import ScipAdapter, driver_input
from ithax.engines.registry import installed_adapters
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.schema import model_schema

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"
# Keys of the other domains, which an optimization model does not take (a chain's
# ``models`` and ``links``: format 0.18, #443).
PROCESS_ONLY = {
    "components",
    "connections",
    "experiments",
    "objectives",
    "time_unit",
    "models",
    "links",
}
OPTIMIZATION_DEFS = ("variable", "linear_objective", "linear_constraint", "term", "table")


def case(name: str) -> dict[str, Any]:
    found: dict[str, Any] = json.loads((BENCHMARKS / name / "model.json").read_text("utf-8"))
    return found


def with_solver() -> dict[str, Any]:
    document = case("product_mix")
    document["format_version"] = "0.9"
    document["solver"] = {"time_limit": "30 s", "mip_gap": 0.01}
    return document


#: A model that uses each feature, and where.
USES: dict[str, tuple[dict[str, Any], str]] = {
    "integer": (case("knapsack"), "/variables/0/type"),
    "indexed": (case("transport"), "/sets"),
    "expression": (case("hs71"), "/objective/expression"),
    "trade_off": (case("trade_off"), "/trade_off"),
    "solver": (with_solver(), "/solver"),
}


def load(document: dict[str, Any]) -> Model:
    result = load_document(copy.deepcopy(document))
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return result.model


def test_every_feature_has_a_model_and_every_engine_is_listed() -> None:
    assert set(USES) == set(FEATURES) == set(FEATURE_KEYS)
    optimization = {
        name
        for name, adapter in installed_adapters().items()
        if "optimization" in adapter.capabilities().domains
    }
    assert optimization == set(SUPPORTED)


@pytest.mark.parametrize("feature", FEATURES)
@pytest.mark.parametrize("engine", sorted(SUPPORTED))
def test_each_engine_takes_or_refuses_each_feature(engine: str, feature: str) -> None:
    document, place = USES[feature]
    model = load(document)
    assert features_used(model)[feature] == tuple(
        int(part) if part.isdigit() else part for part in place.split("/")[1:]
    )
    refused = [
        issue for issue in installed_adapters()[engine].validate(model) if issue.path == place
    ]
    if feature in SUPPORTED[engine]:
        assert refused == []
    else:
        assert [issue.code for issue in refused] == ["E523"]
        others = [name for name, features in SUPPORTED.items() if feature in features]
        assert f"'{others[0]}'" in refused[0].hint


def test_scip_refuses_a_trade_off_rather_than_dropping_it() -> None:
    """Review of PR #381: SCIP solved the first objective alone and reported success."""
    document = case("trade_off")
    document["run"] = {"target": "local", "fidelity": "standard", "engine": "scip"}
    issues = ScipAdapter().validate(load(document))
    assert [(issue.code, issue.path) for issue in issues] == [("E523", "/trade_off")]
    assert issues[0].message == "SCIP does not solve a 'trade_off' of several objectives."
    assert "'highs'" in issues[0].hint


@pytest.mark.parametrize("engine", sorted(SUPPORTED))
def test_a_formula_with_several_goals_is_sent_to_no_engine(engine: str) -> None:
    """#596 (FRM-7): HiGHS said to use SCIP, and SCIP said to use HiGHS."""
    document = case("trade_off")
    document["objective"] = {"sense": "minimize", "expression": {"variable": "x"}}
    issues = [
        issue
        for issue in installed_adapters()[engine].validate(load(document))
        if issue.code == "E523"
    ]
    assert len(issues) == 1
    other = {"highs": "a 'trade_off' of several objectives", "scip": "a nonlinear 'expression'"}
    assert issues[0].hint == f"No engine solves it together with {other[engine]} yet: " + (
        "remove one of them."
    )


def test_every_key_of_an_optimization_model_is_core_or_a_feature() -> None:
    schema = model_schema()
    keys = set(schema["properties"]) - PROCESS_ONLY
    for name in OPTIMIZATION_DEFS:
        keys |= set(schema["$defs"][name].get("properties", {}))
    declared = CORE_KEYS | {key for keys_of in FEATURE_KEYS.values() for key in keys_of}
    assert keys - declared == set()


def test_scip_takes_the_solver_settings_as_its_limits(tmp_path: Path) -> None:
    model = load(with_solver())
    assert model.program is not None
    assert driver_input(model.program)["limits"] == {"time_limit": 30.0, "mip_gap": 0.01}
    adapter = ScipAdapter()
    adapter.translate(model, None, tmp_path)

    adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None
    assert solution["settings"] == {"time_limit": 30.0, "mip_gap": 0.01}
    assert solution["status"] == "optimal"


def test_a_process_model_uses_no_optimization_feature() -> None:
    document = json.loads(
        (BENCHMARKS.parent / "examples" / "coffee_shop.json").read_text(encoding="utf-8")
    )
    assert features_used(load(document)) == {}


def test_an_expression_only_in_a_constraint_is_found_there() -> None:
    document = case("hs71")
    document["objective"] = {"sense": "minimize", "linear": {"x1": 1}}
    assert features_used(load(document))["expression"] == ("constraints", 0, "expression")
