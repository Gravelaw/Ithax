"""Remote runs through the service (M22, #434): the remote host is a setting read at start,
``POST .../runs`` with ``target`` ``remote`` (or a file whose ``run.target`` is ``remote``)
runs on it, and E172 refuses a run only when no host is set or the host fails the check.
The host is reached through the stand-in ``ssh`` of ``tests/runs/fake_ssh.py``, which runs
each command on this machine."""

import json
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from ithax.model import data as data_module
from ithax.runs import remote as remote_module
from ithax.runs.host_folders import HostFolders
from ithax.runs.manifest import read_manifest
from ithax.runs.remote import HostChecks, RemoteHost, RemoteTarget, Ssh
from ithax.service import run_service
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.hardware import SETTINGS_FILE
from processes import processes_naming
from service.service_support import AUTH, BASE_URL, assert_error
from service.test_runs import (
    FINAL,
    folder_of,
    project,
    run_folder,
    shop,
    start,
    two_cafes,
    wait_state,
)

FAKE_SSH = Path(__file__).resolve().parents[1] / "runs" / "fake_ssh.py"


def remote_client(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, host: Path, destination: str
) -> TestClient:
    """A service whose settings name ``destination`` as the remote host, reached through
    the stand-in ``ssh``."""

    checked = run_service._Checked

    def through_fake_ssh(
        found: RemoteHost, folders: HostFolders, checks: HostChecks
    ) -> RemoteTarget:
        return checked(found, folders, checks, Ssh(program=(sys.executable, str(FAKE_SSH))))

    monkeypatch.setattr(run_service, "_Checked", through_fake_ssh)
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


def test_the_system_names_the_host_in_use_until_the_restart(remote: TestClient) -> None:
    """The review of #746: runs go to the host read at start, not the one stored since."""
    stored = remote.put("/v1/settings", json={"remote": {"destination": "me@other"}})
    assert stored.json()["settings"]["remote"]["destination"] == "me@other"
    assert remote.get("/v1/system").json()["remote_host"] == "testhost"
    pid = project(remote, shop("simpy"))
    rid = start(remote, pid, {"experiment_id": "base", "target": "remote"})
    assert wait_state(remote, rid, *FINAL)["host"] == "testhost"


