"""Decision trees (spec 5 "Benchmarks", domain money; #950): against a published worked example,
and every plan of small trees written out."""

import itertools
import math
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

TREE = CALCULATORS["decision_tree"]


def branch(
    start: str, name: str, amount: float, probability: float | None = None, to: str | None = None
) -> dict[str, Any]:
    row: dict[str, Any] = {"from": start, "name": name, "amount": amount}
    if probability is not None:
        row["probability"] = probability
    if to is not None:
        row["to"] = to
    return row


def answered(branches: list[dict[str, Any]], goal: str = "gain") -> Answer:
    done = TREE.calculate({"branches": branches, "goal": goal})
    assert done.answer is not None, done.issues
    return done.answer


def value(answer: Answer, name: str = "value") -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def worth(answer: Answer) -> dict[str, Any]:
    return {str(row[0]): row[2] for row in answer.tables[0].rows}


@pytest.mark.benchmark
def test_the_market_study_of_the_abc_company() -> None:
    """Printed as 12.96 with the study, from 13.455 less 0.5, and 12.85 without."""
    answer = TREE.calculate(dict(TREE.example)).answer
    assert answer is not None
    assert value(answer) == pytest.approx(12.955, abs=1e-4)
    assert value(answer, "best") == "Market study"
    assert worth(answer)["No news"] == pytest.approx(12.85, abs=1e-12)
    outcomes = answer.tables[1].rows
    mean = math.fsum(float(total or 0) * float(chance or 0) for total, chance in outcomes)
    assert mean == pytest.approx(value(answer), rel=1e-5)
    assert math.fsum(float(chance or 0) for _, chance in outcomes) == pytest.approx(1, abs=1e-5)


COINS = [
    branch("play", "toss", 1, to="coin"),
    branch("play", "leave", 2),
    branch("coin", "heads", 10, 0.5, "again"),
    branch("coin", "tails", -10, 0.5),
    branch("again", "stop", 0),
    branch("again", "double", 1),
]


def test_the_least_cost_is_the_other_way_round() -> None:
    """A gain of -x is a cost of x."""
    gain = answered(COINS)
    assert (value(gain), value(gain, "best")) == (2, "leave")
    cost = answered(COINS, "cost")
    assert (value(cost), value(cost, "best")) == (1, "toss")
    turned = answered([{**one, "amount": -one["amount"]} for one in COINS], "gain")
    assert (value(turned), value(turned, "best")) == (-1, "toss")
    assert cost.tables[1].rows == ((-9.0, 0.5), (11.0, 0.5))


@settings(max_examples=examples(60))
@given(
    data=st.lists(
        st.lists(st.tuples(st.integers(-99, 99), st.integers(1, 9)), min_size=1, max_size=3),
        min_size=2,
        max_size=4,
    ),
    goal=st.sampled_from(["gain", "cost"]),
)
def test_no_other_plan_is_better(data: list[list[tuple[int, int]]], goal: str) -> None:
    """Chance leads to a choice, and each choice to a chance: every plan is tried."""
    share = 1 / len(data)
    branches = [branch("start", f"s{at}", 0, share, f"choice {at}") for at in range(len(data))]
    means = []
    for at, choices in enumerate(data):
        for place, (amount, odds) in enumerate(choices):
            to = f"end {at} {place}"
            branches.append(branch(f"choice {at}", f"c{place}", amount, to=to))
            branches += [branch(to, "win", 10, odds / 10), branch(to, "lose", -5, 1 - odds / 10)]
        means.append([amount + 10 * odds / 10 - 5 * (1 - odds / 10) for amount, odds in choices])
    plans = [math.fsum(plan) * share for plan in itertools.product(*means)]
    best = max(plans) if goal == "gain" else min(plans)
    assert value(answered(branches, goal)) == pytest.approx(best, abs=1e-9)


def test_a_long_chain_is_folded_back() -> None:
    branches = [branch(f"n{at}", "on", 1, to=f"n{at + 1}") for at in range(999)]
    answer = answered([*branches, branch("n999", "end", 1)])
    assert value(answer) == 1000 and answer.tables[1].rows == ((1000.0, 1.0),)
    chances = [{**one, "probability": 0.999999001} for one in branches]
    answer = answered([*chances, branch("n999", "end", 1)])
    assert value(answer) == 1000 and answer.tables[1].rows == ((1000.0, 1.0),)


def test_what_it_does_not_show_is_drawn_from_the_tree() -> None:
    told = answered([*COINS[:1], branch("play", "leave", 0.5), *COINS[2:]]).not_shown
    assert "between -9 and 12" in told[0]
    assert told[1] == "The best plan loses money with a probability of 0.5."
    assert "at 'play', where 'leave' is worse by 1:" in told[2]
    sure = answered([branch("a", "x", 3)]).not_shown
    assert len(sure) == 1
    chance = answered([branch("a", "x", 3, 0.5), branch("a", "y", 4, 0.5)]).not_shown
    assert len(chance) == 2 and "between 3 and 4" in chance[0]
    dear = answered([branch("a", "x", 3, 0.5), branch("a", "y", -4, 0.5)], "cost").not_shown
    assert not [one for one in dear if "loses money" in one]


