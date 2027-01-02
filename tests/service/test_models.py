"""``GET`` and ``PUT /v1/projects/{pid}/model``, ``POST .../model/edits`` and
``POST .../validate`` (spec 3 "Endpoints", "Revision", "Model edits"; AKS-111).

Every edit kind has a request test that applies it and one for each case in which it
cannot be applied (E180); the pure functions behind them are tested in
``tests/model/test_edits.py``.
"""

import dataclasses
import hashlib
import json
import os
import threading
import tracemalloc
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from ithax.engines.process.adapter import ProcessAdapter
from ithax.model.edits import EDIT_KINDS
from ithax.model.issues import MAX_ISSUE_TEXT, MORE_ERRORS, Issue
from ithax.model.model import Model
from ithax.model.schema import schema_pass
from ithax.service import model_store, projects_store
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.events import ProjectEvents
from ithax.service.model_store import ModelStore, admit
from ithax.service.projects_store import MODEL_FILE, PROJECT_FILE, write_json
from ithax.strict_json import read_json
from overlap import Overlap
from service.service_support import AUTH, BASE_URL, assert_error

FIXTURES = Path(__file__).resolve().parents[1] / "model" / "fixtures" / "edits"

Json = dict[str, Any]


#: What the shop loads with, as in ``tests/model/test_edits.py`` (#887).
SHOP_CODES = ["W209"]


def shop() -> Json:
    loaded: Json = json.loads((FIXTURES / "shop.json").read_text(encoding="utf-8"))
    return loaded


def plan() -> Json:
    loaded: Json = json.loads((FIXTURES / "plan.json").read_text(encoding="utf-8"))
    return loaded


def plain_shop() -> Json:
    """A shop with nothing to warn of: a till that keeps up, and no rota, pool or failure."""
    service = {"dist": "exponential", "mean": "1 min"}
    arrivals = {"interarrival": {"dist": "exponential", "mean": "2 min"}}
    return {
        "format_version": "0.1",
        "meta": {"name": "Plain shop"},
        "domain": "process",
        "parameters": {},
        "components": [
            {"id": "arrivals", "type": "source", "params": arrivals},
            {"id": "till", "type": "server", "params": {"capacity": 1, "service": service}},
            {"id": "exit", "type": "sink", "params": {}},
        ],
        "connections": [
            {"from": "arrivals.out", "to": "till.in"},
            {"from": "till.out", "to": "exit.in"},
        ],
        "experiments": [{"id": "base", "length": "8 h", "warmup": "0 s", "replications": 30}],
        "run": {"target": "local", "fidelity": "standard"},
    }


def new_project(client: TestClient, domain: str = "process") -> str:
    response = client.post("/v1/projects", json={"name": "Shop", "domain": domain})
    assert response.status_code == 200
    pid = response.json()["id"]
    assert isinstance(pid, str)
    return pid


def folder(client: TestClient, pid: str) -> Path:
    [project] = [item for item in client.get("/v1/projects").json() if item["id"] == pid]
    return Path(project["path"])


def on_disk(client: TestClient, pid: str) -> tuple[Json, int]:
    """The model and revision as the project folder holds them."""
    where = folder(client, pid)
    model: Json = json.loads((where / MODEL_FILE).read_text(encoding="utf-8"))
    revision = json.loads((where / PROJECT_FILE).read_text(encoding="utf-8"))["model_revision"]
    assert isinstance(revision, int)
    return model, revision


def put(client: TestClient, pid: str, model: object, **params: str | int) -> httpx2.Response:
    content = model if isinstance(model, (str, bytes)) else json.dumps(model)
    return client.put(f"/v1/projects/{pid}/model", content=content, params=params)


def edit(
    client: TestClient,
    pid: str,
    *edits: Json,
    base_revision: int | None = None,
    headers: dict[str, str] | None = None,
) -> httpx2.Response:
    body: Json = {"edits": list(edits)}
    if base_revision is not None:
        body["base_revision"] = base_revision
    return client.post(f"/v1/projects/{pid}/model/edits", json=body, headers=headers)


def seeded(client: TestClient, model: Json | None = None) -> str:
    """A project holding the shop model, at revision 1."""
    pid = new_project(client)
    response = put(client, pid, shop() if model is None else model)
    assert response.status_code == 200
    assert response.json()["revision"] == 1
    return pid


def component(model: Json, cid: str) -> Json:
    [found] = [item for item in model["components"] if item["id"] == cid]
    assert isinstance(found, dict)
    return found


# --- GET .../model ---------------------------------------------------------------------


def test_get_model_returns_the_new_projects_model_at_revision_0(client: TestClient) -> None:
    pid = new_project(client)
    response = client.get(f"/v1/projects/{pid}/model")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"model", "revision"}
    assert body["revision"] == 0
    assert body["model"] == on_disk(client, pid)[0]
    assert body["model"]["domain"] == "process"


def test_get_model_of_an_unknown_project_is_404_with_e185(client: TestClient) -> None:
    for response in (
        client.get("/v1/projects/nope/model"),
        put(client, "nope", shop()),
        edit(client, "nope", {"edit": "set_label", "id": "a", "label": None}),
        client.post("/v1/projects/nope/validate"),
    ):
        assert response.status_code == 404
        assert_error(response.json(), "E185")


def test_a_project_whose_project_json_cannot_be_read_is_400_with_e186(
    client: TestClient,
) -> None:
    pid = new_project(client)
    (folder(client, pid) / PROJECT_FILE).write_text("{", encoding="utf-8")
    for response in (
        client.get(f"/v1/projects/{pid}/model"),
        put(client, pid, shop()),
        edit(client, pid, {"edit": "set_label", "id": "a", "label": None}),
        client.post(f"/v1/projects/{pid}/validate"),
    ):
        assert response.status_code == 400
        assert_error(response.json(), "E186")


def test_a_model_json_that_is_not_json_is_400_with_e186(client: TestClient) -> None:
    pid = new_project(client)
    (folder(client, pid) / MODEL_FILE).write_text("{not json", encoding="utf-8")
    response = client.get(f"/v1/projects/{pid}/model")
    assert response.status_code == 400
    body = response.json()
    assert_error(body, "E186")
    assert [issue["code"] for issue in body["issues"]] == ["E100"]
    response = edit(client, pid, {"edit": "set_label", "id": "a", "label": None})
    assert response.status_code == 400
    assert_error(response.json(), "E186")


def test_a_stored_model_with_a_key_written_twice_is_e186_and_is_not_edited(
    client: TestClient,
) -> None:
    """#570: the store kept the last value, so an edit saved the model without the first."""
    pid = new_project(client)
    path = folder(client, pid) / MODEL_FILE
    text = json.dumps(shop())
    written = text.replace('"meta": {', '"meta": {"name": "First", ', 1)
    assert written != text
    path.write_text(written, encoding="utf-8")
    for response in (
        client.get(f"/v1/projects/{pid}/model"),
        edit(client, pid, {"edit": "set_label", "id": "a", "label": None}),
    ):
        assert response.status_code == 400
        assert_error(response.json(), "E186")
        found = [(issue["code"], issue["path"]) for issue in response.json()["issues"]]
        assert found == [("E100", "/meta/name")]
    assert path.read_text("utf-8") == written
    checked = client.post(f"/v1/projects/{pid}/validate").json()
    assert [(issue["code"], issue["path"]) for issue in checked["issues"]] == [
        ("E100", "/meta/name")
    ]
    assert put(client, pid, shop()).status_code == 200


def test_a_stored_model_of_repeated_keys_gives_a_bounded_answer_on_every_route(
    client: TestClient,
) -> None:
    """Review of PR #688: each path held the long key above it, so 237 KB gave 381 MiB."""
    pid = new_project(client)
    keys = ",".join(f'"a{n}":0,"a{n}":0' for n in range(1000))
    text = f'{{"{"K" * 100_000}":{{{keys}}}}}'
    (folder(client, pid) / MODEL_FILE).write_text(text, encoding="utf-8")
    for response, status in (
        (client.get(f"/v1/projects/{pid}/model"), 400),
        (edit(client, pid, {"edit": "set_label", "id": "a", "label": None}), 400),
        (client.post(f"/v1/projects/{pid}/runs", json={}), 400),
        (client.post(f"/v1/projects/{pid}/validate"), 200),
        (client.put(f"/v1/projects/{pid}/model?base_revision=0", content=text), 400),
    ):
        assert response.status_code == status, response.text[:500]
        assert len(response.content) < 1.1 * MAX_ISSUE_TEXT
        listed = response.json()["issues"]
        assert f"{1000 - len(listed) + 1:,} more errors" in listed[-1]["message"]


