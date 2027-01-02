"""``GET /v1/problem-report``, and the log lines it ends with (#829)."""

import getpass
import json
import logging
import os
import re
import secrets
import socket
import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ithax import __version__
from ithax.service import report
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig, new_token
from ithax.service.logs import logging_to_stderr
from ithax.service.report import (
    MAX_PART_BYTES,
    MAX_VALUE_CHARACTERS,
    Redactor,
    _destination_names,
    _lines,
    _own_names,
)
from ithax.service_protocol import LOG_FILE, PREVIOUS_LOG_FILE
from service.service_support import AUTH, BASE_URL, TOKEN, assert_error
from service.test_folder_checks import new, run_to_end

ROOT = Path(__file__).resolve().parents[2]
LINE = re.compile(
    r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z (\w+) \[(-|[0-9a-f]{8})\] ([\w.]+): (.*)"
)


def _text(client: TestClient, **query: str) -> str:
    response = client.get("/v1/problem-report", params=query)
    assert response.status_code == 200, response.text
    body = response.json()
    assert re.fullmatch(r"ithax-problem-report-\d{4}-\d\d-\d\dT\d{6}\.txt", body["name"])
    text: str = body["text"]
    return text


def _log(config: ServiceConfig, text: str) -> None:
    config.config_dir.mkdir(parents=True, exist_ok=True)
    (config.config_dir / LOG_FILE).write_text(text, encoding="utf-8")


def test_the_report_has_the_versions_the_system_the_settings_and_the_log(
    client: TestClient, config: ServiceConfig
) -> None:
    _log(config, "first\nsomething failed\n")
    response = client.get("/v1/problem-report", headers={"User-Agent": "Firefox/140.0"})
    text = response.json()["text"]
    assert f"Ithax {__version__}, run from its source, code " in text
    for engine in client.get("/v1/engines").json():
        assert f"\n{engine['name']} {engine['version']}\n" in text
    assert "Processors: 8\nMemory: 17.2 GB\nBrowser: Firefox/140.0\n" in text
    assert "\nmax_concurrent_runs: 1\n" in text and "\nremote: null\n" in text
    assert text.endswith("== The end of the service's log ==\nfirst\nsomething failed\n")


def test_the_line_ends_of_windows_read_as_any_others(
    client: TestClient, config: ServiceConfig
) -> None:
    (config.config_dir / LOG_FILE).write_bytes(b"first\r\nsecond\r\n")
    assert "==\nfirst\nsecond\n" in _text(client)


def test_a_report_without_a_log_says_so(client: TestClient) -> None:
    assert "(There is no log.)" in _text(client)


def test_no_token_or_one_time_code_is_ever_in_the_report(
    client: TestClient, config: ServiceConfig
) -> None:
    """The token of this service, those of earlier starts and the codes of #832, however the log
    came to hold them."""
    earlier, code = new_token(), secrets.token_urlsafe(32)
    _log(
        config,
        f"Authorization: Bearer {TOKEN}\n{{'token': '{earlier}'}} x{earlier}x _{earlier}\n"
        f"http://127.0.0.1:1/v1/ui/#token={TOKEN} http://127.0.0.1:1/v1/ui/#code={code}\n"
        f"bare {TOKEN} {earlier} {code} short #code=abc&token=def bearer ghi\n",
    )
    text = _text(client)
    for secret in (TOKEN, earlier, code, "=abc", "=def", "ghi"):
        assert secret not in text
    assert "http://127.0.0.1:1/v1/ui/#code=<removed>\n" in text


