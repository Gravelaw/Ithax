"""``POST /v1/settings/remote/check`` (#591; spec 3 "Remote host"): what a host that is typed in
Settings answers, before it is stored. ``ssh`` is the stand-in of ``tests/runs/fake_ssh.py``,
first on ``PATH``."""

import os
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

import ithax
from ithax.engines import registry
from platforms import posix_only
from service.service_support import assert_error

FAKE_SSH = Path(__file__).resolve().parents[1] / "runs" / "fake_ssh.py"
CHECK = "/v1/settings/remote/check"

pytestmark = posix_only("its ssh is a shell script")


@pytest.fixture(autouse=True)
def _ssh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "bin"
    folder.mkdir()
    script = folder / "ssh"
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_SSH}" "$@"\n', "utf-8")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


def ask(client: TestClient, destination: str) -> object:
    response = client.post(CHECK, json={"destination": destination, "python": sys.executable})
    assert response.status_code == 200, response.text
    return response.json()


def test_a_host_that_works_tells_its_processors(client: TestClient) -> None:
    before = client.get("/v1/settings").json()
    assert ask(client, "testhost") == {
        "problem": None,
        "cores": os.cpu_count() or 1,
        "lacks": [],
    }
    assert client.get("/v1/settings").json() == before  # nothing is stored


@pytest.mark.parametrize(
    ("destination", "problem"),
    [
        ("unreachable", "ssh could not connect or log in"),
        ("garbled", "Ithax did not answer there"),
    ],
)
def test_a_host_that_fails_says_why(client: TestClient, destination: str, problem: str) -> None:
    assert ask(client, destination) == {"problem": problem, "cores": None, "lacks": []}


def test_a_stopped_service_ends_the_check_and_its_ssh(app: FastAPI, client: TestClient) -> None:
    runs = app.state.service.runs
    answers: list[object] = []
    asking = threading.Thread(target=lambda: answers.append(ask(client, "silent")), daemon=True)
    asking.start()
    deadline = time.monotonic() + 20
    while runs.host_checks.running == 0 and time.monotonic() < deadline:
        time.sleep(0.01)  # sleep: until the check has started, at most the deadline
    runs.stop(1.0)
    assert runs.host_checks.running == 0  # its ssh was killed and reaped before the stop ended
    asking.join(20)
    assert answers == [{"problem": "the service is stopping", "cores": None, "lacks": []}]


def test_an_engine_of_another_version_there_is_named(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter = next(iter(registry.installed_adapters().values()))
    monkeypatch.setattr(type(adapter), "version", "0.0.1", raising=False)
    answer = ask(client, "testhost")
    assert isinstance(answer, dict)
    assert answer["problem"] is None and adapter.name in answer["lacks"]


def test_a_host_with_another_ithax_says_so(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ithax, "__version__", "9.9.9")
    answer = ask(client, "testhost")
    assert isinstance(answer, dict)
    assert "not 9.9.9" in answer["problem"]


@pytest.mark.parametrize(
    ("body", "path"),
    [
        ('{"destination": "-oProxyCommand=x"}', "/destination"),
        ('{"destination": "h", "user": "me"}', "/user"),
        ('{"python": "python3"}', ""),
        ("null", ""),
        ("[", ""),
    ],
)
def test_a_body_that_names_no_host_is_refused(
    client: TestClient, tmp_path: Path, body: str, path: str
) -> None:
    response = client.post(CHECK, content=body)
    assert response.status_code == 400
    assert_error(response.json(), "E184")
    assert path in [issue["path"] for issue in response.json()["issues"]]