@pytest.mark.parametrize("place", ["schema", "meaning"])
def test_issues_that_repeat_a_long_id_give_a_bounded_answer(client: TestClient, place: str) -> None:
    """#702: 108 KB gave 196 MB, from ``PUT`` and ``validate``. The last issue counts those left
    out, with a code that keeps a file that does not match the schema from being saved."""
    pid = new_project(client)
    keys: Json = {f"k{n}": 0 for n in range(1000)}
    model = shop()
    if place == "schema":
        model["parameters"] = {"p" * 98_000: {"type": "number", "value": 1, **keys}}
    else:
        model["components"].append({"id": "c" * 98_000, "type": "sink", "params": keys})
    written = put(client, pid, model)
    assert written.status_code == (400 if place == "schema" else 200)
    (folder(client, pid) / MODEL_FILE).write_text(json.dumps(model), encoding="utf-8")
    for response in (written, client.post(f"/v1/projects/{pid}/validate")):
        assert len(response.content) < 1.1 * MAX_ISSUE_TEXT
        *listed, rest = response.json()["issues"]
        assert set(rest) == set(listed[0])  # the fields of any other issue
        assert (rest["code"], rest["severity"]) == (
            "E100" if place == "schema" else MORE_ERRORS,
            "error",
        )
        assert (rest["path"], rest["component"]) == ("", None)
        assert "more errors, not listed here" in rest["message"]


def test_a_missing_model_json_is_400_with_e186(client: TestClient) -> None:
    pid = new_project(client)
    (folder(client, pid) / MODEL_FILE).unlink()
    for response in (
        client.get(f"/v1/projects/{pid}/model"),
        client.post(f"/v1/projects/{pid}/validate"),
    ):
        assert response.status_code == 400
        assert_error(response.json(), "E186")


# --- PUT .../model ---------------------------------------------------------------------


def test_put_saves_a_model_that_passes_and_increments_the_revision(client: TestClient) -> None:
    pid = new_project(client)
    response = put(client, pid, shop())
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"model", "revision", "issues"}
    assert [issue["code"] for issue in body.pop("issues")] == SHOP_CODES
    assert body == {"model": shop(), "revision": 1}
    assert on_disk(client, pid) == (shop(), 1)
    assert client.get(f"/v1/projects/{pid}/model").json() == {"model": shop(), "revision": 1}
    assert [item["model_revision"] for item in client.get("/v1/projects").json()] == [1]
    # Written through a temporary file and a rename: nothing else is left behind.
    assert sorted(path.name for path in folder(client, pid).iterdir()) == [
        "data",
        "model.json",
        "project.json",
        "runs",
    ]


def test_put_with_a_schema_failure_is_400_and_saves_nothing(client: TestClient) -> None:
    pid = new_project(client)
    before = on_disk(client, pid)
    broken = shop()
    del broken["meta"]
    for content, code in (
        (broken, "E100"),
        ("{not json", "E100"),
        ('{"format_version": "0.1", "format_version": "0.1"}', "E100"),
        ({**shop(), "format_version": "9.0"}, "E101"),
        ([1, 2], "E100"),
    ):
        response = put(client, pid, content)
        assert response.status_code == 400
        body = response.json()
        assert_error(body, code)
        assert body["issues"] and all(issue["code"] == code for issue in body["issues"])
        assert on_disk(client, pid) == before


def test_put_with_a_number_json_cannot_hold_is_400_with_e100(client: TestClient) -> None:
    pid = new_project(client)
    text = json.dumps(shop()).replace('"ui": {"x": 10', '"ui": {"x": 1e400')
    assert "1e400" in text
    response = put(client, pid, text)
    assert response.status_code == 400
    body = response.json()
    assert_error(body, "E100")
    assert [issue["path"] for issue in body["issues"]] == ["/components/2/ui/x"]
    assert on_disk(client, pid)[1] == 0
    assert client.get(f"/v1/projects/{pid}/model").status_code == 200


