"""A package outside the repository adds a domain (#604, #901): a model of it loads, is checked
and edited, runs and shows its results, with no change to Ithax."""

import json
from pathlib import Path
from typing import Any

from extensions import install, run_with

SOURCE = Path(__file__).with_name("tank_domain.py.txt").read_text(encoding="utf-8")
DEPOTS = Path(__file__).with_name("depot_domain.py.txt").read_text(encoding="utf-8")
#: What both scripts begin and end with: a service, and a run waited for.
SERVICE = """
import json, logging, time
from pathlib import Path
from starlette.testclient import TestClient
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig

def finished(client, run):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        state = client.get(f"/v1/runs/{run['run_id']}").json()
        if state["state"] in ("done", "failed", "cancelled"):
            break
        time.sleep(0.1)
    return state

def main():
    logging.disable()
    found = {}
    folders = {"config_dir": Path(FOLDER) / "c", "data_dir": Path(FOLDER) / "d"}
    config = ServiceConfig(port=8765, token="t", **folders)
    with TestClient(create_app(config), base_url="http://127.0.0.1:8765") as client:
        client.headers["Authorization"] = "Bearer t"
STEPS
    print(json.dumps(found))

if __name__ == "__main__":
    main()
"""
TANK = """\
        found["problems"] = client.get("/v1/engines/problems").json()
        found["domain"] = client.get("/v1/schema").json()["x-domains"]["tank"]
        made = client.post("/v1/projects", json={"name": "Tank", "domain": "tank"}).json()
        project = f"/v1/projects/{made['id']}"
        parameters = {"edit": "set_parameter", "id": "start", "type": "number", "value": 64}
        settings = {"level": {"$param": "start"}, "drain": 2}
        block = {"edit": "add_component", "id": "tub", "type": "tank", "params": settings}
        body = {"edits": [parameters, block], "base_revision": 0}
        found["added"] = client.post(f"{project}/model/edits", json=body).json()
        found["wrong"] = client.post(f"{project}/validate").json()
        slower = {"edit": "set_setting", "id": "tub", "path": "/drain", "value": 0.5}
        half = {"edit": "set_scenario", "experiment_id": "base", "id": "half", "set": {"start": 32}}
        body = {"edits": [slower, half], "base_revision": 1}
        found["mended"] = client.post(f"{project}/model/edits", json=body).json()
        run = client.post(f"{project}/runs", json={"experiment_id": "base"}).json()
        found["started"] = run
        found["state"] = finished(client, run)
        found["results"] = client.get(f"/v1/runs/{run['run_id']}/summary").json()
"""
DEPOT = """\
        found["problems"] = client.get("/v1/engines/problems").json()
        found["domain"] = client.get("/v1/schema").json()["x-domains"]["depots"]
        made = client.post("/v1/projects", json={"name": "D", "domain": "depots"}).json()
        project = f"/v1/projects/{made['id']}"
        found["new"] = client.post(f"{project}/validate").json()
        wrong = {"dist": "uniform", "min": "9 s", "max": "1 s"}
        blocks = [
            {"edit": "add_component", "id": name, "type": "depot", "params": {"at": at}}
            for name, at in (("west", 0), ("middle", 4), ("east", 10))
        ]
        blocks[0]["params"]["handling"] = wrong
        body = {"edits": blocks, "base_revision": 0}
        found["added"] = client.post(f"{project}/model/edits", json=body).json()
        right = {"dist": "uniform", "min": "1 s", "max": "9 s"}
        mend = {"edit": "set_setting", "id": "west", "path": "/handling", "value": right}
        body = {"edits": [mend], "base_revision": 1}
        found["mended"] = client.post(f"{project}/model/edits", json=body).json()
        found["named"] = client.post(f"{project}/runs", json={"experiment_id": "base"}).json()
        run = client.post(f"{project}/runs", json={}).json()
        found["state"] = finished(client, run)
        found["results"] = client.get(f"/v1/runs/{run['run_id']}/summary").json()
"""


def found_by(folder: Path, steps: str) -> dict[str, Any]:
    """What a service with the packages of ``folder`` gave for ``steps``."""
    script = SERVICE.replace("STEPS\n", steps).replace("FOLDER", repr(str(folder)))
    found: dict[str, Any] = json.loads(run_with(folder, script))
    return found


def test_a_package_adds_a_domain_with_one_block(tmp_path: Path) -> None:
    install(tmp_path, "tank_domain", SOURCE, {"drainer": "Drainer"}, {"tank": "DOMAIN"})
    found = found_by(tmp_path, TANK)
    assert found["problems"] == []
    assert found["domain"]["component_types"] == ["tank"]
    for wrong in (found["added"], found["wrong"]):
        assert [issue["code"] for issue in wrong["issues"]] == ["E900"]
    assert found["mended"]["issues"] == []
    assert (found["state"]["state"], found["state"]["error"]) == ("done", None)
    summary = found["results"]["summary"]
    assert summary["fidelity_label"] == "Standard: step 1 h, 10 h"
    metrics = summary["scenarios"]["half"]["metrics"]
    assert metrics["tub.level.final"]["mean"] == 32 / 2**10
    assert metrics["tub.level.max"]["mean"] == 32


def test_a_package_adds_a_domain_that_is_solved_once(tmp_path: Path) -> None:
    """No experiments, as vehicle routing has none; a distribution is checked as in any model."""
    install(tmp_path, "depot_domain", DEPOTS, {"nearest": "Nearest"}, {"depots": "DOMAIN"})
    found = found_by(tmp_path, DEPOT)
    assert found["problems"] == []
    assert found["domain"]["experiment_kind"] is None
    assert found["new"]["issues"] == []
    [issue] = found["added"]["issues"]
    assert (issue["code"], issue["path"]) == ("E160", "/components/0/params/handling/min")
    assert found["mended"]["issues"] == []
    assert "this model has no experiments" in str(found["named"])
    assert (found["state"]["state"], found["state"]["error"]) == ("done", None)
    summary = found["results"]["summary"]
    assert (summary["depot"], summary["distance"]) == ("middle", 10)
    assert found["results"]["findings"] == []
