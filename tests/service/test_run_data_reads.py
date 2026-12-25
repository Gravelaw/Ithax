"""A run's start reads its data files outside every hold (#655; review of PR #708).

The run's checks are made in the project's hold, and a read of a data file there would hold up
the project's every request, and every other run's start, for as long as the read and its
wait for a turn take: minutes, for another project's slow file.
"""

import io
import json
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from starlette.testclient import TestClient

from ithax.model import bounded_child, data_files
from ithax.model import data as data_module
from ithax.model.bounded_child import MOST_CHILDREN, allow_children
from ithax.runs.manifest import read_manifest
from ithax.service.run_service import MOST_READS
from platforms import posix_only
from service.service_support import assert_error
from service.test_runs import (  # noqa: F401 (client and run_config are fixtures)
    FINAL,
    ROOT,
    Json,
    client,
    project,
    run_config,
    run_folder,
    shop,
    start,
    state_of,
    two_cafes,
    wait_state,
    wait_until,
)


@pytest.fixture(autouse=True)
def one_child_at_once(client: TestClient) -> Iterator[None]:  # noqa: F811
    """As on a machine of 8 GB; after the service's start, which sets its own count."""
    allow_children(1)
    yield
    allow_children(MOST_CHILDREN)


def table(*minutes: float) -> bytes:
    out = io.BytesIO()
    pq.write_table(pa.table({"minutes": minutes, "again": minutes}), out)
    return out.getvalue()


def give(client: TestClient, pid: str, name: str, raw: bytes) -> None:  # noqa: F811
    units = json.dumps({"minutes": "min", "again": "min"})
    response = client.post(
        f"/v1/projects/{pid}/data", files={"file": (name, raw)}, data={"units": units}
    )
    assert response.status_code == 200, response.text


def data_of(file: str, column: str = "minutes") -> Json:
    return {"dist": "empirical", "data": {"file": file, "column": column}}


def with_data(client: TestClient, model: Json, *files: str) -> str:  # noqa: F811
    """A project with ``files`` imported, then the model that names them."""
    pid = project(client)
    for file in files:
        give(client, pid, file, table(1.0, 2.0, 1.5))
    put = client.put(f"/v1/projects/{pid}/model", content=json.dumps(model))
    assert put.status_code == 200 and put.json()["issues"] == [], put.text
    return pid


def csv_of(*minutes: float) -> bytes:
    return "\n".join(["minutes,again", *(f"{value},{value}" for value in minutes)]).encode()


def shop_of(file: str) -> Json:
    model = shop("simpy")
    model["components"][1]["params"]["service"] = data_of(file)
    return model


def breakdown_of(*data: Json) -> Json:
    """A machine whose times to failure and to repair and whose service are ``data``."""
    model: Json = json.loads((ROOT / "benchmarks" / "failure" / "model.json").read_text())
    model["run"]["engine"] = "simpy"
    params = [part["params"] for part in model["components"]]
    params[2]["time_to_failure"], params[2]["time_to_repair"], params[1]["service"] = data
    return model


def counting_reads(
    monkeypatch: pytest.MonkeyPatch, before: Callable[[], None] = lambda: None
) -> list[tuple[str, tuple[str, ...]]]:
    """Each file a run's start reads and the columns it takes; ``before`` is called first."""
    made: list[tuple[str, tuple[str, ...]]] = []
    original = data_module.columns_of

    def columns_of(entry: Any, raw: bytes, names: Any) -> Any:
        made.append((entry.name, tuple(names)))
        before()
        return original(entry, raw, names)

    monkeypatch.setattr("ithax.runs.column_reads.columns_of", columns_of)
    return made


def importing_again(
    client: TestClient,  # noqa: F811
    pid: str,
    file: str,
    *raws: bytes,
) -> Callable[[], None]:
    """Imports ``file`` again at each call, with the next of ``raws`` while there is one."""
    left = list(raws)
    return lambda: give(client, pid, file, left.pop(0)) if left else None


class Asked:
    """A request on a thread of its own, and its answer once it has one."""

    def __init__(self, ask: Callable[[], Any]) -> None:
        self.answer: Any = None

        def run() -> None:
            self.answer = ask()

        self._thread = threading.Thread(target=run)
        self._thread.start()

    def answered(self) -> Any:
        self._thread.join(60)
        assert not self._thread.is_alive()
        return self.answer


