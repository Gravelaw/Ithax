"""An installed package with broken engines changes nothing but its own absence (#816)."""

import json
from pathlib import Path

from engine_names import ENGINE_NAMES
from extensions import install, run_with

BROKEN = """
from dataclasses import replace
from ithax.engines.process.adapter import ProcessAdapter

class Tides(ProcessAdapter):
    name = "tides"
    def capabilities(self):
        return replace(super().capabilities(), domains=("tides",))

class Simpy(ProcessAdapter):
    pass

class Second(ProcessAdapter):
    name = "second"
"""
SCRIPT = """
import json, logging
from pathlib import Path
from starlette.testclient import TestClient
from ithax.engines.registry import installed
from ithax.model.loading import load_text
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig

logging.disable()
shop = json.loads(Path("examples/coffee_shop.json").read_text("utf-8"))
tides = {**shop, "domain": "tides"}
found = {
    "engines": list(installed().adapters),
    "codes": [[i.code for i in load_text(json.dumps(m)).errors] for m in (shop, tides)],
}
folders = {"config_dir": Path(FOLDER) / "c", "data_dir": Path(FOLDER) / "d"}
config = ServiceConfig(port=8765, token="t", **folders)
with TestClient(create_app(config), base_url="http://127.0.0.1:8765") as client:
    answer = client.get("/v1/engines/problems", headers={"Authorization": "Bearer t"})
    found["problems"] = answer.json()
print(json.dumps(found))
"""


def test_a_package_with_broken_engines_is_refused_by_name(tmp_path: Path) -> None:
    engines = {"tides": "Tides", "simpy": "Simpy", "second": "Second"}
    install(tmp_path, "broken_engines", BROKEN, engines, {"tides": "Tides"})
    found = json.loads(run_with(tmp_path, SCRIPT.replace("FOLDER", repr(str(tmp_path)))))
    assert found["engines"] == sorted([*ENGINE_NAMES, "second"])
    # The shop names no engine, and a second one of its domain is installed.
    assert found["codes"] == [[], ["E102"]]
    problems = found["problems"]
    assert [problem["code"] for problem in problems] == ["E103", "E103", "E103"]
    assert all("broken_engines 1.0" in problem["message"] for problem in problems)
    assert "Ithax's own engine has this name" in problems[1]["message"]
    assert "The domain extension 'tides'" in problems[0]["message"]
    assert "Ithax has no domain 'tides'" in problems[2]["message"]
