"""The remote target against a real sshd (spec 1's Phase 2 acceptance row: "A dummy adapter
passes through all five methods on the remote target", marker ``remote``; M22, #433).

The fixture starts a private OpenSSH server on a free port of ``127.0.0.1``, as the user
running the tests, with its own host key and a client key made for it (as root it needs
``/run/sshd``); a client ``ssh_config`` names it ``testhost``. The "host" is this machine
with this Python, and ``SetEnv``/``AcceptEnv`` carry ``ITHAX_TEST_ADAPTER`` and
``PYTHONPATH`` to it, so its worker knows the test adapters (``remote_site/``).
``scripts/check.sh`` leaves the marker out; CI runs ``pytest -m remote`` in the job
``remote``, which installs ``openssh-server``.
"""

import getpass
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest
from dummy_adapters import (
    RUN_RECORD,
    STEP_RECORD,
    DummyAdapter,
    IssueAdapter,
    PidAdapter,
    SlowAdapter,
)
from test_local_target import coffee_shop, file_bytes, log_text, wait_for

import ithax
from ithax.engines.adapter import EngineAdapter
from ithax.engines.registry import installed_adapters
from ithax.runs.host_folders import HostFolders
from ithax.runs.remote import RemoteHost, RemoteRun, RemoteTarget, Ssh
from ithax.runs.targets import LocalTarget, RunRefused

pytestmark = pytest.mark.remote

SSHD = shutil.which("sshd") or "/usr/sbin/sshd"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


def keygen(path: Path) -> None:
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(path)], check=True, timeout=30
    )


