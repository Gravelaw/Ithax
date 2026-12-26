"""Whether a project's model is still the one a run ran (spec 3 ``GET .../summary``; #592)."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.service.model_changed import model_changed

SHOP = Path(__file__).resolve().parents[2] / "examples" / "coffee_shop.json"


def shop() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(SHOP.read_text(encoding="utf-8"))
    document["experiments"].append({**document["experiments"][0], "id": "other"})
    return document


def compared(tmp_path: Path, ran: Any, now: Any) -> bool | None:
    for name, document in (("run", ran), ("project", now)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "model.json").write_text(json.dumps(document), encoding="utf-8")
    return model_changed(tmp_path / "run", tmp_path / "project", "base")


def test_a_model_written_another_way_is_the_same(tmp_path: Path) -> None:
    document = shop()
    now = {key: document[key] for key in reversed(document)}
    now["format_version"] = "0.9"
    now["meta"] = {"name": "Another name"}
    now["components"] = copy.deepcopy(document["components"])
    now["components"][1].update(ui={"x": 3, "y": 4}, label="The till")
    now["parameters"] = copy.deepcopy(document["parameters"])
    now["parameters"]["tills"]["description"] = "How many tills are open"
    now["experiments"] = [
        document["experiments"][0],
        {**document["experiments"][1], "replications": 7},
    ]
    now["run"] = {**document["run"], "target": "remote"}
    assert compared(tmp_path, document, now) is False


@pytest.mark.parametrize("part", ["parameters", "components", "experiments", "run", "constraints"])
def test_a_change_of_what_the_run_read_is_told(tmp_path: Path, part: str) -> None:
    now = shop()
    if part == "parameters":
        now["parameters"]["tills"]["value"] = 2
    elif part == "components":
        now["components"][1]["params"]["service"]["mean"] = "2 min"
    elif part == "experiments":
        now["experiments"][0]["replications"] = 31
    elif part == "run":
        now["run"]["fidelity"] = "sketch"
    else:
        now["constraints"] = [{"id": "c", "metric": "till.wait.mean", "op": "<=", "value": 60}]
    assert compared(tmp_path, shop(), now) is True


@pytest.mark.parametrize("now", [[], {"domain": "chain", "chain": {}}], ids=["not one", "chain"])
def test_what_cannot_be_compared_is_not_told(tmp_path: Path, now: Any) -> None:
    assert compared(tmp_path, shop(), now) is None


def test_a_project_without_a_model_is_not_compared(tmp_path: Path) -> None:
    assert model_changed(tmp_path, tmp_path, None) is None
