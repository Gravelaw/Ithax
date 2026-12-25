"""Calculators worked out in a child process (spec 5 "Service and MCP"; #780): the answer is the
same as here, and any other end of the child is an E413 that says what to do."""

import dataclasses
import io
from typing import Any

import pytest

from ithax.calculators import CALCULATORS, Calculator, bounded, child
from ithax.model.bounded_child import ChildFailed, ChildrenEnded
from ithax.strict_json import json_text, read_json

IN_A_CHILD = [item for item in CALCULATORS.values() if item.limits is not None]
TREE = CALCULATORS["fault_tree"]


@pytest.mark.parametrize("calculator", IN_A_CHILD, ids=lambda item: item.kind)
def test_a_child_gives_what_this_process_does(calculator: Calculator) -> None:
    example = dict(calculator.example)
    assert calculator.calculate(example) == calculator.calculate_here(example)


def test_inputs_out_of_range_start_no_child(monkeypatch: pytest.MonkeyPatch) -> None:
    def never(*_: Any) -> bytes:
        raise AssertionError("a child was started")

    monkeypatch.setattr(bounded, "run_child", never)
    assert [issue.code for issue in TREE.calculate({}).issues] == ["E412", "E412"]


@pytest.mark.parametrize(
    ("reason", "said"),
    [
        ("busy", "Nothing was worked out: Ithax is still busy with other work."),
        ("start", "Nothing was worked out: Ithax could not start the process for it."),
        ("time", "This takes more than 20 s to work out."),
        ("answer", "This takes more memory than Ithax allows a calculator, or it failed."),
        ("exit", "This takes more memory than Ithax allows a calculator, or it failed."),
    ],
)
def test_a_child_with_no_answer_is_e413(
    reason: Any, said: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(*_: Any) -> bytes:
        raise ChildFailed(reason)

    monkeypatch.setattr(bounded, "run_child", fails)
    done = TREE.calculate(dict(TREE.example))
    assert done.answer is None
    (issue,) = done.issues
    assert (issue.code, issue.path, issue.message) == ("E413", "/inputs", said)


def test_a_child_past_its_time_is_ended() -> None:
    assert TREE.limits is not None
    short = dataclasses.replace(TREE, limits=dataclasses.replace(TREE.limits, wall_seconds=0.01))
    (issue,) = short.calculate(dict(TREE.example)).issues
    assert (issue.code, issue.message) == ("E413", "This takes more than 0.01 s to work out.")


@pytest.mark.parametrize("calculator", IN_A_CHILD, ids=lambda item: item.kind)
def test_a_child_past_its_memory_is_ended(calculator: Calculator) -> None:
    assert calculator.limits is not None
    little = dataclasses.replace(calculator.limits, memory_bytes=16 * 1024 * 1024)
    done = dataclasses.replace(calculator, limits=little).calculate(dict(calculator.example))
    assert done.answer is None
    (issue,) = done.issues
    assert issue.code == "E413" and "more memory than Ithax allows" in issue.message


def test_the_services_stop_is_not_the_inputs_fault(monkeypatch: pytest.MonkeyPatch) -> None:
    def ended(*_: Any) -> bytes:
        raise ChildrenEnded

    monkeypatch.setattr(bounded, "run_child", ended)
    with pytest.raises(ChildrenEnded):
        TREE.calculate(dict(TREE.example))


def test_the_child_limits_itself_before_it_reads() -> None:
    limits: list[tuple[int, int]] = []

    class Source(io.BytesIO):
        def read(self, size: int | None = -1, /) -> bytes:
            assert limits == [(1000, 7)]
            return super().read(size)

    asked = json_text({"kind": "fault_tree", "inputs": dict(TREE.example)}).encode()
    sink = io.BytesIO()
    arguments = ["--memory", "1000", "--cpu", "7"]
    assert child.main(arguments, Source(asked), sink, lambda *given: limits.append(given)) == 0
    told = read_json(sink.getvalue())
    assert isinstance(told, dict) and told["issues"] == []
    assert told["answer"]["values"][0]["name"] == "probability"