@pytest.mark.parametrize(
    ("branches", "path"),
    [
        ([branch("a", "x", 1, to="b")], "0/to"),
        ([branch("a", "x", 1, to="b"), branch("a", "y", 1, to="b"), branch("b", "z", 1)], "1/to"),
        ([branch("a", "x", 1), branch("b", "y", 1)], ""),
        ([branch("a", "x", 1, to="b"), branch("b", "y", 1, to="a")], ""),
        ([branch("a", "x", 1, to="a")], ""),
        (
            [branch("r", "w", 1), branch("a", "x", 1, to="b"), branch("b", "y", 1, to="a")],
            "",
        ),
        ([branch("a", "x", 1, 0.5), branch("a", "y", 1)], "1/probability"),
        ([branch("a", "x", 1), branch("a", "y", 1, 0.5)], "1/probability"),
        ([branch("a", "x", 1, 0.5), branch("a", "y", 1, 0.4)], "0/probability"),
        ([branch("a", "x", 1), branch("a", "x", 2)], "1/name"),
        ([branch("a", "x", 1), branch("a", "y", 2), branch("a", "y", 3)], "2/name"),
    ],
)
def test_branches_that_are_not_one_tree(branches: list[dict[str, Any]], path: str) -> None:
    (issue,) = TREE.calculate({"branches": branches}).issues
    assert (issue.code, issue.path) == ("E412", f"/inputs/branches/{path}".rstrip("/"))


def test_sums_of_tenths_come_out_as_typed() -> None:
    """Found in review: a plan that broke even was said to lose money, by rounding."""
    answer = answered(
        [
            branch("s", "sell", 0.3, to="c"),
            branch("c", "fee", -0.1, 0.5, "d"),
            branch("c", "big", 5, 0.5),
            branch("d", "tax", -0.2),
        ]
    )
    assert answer.tables[1].rows == ((0.0, 0.5), (5.3, 0.5))
    assert "between 0 and 5.3" in answer.not_shown[0]
    assert not [one for one in answer.not_shown if "loses money" in one]
    large = answered([branch("a", "x", 123456789012.1, 0.5), branch("a", "y", 123456789012.4, 0.5)])
    assert [row[0] for row in large.tables[1].rows] == [123456789012.1, 123456789012.4]


def test_plans_worth_the_same_are_a_tie() -> None:
    tie = answered([branch("a", "A", 0.3), branch("a", "B", 0.1, to="b"), branch("b", "on", 0.2)])
    assert (
        value(tie, "best") == "A"
        and "At 'a' these are worth the same: 'A', 'B'." in tie.not_shown[0]
    )


@pytest.mark.parametrize(
    ("odds", "said"),
    [
        ([0.333333] * 3, None),
        ([0.5, 0.500001], None),
        ([0.5, 0.500003], "add up to 1.000003, not 1."),
        ([0.5, 0.49], "add up to 0.99, not 1."),
    ],
)
def test_probabilities_add_up_to_1_within_a_millionth(odds: list[float], said: str | None) -> None:
    branches = [branch("a", f"b{at}", 6, one) for at, one in enumerate(odds)]
    issues = TREE.calculate({"branches": branches}).issues
    assert [said is not None and said in issue.message for issue in issues] == [True] * bool(said)
    if said is None:
        answer = answered(branches)
        assert value(answer) == 6 and answer.tables[1].rows == ((6.0, 1.0),)


def test_who_decides_each_node_and_what_never_happens() -> None:
    answer = answered(
        [branch("a", "go", 1, to="b"), branch("b", "x", 2, 1), branch("b", "y", 3, 0)]
    )
    assert [row[1] for row in answer.tables[0].rows] == ["you", "chance"]
    assert answer.tables[1].rows == ((3.0, 1.0),)


@pytest.mark.parametrize("goal", ["gain", "cost"])
def test_plans_that_cancel_to_0_are_a_tie(goal: str) -> None:
    """Found in review: -0.1 and a third of 0.3 left 1e-61, and one plan was called the worse."""
    third = [branch("r", f"r{at}", amount, 0.333333) for at, amount in enumerate((1, 0, 0))]
    bet = [branch("p", "on", 0, 0.3, "r"), branch("p", "off", 0, 0.7), *third]
    answer = answered([branch("s", "Bet", -0.1, to="p"), branch("s", "Skip", 0), *bet], goal)
    assert (value(answer), value(answer, "best")) == (0, "Bet")
    assert any("same: 'Bet', 'Skip'." in told for told in answer.not_shown)
    unlike = answered([branch("s", "Bet", -0.1 + 1e-13, to="p"), branch("s", "Skip", 0), *bet])
    assert any("closest" in told for told in unlike.not_shown)