@posix_only("a script with a #! line does not start on Windows")
@pytest.mark.parametrize("kind", ["run", "chain member"])
def test_another_project_s_slow_read_holds_up_no_request_of_a_starting_run(
    client: TestClient,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    model, body = shop_of("times.parquet"), {"experiment_id": "base"}
    if kind == "chain member":
        model, body = two_cafes(), {}
        member = model["models"][0]["model"]
        member["components"][1]["params"]["service"] = data_of("times.parquet")
    pid = with_data(client, model, "times.parquet")
    slow, other = project(client), project(client, shop("simpy"))

    script = tmp_path / "child"
    script.write_text("#!/bin/sh\nexec sleep 60\n", encoding="utf-8")
    script.chmod(0o755)
    with monkeypatch.context() as patched:
        patched.setattr(sys, "executable", str(script))
        importing = Asked(
            lambda: client.post(
                f"/v1/projects/{slow}/data", files={"file": ("slow.parquet", table(1.0))}
            )
        )
        wait_until(lambda: bounded_child._running)
    [child] = bounded_child._running
    try:
        starting = Asked(lambda: client.post(f"/v1/projects/{pid}/runs", json=body))
        wait_until(lambda: bounded_child._line)

        assert client.get(f"/v1/projects/{pid}/model").status_code == 200
        assert client.get(f"/v1/projects/{pid}/data").status_code == 200
        start(client, other)
        # The slow read went on all the while, and the run still waits for its turn.
        assert child.poll() is None and importing.answer is None
        assert bounded_child._line and list(bounded_child._running) == [child]
    finally:
        child.kill()
    assert importing.answered().status_code == 400
    started = starting.answered()
    assert started.status_code == 202, started.text
    ended = wait_state(client, started.json()["run_id"], *FINAL)
    assert ended["state"] == "done", ended["error"]


@pytest.mark.parametrize("kind", ["run", "chain member"])
def test_columns_whose_turn_does_not_come_cost_one_wait(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    files = ("a.parquet", "b.parquet", "c.parquet")
    model, body = breakdown_of(*map(data_of, files)), {"experiment_id": "benchmark"}
    if kind == "chain member":
        chain, body = two_cafes(), {}
        cafe = chain["models"][0]["model"]["components"]
        cafe[0]["params"]["interarrival"] = data_of(files[0])
        cafe[1]["params"]["service"] = data_of(files[1])
        model = chain
    pid = with_data(client, model, *files)
    allow_children(0)
    monkeypatch.setattr(bounded_child, "TURN_WAIT_S", 0.0)
    reads = counting_reads(monkeypatch)
    response = client.post(f"/v1/projects/{pid}/runs", json=body)
    if kind == "chain member":
        ended = wait_state(client, response.json()["run_id"], *FINAL)
        assert ended["state"] == "failed" and ended["error"]["code"] == "E189"
    else:
        assert response.status_code == 422, response.text
        assert_error(response.json(), "E189")
        issues = response.json()["issues"]
        assert sorted(issue["path"] for issue in issues) == [
            "/components/1/params/service/data/column",
            "/components/2/params/time_to_failure/data/column",
            "/components/2/params/time_to_repair/data/column",
        ]
        assert all("other files" in issue["message"] for issue in issues)
    assert len(reads) == 1


def test_a_file_is_read_once_for_all_its_columns_and_outside_the_hold(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = "times.parquet"
    model = breakdown_of(data_of(file), data_of(file, "again"), data_of(file))
    model["experiments"][0].update(length="4 h", warmup="0 s", replications=2)
    pid = with_data(client, model, file)
    held: list[bool] = []
    service = state_of(client)
    reads = counting_reads(
        monkeypatch,
        lambda: held.append(service.models.locks.is_held(pid) or service.runs._submitting.locked()),
    )
    rid = start(client, pid, {"experiment_id": "benchmark"})
    [(name, columns)] = reads
    assert name == file and sorted(columns) == ["again", "minutes"]
    assert held == [False]
    assert wait_state(client, rid, *FINAL)["state"] == "done"


def test_a_file_imported_again_while_it_is_read_is_the_one_the_run_uses(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The run's check, its hash and its copy are of one state of the project."""
    pid = with_data(client, shop_of("times.parquet"), "times.parquet")
    newer = [table(4.0, 5.0)]
    reads = counting_reads(
        monkeypatch, lambda: give(client, pid, "times.parquet", newer.pop()) if newer else None
    )
    rid = start(client, pid)
    assert len(reads) == 2
    folder = run_folder(client, pid, rid)
    [record] = read_manifest(folder)["data_files"]
    [listed] = client.get(f"/v1/projects/{pid}/data").json()
    assert record["sha256"] == listed["sha256"]
    [copied] = (folder / "data").iterdir()
    assert pq.read_table(copied)["value"].to_pylist() == [4.0, 5.0]
    assert wait_state(client, rid, *FINAL)["state"] == "done"


def test_a_run_whose_files_change_at_every_read_is_refused(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid = with_data(client, shop_of("times.parquet"), "times.parquet")
    numbers = iter(range(2, 100))
    reads = counting_reads(
        monkeypatch, lambda: give(client, pid, "times.parquet", table(float(next(numbers))))
    )
    refused = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert refused.status_code == 422, refused.text
    assert_error(refused.json(), "E189")
    assert "were changed each time" in refused.json()["error"]["message"]
    assert len(reads) == MOST_READS
    assert client.get(f"/v1/projects/{pid}/runs").json() == []


def test_csv_files_are_decoded_one_at_a_time_whoever_asks(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of PR #708: a CSV is decoded in the service itself, and starts asked for
    together each took a big file's memory at once. An import and a fit wait too."""
    pids = [project(client) for _ in range(3)]
    for pid in pids:
        give(client, pid, "times.csv", csv_of(1.0, 2.0))
        put = client.put(f"/v1/projects/{pid}/model", content=json.dumps(shop_of("times.csv")))
        assert put.status_code == 200 and put.json()["issues"] == [], put.text
    go, inside, most = threading.Event(), [0], [0]
    original = data_files._read_csv

    def read_csv(*arguments: Any) -> Any:
        inside[0] += 1
        most[0] = max(most[0], inside[0])
        assert go.wait(60)
        inside[0] -= 1
        return original(*arguments)

    monkeypatch.setattr(data_files, "_read_csv", read_csv)
    files = {"file": ("new.csv", csv_of(3.0))}
    data = f"/v1/projects/{pids[0]}/data"
    asks: list[Callable[[], Any]] = [
        *(
            lambda pid=pid: client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
            for pid in pids
        ),
        lambda: client.post(data, files=files),
        lambda: client.post(f"{data}/times.csv/fit", json={"column": "minutes"}),
    ]
    asked = [Asked(ask) for ask in asks]
    try:
        wait_until(lambda: len(bounded_child._own_line) == len(asks) - 1)
        assert inside == [1]
        # None of them waits in a hold.
        assert all(client.get(f"/v1/projects/{pid}/model").status_code == 200 for pid in pids)
    finally:
        go.set()
    answers = [one.answered() for one in asked]
    assert [answer.status_code for answer in answers] == [202, 202, 202, 200, 200]
    assert most == [1]
    for answer in answers[:3]:
        assert wait_state(client, answer.json()["run_id"], *FINAL)["state"] == "done"


def test_a_start_whose_csv_gets_no_turn_is_refused_without_blame_for_the_file(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid = project(client)
    give(client, pid, "times.csv", csv_of(1.0, 2.0))
    client.put(f"/v1/projects/{pid}/model", content=json.dumps(shop_of("times.csv")))
    monkeypatch.setattr(bounded_child, "TURN_WAIT_S", 0.0)
    with bounded_child.own_turn():
        refused = client.post(f"/v1/projects/{pid}/runs", json={"experiment_id": "base"})
    assert refused.status_code == 422, refused.text
    assert_error(refused.json(), "E189")
    message = refused.json()["error"]["message"]
    assert "other files" in message and "damaged" not in message
    start(client, pid)


def test_what_a_reused_member_read_is_not_the_next_member_s(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of PR #708: a file imported again at each of a reused member's reads ended its
    reading, and the next member, which a link feeds, was refused unread."""
    chain = two_cafes()
    for member, file in zip(chain["models"], ("one.csv", "two.csv"), strict=True):
        member["model"]["components"][1]["params"]["service"] = data_of(file)
    pid = project(client)
    last = csv_of(1.0, 2.0)
    give(client, pid, "one.csv", last)
    give(client, pid, "two.csv", last)
    put = client.put(f"/v1/projects/{pid}/model", content=json.dumps(chain))
    assert put.status_code == 200 and put.json()["issues"] == [], put.text
    assert wait_state(client, start(client, pid, {}), *FINAL)["state"] == "done"

    give(client, pid, "one.csv", csv_of(3.0))
    again = importing_again(client, pid, "one.csv", csv_of(4.0), last)
    reads = counting_reads(monkeypatch, again)
    ended = wait_state(client, start(client, pid, {}), *FINAL)
    assert ended["state"] == "done", ended["error"]
    assert [item["reused"] for item in ended["chain"]["members"]] == [True, False]
    assert [name for name, _ in reads] == ["one.csv"] * MOST_READS + ["two.csv"]
