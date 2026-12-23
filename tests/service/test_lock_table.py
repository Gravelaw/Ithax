"""``ithax.service.lock_table`` and the lock tables that use it (spec 3 "Bounded queues and
registries"; #569): an entry lasts only while a caller holds or waits for it."""

import threading
from typing import Any

from fastapi import FastAPI
from starlette.testclient import TestClient

from ithax.service import commit
from ithax.service.lock_table import LockTable
from ithax.service.state import ServiceState


def test_an_entry_lasts_while_it_is_held() -> None:
    table: LockTable[str] = LockTable(threading.Lock)
    assert len(table) == 0
    with table.held("a"):
        assert len(table) == 1
        assert table.is_held("a")
        assert not table.is_held("b")
    assert len(table) == 0
    assert not table.is_held("a")


def test_a_re_entrant_lock_is_held_until_the_outer_hold_ends() -> None:
    table: LockTable[str] = LockTable(threading.RLock)
    with table.held("a"):
        with table.held("a"):
            assert len(table) == 1
        assert table.is_held("a")
    assert len(table) == 0


def test_a_waiter_shares_the_holder_s_lock_and_the_entry_stays_for_it() -> None:
    table: LockTable[str] = LockTable(threading.Lock)
    order: list[str] = []
    entered = threading.Event()

    def second() -> None:
        entered.set()
        with table.held("a"):
            order.append("second")

    with table.held("a"):
        waiter = threading.Thread(target=second)
        waiter.start()
        entered.wait(5)
        order.append("first")
    waiter.join(5)
    assert order == ["first", "second"]
    assert len(table) == 0


def test_the_entry_goes_when_the_block_raises() -> None:
    table: LockTable[str] = LockTable(threading.Lock)
    try:
        with table.held("a"):
            raise ValueError
    except ValueError:
        pass
    assert len(table) == 0


def _state(client: TestClient) -> ServiceState:
    app: Any = client.app
    assert isinstance(app, FastAPI)
    state = app.state.service
    assert isinstance(state, ServiceState)
    return state


def test_a_service_that_opens_and_removes_many_projects_keeps_no_locks(
    client: TestClient,
) -> None:
    """Acceptance row (M23h): removing a project drops its locks; none is kept for a
    project or folder no request is using."""
    state = _state(client)
    for _ in range(5):
        pid = client.post("/v1/projects", json={"name": "Shop"}).json()["id"]
        edits = {"edits": [{"edit": "set_path", "path": "/meta/description", "value": "d"}]}
        assert client.post(f"/v1/projects/{pid}/model/edits", json=edits).status_code == 200
        assert client.post(f"/v1/projects/{pid}/remove").status_code == 200
    assert len(state.models.locks) == 0
    assert len(commit._LOCKS) == 0
