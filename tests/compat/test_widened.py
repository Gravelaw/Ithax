"""Compatibility the other way: a file a released version refused, and this one opens.

E171 refused a ``search`` in an experiment that lists scenarios until #254 (M18): such a
file now loads with zero errors and runs a search within each scenario. Its code stays
retired for that case and is not reused (spec 1 "Validation issues").
"""

import copy
import json
from pathlib import Path
from typing import Any

from ithax.engines.process.adapter import ProcessAdapter
from ithax.model.loading import load_document
from ithax.runs.manager import run_experiment

ROOT = Path(__file__).resolve().parents[2]


def search_with_scenarios() -> dict[str, Any]:
    """The how-many-machines template, short, with two scenarios beside its search."""
    document: dict[str, Any] = json.loads(
        (ROOT / "templates" / "how_many_machines" / "model.json").read_text(encoding="utf-8")
    )
    document = copy.deepcopy(document)
    experiment = document["experiments"][0]
    experiment.update({"length": "20 h", "warmup": "1 h", "replications": 2})
    experiment["search"]["replications"] = 2
    experiment["scenarios"] = [{"id": "one", "set": {}}, {"id": "two", "set": {}}]
    return document


def test_a_search_with_scenarios_once_e171_loads_and_runs(tmp_path: Path) -> None:
    result = load_document(search_with_scenarios())
    assert not result.errors, [issue.as_dict() for issue in result.errors]
    assert result.model is not None
    outcome = run_experiment(ProcessAdapter(), result.model, "base", tmp_path)
    assert outcome.state == "done" and outcome.summary is not None
    assert list(outcome.summary["searches"]) == ["one", "two"]
