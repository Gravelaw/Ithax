"""Two builds of one version on one configuration folder (spec 3 "One service per user";
#815): each is a copy of the package with a commit of its own, run as its own program."""

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx2
import pytest

import ithax
from ithax.service_protocol import ServiceInfo, read_service_file
from processes import KILL, kill_quietly, process_alive, processes_naming

ROOT = Path(__file__).resolve().parents[2]
WAIT_S = 60.0


class Installed:
    """A build of Ithax in a folder of its own."""

    def __init__(self, folder: Path, commit: str, config_dir: Path) -> None:
        shutil.copytree(
            Path(ithax.__file__).parent,
            folder / "ithax",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        (folder / "ithax" / "_commit.txt").write_text(commit + "\n", encoding="ascii")
        self.folder, self.commit, self.config_dir = folder, commit, config_dir

    def launch(self) -> subprocess.CompletedProcess[str]:
        process = self.start()
        out, err = process.communicate(timeout=120)
        return subprocess.CompletedProcess(process.args, process.returncode, out, err)

    def start(self) -> subprocess.Popen[str]:
        folders = ["--config-dir", str(self.config_dir), "--data-dir", str(self.folder / "data")]
        return subprocess.Popen(
            [
                sys.executable,
                "-m",
                "ithax.launcher",
                *folders,
                "--idle-minutes",
                "2",
                "--print-url",
            ],
            env={**os.environ, "PYTHONPATH": str(self.folder)},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )


@pytest.fixture
def builds(tmp_path: Path) -> Iterator[tuple[Installed, Installed]]:
    config_dir = tmp_path / "config"
    yield (
        Installed(tmp_path / "old", "a" * 40, config_dir),
        Installed(tmp_path / "new", "b" * 40, config_dir),
    )
    found = read_service_file(config_dir)
    left = {found.pid} if found is not None else set()
    if os.name != "nt":
        # A second start that has not looked yet would take the place of the one ended here.
        left |= set(processes_naming("ithax.service", str(config_dir)))
    for pid in left:
        kill_quietly(pid, KILL)
    until(lambda: not any(map(process_alive, left)))


def until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_S
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.05)


def service_of(build: Installed) -> ServiceInfo:
    found = read_service_file(build.config_dir)
    assert found is not None
    return found


def api(info: ServiceInfo) -> httpx2.Client:
    return httpx2.Client(
        base_url=f"http://127.0.0.1:{info.port}",
        headers={"Authorization": f"Bearer {info.token}"},
        trust_env=False,
        timeout=30,
    )


def test_an_idle_service_of_another_build_is_replaced_and_a_busy_one_is_named(
    builds: tuple[Installed, Installed],
) -> None:
    """Acceptance row (#815): both builds say they are the same version."""
    old, new = builds
    assert old.launch().returncode == 0
    first = service_of(old)
    assert (first.version, first.commit) == (ithax.__version__, old.commit)
    assert old.launch().returncode == 0
    assert service_of(old) == first  # its own build's service is kept

    model = json.loads((ROOT / "examples" / "coffee_shop.json").read_text(encoding="utf-8"))
    model["experiments"][0].update(length="10000 h", replications=1000)
    with api(first) as client:
        pid = client.post("/v1/projects", json={"name": "Shop", "domain": "process"}).json()["id"]
        assert client.put(f"/v1/projects/{pid}/model", json=model).status_code == 200
        run = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"}).json()
        refused = new.launch()
        assert (refused.returncode, refused.stdout) == (1, "")
        assert f"Ithax {ithax.__version__} (build aaaaaaa) is still running" in refused.stderr
        assert "1 unfinished run." in refused.stderr
        assert service_of(new) == first
        client.post(f"/v1/runs/{run['run_id']}/cancel")
        until(lambda: client.get(f"/v1/runs/{run['run_id']}").json()["state"] == "cancelled")

    # A run is let go of just after its last state is seen.
    until(lambda: new.launch().returncode == 0)
    second = service_of(new)
    assert (second.version, second.commit) == (ithax.__version__, new.commit)
    until(lambda: not process_alive(first.pid))
    with api(second) as client:
        system = client.get("/v1/system").json()
    assert (system["version"], system["commit"]) == (ithax.__version__, new.commit)


def test_two_builds_started_at_once_never_share_a_service(
    builds: tuple[Installed, Installed],
) -> None:
    """Review of #815: each opens its own build's service, or says that the other's runs."""
    started = [build.start() for build in builds]
    said = [process.communicate(timeout=120) for process in started]
    opened = [
        out for (out, _), process in zip(said, started, strict=True) if not process.returncode
    ]
    assert opened and len(set(opened)) == len(opened)
    for (_, err), process in zip(said, started, strict=True):
        assert process.returncode == 0 or "is still running, and this is" in err, err
    last = service_of(builds[0])
    assert any(f":{last.port}/" in out for out in opened)
