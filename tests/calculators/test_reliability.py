"""Block diagrams and redundant units (spec 5 "Benchmarks", domain reliability; #780), against the
formulas' own numbers, and against every combination of working and failed blocks counted out."""

import itertools
import math
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS

DIAGRAM = CALCULATORS["block_diagram"]
REDUNDANT = CALCULATORS["redundant_mttf"]


def answer(inputs: dict[str, Any]) -> dict[str, Any]:
    done = DIAGRAM.calculate(inputs)
    assert done.answer is not None, done.issues
    return {item.name: item.value for item in done.answer.values}


def problems(inputs: dict[str, Any]) -> list[tuple[str, str]]:
    done = DIAGRAM.calculate(inputs)
    assert done.answer is None
    return [(issue.code, issue.path) for issue in done.issues]


def blocks(*reliabilities: float) -> list[dict[str, Any]]:
    return [{"id": f"b{at}", "reliability": value} for at, value in enumerate(reliabilities)]


def group(name: str, kind: str, *of: str, **extra: Any) -> dict[str, Any]:
    return {"id": name, "kind": kind, "of": list(of), **extra}


@pytest.mark.benchmark
def test_the_series_and_parallel_example() -> None:
    given = answer(dict(DIAGRAM.example))
    assert given["works"] == pytest.approx(0.8208, rel=1e-14)
    assert given["fails"] == pytest.approx(0.1792, rel=1e-14)


@pytest.mark.benchmark
def test_two_out_of_three() -> None:
    three = group("vote", "k_of_n", "b0", "b1", "b2", needed=2)
    given = answer({"blocks": blocks(0.9, 0.9, 0.9), "groups": [three]})
    assert given["works"] == pytest.approx(0.972, rel=1e-14)


@pytest.mark.benchmark
@pytest.mark.parametrize(("kind", "expected"), [("series", 0.64), ("parallel", 0.96)])
def test_the_availability_of_two_repaired_units(kind: str, expected: float) -> None:
    units = [{"id": f"b{at}", "mttf": "100 min", "mttr": "25 min"} for at in range(2)]
    done = DIAGRAM.calculate({"blocks": units, "groups": [group("both", kind, "b0", "b1")]})
    assert done.answer is not None
    assert done.answer.values[0].title == "Availability of the system"
    assert done.answer.values[0].value == pytest.approx(expected, rel=1e-14)
    one = answer({"blocks": units[:1], "groups": [group("one", kind, "b0")]})
    assert one["works"] == 0.8


def test_a_small_probability_of_failure_keeps_its_digits() -> None:
    ten = [f"b{at}" for at in range(10)]
    units = [{"id": name, "mttf": "1e9 h", "mttr": "1 h"} for name in ten]
    given = answer({"blocks": units, "groups": [group("line", "series", *ten)]})
    assert given["fails"] == pytest.approx(10 / 1e9, rel=1e-7)
    pair = answer({"blocks": units[:2], "groups": [group("pair", "parallel", "b0", "b1")]})
    assert pair["fails"] == pytest.approx(1e-18, rel=1e-8)


def test_a_probability_that_rounds_to_1_keeps_the_other_sides_digits() -> None:
    """Parallel groups in a parallel group, down to 1e-21, and a series that hardly ever works."""
    four = [f"b{at}" for at in range(4)]
    units = blocks(*[0.99999] * 4, 0.9)
    groups = [group("p", "parallel", *four), group("top", "parallel", "p", "b4")]
    assert answer({"blocks": units, "groups": groups})["fails"] == pytest.approx(1e-21, rel=1e-9)
    groups[1] = group("top", "k_of_n", "p", "b4", needed=1)
    assert answer({"blocks": units, "groups": groups})["fails"] == pytest.approx(1e-21, rel=1e-9)
    rare = {"blocks": blocks(1e-20, 0.5), "groups": [group("line", "series", "b0", "b1")]}
    assert answer(rare)["works"] == pytest.approx(5e-21, rel=1e-12)


