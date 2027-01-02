"""Which build of Ithax this is, and how another build's service makes way (#815)."""

import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

import ithax
import ithax.build as build_module
import ithax.service_protocol as protocol
from ithax.build import Build, this_build
from ithax.service_protocol import (
    MOST_REPLACED,
    ServiceInfo,
    replace_other_build,
    write_service_file,
)

COMMIT = "0123456789abcdef0123456789abcdef01234567"
OTHER = ServiceInfo(41234, "t", 77, "2027-01-02T00:00:00Z", "0.1.0", "f" * 40)


@pytest.mark.parametrize(
    ("text", "commit"), [(None, None), (COMMIT + "\n", COMMIT), ("HEAD", None), ("\u00e9", None)]
)
def test_the_commit_is_the_one_the_package_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str | None, commit: str | None
) -> None:
    file = tmp_path / "_commit.txt"
    if text is not None:
        file.write_text(text, encoding="utf-8")
    monkeypatch.setattr(build_module, "COMMIT_FILE", file)
    assert this_build() == Build(ithax.__version__, commit)


def test_a_source_checkout_holds_no_commit() -> None:
    assert build_module.COMMIT_FILE.parent == Path(ithax.__file__).parent
    assert this_build().commit is None


def test_a_build_is_named_for_the_user() -> None:
    assert str(Build("0.2.0", COMMIT)) == "Ithax 0.2.0 (build 0123456)"
    assert str(Build("0.2.0", None)) == "Ithax 0.2.0 (source)"
    assert str(Build(None, None)) == "An older Ithax"


@pytest.mark.parametrize(
    ("runs", "window", "said"),
    [
        (1, False, "It has 1 unfinished run. Wait"),
        (3, True, "It has 3 unfinished runs and a window open. Wait"),
        (0, True, "It has a window open. Wait"),
    ],
)
def test_a_busy_service_is_named_with_what_it_does(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runs: int, window: bool, said: str
) -> None:
    answer = {"stopping": False, "unfinished_runs": runs, "window_open": window}
    monkeypatch.setattr(protocol, "_ask", lambda *_args, **_named: answer)
    why = replace_other_build(tmp_path, OTHER)
    assert why is not None and said in why
    assert why.startswith("Ithax 0.1.0 (build fffffff) is still running, and this is Ithax ")


@pytest.mark.parametrize(
    ("busy", "said"),
    [
        ({"window_recent": True}, "It has a window that was used lately. Wait"),
        ({"unfinished_runs": 1, "requests": 2}, "1 unfinished run and a request in progress."),
    ],
)
def test_what_else_keeps_a_service_is_named_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, busy: dict[str, object], said: str
) -> None:
    asked: list[str] = []

    def ask(*_args: object, client: str) -> dict[str, object]:
        asked.append(client)
        return busy

    monkeypatch.setattr(protocol, "_ask", ask)
    why = replace_other_build(tmp_path, OTHER, "mcp")
    assert why is not None and said in why
    assert asked == ["mcp"]


def test_requests_alone_are_waited_for_and_then_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The one that found the service may be ending still."""
    answers = [{"requests": 1}, {"requests": 1}, {"stopping": True}]
    monkeypatch.setattr(protocol, "_ask", lambda *_args, **_named: answers.pop(0))
    assert replace_other_build(tmp_path, OTHER) is None
    monkeypatch.setattr(protocol, "_ask", lambda *_args, **_named: {"requests": 1})
    monkeypatch.setattr(protocol, "REQUESTS_WAIT_S", 0.1)
    why = replace_other_build(tmp_path, OTHER)
    assert why is not None and "a request in progress" in why


def test_a_build_that_keeps_coming_back_is_named_and_not_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(protocol, "_ask", None)
    why = replace_other_build(tmp_path, OTHER, tries=MOST_REPLACED)
    assert why is not None and "Another program started it just now" in why


@pytest.mark.parametrize("answer", [None, {"stopping": True}])
def test_a_service_that_does_not_go_is_named_with_its_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: object
) -> None:
    """One from before it could be asked, and one whose stop takes too long."""
    write_service_file(tmp_path, OTHER)
    monkeypatch.setattr(protocol, "_ask", lambda *_args, **_named: answer)
    monkeypatch.setattr(protocol, "REPLACE_WAIT_S", 0.1)
    why = replace_other_build(tmp_path, OTHER)
    assert why is not None and "end its process, 77" in why


def test_a_service_that_goes_is_waited_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_service_file(tmp_path, OTHER)
    monkeypatch.setattr(protocol, "_ask", lambda *_args, **_named: {"stopping": True})
    monkeypatch.setattr(
        protocol,
        "time",
        SimpleNamespace(
            monotonic=lambda: 0.0,
            sleep=lambda _s: protocol.remove_service_file(tmp_path, OTHER),
        ),
    )
    assert replace_other_build(tmp_path, OTHER) is None


def test_the_wheel_carries_the_commit_it_is_told(monkeypatch: pytest.MonkeyPatch) -> None:
    name = "hatchling.builders.hooks.plugin.interface"  # the build's, which tests do not install
    for end in [at for at, sign in enumerate(name + ".") if sign == "."]:
        monkeypatch.setitem(sys.modules, name[:end], ModuleType(name[:end]))
    monkeypatch.setattr(sys.modules[name], "BuildHookInterface", object, raising=False)
    path = Path(__file__).resolve().parents[1] / "hatch_build.py"
    spec = importlib.util.spec_from_file_location("hatch_build", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for commit in (None, COMMIT):
        monkeypatch.delenv("ITHAX_WHEEL_SHARE", raising=False)
        monkeypatch.delenv("ITHAX_COMMIT", raising=False)
        if commit is not None:
            monkeypatch.setenv("ITHAX_COMMIT", commit)
        hook: Any = module.ShareHook()
        data: dict[str, Any] = {"force_include": {}}
        hook.initialize("standard", data)
        found = {target: Path(source) for source, target in data["force_include"].items()}
        assert [*found] == ([] if commit is None else ["ithax/_commit.txt"])
        for file in found.values():
            assert file.read_text(encoding="ascii").strip() == commit
        hook.finalize("standard", data, os.devnull)
        assert not any(file.exists() for file in found.values())