@pytest.mark.parametrize(
    ("branches", "told"),
    [
        ([branch("a", "x", -5)], "is sure to lose money."),
        ([branch("a", "x", -5, 0.5), branch("a", "y", -7, 0.5)], "is sure to lose money."),
        ([branch("a", "x", -1, 0.9999), branch("a", "y", 7, 0.0001)], "of more than 0.999."),
        ([branch("a", "x", -1, 0.25), branch("a", "y", 0, 0.75)], "probability of 0.25."),
        ([branch("a", "x", 0), branch("a", "y", -7)], None),
    ],
)
def test_how_likely_the_plan_loses(branches: list[dict[str, Any]], told: str | None) -> None:
    """Found in review: a sure loss was not said, and a likely one was called sure."""
    said = [one for one in answered(branches).not_shown if "money" in one]
    assert len(said) == (told is not None) and all(one.endswith(told or "") for one in said)


def test_amounts_are_told_as_the_table_shows_them() -> None:
    for low, high, words in (
        (99_999_999_999.97, 99_999_999_999.99, "99,999,999,999.97 and 99,999,999,999.99"),
        (0.1, 0.1000000000001, "0.1 and 0.1000000000001"),
    ):
        answer = answered([branch("a", "x", low, 0.5), branch("a", "y", high, 0.5)])
        assert f"between {words}," in answer.not_shown[0]


def test_a_tie_below_the_first_choice_is_told() -> None:
    """Found in review: a sure 1 was taken over 101 or -99 at evens, and no word of it."""
    risky = [branch("r", "win", 101, 0.5), branch("r", "lose", -99, 0.5)]
    tree = [branch("a", "go", 0, to="q"), branch("q", "x", 1), branch("q", "y", 0, to="r"), *risky]
    assert answered(tree).not_shown[0].startswith("At 'q' these are worth the same: 'x', 'y'.")
    # Of a part of the tree that the best plan never comes to, nothing is told.
    away = answered([*tree, branch("a", "stay", 9)]).not_shown
    assert len(away) == 2 and "at 'a', where 'go' is worse by 8:" in away[0]
    many = answered([branch("a", f"n{at}", 5, to=f"m{at}" if at == 0 else None) for at in range(9)]
        + [branch("m0", "u", 0), branch("m0", "v", 0)]).not_shown  # fmt: skip
    assert "'n4' and 4 more." in many[0] and "at 1 more of its nodes" in many[1]


def test_the_closest_of_three_is_named_for_a_cost_too() -> None:
    tree = [branch("a", "x", 3), branch("a", "y", 9), branch("a", "z", 5)]
    for goal, told in (("cost", "'z' is worse by 2:"), ("gain", "'z' is worse by 4:")):
        assert told in answered(tree, goal).not_shown[0]


@pytest.mark.parametrize("sign", [1, -1])
def test_a_fair_bet_at_one_in_six_is_a_tie(sign: int) -> None:
    """Found in review: 1/6 is no number a float holds, and the bet was called the better."""
    bet = [branch("d", "six", -5 * sign, 1 / 6), branch("d", "other", sign, 5 / 6)]
    answer = answered([branch("s", "Skip", 0), branch("s", "Bet", 0, to="d"), *bet])
    assert (value(answer), value(answer, "best")) == (0, "Skip")
    assert "same: 'Skip', 'Bet'." in answer.not_shown[0] and len(answer.not_shown) == 2


def test_amounts_worked_out_elsewhere_break_even() -> None:
    chain = [branch("a", "sell", 0.3, to="b"), branch("b", "tax", -(0.1 + 0.2), 0.5)]
    answer = answered([*chain, branch("b", "none", 0, 0.5)])
    assert answer.tables[1].rows == ((0.0, 0.5), (0.3, 0.5))
    assert not [told for told in answer.not_shown if "loses money" in told]
    alike = answered([branch("a", "x", 0.1 + 0.2, 0.5), branch("a", "y", 0.3, 0.5)])
    assert alike.tables[1].rows == ((0.3, 1.0),) and len(alike.not_shown) == 1


def test_a_size_far_off_hides_nothing() -> None:
    """Found in review: an unused branch of 1e12 made a tie of two others."""
    rows = [branch("a", "x", -0.01), branch("a", "y", 0), branch("a", "z", -1e12)]
    assert value(answered(rows), "best") == "y"
    rare = [branch("p", "win", 1e12, 1e-9), branch("p", "lose", 0, 0.999999999)]
    answer = answered([branch("a", "safe", 999.99), branch("a", "try", 0, to="p"), *rare])
    assert value(answer, "best") == "try" and "'safe' is worse by 0.01:" in answer.not_shown[1]


