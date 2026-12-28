"""The size limits of request bodies and of ``model.json`` (spec 3 "Service rules", "What an
input may cost"; #564).

Acceptance row (M23h): a body over its route's limit is 400 with E184 before it is parsed,
an edit batch as large as the model limit is taken, and a project folder whose
``model.json`` is over the limit is refused with E186.
"""

import asyncio
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from ithax.runs import chain
from ithax.service import run_service
from ithax.service.app import route_table
from ithax.service.body_limit import MAX_BODY_BYTES, MAX_MODEL_BYTES, limit_of
from ithax.service.errors import ServiceError
from ithax.service.model_store import ModelStore
from ithax.service.projects_store import MODEL_FILE
from service.service_support import PORT, TOKEN, assert_error
from service.test_models import folder, new_project, put, shop

MiB = 2**20
JSON = {"Content-Type": "application/json"}
LABEL = {"edits": [{"edit": "set_label", "id": "arrivals", "label": None}]}


def _never(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("the route ran")


def test_the_limits_of_spec_3() -> None:
    assert MAX_MODEL_BYTES == 8 * MiB
    assert MAX_BODY_BYTES == 1 * MiB
    assert limit_of("PUT", "/v1/projects/p/model") == MAX_MODEL_BYTES
    assert limit_of("POST", "/v1/projects/p/model/edits") == MAX_MODEL_BYTES
    assert limit_of("POST", "/v1/projects") == MAX_MODEL_BYTES
    assert limit_of("POST", "/v1/projects/p/data") is None
    assert limit_of("POST", "/v1/calculators/columns") is None
    assert limit_of("POST", "/v1/projects/import") is None
    assert limit_of("POST", "/v1/calculators/compare_groups") == MAX_MODEL_BYTES
    assert limit_of("PUT", "/v1/settings") == MAX_BODY_BYTES
    assert limit_of("POST", "/v1/projects/open") == MAX_BODY_BYTES
    assert limit_of("POST", "/v1/projects/p/runs") == MAX_BODY_BYTES


def test_every_route_with_a_body_has_the_limit_its_kind_gives(client: TestClient) -> None:
    """A route that carries a model, or a file's columns, is named in ``_LARGE_BODIES``; a new
    one that is not gets the 1 MiB limit, and this list says which do."""
    app: Any = client.app
    model_routes = {
        (method, path)
        for method, path in route_table(app)
        if limit_of(method, path.replace("{pid}", "p")) == MAX_MODEL_BYTES
    }
    assert model_routes == {
        ("PUT", "/v1/projects/{pid}/model"),
        ("POST", "/v1/projects"),
        ("POST", "/v1/projects/{pid}/model/edits"),
        ("POST", "/v1/calculators/{kind}"),
    }


def test_a_put_over_the_model_limit_is_400_with_e184_before_it_is_parsed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = new_project(client)
    monkeypatch.setattr(ModelStore, "put", _never)
    response = put(client, pid, b" " * (MAX_MODEL_BYTES + 1))
    assert response.status_code == 400
    assert_error(response.json(), "E184")
    assert "8 MiB" in response.json()["error"]["message"]


def _chunks(total: int) -> Iterator[bytes]:
    chunk = b" " * 65536
    for _ in range(total // len(chunk)):
        yield chunk
    yield b" " * (total % len(chunk))


def test_a_body_without_a_length_is_refused_as_soon_as_it_passes_the_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = new_project(client)
    monkeypatch.setattr(ModelStore, "put", _never)
    response = client.put(f"/v1/projects/{pid}/model", content=_chunks(MAX_MODEL_BYTES + 1))
    assert response.status_code == 400
    assert_error(response.json(), "E184")


def test_another_body_over_one_mib_is_400_with_e184(client: TestClient) -> None:
    response = client.put("/v1/settings", content=b" " * (MAX_BODY_BYTES + 1))
    assert response.status_code == 400
    assert_error(response.json(), "E184")
    assert "1 MiB" in response.json()["error"]["message"]


def test_a_body_at_the_limit_reaches_its_route(client: TestClient) -> None:
    pid = new_project(client)
    text = json.dumps(shop())
    response = put(client, pid, text + " " * (MAX_MODEL_BYTES - len(text)))
    assert response.status_code == 200


def test_a_body_is_read_only_after_the_token(client: TestClient) -> None:
    """A request without the token is refused with E182 whatever its size."""
    response = client.put(
        "/v1/settings", content=b" " * (MAX_BODY_BYTES + 1), headers={"Authorization": ""}
    )
    assert response.status_code == 401
    assert_error(response.json(), "E182")


def test_an_edit_batch_as_large_as_the_model_limit_is_taken(client: TestClient) -> None:
    pid = new_project(client)
    assert put(client, pid, shop()).status_code == 200
    # The batch's own keys and the model around the text take the rest of the 8 MiB.
    text = "x" * (MAX_MODEL_BYTES - 64 * 2**10)
    edits = [{"edit": "set_path", "path": "/meta/description", "value": text}]
    body = json.dumps({"edits": edits}).encode()
    assert MAX_MODEL_BYTES - len(body) < 64 * 2**10
    response = client.post(f"/v1/projects/{pid}/model/edits", content=body, headers=JSON)
    assert response.status_code == 200, response.json()
    assert response.json()["model"]["meta"]["description"] == text


#: Compact, two bytes an element; written indented, more than ten, so past the model limit.
WIDE_UI = {"points": [0] * (MAX_MODEL_BYTES // 8)}


def test_an_edit_that_would_make_the_model_too_large_is_e180(client: TestClient) -> None:
    pid = new_project(client)
    assert put(client, pid, shop()).status_code == 200
    edits = [{"edit": "set_ui", "id": shop()["components"][0]["id"], "ui": WIDE_UI}]
    body = json.dumps({"edits": edits}, separators=(",", ":"))
    assert len(body) <= MAX_MODEL_BYTES
    response = client.post(f"/v1/projects/{pid}/model/edits", content=body, headers=JSON)
    assert response.status_code == 400
    assert_error(response.json(), "E180")
    assert "8 MiB" in response.json()["error"]["message"]


def test_a_put_that_grows_past_the_limit_when_written_is_e100(client: TestClient) -> None:
    """The service writes ``model.json`` indented, so a compact body under the limit can be
    larger written; it is refused, so no file the service writes is one it cannot read."""
    pid = new_project(client)
    model = shop()
    model["components"][0]["ui"] = WIDE_UI
    body = json.dumps(model, separators=(",", ":"))
    assert len(body) <= MAX_MODEL_BYTES
    response = put(client, pid, body)
    assert response.status_code == 400
    assert_error(response.json(), "E100")
    assert "8 MiB" in response.json()["issues"][0]["message"]


def _oversized(where: Path) -> None:
    text = json.dumps(shop())
    (where / MODEL_FILE).write_text(text + " " * (MAX_MODEL_BYTES + 1 - len(text)))


def test_a_model_json_over_the_limit_is_e186_and_not_read(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = new_project(client)
    _oversized(folder(client, pid))
    monkeypatch.setattr(ModelStore, "_parse", _never)
    for response in (
        client.get(f"/v1/projects/{pid}/model"),
        client.post(f"/v1/projects/{pid}/validate"),
        client.post(f"/v1/projects/{pid}/model/edits", json=LABEL),
    ):
        assert response.status_code == 400
        assert_error(response.json(), "E186")
        assert "8 MiB" in response.json()["error"]["message"]


def test_a_model_json_at_the_limit_is_read(client: TestClient) -> None:
    pid = new_project(client)
    text = json.dumps(shop())
    (folder(client, pid) / MODEL_FILE).write_text(text + " " * (MAX_MODEL_BYTES - len(text)))
    assert client.get(f"/v1/projects/{pid}/model").status_code == 200


def test_the_upload_keeps_its_own_limit(client: TestClient) -> None:
    """The data upload is over 1 MiB and under its own 64 MiB limit: the middleware lets
    it through to the route, which counts it (E189 past 64 MiB, ``test_data.py``)."""
    pid = new_project(client)
    rows = b"x\n" + b"1\n" * (MAX_BODY_BYTES // 2 + 1)
    response = client.post(
        f"/v1/projects/{pid}/data", files={"file": ("big.csv", rows, "text/csv")}
    )
    assert response.status_code == 200, response.json()


# --- the review of PR #657 ---------------------------------------------------------------


def _compact() -> bytes:
    """A model file under the limit whose indented form is over it."""
    model = shop()
    model["components"][0]["ui"] = WIDE_UI
    raw = json.dumps(model, separators=(",", ":")).encode()
    assert len(raw) <= MAX_MODEL_BYTES
    return raw


def test_a_compact_model_json_under_the_limit_is_read_validated_and_run(
    client: TestClient,
) -> None:
    """Finding 1: a file is judged by its own size, never by its size once indented."""
    pid = new_project(client)
    (folder(client, pid) / MODEL_FILE).write_bytes(_compact())
    response = client.get(f"/v1/projects/{pid}/model")
    assert response.status_code == 200, response.json()
    codes = [i["code"] for i in client.post(f"/v1/projects/{pid}/validate").json()["issues"]]
    assert "E100" not in codes
    app: Any = client.app
    assert app.state.service.models.model_file(pid) == _compact()  # what a run copies


@pytest.mark.parametrize("sent", [b"", b'{"experiment_id": "no'], ids=["nothing", "a part"])
def test_a_request_cut_off_in_its_body_starts_no_run(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, sent: bytes
) -> None:
    """Finding 2: the route sees the disconnect, not a complete request with less body."""
    pid = new_project(client)
    app: Any = client.app
    started: list[object] = []
    monkeypatch.setattr(app.state.service.runs, "submit", lambda *args: started.append(args))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": f"/v1/projects/{pid}/runs",
        "raw_path": b"",
        "query_string": b"",
        "headers": [
            (b"host", f"127.0.0.1:{PORT}".encode()),
            (b"authorization", f"Bearer {TOKEN}".encode()),
            (b"content-type", b"application/json"),
            (b"content-length", b"40"),
        ],
    }
    messages = [{"type": "http.disconnect"}]
    if sent:
        messages.insert(0, {"type": "http.request", "body": sent, "more_body": True})  # type: ignore[dict-item]

    async def receive() -> Any:
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(_message: Any) -> None:
        return None

    asyncio.run(app(scope, receive, send))
    assert started == []


def test_a_project_whose_model_json_would_be_too_large_is_not_created(
    client: TestClient, tmp_path: Path
) -> None:
    """Finding 3: creation refuses what it could not read back, before it makes a folder."""
    where = tmp_path / "large"
    name = "x" * (MAX_MODEL_BYTES - 4096)
    body = json.dumps({"name": name, "path": str(where)})
    assert len(body) <= MAX_MODEL_BYTES
    # The default model holds the name, so its file is just under the limit: created.
    assert client.post("/v1/projects", content=body, headers=JSON).status_code == 200
    where = tmp_path / "larger"
    body = json.dumps({"name": "x" * (MAX_MODEL_BYTES - 200), "path": str(where)})
    assert len(body) <= MAX_MODEL_BYTES
    before = len(client.get("/v1/projects").json())
    response = client.post("/v1/projects", content=body, headers=JSON)
    assert response.status_code == 400
    assert_error(response.json(), "E100")
    assert "8 MiB" in response.json()["issues"][0]["message"]
    assert not where.exists()
    assert len(client.get("/v1/projects").json()) == before


def test_a_run_folder_s_model_json_over_the_limit_is_not_parsed(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Finding 5: the limit holds for a run folder's ``model.json`` too (404, E185)."""
    app: Any = client.app
    _oversized(tmp_path)
    monkeypatch.setattr(run_service, "build_document", _never)
    with pytest.raises(ServiceError) as refused:
        app.state.service.runs._run_model("r", tmp_path, {})
    assert (refused.value.status, refused.value.code) == (404, "E185")


#: The calls of the service and of ``ithax.runs`` that may name a ``model.json`` in a path:
#: the bounded reader, the writes of bytes already checked by ``ithax.model.model_file``,
#: and a look at whether it is there and at its time, the marks of ``RecentFindings`` too.
_MODEL_FILE_USES = (
    "read_model_file(folder / MODEL_FILE)",
    "atomic_write(folder / MODEL_FILE, data)",
    "Planned(folder / MODEL_FILE, data)",
    "(folder / MODEL_FILE).stat()",
    "(folder / MODEL_FILE).exists()",
    "(folder / SUMMARY_FILE, folder / MODEL_FILE),",
    "(folder / MODEL_FILE).write_bytes(model_file)",
    "read_model_file(folder / _MODEL_FILE)",
    "read_model_file(run.folder / _MODEL_FILE)",
    "(folder / _MODEL_FILE).write_bytes(chain_file)",
)


def test_a_model_json_is_read_and_written_only_within_its_limit() -> None:
    """Findings of both reviews of PR #657 were one class: a place that read or wrote a
    ``model.json`` beside the limit. A new place in the service or in ``ithax.runs`` fails
    here until it goes through ``ithax.model.model_file``."""
    seen = 0
    places = [*Path(run_service.__file__).parent.rglob("*.py")]
    places += Path(chain.__file__).parent.rglob("*.py")
    for path in sorted(places):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r'/ (_?MODEL_FILE\b|"model\.json")', line):
                seen += 1
                assert any(use in line for use in _MODEL_FILE_USES), f"{path.name}:{number}: {line}"
    assert seen >= len(_MODEL_FILE_USES)
