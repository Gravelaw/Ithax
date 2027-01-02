"""``/v1/page-codes`` (spec 3 "Service rules", Token; #832): the address of a page that a
browser opens holds a code that counts once, and never the token."""

import logging
import os
import socket
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from ithax.runs.proc import _end, in_wsl, peer_users
from ithax.service import pages
from ithax.service.page_codes import CODE_LIFE_S, LOG_EVERY_S, MAX_CODES, PageCodes
from service.service_support import AUTH, BASE_URL, TOKEN, assert_error

linux = pytest.mark.skipif(sys.platform != "linux", reason="only Linux names a peer's user")


@pytest.fixture
def page(app: FastAPI) -> Iterator[TestClient]:
    """A page as it loads: it has no token."""
    with TestClient(app, base_url=BASE_URL) as client:
        yield client


@pytest.fixture
def own_user(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The page is the service's own user's: a ``TestClient`` has no socket to ask about.
    ``tmp_path`` is made first, since pytest checks that its folder is this user's."""
    monkeypatch.setattr(pages, "PEERS_KNOWN", True)
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    monkeypatch.setattr(pages, "peer_users", lambda *_ends: {1000})


def code_from(client: TestClient) -> str:
    answer = client.post("/v1/page-codes", headers=AUTH)
    assert answer.status_code == 200
    code: str = answer.json()["code"]
    return code


@pytest.mark.usefixtures("own_user")
def test_a_code_gives_the_token_once(page: TestClient) -> None:
    code = code_from(page)
    assert code != TOKEN
    first = page.post("/v1/page-codes/take", json={"code": code})
    assert (first.status_code, first.json()) == (200, {"token": TOKEN})
    again = page.post("/v1/page-codes/take", json={"code": code})
    assert again.status_code == 401
    assert_error(again.json(), "E182")
    assert TOKEN not in again.text


@pytest.mark.usefixtures("own_user")
def test_a_code_that_was_never_given_out_is_refused(page: TestClient) -> None:
    for code in ("", "guess", TOKEN):
        answer = page.post("/v1/page-codes/take", json={"code": code})
        assert answer.status_code == 401
    assert page.post("/v1/page-codes/take", json={}).status_code == 400


def test_a_code_is_given_out_only_for_the_token(page: TestClient) -> None:
    answer = page.post("/v1/page-codes")
    assert answer.status_code == 401
    assert_error(answer.json(), "E182")
    assert page.get("/v1/page-codes/take").status_code == 401


@pytest.mark.parametrize("users", [{1001}, {1000, 1001}, set(), None])
def test_another_user_who_reads_the_code_first_gets_nothing_and_the_page_still_does(
    page: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    own_user: None,
    users: set[int] | None,
) -> None:
    code = code_from(page)

    def asked(*_ends: object) -> set[int]:
        if users is None:
            raise PermissionError
        return users

    with monkeypatch.context() as patch, caplog.at_level(logging.WARNING):
        patch.setattr(pages, "peer_users", asked)
        answer = page.post("/v1/page-codes/take", json={"code": code})
    assert answer.status_code == 403
    assert_error(answer.json(), "E183")
    assert TOKEN not in answer.text
    assert "another user of this computer" in caplog.text
    assert page.post("/v1/page-codes/take", json={"code": code}).json() == {"token": TOKEN}


@pytest.mark.parametrize(("wsl", "status"), [(True, 200), (False, 403)])
@pytest.mark.usefixtures("own_user")
def test_a_connection_with_no_end_on_this_system_is_windows_s_only_in_wsl(
    page: TestClient, monkeypatch: pytest.MonkeyPatch, wsl: bool, status: int
) -> None:
    """Review of #832: under mirrored networking every code was refused for good. A local user
    whose connection is not open any more (an empty set) is still refused."""
    code = code_from(page)
    monkeypatch.setattr(pages, "in_wsl", lambda: wsl)
    monkeypatch.setattr(pages, "peer_users", lambda *_ends: set())
    assert page.post("/v1/page-codes/take", json={"code": code}).status_code == 403
    monkeypatch.setattr(pages, "peer_users", lambda *_ends: None)
    assert page.post("/v1/page-codes/take", json={"code": code}).status_code == status


def test_wsl_is_known_by_its_kernel_or_its_mirrored_loopback(tmp_path: Path) -> None:
    release = tmp_path / "sys" / "kernel" / "osrelease"
    release.parent.mkdir(parents=True)
    interfaces = tmp_path / "interfaces"
    (interfaces / "lo").mkdir(parents=True)
    assert not in_wsl(tmp_path, interfaces)  # a kernel that says nothing
    release.write_text("6.8.0-45-generic\n", encoding="ascii")
    assert not in_wsl(tmp_path, interfaces)
    (interfaces / "loopback0").mkdir()
    assert in_wsl(tmp_path, interfaces)
    release.write_text("5.15.153.1-microsoft-standard-WSL2\n", encoding="ascii")
    assert in_wsl(tmp_path, tmp_path / "none")


@pytest.mark.usefixtures("own_user")
def test_refused_codes_do_not_fill_the_log(
    app: FastAPI,
    page: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    now = [0.0]
    monkeypatch.setattr(app.state.service.page_codes, "_clock", lambda: now[0])
    monkeypatch.setattr(pages, "peer_users", lambda *_ends: {1001})
    with caplog.at_level(logging.WARNING):
        for now[0] in (0.0, 1.0, LOG_EVERY_S - 1, LOG_EVERY_S, LOG_EVERY_S + 1):
            assert page.post("/v1/page-codes/take", json={"code": "x"}).status_code == 403
    assert caplog.text.count("another user of this computer") == 2


@pytest.mark.usefixtures("own_user")
def test_a_code_that_is_being_sent_does_not_count_as_a_request_in_progress(
    app: FastAPI, page: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Second review of #832: another user's body that never ends would keep the service from
    being replaced after an upgrade (#815)."""
    service, holds = app.state.service, []
    monkeypatch.setattr(
        service.page_codes, "take", lambda _code: holds.append(service.lifetime.holds)
    )
    assert page.post("/v1/page-codes/take", json={"code": "x"}).status_code == 401
    assert holds == [0]


def test_where_a_peer_s_user_is_not_known_the_code_alone_counts(
    page: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pages, "PEERS_KNOWN", False)
    answer = page.post("/v1/page-codes/take", json={"code": code_from(page)})
    assert answer.json() == {"token": TOKEN}


def test_a_code_is_too_old_after_its_life_and_the_oldest_gives_way() -> None:
    now = [0.0]
    codes = PageCodes(clock=lambda: now[0])
    late, soon = codes.new(), codes.new()
    now[0] = CODE_LIFE_S - 1
    assert codes.take(soon)
    now[0] = CODE_LIFE_S
    assert not codes.take(late)
    oldest = codes.new()
    kept = [codes.new() for _ in range(MAX_CODES)]
    assert not codes.take(oldest)
    assert all(codes.take(code) for code in kept)


@linux
@pytest.mark.parametrize("family", [socket.AF_INET, socket.AF_INET6])
def test_the_kernel_names_the_user_of_an_open_connection(family: socket.AddressFamily) -> None:
    """An IPv6 socket may hold an IPv4 connection too, which is in the other table."""
    if family == socket.AF_INET6 and not Path("/proc/net/tcp6").exists():
        pytest.skip("no IPv6 here")
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        address = server.getsockname()
        with socket.socket(family, socket.SOCK_STREAM) as client:
            client.settimeout(10)
            if family == socket.AF_INET6:
                client.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            client.connect(
                ("::ffff:127.0.0.1" if family == socket.AF_INET6 else "127.0.0.1", address[1])
            )
            accepted, peer = server.accept()
            with accepted:
                assert peer_users(peer, address) == {os.getuid()}
                # The service's own end, or another port, is not the client's.
                assert peer_users((peer[0], peer[1] ^ 1), address) == set()
                client.close()
                # Let go of, it is listed as root's: it must not count as anyone's.
                assert peer_users(peer, address) == set()


def test_only_an_open_connection_s_own_line_counts(tmp_path: Path) -> None:
    (tmp_path / "net").mkdir()
    table = tmp_path / "net" / "tcp"
    client, server = ("127.0.0.1", 40000), ("127.0.0.1", 8765)
    a, b = min(_end(*client), key=len), min(_end(*server), key=len)
    rest = "00000000:00000000 00:00000000 00000000"
    rows = [f"{a} {b} 01 {rest} 1001", f"{b} {a} 01 {rest} 1002", f"{a} {b} 06 {rest} 0"]
    lines = [f"  {n}: {row} 0 1" for n, row in enumerate(rows)]
    table.write_text("\n".join(["  sl  local_address rem_address", *lines]), encoding="ascii")
    assert peer_users(client, server, tmp_path) == {1001}
    with pytest.raises(OSError):
        peer_users(("testclient", 40000), server, tmp_path)

    def users(*held: str) -> set[int] | None:
        lines = [f"  {n}: {row} 0 1" for n, row in enumerate(held)]
        table.write_text("\n".join(["  sl", *lines]), encoding="ascii")
        return peer_users(client, server, tmp_path)

    # The service's end alone: the client's is not on this system (WSL, mirrored).
    assert users(rows[1]) is None
    # One that has let half of it go (FIN_WAIT2) can still read: it is here, and not open.
    assert users(rows[1], f"{a} {b} 05 {rest} 1001") == set()
    # Nothing of the connection, or the service's end half closed, tells nothing.
    assert users() == users(f"{b} {a} 08 {rest} 1002") == set()
    table.rename(table.with_name("tcp6"))
    with pytest.raises(FileNotFoundError):
        peer_users(client, server, tmp_path)
