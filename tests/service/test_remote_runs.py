"""Remote runs through the service (M22, #434): the remote host is a setting read at start,
``POST .../runs`` with ``target`` ``remote`` (or a file whose ``run.target`` is ``remote``)
runs on it, and E172 refuses a run only when no host is set or the host fails the check.
The host is reached through the stand-in ``ssh`` of ``tests/runs/fake_ssh.py``, which runs
each command on this machine."""

import json
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from ithax.runs.manifest import read_manifest
from ithax.runs.remote import RemoteHost, RemoteTarget, Ssh
from ithax.service import run_service
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.hardware import SETTINGS_FILE
from service.service_support import AUTH, BASE_URL, assert_error
from service.test_runs import FINAL, folder_of, project, run_folder, shop, start, wait_state

FAKE_SSH = Path(__file__).resolve().parents[1] / "runs" / "fake_ssh.py"


def remote_client(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, host: Path, destination: str
) -> TestClient:
    """A service whose settings name ``destination`` as the remote host, reached through
    the stand-in ``ssh``."""

    def through_fake_ssh(found: RemoteHost) -> RemoteTarget:
        return RemoteTarget(found, Ssh(program=(sys.executable, str(FAKE_SSH))))

    monkeypatch.setattr(run_service, "RemoteTarget", through_fake_ssh)
    config.config_dir.mkdir(parents=True, exist_ok=True)
    remote = {"destination": destination, "python": sys.executable, "folder": str(host)}
    (config.config_dir / SETTINGS_FILE).write_text(json.dumps({"remote": remote}), "utf-8")
    return TestClient(create_app(config), base_url=BASE_URL, headers=AUTH)


@pytest.fixture
def remote(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[TestClient]:
    with remote_client(config, monkeypatch, tmp_path / "host", "testhost") as client:
        yield client


def test_a_request_for_remote_runs_on_the_host(remote: TestClient, tmp_path: Path) -> None:
    pid = project(remote, shop("simpy"))
    rid = start(remote, pid, {"experiment_id": "base", "target": "remote"})
    assert wait_state(remote, rid, *FINAL)["state"] == "done"
    manifest = read_manifest(run_folder(remote, pid, rid))
    assert manifest["target"] == "remote" and manifest["host"] == "testhost"
    assert remote.get(f"/v1/runs/{rid}/summary").status_code == 200
    assert list((tmp_path / "host" / rid).iterdir()) == []


def test_a_file_naming_remote_runs_on_the_host(remote: TestClient) -> None:
    model = shop("simpy")
    model["run"]["target"] = "remote"
    pid = project(remote, model)
    rid = start(remote, pid)
    assert wait_state(remote, rid, *FINAL)["state"] == "done"
    assert read_manifest(run_folder(remote, pid, rid))["target"] == "remote"


def test_a_host_that_fails_the_check_is_422_with_e172(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with remote_client(config, monkeypatch, tmp_path / "host", "unreachable") as client:
        pid = project(client, shop("simpy"))
        response = client.post(
            f"/v1/projects/{pid}/runs", json={"experiment_id": "base", "target": "remote"}
        )
        assert response.status_code == 422
        assert_error(response.json(), "E172")
        assert "could not connect" in response.json()["issues"][0]["message"]
        assert list((folder_of(client, pid) / "runs").iterdir()) == []


def test_without_a_remote_host_remote_is_not_configured(client: TestClient) -> None:
    pid = project(client, shop("simpy"))
    response = client.post(
        f"/v1/projects/{pid}/runs", json={"experiment_id": "base", "target": "remote"}
    )
    assert response.status_code == 422
    issue = response.json()["issues"][0]
    assert issue["code"] == "E172" and issue["path"] == "/target"
    assert "not configured" in issue["message"] and "Settings" in issue["hint"]
