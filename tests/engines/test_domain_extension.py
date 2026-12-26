"""A package outside the repository adds a domain (#604, #901): a model of it loads, is checked
and edited, runs and shows its results, with no change to Ithax."""

import json
from pathlib import Path

from extensions import install, run_with

SOURCE = Path(__file__).with_name("tank_domain.py.txt").read_text(encoding="utf-8")
SCRIPT = """
import json, logging, time
from pathlib import Path
from starlette.testclient import TestClient
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig

def main():
    logging.disable()
    found = {}
    folders = {"config_dir": Path(FOLDER) / "c", "data_dir": Path(FOLDER) / "d"}
    config = ServiceConfig(port=8765, token="t", **folders)
    with TestClient(create_app(config), base_url="http://127.0.0.1:8765") as client:
        client.headers["Authorization"] = "Bearer t"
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
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            state = client.get(f"/v1/runs/{run['run_id']}").json()
            if state["state"] in ("done", "failed", "cancelled"):
                break
            time.sleep(0.1)
        found["state"] = state
        found["results"] = client.get(f"/v1/runs/{run['run_id']}/summary").json()
    print(json.dumps(found))

if __name__ == "__main__":
    main()
"""


def test_a_package_adds_a_domain_with_one_block(tmp_path: Path) -> None:
    install(tmp_path, "tank_domain", SOURCE, {"drainer": "Drainer"}, {"tank": "DOMAIN"})
    found = json.loads(run_with(tmp_path, SCRIPT.replace("FOLDER", repr(str(tmp_path)))))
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
