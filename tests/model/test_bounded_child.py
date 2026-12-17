"""The bounded child (fourth review of PR #539): every way it can fail to answer is
``ChildFailed``, and its own limits hold without the parent."""

import subprocess
import sys
import time
from pathlib import Path

import pytest

from ithax.model import bounded_child
from ithax.model.bounded_child import ChildFailed, ChildLimits, limit_self, run_child

LIMITS = ChildLimits(memory_bytes=2**31, cpu_seconds=30, wall_seconds=20.0, answer_bytes=1000)


def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    """Makes the child ``python`` a shell script with ``body``."""
    script = tmp_path / "child"
    script.write_text(f"#!/bin/sh\ncat > /dev/null\n{body}\n")
    script.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(script))


def test_an_answer_is_read_whole_within_its_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake(tmp_path, monkeypatch, "printf 'answer'")
    assert run_child("any", [], b"input", LIMITS) == b"answer"


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("head -c 5000 /dev/zero", "answer"),  # more than answer_bytes
        ("head -c 200000 /dev/zero >&2", "answer"),  # more than error_bytes
        ("printf 'answer'; exit 3", "exit"),
        ("kill -9 $$", "exit"),
    ],
)
def test_any_other_end_is_child_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str, reason: str
) -> None:
    fake(tmp_path, monkeypatch, body)
    with pytest.raises(ChildFailed) as caught:
        run_child("any", [], b"input", LIMITS)
    assert caught.value.reason == reason


def test_a_child_past_its_wall_time_is_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake(tmp_path, monkeypatch, "sleep 30")
    started = time.monotonic()
    with pytest.raises(ChildFailed) as caught:
        run_child("any", [], b"", ChildLimits(2**31, 30, 0.5, 1000))
    assert caught.value.reason == "time"
    assert time.monotonic() - started < 10


def test_a_child_that_cannot_start_is_child_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "executable", "/nonexistent/python")
    with pytest.raises(ChildFailed) as caught:
        run_child("any", [], b"", LIMITS)
    assert caught.value.reason == "start"


def test_the_child_limits_its_own_processor_time() -> None:
    # Review r539d: a child whose parent is killed must not run on unbounded.
    busy = (
        "from ithax.model.bounded_child import limit_self\n"
        "limit_self(2**31, 1)\n"
        "while True:  # bound: RLIMIT_CPU ends it\n"
        "    pass\n"
    )
    done = subprocess.run([sys.executable, "-c", busy], timeout=30, check=False)
    assert done.returncode < 0  # ended by SIGXCPU or SIGKILL


def test_the_child_limits_its_data_segment_not_its_address_space(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import resource

    calls: list[tuple[int, tuple[int, int]]] = []
    monkeypatch.setattr(resource, "setrlimit", lambda kind, limits: calls.append((kind, limits)))
    limit_self(2**31, 70)
    assert calls == [
        (resource.RLIMIT_DATA, (2**31, 2**31)),
        (resource.RLIMIT_CPU, (70, 71)),
    ]
    assert bounded_child.CHILD_ENVIRONMENT["ARROW_DEFAULT_MEMORY_POOL"] == "system"
