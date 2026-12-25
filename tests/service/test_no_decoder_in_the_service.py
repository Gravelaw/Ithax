"""A running service loads no third-party decoder while it imports, fits, validates, runs and
shows results (#561; spec 3 "Service rules", Outside files are decoded outside the service).
``watched_service.py`` writes down each one its process loads; the children do the decoding.
Where the code may name one is ``tests/test_conventions.py``'s."""

import io
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.service.discovery import read_service_file
from ithax.service.hardware import SETTINGS_FILE
from platforms import posix_only
from processes import KILL, kill_quietly
from service.test_runs import FINAL, search_model, shop
from service.watched_service import VARIABLE

HERE = Path(__file__).resolve().parent
FAKE_SSH = HERE.parent / "runs" / "fake_ssh.py"


class Watched:
    """``watched_service.py`` as a process, its ``ssh`` the stand-in, and a client of it."""

    def __init__(self, folder: Path) -> None:
        self.log = folder / "decoders"
        self.log.touch()
        config, programs = folder / "config", folder / "bin"
        config.mkdir()
        programs.mkdir()
        host = {"destination": "testhost", "python": sys.executable, "folder": str(folder / "h")}
        (config / SETTINGS_FILE).write_text(json.dumps({"remote": host}), "utf-8")
        ssh = programs / "ssh"
        ssh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_SSH}" "$@"\n', "utf-8")
        ssh.chmod(0o755)
        path = os.pathsep.join((str(programs), os.environ["PATH"]))
        self.process = subprocess.Popen(
            [
                *(sys.executable, str(HERE / "watched_service.py")),
                *("--config-dir", str(config), "--data-dir", str(folder / "data")),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={**os.environ, VARIABLE: str(self.log), "PATH": path},
        )
        deadline = time.monotonic() + 60
        while (info := read_service_file(config)) is None:  # bound: the deadline
            assert self.process.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)  # sleep: polling for the service's file, with a deadline
        self.client = httpx2.Client(
            base_url=f"http://127.0.0.1:{info.port}/v1",
            headers={"Authorization": f"Bearer {info.token}"},
            trust_env=False,
            timeout=120,
        )

    def ask(self, method: str, path: str, **sent: Any) -> Any:
        answer = self.client.request(method, path, **sent)
        assert answer.status_code in (200, 202), answer.text
        return answer.json()

    def project(self, model: Any, domain: str = "process") -> str:
        pid: str = self.ask("POST", "/projects", json={"name": "P", "domain": domain})["id"]
        self.ask("PUT", f"/projects/{pid}/model", content=json.dumps(model))
        return pid

    def run(self, pid: str, **body: str) -> str:
        """A run of ``pid`` to its end, its summary and its table read."""
        self.ask("POST", f"/projects/{pid}/validate")
        rid: str = self.ask("POST", f"/projects/{pid}/runs", json=body)["run_id"]
        deadline = time.monotonic() + 120
        while (found := self.ask("GET", f"/runs/{rid}"))["state"] not in FINAL:  # bound: deadline
            assert time.monotonic() < deadline
            time.sleep(0.05)  # sleep: polling the run's state, with a deadline
        assert found["state"] == "done", found
        self.ask("GET", f"/runs/{rid}/summary")
        assert self.ask("GET", f"/runs/{rid}/tables/replications")
        return rid

    def loaded(self) -> list[str]:
        return self.log.read_text("utf-8").splitlines()


@pytest.fixture
def watched(tmp_path: Path) -> Iterator[Watched]:
    service = Watched(tmp_path)
    try:
        yield service
    finally:
        service.client.close()
        service.process.send_signal(signal.SIGTERM)
        try:
            service.process.wait(30)
        finally:
            kill_quietly(service.process.pid, KILL)


def workbook() -> bytes:
    book, raw = openpyxl.Workbook(), io.BytesIO()
    for row in (["minutes"], [1.0], [2.0], [4.0]):
        book.active.append(row)
    book.save(raw)
    return raw.getvalue()


def parquet() -> bytes:
    raw = io.BytesIO()
    pq.write_table(pa.table({"minutes": [1.0, 2.0, 4.0]}), raw)
    return raw.getvalue()


@posix_only("its remote host is a shell script in the place of ssh")
def test_a_running_service_loads_no_decoder(watched: Watched) -> None:
    pid = watched.project(shop("simpy"))
    for name, raw in (("times.xlsx", workbook()), ("times.parquet", parquet())):
        units = {"units": '{"minutes": "min"}'}
        watched.ask("POST", f"/projects/{pid}/data", files={"file": (name, raw)}, data=units)
        fit = {"column": "minutes"}
        watched.ask("POST", f"/projects/{pid}/data/{name}/fit", json=fit)
    watched.run(pid, experiment_id="base")
    watched.run(pid, experiment_id="base", target="remote")
    dose = json.loads((HERE.parents[1] / "templates/drug_infusion/model.json").read_text("utf-8"))
    watched.run(
        watched.project(dose, "system_dynamics"), experiment_id=dose["experiments"][0]["id"]
    )
    search = search_model()
    watched.run(watched.project(search), experiment_id=search["experiments"][0]["id"])
    assert watched.loaded() == []

    # A run's data column is read in a child and copied to the run's folder by the service.
    model = shop("simpy")
    column = {"file": "times.xlsx", "column": "minutes"}
    model["components"][1]["params"]["service"] = {"dist": "empirical", "data": column}
    watched.ask("PUT", f"/projects/{pid}/model", content=json.dumps(model))
    watched.run(pid, experiment_id="base")
    loaded = [line.split() for line in watched.loaded()]
    assert "pyarrow.parquet" in {name for name, _ in loaded}
    assert {asked for _, asked in loaded} == {"ithax.runs.snapshots.write_snapshots"}
