"""Fault trees (spec 5 "Benchmarks", domain reliability; #780): against the closed form of the
published safety function, and against every combination of events counted out."""

import itertools
import math
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

TREE = CALCULATORS["fault_tree"]


def answered(inputs: dict[str, Any]) -> tuple[dict[str, Any], Answer]:
    done = TREE.calculate_here(inputs)
    assert done.answer is not None, done.issues
    return {item.name: item.value for item in done.answer.values}, done.answer


def gate(name: str, kind: str, *of: str, **extra: Any) -> dict[str, Any]:
    return {"id": name, "kind": kind, "of": list(of), **extra}


def events(*chances: float) -> list[dict[str, Any]]:
    return [{"id": f"e{at}", "probability": chance} for at, chance in enumerate(chances)]


@pytest.mark.benchmark
def test_the_published_safety_function() -> None:
    done = TREE.calculate(dict(TREE.example))
    assert done.answer is not None
    values = {item.name: item.value for item in done.answer.values}
    voted = 3 * 0.05**2 - 2 * 0.05**3
    closed = 1 - (1 - voted) * (1 - 0.01) * (1 - 0.1**2)
    assert values["probability"] == pytest.approx(closed, rel=1e-12)
    assert values["rare_event"] == pytest.approx(0.0275, rel=1e-12)
    assert values["upper_bound"] == pytest.approx(0.027232388439, rel=1e-10)
    assert values["cut_sets"] == "all"
    pressure = [f"pressure transmitter {at}" for at in (1, 2, 3)]
    assert {row[0] for row in done.answer.tables[0].rows} == {
        *(", ".join(pair) for pair in itertools.combinations(pressure, 2)),
        "logic solver",
        "shutdown valve 1, shutdown valve 2",
    }


CHANCES = st.sampled_from([0.0, 0.01, 0.25, 0.5, 1.0])
KINDS = st.sampled_from(["and", "or", "k_of_n"])


@settings(max_examples=examples(100))
@given(data=st.data())
def test_a_tree_is_every_combination_counted_out(data: st.DataObject) -> None:
    """Gates over any of the events and the gates before them, so both may be shared."""
    chances = data.draw(st.lists(CHANCES, min_size=1, max_size=5))
    basic = events(*chances)
    names = [event["id"] for event in basic]
    gates: list[dict[str, Any]] = []
    for at in range(data.draw(st.integers(0, 3))):
        of = data.draw(st.lists(st.sampled_from(names), min_size=1, max_size=4, unique=True))
        kind = data.draw(KINDS)
        needed = {"needed": data.draw(st.integers(1, len(of)))} if kind == "k_of_n" else {}
        gates.append(gate(f"g{at}", kind, *of, **needed))
        names.append(f"g{at}")
    held = {name for item in gates for name in item["of"]}
    loose = [name for name in names if name not in held]
    gates.append(gate("top", data.draw(st.sampled_from(["and", "or"])), *loose))
    total = 0.0
    minimal: list[set[str]] = []
    for states in sorted(itertools.product([0, 1], repeat=len(chances)), key=sum):
        happens = dict(zip(names, states, strict=False))
        for item in gates:
            least = {"and": len(item["of"]), "or": 1}.get(item["kind"]) or item["needed"]
            happens[item["id"]] = int(sum(happens[name] for name in item["of"]) >= least)
        if happens["top"]:
            total += math.prod(
                chance if state else 1 - chance
                for chance, state in zip(chances, states, strict=True)
            )
            cut = {name for name, state in zip(names, states, strict=False) if state}
            if not any(smaller <= cut for smaller in minimal):
                minimal.append(cut)
    values, answer = answered({"events": basic, "groups": gates})
    assert values["probability"] == pytest.approx(total, abs=1e-12)
    assert values["cut_sets"] == "all"
    assert {frozenset(str(row[0]).split(", ")) for row in answer.tables[0].rows} == {
        frozenset(cut) for cut in minimal
    }
    assert values["probability"] <= values["upper_bound"] + 1e-12
    assert values["upper_bound"] <= values["rare_event"] + 1e-12


def test_cut_sets_too_many_to_list_leave_the_exact_value() -> None:
    many = events(*[0.01] * 100)
    vote = gate("vote", "k_of_n", *(event["id"] for event in many), needed=3)
    values, answer = answered({"events": many, "groups": [vote]})
    below = math.fsum(math.comb(100, k) * 0.01**k * 0.99 ** (100 - k) for k in range(3))
    assert values["probability"] == pytest.approx(1 - below, rel=1e-10)
    assert (values["cut_sets"], values["rare_event"], values["upper_bound"]) == (
        *("not all: those of up to 2 events, and only some of the larger ones", None, None),
    )
    assert len(answer.tables[0].rows) == 1000


def test_a_list_that_may_miss_the_most_probable_cut_set_says_so() -> None:
    """33 gates of three events, the last by far the most probable, past what is tried."""
    basic = events(*[0.001] * 96, *[0.5] * 3)
    trios = [gate(f"g{at}", "and", *(f"e{3 * at + one}" for one in range(3))) for at in range(33)]
    top = gate("top", "or", *(trio["id"] for trio in trios))
    values, answer = answered({"events": basic, "groups": [*trios, top]})
    assert values["probability"] == pytest.approx(0.125, rel=1e-6)
    assert values["cut_sets"].startswith("not all: those of up to 2 events")
    assert len(answer.tables[0].rows) < 33


def test_a_large_vote_is_answered_without_its_cut_sets() -> None:
    vote = gate("vote", "k_of_n", *(f"e{at}" for at in range(60)), needed=30)
    values, answer = answered({"events": events(*[0.5] * 60), "groups": [vote]})
    assert values["probability"] == pytest.approx(0.5 + math.comb(60, 30) / 2**61, rel=1e-12)
    assert values["cut_sets"] == "none: each has more than 3 events, too many to try"
    assert not answer.tables


def test_a_tree_that_does_not_fit_together_is_e412() -> None:
    inputs = {"events": events(0.1), "groups": [gate("top", "or", "e0", "e1")]}
    done = TREE.calculate(inputs)  # through the child, whose issues come back as they were
    assert done.answer is None
    assert [(issue.code, issue.path) for issue in done.issues] == [
        ("E412", "/inputs/groups/0/of/1")
    ]


def test_an_event_that_never_happens_has_no_minus_sign() -> None:
    values, _ = answered({"events": events(0, 0.5), "groups": [gate("top", "and", "e0", "e1")]})
    assert str(values["upper_bound"]) == "0.0"