def test_a_log_cut_inside_a_token_shows_no_part_of_it(
    client: TestClient, config: ServiceConfig
) -> None:
    token = new_token()
    after = "x." * 49 + "x\n"
    lines = after * (MAX_PART_BYTES // 100)
    rest = MAX_PART_BYTES - len(lines)  # the cut falls this many bytes before the last lines
    _log(config, f"an earlier line\n{token}{'.' * (rest - 20)}\n{lines}")
    text = _text(client)
    assert token[-15:] not in text and "an earlier line" not in text
    assert text.endswith(after)


def test_names_hosts_homes_and_key_paths_are_replaced(
    client: TestClient, config: ServiceConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: Path("/srv/people/jdoe"))
    monkeypatch.setattr(getpass, "getuser", lambda: "jdoe")
    monkeypatch.setattr(socket, "gethostname", lambda: "JANES-PC.example.org")
    remote = {"destination": "jd@lab7.example.org", "python": "/opt/jd/python", "folder": "runs"}
    assert client.put("/v1/settings", json={"remote": remote}).status_code == 200
    _log(
        config,
        "/srv/people/jdoe/shop JDOE jdoe_2 janes-pc lab7 LAB7.example.org jd /opt/jd/python\n"
        "/home/other/x C:\\Users\\Other\\x ann@host.example -i ~/.ssh/id_ed25519 jdoes\n",
    )
    text = _text(client)
    assert text.endswith(
        "<home>/shop <user> <user>_2 <host> <host> <host> <user> <remote python>\n"
        "/home/<user>/x C:\\Users\\<user>\\x <user>@<host> -i <key path> jdoes\n"
    )
    assert '\nremote: "set"\n' in text
    for name in ("lab7", "jdoe/", "JANES", "id_ed25519", "/opt/jd"):
        assert name.lower() not in text.lower()


def test_a_windows_home_is_replaced_as_text_and_as_json() -> None:
    clean = Redactor([], {"C:\\Users\\Jane Doe": "<home>", "Jane Doe": "<user>"})
    for written in ("C:\\Users\\Jane Doe\\x", "C:/Users/Jane Doe/x"):
        assert clean(written) in ("<home>\\x", "<home>/x")
    assert clean(json.dumps("C:\\Users\\Jane Doe\\x")) == '"<home>\\\\x"'


@pytest.mark.parametrize(
    ("written", "names"),
    [
        ("jd@lab7.example.org", {"jd", "lab7.example.org", "lab7"}),
        ("ssh://jd@lab7.example.org:2222/", {"jd", "lab7.example.org", "lab7"}),
        ("SSH://jd@lab7:22", {"jd", "lab7"}),
        ("lab7", {"lab7"}),
        ("jd@[2001:db8::7]:22", {"jd", "2001:db8::7"}),
        ("jd@fe80::1%eth0", {"jd", "fe80::1"}),
        ("[::ffff:10.0.0.5]", {"::ffff:10.0.0.5"}),
        ("10.0.0.5", {"10.0.0.5"}),
        ("7.example.org", {"7.example.org"}),
    ],
)
def test_the_names_in_a_destination(written: str, names: set[str]) -> None:
    assert set(_destination_names(written)) == names


def test_an_address_s_first_number_and_a_computer_s_stay(monkeypatch: pytest.MonkeyPatch) -> None:
    clean = Redactor([], _destination_names("root@10.0.0.5"))
    assert clean("10 of 10 on 10.0.0.5, root") == "10 of 10 on <host>, <user>"
    monkeypatch.setattr(socket, "gethostname", lambda: "12.example.org")
    assert "12" not in _own_names() and "12.example.org" in _own_names()


@pytest.mark.parametrize(
    ("written", "clean"),
    [
        ("/mnt/c/Users/Jane Doe/models", "/mnt/c/Users/<user>/models"),
        ("C:\\Users\\Jane Doe\\x", "C:\\Users\\<user>\\x"),
        ("/home/Jane O'Neil/x", "/home/<user>/x"),
        ("in /home/jane and /var/x", "in /home/<user> and /var/x"),
        (f"/home/{'a b' * 40}/x", f"/home/<user> {'ba ' * 39}b/x"),
        ("ssh: connect to host lab7 port 22: no", "ssh: connect to host <host> port 22: no"),
        ("resolve hostname lab7.corp: Name", "resolve hostname <host>: Name"),
        ("Connection closed by 10.1.2.3 port 22", "Connection closed by <host> port 22"),
        ("Connection reset by lab7 port 22", "Connection reset by <host> port 22"),
        (
            "Unable to negotiate with 10.1.2.3 port 22: no",
            "Unable to negotiate with <host> port 22: no",
        ),
        ("Connection to 10.1.2.3 port 22 timed out", "Connection to <host> port 22 timed out"),
        ("'/home/bob' is not in '/data/x'", "'/home/<user>' is not in '/data/x'"),
        ("/home/bob, done 3/10 runs", "/home/<user> done 3/10 runs"),
        ("Connection reset by peer", "Connection reset by peer"),
        ("Connection to lab7 closed.", "Connection to <host> closed."),
        ("server lab7 not responding", "server <host> not responding"),
        ("host key is known for lab7 and you", "host key is known for <host> and you"),
        ("Host key for lab7 has changed", "Host key for <host> has changed"),
        ("authenticity of host 'lab7 (10.1.2.3)' can't", "authenticity of host <host> can't"),
        ("bob@h, bob@lab7. bob@[fe80::1]", "<user>@<host>, <user>@<host>. <user>@<host>"),
        ("bob@fe80::1%eth0 x", "<user>@<host> x"),
    ],
)
def test_names_that_nothing_knows_go_by_their_shape(written: str, clean: str) -> None:
    assert Redactor([], {})(written) == clean


def test_a_name_goes_after_an_escape_and_a_placeholder_is_not_replaced_again() -> None:
    clean = Redactor([], {"/home/jdoe": "<home>", "jdoe": "<user>"})
    assert clean(json.dumps("a\njdoe\tjdoe\rjdoe njdoe")) == (
        '"a\\n<user>\\t<user>\\r<user> njdoe"'
    )
    assert clean("%2Fhome%2Fjdoe") == "%2Fhome%2F<user>"
    clean = Redactor([], {"user": "<user>", "host": "<host>"})
    assert clean("bob@lab7 user <user> /home/x") == "<user>@<host> <user> <user> /home/<user>"


def test_one_long_line_is_gone_over_in_time_that_grows_with_its_length() -> None:
    clean = Redactor(["secret"], {"jdoe": "<user>"})
    for piece in (
        "a",
        "a.",
        "/a",
        "a/",
        "=",
        "/home/",
        "/home/a ",
        "a@a.",
        "closed by ",
        "a:",
        "%",
    ):
        started = time.process_time()
        clean(piece * (MAX_PART_BYTES // len(piece)))
        assert time.process_time() - started < 2


def test_a_run_gives_its_manifest_and_the_end_of_its_log(
    config: ServiceConfig, tmp_path: Path
) -> None:
    app = create_app(replace(config, templates_dir=ROOT / "templates"))
    with TestClient(app, base_url=BASE_URL, headers=AUTH) as client:
        _check_a_run_s_report(client, tmp_path)


def _check_a_run_s_report(client: TestClient, tmp_path: Path) -> None:
    rid = run_to_end(client, new(client, tmp_path / "shop")["id"])
    folder = tmp_path / "shop" / "runs" / rid
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    manifest |= {"host": "bench-4", "chain_inputs": ["x" * MAX_VALUE_CHARACTERS]}
    (folder / "manifest.json").write_text(json.dumps(manifest), "utf-8")
    (folder / "log.txt").write_text("Ran on bench-4.\n", "utf-8")
    text = _text(client, run=rid)
    assert f'run_id: "{rid}"' in text and 'state: "done"' in text and 'host: "<host>"' in text
    assert "chain_inputs: (4,004 characters, left out)" in text
    assert text.endswith("== The end of the run's log ==\nRan on <host>.\n")
    for host in ("jd@lab7.example.org", "ssh://jd@lab7.example.org:22"):  # since changed
        (folder / "manifest.json").write_text(json.dumps(manifest | {"host": host}), "utf-8")
        (folder / "log.txt").write_text("LAB7.example.org lab7 /data/jd/x\n", "utf-8")
        assert _text(client, run=rid).endswith("==\n<host> <host> /data/<user>/x\n")
    nearly = "a " * 100_000
    long = manifest | {"host": nearly + "c", nearly + "b": 1}
    (folder / "manifest.json").write_text(json.dumps(long), "utf-8")
    started = time.process_time()
    text = _text(client, run=rid)
    assert time.process_time() - started < 2
    assert 'host: "(left out)"' in text and "a a" not in text
    if os.name == "nt":
        return  # a link needs a privilege on Windows
    (folder / "log.txt").unlink()
    secret = tmp_path / "secret"
    secret.write_text("another file", "utf-8")
    (folder / "log.txt").symlink_to(secret)
    assert "another file" not in _text(client, run=rid)


def test_a_user_without_a_home_or_a_name_has_none_to_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_name() -> str:
        raise KeyError("no such user")

    monkeypatch.setattr(Path, "home", lambda: Path("/"))
    monkeypatch.setattr(getpass, "getuser", no_name)
    monkeypatch.setattr(socket, "gethostname", lambda: "pc")
    assert _own_names() == {"pc": "<host>"}


def test_a_log_that_cannot_be_read_says_so(
    client: TestClient, config: ServiceConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(_path: Path) -> None:
        raise PermissionError

    _log(config, "here\n")
    monkeypatch.setattr(report, "open_read", refused)
    assert _text(client).endswith("==\n(The log cannot be read.)\n")


def test_the_host_in_use_is_replaced_after_another_is_stored(config: ServiceConfig) -> None:
    _log(config, "on lab7\n")
    stored = json.dumps({"remote": {"destination": "jd@lab7"}})
    (config.config_dir / "settings.json").write_text(stored, "utf-8")
    with TestClient(create_app(config), base_url=BASE_URL, headers=AUTH) as client:
        assert client.put("/v1/settings", json={"remote": None}).status_code == 200
        text = _text(client)
    assert "\nremote: null\n" in text and text.endswith("==\non <host>\n")


def test_a_manifest_s_part_has_a_most() -> None:
    text = _lines({"k" * 101: 1} | {f"k{at}": "x" * 3_000 for at in range(30)})
    assert text.startswith("(a name of 101 characters): 1\nk0: ")
    assert len(text) < MAX_PART_BYTES + 100
    assert text.endswith("\n(9 more values are left out.)")


def test_a_line_too_long_to_show_is_said_to_be(client: TestClient, config: ServiceConfig) -> None:
    for end in ("", "\n"):
        _log(config, f"first\n{'y ' * MAX_PART_BYTES}{end}")
        assert _text(client).endswith("==\n(The last line is too long to show.)\n")
    _log(config, "\n")
    assert _text(client).endswith("==\n(The log is empty.)\n")


def test_the_log_before_the_last_rotation_is_added_to_a_short_one(
    client: TestClient, config: ServiceConfig
) -> None:
    _log(config, "now\n")
    (config.config_dir / PREVIOUS_LOG_FILE).write_text(f"before {TOKEN}\n", "utf-8")
    assert "before it ==\nbefore <removed>\n\n== The end of the service's log ==" in _text(client)
    _log(config, "now\n" * MAX_PART_BYTES)
    assert "before <removed>" not in _text(client)


def test_a_run_that_is_not_there_is_404(client: TestClient) -> None:
    response = client.get("/v1/problem-report", params={"run": "nope"})
    assert response.status_code == 404
    assert_error(response.json(), "E185")


def test_a_log_line_has_its_time_and_the_id_that_the_error_answer_names(
    app: FastAPI, capsys: pytest.CaptureFixture[str]
) -> None:
    @app.get("/v1/fails")
    def fails() -> None:
        logging.getLogger("ithax.test").warning("on the way")
        raise RuntimeError("boom")

    with logging_to_stderr():
        logging.getLogger("ithax.test").warning("outside")
        with TestClient(app, base_url=BASE_URL, headers=AUTH, raise_server_exceptions=False) as on:
            first, second = on.get("/v1/fails"), on.get("/v1/fails")
            refused = on.get("/v1/nothing", headers={"Authorization": "Bearer no"})
    logging.getLogger("ithax.test").warning("afterwards")
    for response, code in ((first, "E187"), (second, "E187"), (refused, "E182")):
        assert_error(response.json(), code)
    ids = [response.json()["request_id"] for response in (first, second, refused)]
    assert len(set(ids)) == 3
    lines = [
        found.groups()
        for found in map(LINE.fullmatch, capsys.readouterr().err.splitlines())
        if found is not None
    ]
    failed = ("ERROR", "ithax.service.errors", "The service failed while answering GET /v1/fails.")
    wanted = [("WARNING", "-", "ithax.test", "outside")]
    for each in ids[:2]:
        wanted += [("WARNING", each, "ithax.test", "on the way"), (failed[0], each, *failed[1:])]
    assert lines == wanted