def test_a_sum_that_rounds_past_1_stays_a_probability() -> None:
    """Found in review: a k out of n of 1.0000000000000002 inside a group had no answer."""
    for kept, needed, kind in (((0.88, 1, 0.19), 1, "parallel"), ((0, 0.208, 0.1), 3, "series")):
        vote = group("v", "k_of_n", "b0", "b1", "b2", needed=needed)
        given = answer(
            {"blocks": blocks(*kept, 0.5), "groups": [vote, group("t", kind, "v", "b3")]}
        )
        assert (given["works"], given["fails"]) == ((1, 0) if kind == "parallel" else (0, 1))
    alike = group("v", "k_of_n", *(f"b{at}" for at in range(18)), needed=1)
    assert answer({"blocks": blocks(*[0.9] * 18), "groups": [alike]})["works"] == 1


@pytest.mark.parametrize(
    ("kind", "every", "zero"), [("series", 1, "fails"), ("parallel", 0, "works")]
)
def test_a_zero_has_no_minus_sign(kind: str, every: float, zero: str) -> None:
    given = answer({"blocks": blocks(every, every), "groups": [group("g", kind, "b0", "b1")]})
    assert str(given[zero]) == "0.0"
    line = {"blocks": blocks(-0.0, 0.9), "groups": [group("g", "series", "b0", "b1")]}
    assert str(answer(line)["works"]) == "0.0"


KINDS = st.sampled_from(["series", "parallel", "k_of_n"])


@given(data=st.data())
def test_a_diagram_is_every_combination_counted_out(data: st.DataObject) -> None:
    """Two groups of blocks inside a third, against the sum over all the blocks' states."""
    shares = data.draw(st.lists(st.integers(0, 100), min_size=2, max_size=6))
    cut = data.draw(st.integers(1, len(shares) - 1))
    names = [f"b{at}" for at in range(len(shares))]
    groups = []
    for name, of in (("g", names[:cut]), ("h", names[cut:]), ("top", ["g", "h"])):
        kind = data.draw(KINDS)
        needed = {"needed": data.draw(st.integers(1, len(of)))} if kind == "k_of_n" else {}
        groups.append(group(name, kind, *of, **needed))
    works = Fraction(0)
    for states in itertools.product([0, 1], repeat=len(shares)):
        up = dict(zip(names, states, strict=True))
        for item in groups:
            least = {"series": len(item["of"]), "parallel": 1}.get(item["kind"]) or item["needed"]
            up[item["id"]] = int(sum(up[name] for name in item["of"]) >= least)
        chance = math.prod(
            Fraction(share if state else 100 - share, 100)
            for share, state in zip(shares, states, strict=True)
        )
        works += up["top"] * chance
    given = answer({"blocks": blocks(*(share / 100 for share in shares)), "groups": groups[::-1]})
    assert given["works"] == pytest.approx(float(works), rel=1e-12, abs=1e-15)
    assert 0 <= given["works"] <= 1 and 0 <= given["fails"] <= 1
    assert given["fails"] == pytest.approx(float(1 - works), rel=1e-12, abs=1e-15)


PAIR = blocks(0.9, 0.8)