def test_a_service_removes_what_the_one_before_it_left_on_the_host(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """#666: the records are the service's own, so they outlive it, in any project."""
    records = config.config_dir / run_service.HOST_FOLDERS
    left = tmp_path / "host" / "20261224T101500-ABCDEF" / "1"
    (left / "engine").mkdir(parents=True)
    HostFolders(records).use("testhost", str(left))  # and that service ended
    with remote_client(config, monkeypatch, tmp_path / "host", "testhost") as client:
        pid = project(client, shop("simpy"))
        rid = start(client, pid, {"experiment_id": "base", "target": "remote"})
        assert wait_state(client, rid, *FINAL)["state"] == "done"
    assert not left.exists()
    assert list(records.iterdir()) == []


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
        assert "unreachable" not in response.text  # the destination: an assistant reads this
        assert list((folder_of(client, pid) / "runs").iterdir()) == []


def test_without_a_remote_host_remote_is_not_configured(client: TestClient) -> None:
    pid = project(client, shop("simpy"))
    response = client.post(
        f"/v1/projects/{pid}/runs", json={"experiment_id": "base", "target": "remote"}
    )
    assert response.status_code == 422
    issue = response.json()["issues"][0]
    assert issue["code"] == "E172" and issue["path"] == "/target"
    assert "not configured" in issue["message"] and "restart" in issue["hint"]


#: How long a request may take while another request's host check hangs: well under the
#: check's limit (``CHECK_TIMEOUT_S``, patched to 4 s below), well above a normal answer.
PROMPT_S = 1.5


def test_a_host_check_that_hangs_holds_up_no_other_request(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The review of #493: the host's check (ssh, up to ``CHECK_TIMEOUT_S``) runs outside
    the service-wide submit lock and the project's hold, so while it hangs a local run
    starts on another project and this project's model reads at once; the remote request
    then ends with E172."""
    monkeypatch.setattr(remote_module, "CHECK_TIMEOUT_S", 4.0)
    with remote_client(config, monkeypatch, tmp_path / "host", "silent") as client:
        pid, other = project(client, shop("simpy")), project(client, shop("simpy"))
        answers: list[int] = []
        body = {"experiment_id": "base", "target": "remote"}
        asking = threading.Thread(
            target=lambda: answers.append(
                client.post(f"/v1/projects/{pid}/runs", json=body).status_code
            )
        )
        asking.start()
        deadline = time.monotonic() + 10
        while not processes_naming("fake_ssh.py", "silent"):  # bound: the 10 s deadline
            assert time.monotonic() < deadline
            time.sleep(0.02)  # sleep: polling for the hanging check, with a deadline
        began = time.monotonic()
        start(client, other)
        assert time.monotonic() - began < PROMPT_S
        began = time.monotonic()
        assert client.get(f"/v1/projects/{pid}/model").status_code == 200
        assert time.monotonic() - began < PROMPT_S
        asking.join(30)
        assert not asking.is_alive() and answers == [422]


def test_a_chain_member_s_host_check_holds_up_no_model_read(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Review of #525: a chain's member is made in the project's hold, but its host check
    runs outside it, so while a remote member's check hangs the project's model reads at
    once; the member is then refused (E172) and the chain fails with it."""
    monkeypatch.setattr(remote_module, "CHECK_TIMEOUT_S", 4.0)
    chain = two_cafes()
    chain["models"][0]["model"]["run"]["target"] = "remote"
    with remote_client(config, monkeypatch, tmp_path / "host", "silent") as client:
        pid = project(client, chain)
        rid = start(client, pid, {})
        deadline = time.monotonic() + 10
        while not processes_naming("fake_ssh.py", "silent"):  # bound: the 10 s deadline
            assert time.monotonic() < deadline
            time.sleep(0.02)  # sleep: polling for the hanging check, with a deadline
        began = time.monotonic()
        assert client.get(f"/v1/projects/{pid}/model").status_code == 200
        assert time.monotonic() - began < PROMPT_S
        ended = wait_state(client, rid, *FINAL)
        assert (ended["state"], ended["error"]["code"]) == ("failed", "E172")
        assert ended["error"]["path"] == "/models/0/model/run/target"


def test_a_chain_stopped_during_its_host_check_is_interrupted(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Second review of #591: the stop ends the check, and the chain ends E191, not E172."""
    chain = two_cafes()
    chain["models"][0]["model"]["run"]["target"] = "remote"
    with remote_client(config, monkeypatch, tmp_path / "host", "silent") as client:
        rid = start(client, project(client, chain), {})
        runs = client.app.state.service.runs  # type: ignore[attr-defined]
        deadline = time.monotonic() + 10
        while runs.host_checks.running == 0:  # bound: the 10 s deadline
            assert time.monotonic() < deadline
            time.sleep(0.02)  # sleep: polling for the hanging check, with a deadline
        runs.stop()
        ended = wait_state(client, rid, *FINAL)
        assert (ended["state"], ended["error"]["code"]) == ("failed", "E191")


def counting_checks(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Each check of the host that reaches ``ssh``, by the adapter it was for."""
    made: list[str] = []
    original = RemoteTarget.check

    def check(self: RemoteTarget, adapter: Any, *, requested: bool = False) -> Any:
        made.append(adapter.name)
        return original(self, adapter, requested=requested)

    monkeypatch.setattr(RemoteTarget, "check", check)
    return made


def test_the_host_is_checked_once_per_request(
    remote: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second review of #493: the check made outside the holds is the one ``create``
    uses, so ``ssh`` is not reached again under them."""
    made = counting_checks(monkeypatch)
    pid = project(remote, shop("simpy"))
    rid = start(remote, pid, {"experiment_id": "base", "target": "remote"})
    assert made == ["simpy"]
    assert wait_state(remote, rid, *FINAL)["state"] == "done"


def test_each_remote_chain_member_has_its_own_host_check(
    remote: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #525: a chain's members are checked one by one, each when it is made, so a
    host that went down or changed between members refuses the later one (E172), not its
    transfer; the submit's check stood in for every member before."""
    made = counting_checks(monkeypatch)
    chain = two_cafes()
    for member in chain["models"]:
        member["model"]["run"]["target"] = "remote"
    pid = project(remote, chain)
    rid = start(remote, pid, {})
    ended = wait_state(remote, rid, *FINAL)
    assert ended["state"] == "done", ended["error"]
    assert made == ["simpy", "simpy"]


def test_a_remote_chain_member_is_reused_with_no_host_check(
    remote: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #525: the reuse check of a remote member is made with the host set, or it
    refuses the member and nothing is reused; it reaches no host itself."""
    chain = two_cafes()
    for member in chain["models"]:
        member["model"]["run"]["target"] = "remote"
    pid = project(remote, chain)
    first = start(remote, pid, {})
    assert wait_state(remote, first, *FINAL)["state"] == "done"
    made = counting_checks(monkeypatch)
    again = start(remote, pid, {})
    ended = wait_state(remote, again, *FINAL)
    assert ended["state"] == "done", ended["error"]
    reused, fed = ended["chain"]["members"]
    assert (reused["reused"], fed["reused"]) == (True, False)
    assert made == ["simpy"]  # the fed member's check only


def test_a_run_refused_for_another_reason_never_reaches_the_host(
    config: ServiceConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The second review of #493: spec 1 checks the host after every other check, so an
    experiment the model does not have is refused at once, with no ``ssh``, even when the
    host would not answer."""
    monkeypatch.setattr(remote_module, "CHECK_TIMEOUT_S", 4.0)
    made = counting_checks(monkeypatch)
    with remote_client(config, monkeypatch, tmp_path / "host", "silent") as client:
        pid = project(client, shop("simpy"))
        began = time.monotonic()
        response = client.post(
            f"/v1/projects/{pid}/runs", json={"experiment_id": "nope", "target": "remote"}
        )
        assert time.monotonic() - began < PROMPT_S
        assert response.status_code == 400
        assert_error(response.json(), "E184")
    assert made == []


@pytest.mark.parametrize("target", ["local", "remote"])
def test_a_run_reads_its_columns_once_with_a_remote_host_set(
    remote: TestClient, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    """The third review of #493: the check before the holds goes through every other check
    only for a ``remote`` run. A run on either target decodes its data file once, a remote
    one before its host is checked (#655)."""
    done: list[str] = []
    original = data_module.columns_of

    def columns_of(entry: Any, raw: bytes, names: Any) -> Any:
        done.append("read")
        return original(entry, raw, names)

    monkeypatch.setattr("ithax.runs.column_reads.columns_of", columns_of)
    checks = counting_checks(monkeypatch)
    model = shop("simpy")
    model["components"][1]["params"]["service"] = {
        "dist": "empirical",
        "data": {"file": "times.csv", "column": "minutes"},
    }
    pid = project(remote)
    files = {"file": ("times.csv", b"minutes\n1\n2\n")}
    given = remote.post(
        f"/v1/projects/{pid}/data", files=files, data={"units": '{"minutes":"min"}'}
    )
    assert given.status_code == 200, given.text
    assert remote.put(f"/v1/projects/{pid}/model", content=json.dumps(model)).status_code == 200
    rid = start(remote, pid, {"experiment_id": "base", "target": target})
    assert done == ["read"] and checks == (["simpy"] if target == "remote" else [])
    assert wait_state(remote, rid, *FINAL)["state"] == "done"


def test_a_start_reads_changing_files_as_often_with_a_remote_host_set(
    remote: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of PR #708: the check before the holds and the creation share one count."""
    pid = project(remote)
    minutes = iter(range(1, 100))

    def give() -> None:
        raw = f"minutes\n{next(minutes)}\n".encode()
        units = {"units": '{"minutes":"min"}'}
        url = f"/v1/projects/{pid}/data"
        given = remote.post(url, files={"file": ("times.csv", raw)}, data=units)
        assert given.status_code == 200, given.text

    done: list[str] = []
    original = data_module.columns_of

    def columns_of(entry: Any, raw: bytes, names: Any) -> Any:
        done.append("read")
        if len(done) != 2:  # the second is the check's last: it finds the file unchanged
            give()
        return original(entry, raw, names)

    check = RemoteTarget.check

    def changed(self: RemoteTarget, adapter: Any, *, requested: bool = False) -> Any:
        done.append("host")
        give()
        return check(self, adapter, requested=requested)

    monkeypatch.setattr("ithax.runs.column_reads.columns_of", columns_of)
    monkeypatch.setattr(RemoteTarget, "check", changed)
    give()
    model = shop("simpy")
    data = {"file": "times.csv", "column": "minutes"}
    model["components"][1]["params"]["service"] = {"dist": "empirical", "data": data}
    assert remote.put(f"/v1/projects/{pid}/model", content=json.dumps(model)).status_code == 200
    body = {"experiment_id": "base", "target": "remote"}
    refused = remote.post(f"/v1/projects/{pid}/runs", json=body)
    assert refused.status_code == 422, refused.text
    assert_error(refused.json(), "E189")
    assert done == ["read", "read", "host", "read"]
    assert len(done) - 1 == run_service.MOST_READS