@pytest.fixture(scope="module")
def ssh_config(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A running private sshd; the client configuration that reaches it as ``testhost``."""
    if not Path(SSHD).exists():
        # CI's job `remote` sets ITHAX_REQUIRE_REMOTE=1: there a missing sshd fails.
        message = f"sshd is not installed ({SSHD}); the remote tests need openssh-server"
        if os.environ.get("ITHAX_REQUIRE_REMOTE") == "1":
            pytest.fail(message)
        pytest.skip(message)
    folder = tmp_path_factory.mktemp("sshd")
    keygen(folder / "host_key")
    keygen(folder / "client_key")
    shutil.copy(folder / "client_key.pub", folder / "authorized_keys")
    port = free_port()
    (folder / "sshd_config").write_text(
        f"Port {port}\nListenAddress 127.0.0.1\nHostKey {folder / 'host_key'}\n"
        f"AuthorizedKeysFile {folder / 'authorized_keys'}\nPidFile {folder / 'sshd.pid'}\n"
        "StrictModes no\nUsePAM no\nPasswordAuthentication no\n"
        "KbdInteractiveAuthentication no\nPubkeyAuthentication yes\n"
        "AcceptEnv ITHAX_TEST_ADAPTER PYTHONPATH\n",
        encoding="utf-8",
    )
    host_key = (folder / "host_key.pub").read_text(encoding="utf-8").strip()
    (folder / "known_hosts").write_text(f"[127.0.0.1]:{port} {host_key}\n", encoding="utf-8")
    # The host imports the same ithax as these tests, wherever it is installed from.
    source = str(Path(ithax.__file__).resolve().parents[1])
    python_path = os.pathsep.join([str(HERE / "remote_site"), str(HERE), source])
    (folder / "ssh_config").write_text(
        f"Host testhost\n  HostName 127.0.0.1\n  Port {port}\n  User {getpass.getuser()}\n"
        f"  IdentityFile {folder / 'client_key'}\n  IdentitiesOnly yes\n"
        f"  UserKnownHostsFile {folder / 'known_hosts'}\n"
        f"  SetEnv ITHAX_TEST_ADAPTER=DummyAdapter PYTHONPATH={python_path}\n",
        encoding="utf-8",
    )
    if os.geteuid() == 0:
        Path("/run/sshd").mkdir(exist_ok=True)
    server = subprocess.Popen([SSHD, "-D", "-e", "-f", str(folder / "sshd_config")])
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:  # bound: 10 s for the server to listen
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.05)  # sleep: polling for the port, with a deadline
        yield folder / "ssh_config"
    finally:
        server.terminate()
        server.wait(10)


def target(
    ssh_config: Path, tmp_path: Path, adapter: EngineAdapter, **options: object
) -> LocalTarget:
    host = RemoteHost("testhost", python=sys.executable, folder=str(tmp_path / "host"))
    folders = HostFolders(tmp_path / "remote-folders")
    remote = RemoteTarget(host, folders, Ssh(options=("-F", str(ssh_config))))
    return LocalTarget(
        tmp_path / "runs",
        adapters={adapter.name: adapter},
        remote=remote,
        **options,  # type: ignore[arg-type]
    )


def remote_file() -> bytes:
    document = coffee_shop()
    document["run"]["target"] = "remote"
    return file_bytes(document)


def test_a_dummy_adapter_passes_through_all_five_methods_on_the_remote_target(
    ssh_config: Path, tmp_path: Path
) -> None:
    adapter = PidAdapter()
    run = target(ssh_config, tmp_path, adapter).create(remote_file(), "base")
    assert isinstance(run, RemoteRun)
    assert run.execute() == "done", log_text(run)
    # validate here; translate and collect in the run's driver (#565); run on the host.
    here = {name for name, pid in adapter.calls if pid == os.getpid()}
    assert here == {"capabilities", "validate"}
    steps = [run.engine_folder / STEP_RECORD.format(step) for step in ("translate", "collect")]
    [driver] = {json.loads(step.read_text(encoding="utf-8")) for step in steps}
    assert driver != os.getpid()
    record = json.loads((run.engine_folder / RUN_RECORD).read_text(encoding="utf-8"))
    assert record["pid"] != os.getpid() and record["workers"] == (os.cpu_count() or 1)
    manifest = json.loads((run.folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["target"] == "remote" and manifest["host"] == "testhost"
    assert (run.folder / "summary.json").is_file()


def test_a_run_time_issue_crosses_a_real_ssh(ssh_config: Path, tmp_path: Path) -> None:
    config = ssh_config.read_text(encoding="utf-8")
    issue_config = tmp_path / "ssh_config"
    issue_config.write_text(config.replace("=DummyAdapter", "=IssueAdapter"), encoding="utf-8")
    run = target(issue_config, tmp_path, IssueAdapter()).create(remote_file(), "base")
    assert run.execute() == "failed"
    manifest = json.loads((run.folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["error"]["code"] == "E196"


def test_cancel_over_a_real_ssh_stops_the_host_worker(ssh_config: Path, tmp_path: Path) -> None:
    config = ssh_config.read_text(encoding="utf-8")
    slow_config = tmp_path / "ssh_config"
    slow_config.write_text(config.replace("=DummyAdapter", "=SlowAdapter"), encoding="utf-8")
    run = target(
        slow_config, tmp_path, SlowAdapter(), on_progress=lambda run, *_: run.cancel()
    ).create(remote_file(), "base")
    started = time.monotonic()
    assert run.execute() == "cancelled"
    assert time.monotonic() - started < 20
    # The host removes it too, once the worker has ended, however long that takes it (#666).
    wait_for(lambda: not (tmp_path / "host" / run.run_id / "1").exists())


def test_an_unknown_host_key_is_refused_with_e172(ssh_config: Path, tmp_path: Path) -> None:
    config = ssh_config.read_text(encoding="utf-8")
    strange = tmp_path / "ssh_config"
    strange.write_text(
        config.replace(str(ssh_config.parent / "known_hosts"), str(tmp_path / "empty")),
        encoding="utf-8",
    )
    with pytest.raises(RunRefused) as refused:
        target(strange, tmp_path, DummyAdapter()).create(remote_file(), "base")
    assert refused.value.issues[0].code == "E172"


# --- M23's adapters on the remote target (spec 5 acceptance row; #446) ---------------------


def stepped_case(case: str) -> dict[str, Any]:
    """A spec 5 benchmark, the agent one cut to 4 replications: results equal to a local
    run need only the same seed and engine, not the benchmark's 100."""
    document: dict[str, Any] = json.loads(
        (ROOT / "benchmarks" / "spec_5" / case / "model.json").read_text(encoding="utf-8")
    )
    if document["domain"] == "agent":
        document["experiments"][0]["replications"] = 4
    return document


@pytest.mark.parametrize(
    ("case", "engine"),
    [("sir_system_dynamics", "pysd"), ("sir_agents", "mesa")],
    ids=["system dynamics", "agent"],
)
def test_each_m23_adapter_runs_on_the_remote_target_as_it_runs_here(
    ssh_config: Path, tmp_path: Path, case: str, engine: str
) -> None:
    """Spec 5 "Every new adapter runs on the `remote` target", for M23's adapters (#446):
    the same model, run here and on the sshd host, gives the same summary and tables."""
    adapter = installed_adapters()[engine]
    document = stepped_case(case)
    here = LocalTarget(tmp_path / "here", adapters={engine: adapter})
    local = here.create(file_bytes(document), "base")
    assert local.execute() == "done", log_text(local)
    document["run"] = {"target": "remote", "fidelity": "standard"}
    run = target(ssh_config, tmp_path, adapter).create(file_bytes(document), "base")
    assert isinstance(run, RemoteRun)
    assert run.execute() == "done", log_text(run)
    manifest = json.loads((run.folder / "manifest.json").read_text(encoding="utf-8"))
    assert (manifest["target"], manifest["engine"]["name"]) == ("remote", engine)
    # It ran on the host (review of #526): PySD and Mesa leave no run record with a pid, so
    # the results' arrival over ssh and the host's run folder, made and then emptied, show
    # that the worker did not run here.
    assert "remote results received" in log_text(run)
    host = tmp_path / "host"
    assert list(host.iterdir()) == [host / run.run_id]
    assert list((host / run.run_id).iterdir()) == []
    summary = json.loads((run.folder / "summary.json").read_text(encoding="utf-8"))
    expected = json.loads((local.folder / "summary.json").read_text(encoding="utf-8"))
    assert summary == expected
    tables = sorted(path.name for path in (run.folder / "tables").iterdir())
    assert tables == sorted(path.name for path in (local.folder / "tables").iterdir())
    for name in tables:
        assert pq.read_table(run.folder / "tables" / name).equals(
            pq.read_table(local.folder / "tables" / name)
        ), name