def test_write_json_never_writes_a_number_json_cannot_hold(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        projects_store.write_json(tmp_path / "x.json", {"x": float("nan")})
    assert list(tmp_path.iterdir()) == []


def test_put_with_meaning_errors_saves_and_returns_them(client: TestClient) -> None:
    pid = new_project(client)
    model = shop()
    component(model, "till")["type"] = "pump"
    response = put(client, pid, model)
    assert response.status_code == 200
    body = response.json()
    assert body["revision"] == 1
    assert "E120" in [issue["code"] for issue in body["issues"]]
    assert all(
        set(issue) == {"code", "severity", "component", "path", "message", "hint"}
        for issue in body["issues"]
    )
    assert on_disk(client, pid) == (model, 1)


def test_put_reads_the_body_as_a_model_file_whatever_its_content_type(client: TestClient) -> None:
    pid = new_project(client)
    text = "﻿" + json.dumps(shop())
    response = client.put(
        f"/v1/projects/{pid}/model",
        content=text.encode("utf-8"),
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 200
    assert on_disk(client, pid) == (shop(), 1)
    # Saved as JSON indented by two spaces.
    saved = (folder(client, pid) / MODEL_FILE).read_text(encoding="utf-8")
    assert saved == json.dumps(shop(), indent=2, ensure_ascii=False) + "\n"


def test_put_with_the_current_base_revision_is_saved(client: TestClient) -> None:
    pid = new_project(client)
    response = put(client, pid, shop(), base_revision=0)
    assert response.status_code == 200
    assert response.json()["revision"] == 1


def test_put_with_a_stale_base_revision_is_409_with_e181(client: TestClient) -> None:
    pid = seeded(client)
    changed = shop()
    changed["meta"]["name"] = "Other"
    response = put(client, pid, changed, base_revision=0)
    assert response.status_code == 409
    body = response.json()
    assert set(body) == {"error", "issues", "request_id", "model", "revision"}
    assert body["error"]["code"] == "E181"
    assert body["error"]["message"]
    assert body["issues"] == []
    assert body["model"] == shop()
    assert body["revision"] == 1
    assert on_disk(client, pid) == (shop(), 1)


@pytest.mark.parametrize("value", ["one", "1.5", "", "-"])
def test_put_with_a_base_revision_that_is_not_a_whole_number_is_e184(
    client: TestClient, value: str
) -> None:
    pid = new_project(client)
    response = put(client, pid, shop(), base_revision=value)
    assert response.status_code == 400
    body = response.json()
    assert_error(body, "E184")
    assert "base_revision" in body["issues"][0]["message"]
    assert on_disk(client, pid)[1] == 0


def test_put_may_change_the_domain(client: TestClient) -> None:
    """The owner design review's M6 gap: no edit changes ``domain``; a project chooses it
    at creation (AKS-110) and changes it only with a whole-model PUT."""
    pid = new_project(client)
    response = put(client, pid, plan())
    assert response.status_code == 200
    assert response.json()["issues"] == []
    assert on_disk(client, pid) == (plan(), 1)
    pid = new_project(client, "optimization")
    assert client.get(f"/v1/projects/{pid}/model").json()["model"]["domain"] == "optimization"


def test_a_failed_write_leaves_the_model_and_revision(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = seeded(client)

    def refuse(*_args: object) -> None:
        raise PermissionError("denied")

    monkeypatch.setattr(os, "replace", refuse)
    changed = shop()
    changed["meta"]["name"] = "Other"
    response = put(client, pid, changed)
    assert response.status_code == 400
    assert_error(response.json(), "E186")
    assert "denied" not in response.text
    monkeypatch.undo()
    assert on_disk(client, pid) == (shop(), 1)


def test_two_writes_with_the_same_base_revision_cannot_both_pass(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Writes to one project are serialized: the second waits for the first, then finds
    the revision moved. Reading the revision is slowed so that both would pass the check
    without the lock."""
    pid = seeded(client)
    slow_read = projects_store.read_project
    overlap = Overlap()

    def slowly(where: Path) -> object:
        record = slow_read(where)
        overlap.enter()  # without the lock, the other write reads here too
        return record

    monkeypatch.setattr("ithax.service.model_store.read_project", slowly)
    statuses: list[int] = []

    def write(name: str) -> None:
        changed = shop()
        changed["meta"]["name"] = name
        statuses.append(put(client, pid, changed, base_revision=1).status_code)

    threads = [threading.Thread(target=write, args=(name,)) for name in ("A", "B")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(statuses) == [200, 409]
    model, revision = on_disk(client, pid)
    assert revision == 2
    assert model["meta"]["name"] in ("A", "B")


# --- POST .../model/edits: one request test per kind ---------------------------------

Check = Callable[[Json], None]


def _added(model: Json) -> None:
    assert component(model, "bin") == {"id": "bin", "type": "sink", "params": {}, "ui": {"x": 5}}


def _removed(model: Json) -> None:
    assert [item["id"] for item in model["components"]].count("exit") == 0
    assert model["connections"] == [{"from": "arrivals.out", "to": "till.in"}]


def _renamed(model: Json) -> None:
    assert component(model, "counter")["label"] == "Till"
    assert {"from": "arrivals.out", "to": "counter.in"} in model["connections"]
    assert component(model, "breakdown")["params"]["target"] == "counter"
    assert model["objectives"][0]["metric"] == "counter.wait.mean"
    assert model["constraints"][0]["metric"] == "counter.utilization"


def _setting(model: Json) -> None:
    assert component(model, "till")["params"]["service"]["mean"] == "2 min"


def _parameter_bound_removed(model: Json) -> None:
    assert "max" not in model["parameters"]["tills"]


def _setting_removed(model: Json) -> None:
    assert "pool" not in component(model, "till")["params"]


def _experiment_field_removed(model: Json) -> None:
    assert "seed" not in model["experiments"][0]


def _connected(model: Json) -> None:
    assert model["connections"][1] == {"from": "till.out", "to": "bin.in"}
    assert len(model["connections"]) == 2


def _disconnected(model: Json) -> None:
    assert model["connections"] == [{"from": "arrivals.out", "to": "till.in"}]


def _parameter(model: Json) -> None:
    assert model["parameters"]["speed"] == {"value": "1 min", "type": "quantity"}


def _parameter_removed(model: Json) -> None:
    assert list(model["parameters"]) == ["tills"]


def _parameter_renamed(model: Json) -> None:
    assert list(model["parameters"]) == ["counters", "spare"]
    assert '"$param": "counters"' in json.dumps(model["components"])


def _experiment(model: Json) -> None:
    assert model["experiments"][1] == {
        "id": "long",
        "length": "40 h",
        "warmup": "0 s",
        "replications": 30,
    }


def _experiment_removed(model: Json) -> None:
    assert [item["id"] for item in model["experiments"]] == ["long"]


def _scenario(model: Json) -> None:
    assert model["experiments"][0]["scenarios"][-1] == {"id": "two", "set": {"tills": 2}}


def _scenario_removed(model: Json) -> None:
    assert model["experiments"][0]["scenarios"] == []


def _path(model: Json) -> None:
    assert model["meta"]["description"] == "A small shop"


def _path_removed(model: Json) -> None:
    assert "constraints" not in model


def _ui(model: Json) -> None:
    assert component(model, "till")["ui"] == {"x": 300, "y": 40}


def _label(model: Json) -> None:
    assert "label" not in component(model, "till")
    assert component(model, "exit")["label"] == "Door"


BIN = {"edit": "add_component", "id": "bin", "type": "sink", "params": {}}

APPLIED: list[tuple[str, list[Json], Check]] = [
    ("add_component", [{**BIN, "ui": {"x": 5}}], _added),
    ("remove_component", [{"edit": "remove_component", "id": "exit"}], _removed),
    (
        "rename_component",
        [{"edit": "rename_component", "id": "till", "new_id": "counter"}],
        _renamed,
    ),
    (
        "set_setting",
        [{"edit": "set_setting", "id": "till", "path": "/service/mean", "value": "2 min"}],
        _setting,
    ),
    (
        "remove_setting",
        [{"edit": "remove_setting", "id": "till", "path": "/pool"}],
        _setting_removed,
    ),
    ("connect", [BIN, {"edit": "connect", "from": "till.out", "to": "bin.in"}], _connected),
    ("disconnect", [{"edit": "disconnect", "from": "till.out"}], _disconnected),
    (
        "set_parameter",
        [{"edit": "set_parameter", "id": "speed", "value": "1 min", "type": "quantity"}],
        _parameter,
    ),
    (
        "remove_parameter_field",
        [{"edit": "remove_parameter_field", "id": "tills", "field": "max"}],
        _parameter_bound_removed,
    ),
    (
        "remove_parameter",
        [
            {"edit": "remove_scenario", "experiment_id": "base", "id": "more"},
            {"edit": "remove_parameter", "id": "spare"},
        ],
        _parameter_removed,
    ),
    (
        "rename_parameter",
        [{"edit": "rename_parameter", "id": "tills", "new_id": "counters"}],
        _parameter_renamed,
    ),
    ("set_experiment", [{"edit": "set_experiment", "id": "long", "length": "40 h"}], _experiment),
    (
        "remove_experiment_field",
        [
            {"edit": "set_experiment", "id": "base", "seed": 7},
            {"edit": "remove_experiment_field", "id": "base", "field": "seed"},
        ],
        _experiment_field_removed,
    ),
    (
        "remove_experiment",
        [{"edit": "set_experiment", "id": "long"}, {"edit": "remove_experiment", "id": "base"}],
        _experiment_removed,
    ),
    (
        "set_scenario",
        [{"edit": "set_scenario", "experiment_id": "base", "id": "two", "set": {"tills": 2}}],
        _scenario,
    ),
    (
        "remove_scenario",
        [{"edit": "remove_scenario", "experiment_id": "base", "id": "more"}],
        _scenario_removed,
    ),
    (
        "set_path",
        [{"edit": "set_path", "path": "/meta/description", "value": "A small shop"}],
        _path,
    ),
    ("remove_path", [{"edit": "remove_path", "path": "/constraints"}], _path_removed),
    ("set_ui", [{"edit": "set_ui", "id": "till", "ui": {"x": 300, "y": 40}}], _ui),
    (
        "set_label",
        [
            {"edit": "set_label", "id": "till", "label": None},
            {"edit": "set_label", "id": "exit", "label": "Door"},
        ],
        _label,
    ),
]


def test_every_edit_kind_has_a_request_test() -> None:
    assert [kind for kind, _, _ in APPLIED] == list(EDIT_KINDS)
    assert all(edits[-1]["edit"] == kind for kind, edits, _ in APPLIED)


@pytest.mark.parametrize(("kind", "edits", "check"), APPLIED, ids=[case[0] for case in APPLIED])
def test_an_edit_is_applied_saved_and_counted_as_a_write(
    client: TestClient, kind: str, edits: list[Json], check: Check
) -> None:
    pid = seeded(client)
    response = edit(client, pid, *edits, base_revision=1)
    assert response.status_code == 200, response.json()
    body = response.json()
    assert set(body) == {"model", "revision", "issues"}
    assert body["revision"] == 2
    check(body["model"])
    assert on_disk(client, pid) == (body["model"], 2)
    assert all(issue["severity"] in ("error", "warning") for issue in body["issues"])


def test_set_path_reaches_variables_and_objective_in_an_optimization_model(
    client: TestClient,
) -> None:
    pid = seeded(client, plan())
    response = edit(
        client,
        pid,
        {"edit": "set_path", "path": "/variables/-", "value": {"id": "chairs", "type": "integer"}},
        {"edit": "set_path", "path": "/objective/linear/chairs", "value": 2},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["issues"] == []
    assert body["model"]["objective"]["linear"] == {"desks": 3, "chairs": 2}


def test_an_edit_batch_with_meaning_errors_is_saved_with_them(client: TestClient) -> None:
    pid = seeded(client)
    response = edit(
        client, pid, {"edit": "add_component", "id": "Bin 2", "type": "sink", "params": {}}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["revision"] == 2
    assert [issue["code"] for issue in body["issues"] if issue["severity"] == "error"] == ["E111"]
    assert on_disk(client, pid)[1] == 2


EPIDEMIC = Path(__file__).resolve().parents[2] / "templates" / "epidemic_agents" / "model.json"


@pytest.mark.parametrize(
    ("model", "first", "value"),
    [
        # a quantity parameter that is a time, as the till's mean service time
        (
            "shop",
            [
                {"edit": "set_parameter", "id": "service", "type": "quantity", "value": "5 min"},
                {
                    "edit": "set_setting",
                    "id": "till",
                    "path": "/service/mean",
                    "value": {"$param": "service"},
                },
            ],
            90,
        ),
        # a rate parameter, with the unit 1/h, as an agent transition's rate
        (
            "epidemic",
            [{"edit": "set_parameter", "id": "beta", "unit": "1/h", "value": "0.02 1/h"}],
            90,
        ),
    ],
)
def test_a_parameter_value_of_the_wrong_kind_is_saved_with_e123(
    client: TestClient, model: str, first: list[Json], value: object
) -> None:
    """A ``set_parameter`` that applies is saved, as every edit that applies is, and its
    value's meaning error comes back with the write (spec 3 "Model edits"; #524). The
    model is not refused, as a ``PUT`` of the same file is not."""
    seed = shop() if model == "shop" else json.loads(EPIDEMIC.read_text(encoding="utf-8"))
    pid = seeded(client, seed)
    before = edit(client, pid, *first).json()["issues"]
    assert [issue for issue in before if issue["severity"] == "error"] == []
    ident = first[0]["id"]
    response = edit(client, pid, {"edit": "set_parameter", "id": ident, "value": value})
    assert response.status_code == 200
    errors = [issue for issue in response.json()["issues"] if issue["severity"] == "error"]
    assert [(issue["code"], issue["path"]) for issue in errors] == [
        ("E123", f"/parameters/{ident}/value")
    ]
    saved, revision = on_disk(client, pid)
    assert saved["parameters"][ident]["value"] == value and revision == 3


# --- POST .../model/edits: E180, E181, E184, E186 ------------------------------------


REJECTED: list[tuple[str, list[Json]]] = [
    (
        "add_component: duplicate id",
        [{"edit": "add_component", "id": "till", "type": "sink", "params": {}}],
    ),
    (
        "add_component: unknown type",
        [{"edit": "add_component", "id": "pump", "type": "pump", "params": {}}],
    ),
    ("remove_component: unknown id", [{"edit": "remove_component", "id": "pump"}]),
    ("rename_component: unknown id", [{"edit": "rename_component", "id": "pump", "new_id": "p"}]),
    (
        "rename_component: duplicate id",
        [{"edit": "rename_component", "id": "till", "new_id": "exit"}],
    ),
    (
        "set_setting: unknown id",
        [{"edit": "set_setting", "id": "pump", "path": "/capacity", "value": 1}],
    ),
    (
        "set_setting: no parent",
        [{"edit": "set_setting", "id": "till", "path": "/arrival/mean", "value": 1}],
    ),
    ("remove_setting: missing", [{"edit": "remove_setting", "id": "till", "path": "/nothing"}]),
    (
        "remove_experiment_field: missing",
        [{"edit": "remove_experiment_field", "id": "base", "field": "seed"}],
    ),
    (
        "set_parameter: new without value and type",
        [{"edit": "set_parameter", "id": "speed", "value": 1}],
    ),
    (
        "remove_parameter_field: missing",
        [{"edit": "remove_parameter_field", "id": "spare", "field": "max"}],
    ),
    ("remove_parameter: unknown", [{"edit": "remove_parameter", "id": "speed"}]),
    ("remove_parameter: referenced", [{"edit": "remove_parameter", "id": "tills"}]),
    (
        "rename_parameter: duplicate id",
        [{"edit": "rename_parameter", "id": "tills", "new_id": "spare"}],
    ),
    ("set_experiment: schema", [{"edit": "set_experiment", "id": "base", "scenarios": 3}]),
    ("remove_experiment: unknown", [{"edit": "remove_experiment", "id": "long"}]),
    (
        "set_scenario: unknown experiment",
        [{"edit": "set_scenario", "experiment_id": "long", "id": "s", "set": {}}],
    ),
    (
        "set_scenario: unknown parameter",
        [{"edit": "set_scenario", "experiment_id": "base", "id": "s", "set": {"speed": 1}}],
    ),
    (
        "remove_scenario: unknown experiment",
        [{"edit": "remove_scenario", "experiment_id": "long", "id": "more"}],
    ),
    (
        "remove_scenario: unknown scenario",
        [{"edit": "remove_scenario", "experiment_id": "base", "id": "less"}],
    ),
    ("set_path: no parent", [{"edit": "set_path", "path": "/meta/extra/name", "value": "x"}]),
    ("set_path: out of reach", [{"edit": "set_path", "path": "/domain", "value": "optimization"}]),
    ("set_path: schema", [{"edit": "set_path", "path": "/meta/name", "value": 5}]),
    ("remove_path: missing", [{"edit": "remove_path", "path": "/meta/author"}]),
    ("remove_path: out of reach", [{"edit": "remove_path", "path": "/components/0"}]),
    ("set_ui: unknown id", [{"edit": "set_ui", "id": "pump", "ui": {}}]),
    ("set_label: unknown id", [{"edit": "set_label", "id": "pump", "label": "x"}]),
]


def test_every_edit_kind_with_a_rejection_case_has_its_request_test() -> None:
    kinds = {edits[-1]["edit"] for _, edits in REJECTED}
    # connect is rejected only when it breaks the schema (an optimization model, below);
    # disconnect never is.
    assert kinds == set(EDIT_KINDS) - {"connect", "disconnect"}


@pytest.mark.parametrize(("case", "edits"), REJECTED, ids=[case for case, _ in REJECTED])
def test_an_edit_that_cannot_be_applied_is_400_with_e180_and_nothing_is_saved(
    client: TestClient, case: str, edits: list[Json]
) -> None:
    pid = seeded(client)
    first = {"edit": "set_label", "id": "exit", "label": "Door"}
    response = edit(client, pid, first, *edits)
    assert response.status_code == 400
    body = response.json()
    assert_error(body, "E180")
    [issue] = body["issues"]
    assert issue["code"] == "E180" and issue["severity"] == "error"
    assert issue["path"] == f"/edits/{len(edits)}"
    assert issue["component"] is None
    assert issue["message"] and issue["hint"]
    assert body["error"]["message"] == issue["message"]
    assert "Traceback" not in response.text and "Error(" not in response.text
    assert on_disk(client, pid) == (shop(), 1)


def test_connect_in_an_optimization_model_is_e180(client: TestClient) -> None:
    pid = seeded(client, plan())
    response = edit(client, pid, {"edit": "connect", "from": "a.out", "to": "b.in"})
    assert response.status_code == 400
    body = response.json()
    assert_error(body, "E180")
    assert [issue["path"] for issue in body["issues"]] == ["/edits/0"]
    assert on_disk(client, pid) == (plan(), 1)


def test_remove_experiment_in_an_optimization_model_is_e180_not_500(client: TestClient) -> None:
    """Review of PR #35: an optimization model has no experiments."""
    pid = seeded(client, plan())
    response = edit(client, pid, {"edit": "remove_experiment", "id": "base"})
    assert response.status_code == 400
    assert_error(response.json(), "E180")
    assert on_disk(client, pid) == (plan(), 1)


def test_a_null_scenario_set_in_a_batch_does_not_fail_the_request(client: TestClient) -> None:
    """Review of PR #35: a batch may pass through a state the schema pass would refuse."""
    pid = seeded(client)
    response = edit(
        client,
        pid,
        {"edit": "set_experiment", "id": "base", "scenarios": [{"id": "s", "set": None}]},
        {"edit": "remove_parameter", "id": "spare"},
        {"edit": "set_experiment", "id": "base", "scenarios": []},
    )
    assert response.status_code == 200
    assert "spare" not in response.json()["model"]["parameters"]


def test_a_stale_base_revision_is_409_with_e181_and_nothing_is_applied(client: TestClient) -> None:
    pid = seeded(client)
    response = edit(client, pid, {"edit": "set_label", "id": "till", "label": "X"}, base_revision=0)
    assert response.status_code == 409
    body = response.json()
    assert set(body) == {"error", "issues", "request_id", "model", "revision"}
    assert body["error"]["code"] == "E181"
    assert "0" in body["error"]["message"] and "1" in body["error"]["message"]
    assert body["issues"] == []
    assert (body["model"], body["revision"]) == (shop(), 1)
    assert on_disk(client, pid) == (shop(), 1)


@pytest.mark.parametrize(
    ("body", "path"),
    [
        ({}, "/edits"),
        ({"edits": []}, "/edits"),
        ({"edits": "set_label"}, "/edits"),
        ({"edits": [{"edit": "fly"}]}, "/edits/0/edit"),
        ({"edits": [{"edit": "set_label", "id": 1, "label": None}]}, "/edits/0/id"),
        (
            {"edits": [{"edit": "set_label", "id": "a", "label": None}], "base_revision": "1"},
            "/base_revision",
        ),
        (
            {"edits": [{"edit": "set_label", "id": "a", "label": None}], "base_revision": True},
            "/base_revision",
        ),
        ({"edits": [{"edit": "set_label", "id": "a", "label": None}], "force": True}, "/force"),
    ],
)
def test_a_malformed_edit_request_is_400_with_e184(
    client: TestClient, body: Json, path: str
) -> None:
    pid = seeded(client)
    response = client.post(f"/v1/projects/{pid}/model/edits", json=body)
    assert response.status_code == 400
    answer = response.json()
    assert_error(answer, "E184")
    assert [issue["path"] for issue in answer["issues"]] == [path]
    assert on_disk(client, pid) == (shop(), 1)


def test_a_model_this_service_saved_is_not_checked_again_before_an_edit(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The model an edit starts from passed the schema pass when it was saved (#590); one that
    another program wrote has not."""
    checked: list[object] = []

    def counted(document: object) -> list[Issue]:
        checked.append(document)
        return schema_pass(document)

    monkeypatch.setattr(model_store, "schema_pass", counted)
    pid = new_project(client)
    put(client, pid, plain_shop())
    move = {"edit": "set_ui", "id": "till", "ui": {"x": 8, "y": 16}}
    for x in (8, 16):
        move["ui"] = {"x": x, "y": 16}
        assert edit(client, pid, move).status_code == 200
    assert checked == []

    path = folder(client, pid) / MODEL_FILE
    written = json.loads(path.read_text(encoding="utf-8"))
    written["meta"]["name"] = "Another"
    path.write_text(json.dumps(written), encoding="utf-8")
    assert edit(client, pid, move).status_code == 200
    assert checked == [written]


def test_edits_on_a_model_json_that_fails_the_schema_are_e186(client: TestClient) -> None:
    pid = seeded(client)
    broken = shop()
    broken["surprise"] = 1
    (folder(client, pid) / MODEL_FILE).write_text(json.dumps(broken), encoding="utf-8")
    response = edit(client, pid, {"edit": "set_label", "id": "till", "label": "X"})
    assert response.status_code == 400
    body = response.json()
    assert_error(body, "E186")
    assert [issue["code"] for issue in body["issues"]] == ["E100"]
    # A whole-model PUT replaces it.
    assert put(client, pid, shop()).status_code == 200


def test_a_rejected_write_is_not_a_write(client: TestClient) -> None:
    pid = seeded(client)
    edit(client, pid, {"edit": "remove_component", "id": "pump"})
    edit(client, pid, {"edit": "set_label", "id": "till", "label": "X"}, base_revision=0)
    put(client, pid, "{")
    response = edit(client, pid, {"edit": "set_label", "id": "till", "label": "X"})
    assert response.json()["revision"] == 2


# --- POST .../validate -----------------------------------------------------------------


class FlaggingAdapter(ProcessAdapter):
    """The process adapter with one engine-specific issue from ``validate``."""

    name = "flagging"
    calls: list[str]

    def __init__(self) -> None:
        self.calls = []

    def validate(self, model: Model) -> list[Issue]:
        self.calls.append(model.meta.name)
        return [
            Issue(
                code="E300",
                component="till",
                path="/components/2",
                message="The engine cannot run 'till' this way.",
                hint="Change it.",
            )
        ]


@pytest.fixture
def flagging(config: ServiceConfig) -> tuple[FastAPI, FlaggingAdapter]:
    adapter = FlaggingAdapter()
    return create_app(dataclasses.replace(config, adapters={"flagging": adapter})), adapter


def test_validate_runs_the_schema_and_meaning_passes_then_the_adapter(
    flagging: tuple[FastAPI, FlaggingAdapter],
) -> None:
    app, adapter = flagging
    with TestClient(app, base_url=BASE_URL, headers=AUTH) as client:
        model = shop()
        component(model, "arrivals")["params"]["interarrival"] = {
            "dist": "normal",
            "mean": "1 min",
            "sd": "1 min",
        }
        pid = seeded(client, model)
        response = client.post(f"/v1/projects/{pid}/validate")
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"revision", "issues"}
        assert body["revision"] == 1
        # The meaning pass's warnings, then the adapter's issue. Arrivals about every
        # 1.08 min (the clipped normal) need 1.38 tills of the one there is, under its
        # failure, and of the pool under its rota: W201 at both since #73.
        warnings = ["W201", "W201", "W202", *SHOP_CODES]
        assert [issue["code"] for issue in body["issues"]] == [*warnings, "E300"]
        assert adapter.calls == ["Shop"]
        # A write's response carries loading's issues only, not the adapter's.
        response = edit(client, pid, {"edit": "set_label", "id": "till", "label": "X"})
        assert [issue["code"] for issue in response.json()["issues"]] == warnings
        assert adapter.calls == ["Shop"]


def test_validate_does_not_call_the_adapter_after_a_meaning_error(
    flagging: tuple[FastAPI, FlaggingAdapter],
) -> None:
    app, adapter = flagging
    with TestClient(app, base_url=BASE_URL, headers=AUTH) as client:
        model = shop()
        component(model, "till")["params"]["capacity"] = "two"
        pid = seeded(client, model)
        body = client.post(f"/v1/projects/{pid}/validate").json()
        assert [issue["code"] for issue in body["issues"]] == ["E123"]
        assert adapter.calls == []


def test_validate_reports_a_schema_failure_of_the_saved_file(client: TestClient) -> None:
    pid = seeded(client)
    (folder(client, pid) / MODEL_FILE).write_text('{"format_version": "0.1"}', encoding="utf-8")
    body = client.post(f"/v1/projects/{pid}/validate").json()
    assert body["issues"] and {issue["code"] for issue in body["issues"]} == {"E100"}


def test_validate_of_the_default_models(client: TestClient) -> None:
    """A new process model's one issue is W204 at /components, a warning (#95; owner
    decision #188, option A); a new optimization model starts empty, so its one issue is
    E179 at /variables (#80, D2)."""
    pid = new_project(client, "process")
    body = client.post(f"/v1/projects/{pid}/validate").json()
    assert body["revision"] == 0
    assert [(issue["code"], issue["severity"]) for issue in body["issues"]] == [("W204", "warning")]
    pid = new_project(client, "optimization")
    body = client.post(f"/v1/projects/{pid}/validate").json()
    assert [(issue["code"], issue["path"]) for issue in body["issues"]] == [("E179", "/variables")]


def test_validate_checks_data_references_against_the_project(client: TestClient) -> None:
    model = shop()
    component(model, "arrivals")["params"]["interarrival"] = {
        "dist": "empirical",
        "data": {"file": "a.csv", "column": "gap"},
    }
    pid = seeded(client, model)
    body = client.post(f"/v1/projects/{pid}/validate").json()
    assert [issue["code"] for issue in body["issues"]] == ["E162", *SHOP_CODES]


# --- a saved model is loaded once for its check (#696) ---------------------------------


@pytest.fixture
def loads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """One entry for each time the store loads a model."""
    seen: list[str] = []

    def noted(name: str, load: Any) -> Any:
        def noting(*args: Any, **options: Any) -> Any:
            seen.append(name)
            return load(*args, **options)

        return noting

    for name in ("load_text", "load_document"):
        monkeypatch.setattr(model_store, name, noted(name, getattr(model_store, name)))
    return seen


def validated(client: TestClient, pid: str) -> list[str]:
    body = client.post(f"/v1/projects/{pid}/validate").json()
    return [issue["code"] for issue in body["issues"]]


BROKEN_TILL = {"edit": "set_setting", "id": "till", "path": "/capacity", "value": "two"}


@pytest.mark.parametrize(("change", "codes"), [(BROKEN_TILL, ["E123"]), (None, [])])
def test_the_check_after_a_save_does_not_load_the_model_again(
    client: TestClient, loads: list[str], change: dict[str, Any] | None, codes: list[str]
) -> None:
    pid = seeded(client, plain_shop())
    if change is not None:
        loads.clear()
        edit(client, pid, change)
    assert len(loads) == 1
    assert validated(client, pid) == codes
    assert len(loads) == 1
    # It is kept for one check: the next one loads the file, and finds the same.
    assert validated(client, pid) == codes
    assert len(loads) == 2


def test_the_check_still_asks_the_adapter_of_a_model_loaded_at_its_save(
    flagging: tuple[FastAPI, FlaggingAdapter], loads: list[str]
) -> None:
    app, adapter = flagging
    with TestClient(app, base_url=BASE_URL, headers=AUTH) as client:
        pid = seeded(client, plain_shop())
        assert validated(client, pid) == ["E300"]
        assert (len(loads), len(adapter.calls)) == (1, 1)


def test_a_model_file_changed_since_its_save_is_loaded(
    client: TestClient, loads: list[str]
) -> None:
    pid = seeded(client, plain_shop())
    changed = plain_shop()
    component(changed, "till")["params"]["capacity"] = "two"
    write_json(folder(client, pid) / MODEL_FILE, changed)
    assert validated(client, pid) == ["E123"]
    assert len(loads) == 2


def test_another_project_s_check_does_not_get_the_model_saved_last(
    client: TestClient, loads: list[str]
) -> None:
    broken = plain_shop()
    component(broken, "till")["params"]["capacity"] = "two"
    first, _last = seeded(client, broken), seeded(client, plain_shop())
    assert validated(client, first) == ["E123"]


def test_a_model_with_warnings_or_imported_files_is_loaded_for_its_check(
    client: TestClient, loads: list[str]
) -> None:
    warned = plain_shop()
    component(warned, "arrivals")["params"]["interarrival"]["mean"] = "1 min"
    pid = seeded(client, warned)  # its arrivals outrun the till
    assert validated(client, pid) == ["W201"]
    assert len(loads) == 2
    pid = seeded(client, plain_shop())
    loads.clear()
    files = {"file": ("a.csv", b"gap\n1\n2\n", "text/csv")}
    assert client.post(f"/v1/projects/{pid}/data", files=files).status_code < 300
    assert validated(client, pid) == []  # saved before the import, checked after it
    edit(client, pid, {"edit": "set_label", "id": "till", "label": "X"})
    assert validated(client, pid) == []
    assert len(loads) == 3


# --- numbers JSON cannot hold, on every way in (review of PR #35) ---------------------

INFINITE_UI = '"ui": {"x": 1e400'


def infinite_shop_text() -> str:
    text = json.dumps(shop()).replace('"ui": {"x": 10', INFINITE_UI)
    assert INFINITE_UI in text
    return text


@pytest.mark.parametrize("number", ["1e400", "NaN", "-Infinity"])
def test_a_model_json_on_disk_with_a_number_json_cannot_hold_is_e186(
    client: TestClient, number: str
) -> None:
    pid = seeded(client)
    text = json.dumps(shop()).replace('"ui": {"x": 10', '"ui": {"x": ' + number)
    (folder(client, pid) / MODEL_FILE).write_text(text, encoding="utf-8")
    for response in (
        client.get(f"/v1/projects/{pid}/model"),
        edit(client, pid, {"edit": "set_label", "id": "till", "label": "X"}),
        edit(client, pid, {"edit": "set_label", "id": "till", "label": "X"}, base_revision=0),
    ):
        assert response.status_code == 400
        body = response.json()
        assert_error(body, "E186")
        assert [(issue["code"], issue["path"]) for issue in body["issues"]] == [
            ("E100", "/components/2/ui/x")
        ]
    # Nothing moved: the revision is where it was.
    assert json.loads((folder(client, pid) / PROJECT_FILE).read_text())["model_revision"] == 1
    # Validate reports the admission gate's E100, at its place, and nothing else.
    body = client.post(f"/v1/projects/{pid}/validate").json()
    assert [(issue["code"], issue["path"]) for issue in body["issues"]] == [
        ("E100", "/components/2/ui/x")
    ]
    # A whole-model PUT replaces it.
    assert put(client, pid, shop()).status_code == 200


def test_an_opened_folder_whose_model_json_holds_one_is_e186_when_read(
    client: TestClient, tmp_path: Path
) -> None:
    pid = seeded(client)
    source = folder(client, pid)
    (source / MODEL_FILE).write_text(infinite_shop_text(), encoding="utf-8")
    moved = tmp_path / "moved"
    source.rename(moved)
    assert client.post("/v1/projects/open", json={"path": str(moved)}).status_code == 200
    response = client.get(f"/v1/projects/{pid}/model")
    assert response.status_code == 400
    assert_error(response.json(), "E186")


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-1e400"])
def test_a_put_body_with_a_number_json_cannot_hold_is_e100(client: TestClient, number: str) -> None:
    pid = new_project(client)
    text = json.dumps(shop()).replace('"ui": {"x": 10', '"ui": {"x": ' + number)
    response = put(client, pid, text)
    assert response.status_code == 400
    assert_error(response.json(), "E100")
    assert on_disk(client, pid)[1] == 0


@pytest.mark.parametrize("number", ["NaN", "Infinity", "1e400"])
def test_an_edit_value_with_a_number_json_cannot_hold_is_e184(
    client: TestClient, number: str
) -> None:
    pid = seeded(client)
    body = '{"edits": [{"edit": "set_path", "path": "/meta/x", "value": [' + number + "]}]}"
    response = client.post(
        f"/v1/projects/{pid}/model/edits",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    answer = response.json()
    assert_error(answer, "E184")
    assert [issue["path"] for issue in answer["issues"]] == ["/edits/0/value"]
    assert on_disk(client, pid) == (shop(), 1)


@pytest.mark.parametrize("number", ["NaN", "1e400"])
def test_other_bodies_with_a_number_json_cannot_hold_are_e184(
    client: TestClient, number: str
) -> None:
    for path, body in (
        ("/v1/projects", '{"name": ' + number + "}"),
        ("/v1/projects/open", '{"path": ' + number + "}"),
        (
            f"/v1/projects/{seeded(client)}/model/edits",
            '{"edits": [{"edit": "set_label", "id": "a", "label": null}], "base_revision": '
            + number
            + "}",
        ),
    ):
        response = client.post(path, content=body, headers={"Content-Type": "application/json"})
        assert response.status_code == 400, path
        assert_error(response.json(), "E184")


def deep(levels: int) -> object:
    value: object = 0
    for _ in range(levels):
        value = [value]
    return value


def test_a_model_nested_past_64_levels_is_400_with_e100_and_not_saved(client: TestClient) -> None:
    """PUT reads the body as spec 1 reads a file, 64 levels at most (#290)."""
    pid = new_project(client)
    model = shop()
    model["components"][0]["ui"] = {"n": deep(61)}  # 3 + 1 + 61 = 65 levels
    response = put(client, pid, model)
    assert response.status_code == 400
    assert_error(response.json(), "E100")
    assert "nested too deeply" in response.json()["issues"][0]["message"]
    assert on_disk(client, pid)[1] == 0


@pytest.mark.parametrize("levels", [64, 5_000])
def test_an_edit_batch_nested_past_64_levels_is_refused_not_500(
    client: TestClient, levels: int
) -> None:
    """The body of POST .../edits, parsed by the framework, is bounded too (#290)."""
    pid = seeded(client)
    text = '{"edits": [{"edit": "set_label", "id": "till", "label": ' + "[" * levels
    text += "]" * levels + "}]}"
    response = client.post(
        f"/v1/projects/{pid}/model/edits",
        content=text,
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 400
    assert on_disk(client, pid)[1] == 1


def test_a_deep_model_is_refused_by_its_size_and_read_without_being_indented(
    client: TestClient,
) -> None:
    """#1104: 0.2 MiB as sent, over 10 MiB indented. A file of it still opens."""
    pid = new_project(client)
    model = shop()
    model["components"][0]["ui"] = {"n": [0] * 100_000}
    for _ in range(50):
        model["components"][0]["ui"]["n"] = [model["components"][0]["ui"]["n"]]
    text = json.dumps(model, separators=(",", ":"))
    response = put(client, pid, model)
    assert response.status_code == 400
    assert_error(response.json(), "E100")
    assert "more than 8 MiB" in response.json()["issues"][0]["message"]
    (folder(client, pid) / MODEL_FILE).write_text(text, encoding="utf-8")
    assert client.get(f"/v1/projects/{pid}/model").status_code == 200
    tracemalloc.start()
    try:
        assert admit(model) is None
        assert tracemalloc.get_traced_memory()[1] < 5 * 2**20
    finally:
        tracemalloc.stop()


def test_a_stored_model_nested_past_64_levels_is_400_with_e186(client: TestClient) -> None:
    pid = new_project(client)
    model = shop()
    model["components"][0]["ui"] = {"n": deep(61)}  # 3 + 1 + 61 = 65 levels
    (folder(client, pid) / MODEL_FILE).write_text(json.dumps(model), encoding="utf-8")
    response = client.get(f"/v1/projects/{pid}/model")
    assert response.status_code == 400
    assert_error(response.json(), "E186")


def test_a_model_of_64_levels_is_served_and_its_answer_reads_back(client: TestClient) -> None:
    """GET wraps the model in ``{model, revision}``, one level more; the MCP client reads
    that answer with ``read_json`` (review of PR #302)."""
    pid = new_project(client)
    model = shop()
    model["components"][0]["ui"] = {"n": deep(60)}  # the file: 3 + 1 + 60 = 64 levels
    assert put(client, pid, model).status_code == 200
    response = client.get(f"/v1/projects/{pid}/model")
    assert response.status_code == 200
    assert read_json(response.content)["model"] == model  # type: ignore[index]


@pytest.mark.parametrize("depth", [63, 64, 65, 66])
@pytest.mark.parametrize("way", ["put", "edit"])
def test_a_model_the_store_accepts_it_can_read_back(
    client: TestClient, way: str, depth: int
) -> None:
    """Whatever way a model is written, the store saves it only when it can read it back:
    at most 64 levels (#290). An edit's value can land deeper in the model than it sits in
    the request (Codex on PR #302: ``/service/mean`` is 5 levels down), so the limit is
    checked on the model saved, in ``admit``, not on the request."""
    pid = seeded(client)
    if way == "put":
        model = shop()
        model["components"][0]["ui"] = {"n": deep(depth - 4)}
        response = put(client, pid, model, base_revision=1)
    else:
        value = deep(depth - 5)  # components, the component, params, service, mean
        till = {"edit": "set_setting", "id": "till", "path": "/service/mean", "value": value}
        response = edit(client, pid, till, base_revision=1)
    saved = client.get(f"/v1/projects/{pid}/model")
    assert saved.status_code == 200, saved.text
    if depth <= 64:
        assert response.status_code == 200, response.text
        assert saved.json()["revision"] == 2
    else:
        assert response.status_code == 400
        assert_error(response.json(), "E100" if way == "put" else "E180")
        assert "nested too deeply" in response.json()["issues"][0]["message"]
        assert saved.json()["revision"] == 1


def test_validate_checks_each_member_of_a_chain_with_its_adapter(
    flagging: tuple[FastAPI, FlaggingAdapter],
) -> None:
    """Review of PR #495: a chain has no adapter of its own, and validate failed with an
    AssertionError (500); each member is now checked by its own adapter, its issues at the
    member's place (second review: with an adapter that reports one issue per member)."""
    app, adapter = flagging
    chain = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "compat"
            / "models"
            / "0.18"
            / "chain_of_two_cafes.json"
        ).read_text("utf-8")
    )
    with TestClient(app, base_url=BASE_URL, headers=AUTH) as client:
        pid = seeded(client, chain)
        response = client.post(f"/v1/projects/{pid}/validate")
    assert response.status_code == 200, response.text
    found = [
        (issue["code"], issue["path"])
        for issue in response.json()["issues"]
        if issue["code"] == "E300"
    ]
    assert found == [
        ("E300", "/models/0/model/components/2"),
        ("E300", "/models/1/model/components/2"),
    ]
    assert len(adapter.calls) == 2


# --- edits that remove (#262) --------------------------------------------------------------


def test_a_setting_and_an_experiment_field_are_removed_by_edits_and_validated(
    client: TestClient,
) -> None:
    """Through the API: the edits save, the response's issues are validation's, and the
    earlier model written back (Undo) restores both."""
    pid = new_project(client)
    assert client.put(f"/v1/projects/{pid}/model", content=json.dumps(shop())).status_code == 200
    before = client.get(f"/v1/projects/{pid}/model").json()
    edits = {
        "edits": [
            {"edit": "set_experiment", "id": "base", "seed": 7},
            {"edit": "remove_experiment_field", "id": "base", "field": "seed"},
            {"edit": "remove_setting", "id": "till", "path": "/service"},
        ]
    }
    response = client.post(f"/v1/projects/{pid}/model/edits", json=edits)
    assert response.status_code == 200, response.text
    body = response.json()
    [till] = [item for item in body["model"]["components"] if item["id"] == "till"]
    assert "service" not in till["params"]
    assert "seed" not in body["model"]["experiments"][0]
    # A required setting removed: saved, and validation says what is missing.
    assert any(issue["component"] == "till" for issue in body["issues"])
    assert on_disk(client, pid)[0] == body["model"]
    undone = client.put(
        f"/v1/projects/{pid}/model",
        content=json.dumps(before["model"]),
        params={"base_revision": body["revision"]},
    )
    assert undone.status_code == 200
    assert on_disk(client, pid)[0] == before["model"]


def test_removing_what_is_not_there_is_e180_and_saves_nothing(client: TestClient) -> None:
    pid = new_project(client)
    assert client.put(f"/v1/projects/{pid}/model", content=json.dumps(shop())).status_code == 200
    model, revision = on_disk(client, pid)
    edits = {"edits": [{"edit": "remove_setting", "id": "till", "path": "/nothing"}]}
    response = client.post(f"/v1/projects/{pid}/model/edits", json=edits)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "E180"
    assert on_disk(client, pid) == (model, revision)


# --- spec 5's domains (#445) ------------------------------------------------------------------


def stepped_project(client: TestClient, domain: str) -> str:
    response = client.post("/v1/projects", json={"name": "New", "domain": domain})
    assert response.status_code == 200, response.text
    pid: str = response.json()["id"]
    return pid


def test_the_edit_tools_build_a_system_dynamics_model(client: TestClient) -> None:
    """#445: the existing edits work on the new types, with no new edit kinds."""
    pid = stepped_project(client, "system_dynamics")
    response = edit(
        client,
        pid,
        {"edit": "set_parameter", "id": "rate", "value": 0.1, "type": "number"},
        {"edit": "add_component", "id": "untrained", "type": "stock", "params": {"initial": "1"}},
        {"edit": "add_component", "id": "trained", "type": "stock", "params": {"initial": "0"}},
        {
            "edit": "add_component",
            "id": "practice",
            "type": "flow",
            "params": {"from": "untrained", "to": "trained", "rate": "$rate * untrained"},
        },
        base_revision=0,
    )
    assert response.status_code == 200, response.text
    assert response.json()["issues"] == []
    model, revision = on_disk(client, pid)
    assert revision == 1
    assert [item["type"] for item in model["components"]] == ["stock", "stock", "flow"]
    renamed = edit(client, pid, {"edit": "rename_component", "id": "trained", "new_id": "skilled"})
    assert renamed.status_code == 200, renamed.text
    model, _ = on_disk(client, pid)
    assert component(model, "practice")["params"]["to"] == "skilled"


def test_the_edit_tools_build_an_agent_model(client: TestClient) -> None:
    pid = stepped_project(client, "agent")
    population = {
        "count": 100,
        "states": ["well", "ill"],
        "initial": {"well": 99, "ill": 1},
    }
    response = edit(
        client,
        pid,
        {"edit": "add_component", "id": "people", "type": "population", "params": population},
        {
            "edit": "add_component",
            "id": "infection",
            "type": "transition",
            "params": {
                "population": "people",
                "from": "well",
                "to": "ill",
                "rate": "0.3 1/d",
                "contact": "ill",
            },
        },
        base_revision=0,
    )
    assert response.status_code == 200, response.text
    assert response.json()["issues"] == []
    model, _ = on_disk(client, pid)
    assert component(model, "infection")["params"]["population"] == "people"
    assert model["experiments"][0]["time_step"] == "0.25 d"  # from its rate, 0.3 a day (#806)


@pytest.mark.parametrize("domain", ["system_dynamics", "agent"])
def test_the_edit_tools_set_the_step_and_the_time_unit(client: TestClient, domain: str) -> None:
    """#807: neither could be changed by any edit."""
    pid = stepped_project(client, domain)
    response = edit(
        client,
        pid,
        {"edit": "set_experiment", "id": "base", "time_step": "0.1 d", "record_interval": "2 d"},
        {"edit": "set_experiment", "id": "second"},
        base_revision=0,
    )
    assert response.status_code == 200, response.text
    base, second = on_disk(client, pid)[0]["experiments"]
    assert (base["time_step"], base["record_interval"]) == ("0.1 d", "2 d")
    assert (second["time_step"], second["length"]) == ("0.1 d", base["length"])
    unit = edit(client, pid, {"edit": "set_path", "path": "/time_unit", "value": "h"})
    assert unit.status_code == (200 if domain == "system_dynamics" else 400)


# --- a model.json another program changed (#811) ------------------------------------------------


def outside(client: TestClient, pid: str, till: str) -> Json:
    """An editor's change of ``model.json``: the service is not asked."""
    path = folder(client, pid) / MODEL_FILE
    model: Json = json.loads(path.read_text(encoding="utf-8"))
    component(model, "till")["label"] = till
    path.write_text(json.dumps(model, indent=4), encoding="utf-8")
    return model


def test_an_undo_never_erases_an_outside_edit(client: TestClient) -> None:
    """SWE-1: undo writes the earlier model with the revision it knows. The file had changed and
    the revision had not, so the write passed and the change was gone."""
    pid = seeded(client)
    before, revision = on_disk(client, pid)
    saved = edit(client, pid, {"edit": "set_label", "id": "exit", "label": "Door"}).json()
    changed = outside(client, pid, "Main till")
    refused = put(client, pid, before, base_revision=saved["revision"])
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "E181"
    assert refused.json()["model"] == changed
    assert refused.json()["revision"] == saved["revision"] + 1 == revision + 2
    assert on_disk(client, pid) == (changed, revision + 2)
    # Once the change is known, the person's own choice is written.
    assert put(client, pid, before, base_revision=revision + 2).status_code == 200
    assert on_disk(client, pid) == (before, revision + 3)


def test_an_outside_edit_is_a_new_revision_by_no_known_client(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = seeded(client)
    _, revision = on_disk(client, pid)
    told: list[tuple[int, str | None]] = []
    monkeypatch.setattr(
        ProjectEvents, "model_written", lambda _self, _pid, at, by: told.append((at, by))
    )
    changed = outside(client, pid, "Main till")
    for _ in range(3):  # taken in once
        assert client.get(f"/v1/projects/{pid}/model").json() == {
            "model": changed,
            "revision": revision + 1,
        }
    assert told == [(revision + 1, None)]
    refused = edit(
        client, pid, {"edit": "set_label", "id": "exit", "label": "Out"}, base_revision=revision
    )
    assert refused.status_code == 409


def test_a_change_of_both_files_at_one_revision_is_taken_in(client: TestClient) -> None:
    """A ``git pull`` brings another machine's ``model.json`` and ``project.json``, which may
    number a different model with the same revision."""
    pid = seeded(client)
    before, revision = on_disk(client, pid)
    changed = outside(client, pid, "From the other machine")
    where = folder(client, pid)
    record = json.loads((where / PROJECT_FILE).read_text(encoding="utf-8"))
    record["model_sha256"] = hashlib.sha256((where / MODEL_FILE).read_bytes()).hexdigest()
    (where / PROJECT_FILE).write_text(json.dumps(record), encoding="utf-8")
    assert put(client, pid, before, base_revision=revision).status_code == 409
    assert on_disk(client, pid) == (changed, revision + 1)


def test_a_project_saved_before_the_digest_keeps_its_revision(client: TestClient) -> None:
    """Its ``project.json`` holds no digest, so nothing says the file changed; from its first
    use, a change is seen as in any project."""
    pid = seeded(client)
    where = folder(client, pid)
    record = json.loads((where / PROJECT_FILE).read_text(encoding="utf-8"))
    for digest in (None, "no digest", 3):
        record["model_sha256"] = digest
        (where / PROJECT_FILE).write_text(json.dumps(record), encoding="utf-8")
        response = client.get(f"/v1/projects/{pid}/model").json()
        assert response["revision"] == record["model_revision"]
    changed = outside(client, pid, "Main till")
    response = client.get(f"/v1/projects/{pid}/model").json()
    assert (response["model"], response["revision"]) == (changed, record["model_revision"] + 1)


def test_an_unchanged_file_is_read_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The digest is not taken again for a file whose size, time and place are the same."""
    pid = seeded(client)
    monkeypatch.setattr(model_store, "_TICK_NS", 0)  # it was saved this moment
    client.get(f"/v1/projects/{pid}/model")
    monkeypatch.setattr(model_store, "sha256", lambda _data: pytest.fail("read again"))
    client.get(f"/v1/projects/{pid}/model")


def test_an_outside_edit_that_cannot_be_recorded_is_still_shown(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = seeded(client)
    _, revision = on_disk(client, pid)
    changed = outside(client, pid, "Main till")

    def refused(*_: object) -> None:
        raise PermissionError

    with monkeypatch.context() as patched:
        patched.setattr(model_store, "write_json", refused)
        response = client.get(f"/v1/projects/{pid}/model").json()
        assert response == {"model": changed, "revision": revision}
    assert client.get(f"/v1/projects/{pid}/model").json()["revision"] == revision + 1


def test_an_undo_never_erases_a_file_left_unusable(client: TestClient) -> None:
    """A hand edit with a comma too many is no model, so it has no revision; the undo is refused
    until the file is put right or a write that states no revision replaces it."""
    pid = seeded(client)
    before, revision = on_disk(client, pid)
    path = folder(client, pid) / MODEL_FILE
    broken = path.read_text(encoding="utf-8").replace("{", "{,", 1)
    path.write_text(broken, encoding="utf-8")
    refused = put(client, pid, before, base_revision=revision)
    assert refused.status_code == 400
    assert_error(refused.json(), "E186")
    assert path.read_text(encoding="utf-8") == broken
    assert put(client, pid, before).status_code == 200
    path.unlink()
    assert put(client, pid, before, base_revision=revision + 1).status_code == 200


def test_a_change_that_cannot_be_recorded_is_not_written_over(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #811: ``project.json`` could not be written for a moment, and the save that
    followed, which goes another way, could."""
    pid = seeded(client)
    before, revision = on_disk(client, pid)
    changed = outside(client, pid, "Main till")

    def refused(*_: object) -> None:
        raise PermissionError

    with monkeypatch.context() as patched:
        patched.setattr(model_store, "write_json", refused)
        for answer in (
            put(client, pid, before, base_revision=revision),
            edit(client, pid, {"edit": "set_label", "id": "exit", "label": "Door"}),
        ):
            assert answer.status_code == 400
            assert_error(answer.json(), "E186")
            assert "could not be recorded" in answer.json()["error"]["message"]
    assert put(client, pid, before, base_revision=revision).status_code == 409
    assert on_disk(client, pid) == (changed, revision + 1)


def pulled(where: Path, revision: int) -> None:
    """Another machine's ``project.json`` beside the ``model.json`` now in ``where``."""
    record = json.loads((where / PROJECT_FILE).read_text(encoding="utf-8"))
    record["model_sha256"] = hashlib.sha256((where / MODEL_FILE).read_bytes()).hexdigest()
    record["model_revision"] = revision
    (where / PROJECT_FILE).write_text(json.dumps(record), encoding="utf-8")


def test_a_pull_that_could_not_be_recorded_at_first_is_not_forgotten(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = seeded(client)
    before, revision = on_disk(client, pid)
    changed = outside(client, pid, "From the other machine")
    pulled(folder(client, pid), revision)

    def refused(*_: object) -> None:
        raise PermissionError

    with monkeypatch.context() as patched:
        patched.setattr(model_store, "write_json", refused)
        assert client.get(f"/v1/projects/{pid}/model").json()["revision"] == revision
    assert put(client, pid, before, base_revision=revision).status_code == 409
    assert on_disk(client, pid) == (changed, revision + 1)


def test_a_pull_never_lowers_the_revision(client: TestClient) -> None:
    """Review of #811: an older commit whose model is the current one brought its lower number
    back, and a later save reached a number that a window still held."""
    pid = seeded(client)
    revision = 0
    for label in ("Door", "Out", "Door"):
        revision = edit(client, pid, {"edit": "set_label", "id": "exit", "label": label}).json()[
            "revision"
        ]
    model, _ = on_disk(client, pid)
    pulled(folder(client, pid), revision - 2)
    answer = client.get(f"/v1/projects/{pid}/model").json()
    assert answer == {"model": model, "revision": revision + 1}


def test_a_pull_that_raises_the_revision_is_told_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = seeded(client)
    told: list[tuple[int, str | None]] = []
    monkeypatch.setattr(
        ProjectEvents, "model_written", lambda _self, _pid, at, by: told.append((at, by))
    )
    outside(client, pid, "From the other machine")
    pulled(folder(client, pid), 9)
    for _ in range(2):
        assert client.get(f"/v1/projects/{pid}/model").json()["revision"] == 9
    assert told == [(9, None)]


def test_a_change_made_while_a_write_is_worked_out_is_kept(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #811: the file was compared once, when the write began."""
    pid = seeded(client)
    model, revision = on_disk(client, pid)
    label = {"edit": "set_label", "id": "exit", "label": "Door"}
    writes: list[Callable[[int], httpx2.Response]] = [
        lambda base: edit(client, pid, label, base_revision=base),
        lambda base: put(client, pid, model, base_revision=base),
        lambda _base: edit(client, pid, label),
    ]
    check = ModelStore._check_revision
    for number, write in enumerate(writes, 1):

        def then_changed(*args: Any, name: str = f"Till {number}") -> None:
            check(*args)
            outside(client, pid, name)

        with monkeypatch.context() as patched:
            patched.setattr(ModelStore, "_check_revision", then_changed)
            answer = write(revision)
        assert answer.status_code == 409 and answer.json()["error"]["code"] == "E181"
        revision = answer.json()["revision"]
        saved, at = on_disk(client, pid)
        assert (component(saved, "till")["label"], at) == (f"Till {number}", number + 1)
        assert not list(folder(client, pid).glob("*.tmp*"))