@pytest.mark.parametrize(
    ("groups", "expected"),
    [
        # A block, or a group, in two places: no series, parallel or k-out-of-n step takes it.
        (
            [group("g", "series", "b0", "b1"), group("top", "parallel", "g", "b0")],
            ("E410", "/inputs/groups/1/of/1"),
        ),
        ([group("top", "series", "b0", "b0", "b1")], ("E410", "/inputs/groups/0/of/1")),
        ([group("top", "series", "b0", "x", "b1")], ("E412", "/inputs/groups/0/of/1")),
        ([group("b0", "series", "b1")], ("E412", "/inputs/groups/0/id")),
        ([group("top", "series", "b0")], ("E412", "/inputs/blocks/1")),
        ([group("top", "k_of_n", "b0", "b1")], ("E412", "/inputs/groups/0/needed")),
        ([group("top", "k_of_n", "b0", "b1", needed=3)], ("E412", "/inputs/groups/0/needed")),
        ([group("top", "series", "b0", "b1", needed=1)], ("E412", "/inputs/groups/0/needed")),
        (
            [group("g", "series", "b0", "h"), group("h", "series", "b1", "g")],
            ("E412", "/inputs/groups"),
        ),
        ([group("top", "series", *["b0", "b1"] * 400)] * 2, ("E412", "/inputs/groups/1/id")),
    ],
)
def test_a_diagram_that_cannot_be_reduced_says_where(
    groups: list[dict[str, Any]], expected: tuple[str, str]
) -> None:
    assert problems({"blocks": PAIR, "groups": groups})[0] == expected


def test_too_much_held_together_is_refused() -> None:
    both = [group(name, "series", *["b0", "b1"] * 400) for name in ("g", "h")]
    assert problems({"blocks": PAIR, "groups": both}) == [("E412", "/inputs/groups")]


def test_blocks_are_given_one_way_or_the_other_and_alike() -> None:
    line = [group("top", "series", "b0", "b1")]
    halves = [{"id": "b0", "mttf": "1 h"}, {"id": "b1"}]
    assert problems({"blocks": halves, "groups": line}) == [
        ("E412", "/inputs/blocks/0"),
        ("E412", "/inputs/blocks/1"),
    ]
    mixed = [PAIR[0], {"id": "b1", "mttf": "9 h", "mttr": "0 h"}]
    assert problems({"blocks": mixed, "groups": line}) == [("E412", "/inputs/blocks")]


def test_a_deep_nest_of_groups_is_answered() -> None:
    nest = [group("g0", "series", "b0")]
    nest += [group(f"g{at}", "parallel", f"g{at - 1}") for at in range(1, 200)]
    assert answer({"blocks": blocks(0.9), "groups": nest})["works"] == pytest.approx(0.9)


def test_a_time_keeps_the_unit_layers_codes_and_has_a_range() -> None:
    line = [group("top", "series", "b0")]
    for wrong, code in (("5 1/h", "E140"), ("5 hours", "E141"), (5, "E123"), ("0 h", "E412")):
        given = {"blocks": [{"id": "b0", "mttf": wrong, "mttr": "0 h"}], "groups": line}
        assert problems(given) == [(code, "/inputs/blocks/0/mttf")]


@pytest.mark.benchmark
@pytest.mark.parametrize(
    ("needed", "units", "hours"), [(1, 2, 1500), (2, 3, 5000 / 6), (3, 3, 1000 / 3)]
)
def test_the_mean_life_of_redundant_units(needed: int, units: int, hours: float) -> None:
    given = {"needed": needed, "units": units, "failure_rate": "0.001 1/h"}
    done = REDUNDANT.calculate(given)
    assert done.answer is not None
    system, one = done.answer.values
    assert (system.unit, one.unit) == ("s", "s")
    assert system.value == pytest.approx(hours * 3600, rel=1e-12)
    assert one.value == pytest.approx(1000 * 3600, rel=1e-12)


def test_more_units_needed_than_there_are_is_refused() -> None:
    done = REDUNDANT.calculate({"needed": 3, "units": 2, "failure_rate": "1 1/h"})
    assert [(issue.code, issue.path) for issue in done.issues] == [("E412", "/inputs/needed")]


def test_a_circle_names_a_group_that_is_in_it() -> None:
    rings = [
        group("top", "series", "g", "b0"),
        group("g", "series", "h"),
        group("h", "series", "g"),
    ]
    done = DIAGRAM.calculate({"blocks": blocks(0.9), "groups": rings})
    (issue,) = done.issues
    assert "'top'" not in issue.message and "'g'" in issue.message