def test_the_closest_apart_from_a_tie() -> None:
    told = answered([branch("s", "A", 3), branch("s", "B", 3), branch("s", "C", 1)]).not_shown
    assert "same: 'A', 'B'." in told[0]
    assert told[1].startswith("Apart from those, the closest decision is at 's', where 'C'")


def test_of_what_never_happens_nothing_is_told() -> None:
    tree = [branch("r", "good", 10, 1), branch("r", "bad", -1000, 0, "q")]
    answer = answered([*tree, branch("q", "sell", 5), branch("q", "keep", 5)])
    assert len(answer.not_shown) == 1


@pytest.mark.parametrize("size", [1e3, 1e4, 1e5, 1e6])
@pytest.mark.parametrize("goal", ["gain", "cost"])
def test_a_fair_premium_for_a_rare_loss_is_a_tie(size: float, goal: str) -> None:
    """Found in review: 1 - 0.9999 is off by a share of 1, not of itself."""
    rare = [branch("r", "loss", -size, 1 - (1 - 1 / size)), branch("r", "none", 0, 1 - 1 / size)]
    rows = [branch("s", "insure", -1), branch("s", "not", 0, to="r"), *rare]
    answer = answered(rows, goal)
    assert value(answer, "best") == "insure" and "'insure', 'not'." in " ".join(answer.not_shown)
    dearer = answered([branch("s", "insure", -1.0001), *rows[1:]])
    assert value(dearer, "best") == "not"


@pytest.mark.parametrize(
    ("odds", "steps"), [(0.9, 15), (0.99, 300), (1 / 3, 20), (1 / 7, 12), (1 / 1.1, 200)]
)
def test_a_fair_prize_after_many_steps_is_a_tie(odds: float, steps: int) -> None:
    """Found in review: each step adds its own rounding."""
    rows = [branch("s", "sure", 1), branch("s", "play", 0, to="n0")]
    for at in range(steps):
        last = at == steps - 1
        prize = (1 / odds) ** steps if last else 0
        rows.append(branch(f"n{at}", "on", prize, odds, None if last else f"n{at + 1}"))
        rows.append(branch(f"n{at}", "stop", 0, 1 - odds))
    answer = answered(rows)
    assert value(answer, "best") == "sure" and "'sure', 'play'." in " ".join(answer.not_shown)


def test_totals_that_are_the_same_but_for_rounding_are_one() -> None:
    for one, start, on in ((6 / 19, 1 / 19, 5 / 19), (1 / 3, 1000 / 3, -333)):
        rows = [branch("a", "x", one, 0.5), branch("a", "y", start, 0.5, "c"), branch("c", "z", on)]
        ((total, chance),) = answered(rows).tables[1].rows
        assert total == pytest.approx(one, rel=1e-12) and chance == 1


def test_the_plan_takes_the_first_of_those_named() -> None:
    """Found in review: each was the same as the next, and the first not as the last."""
    rows = [branch("a", "y", 10), branch("a", "b", 10.00000000000001)]
    answer = answered([*rows, branch("a", "c", 10.00000000000002)])
    assert value(answer, "best") == "b" and "same: 'b', 'c'." in answer.not_shown[0]


@pytest.mark.parametrize(("ulps", "tied"), [(7, True), (11, False)])
def test_how_far_apart_two_plans_may_be_and_worth_the_same(ulps: int, tied: bool) -> None:
    """By 2e-15 where 2 is what one is added up from, the amounts that follow among it."""
    more = branch("a", "y", 1 + ulps * math.ulp(1), to="b")
    rows = [branch("a", "x", 0), more, branch("b", "z", -1)]
    assert ("worth the same" in answered(rows).not_shown[0]) == tied


def test_what_rounding_leaves_of_1_is_no_chance() -> None:
    """Found in review: a branch given 1 - 0.7 - 0.2 - 0.1 was told as a chance of ruin."""
    odds = {
        "x": (5.0, 0.7),
        "y": (3.0, 0.2),
        "z": (2.0, 0.1),
        "ruin": (-1000.0, 1 - 0.7 - 0.2 - 0.1),
    }
    answer = answered([branch("a", name, *one) for name, one in odds.items()])
    assert odds["ruin"][1] > 0 and value(answer) == 4.3
    assert "between 2 and 5," in answer.not_shown[0] and len(answer.not_shown) == 2


def test_an_amount_that_never_comes_makes_no_tie() -> None:
    never = [branch("p", "sure", 0, 1), branch("p", "never", -1e12, 0)]
    answer = answered([branch("a", "x", 0.0001), branch("a", "y", 0, to="p"), *never])
    assert value(answer, "best") == "x" and "'y' is worse by 0.0001:" in answer.not_shown[0]
