"""Loans and investments (spec 5 "Benchmarks", domain money; #950): against the published worked
examples, and the sums written out payment by payment."""

import math
import time
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

LOAN = CALCULATORS["loan"]
INVESTMENT = CALCULATORS["investment"]


def value(answer: Answer, name: str) -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def loan(**inputs: object) -> Answer:
    done = LOAN.calculate(inputs)
    assert done.answer is not None, done.issues
    return done.answer


def invested(flows: list[float], rate: float = 0) -> Answer:
    done = INVESTMENT.calculate({"flows": flows, "rate": rate})
    assert done.answer is not None, done.issues
    return done.answer


@pytest.mark.benchmark
def test_the_sample_loan_estimate() -> None:
    answer = loan(**LOAN.example)
    assert value(answer, "payment") == pytest.approx(761.78, abs=5e-3)
    owed = [row[3] for row in answer.tables[0].rows]
    assert 162000 - float(owed[59] or 0) == pytest.approx(15773, abs=0.5)
    assert len(owed) == 360 and owed[-1] == 0


def test_a_loan_without_interest_is_divided_evenly() -> None:
    answer = loan(amount=1000, rate=0, payments=8)
    assert (value(answer, "payment"), value(answer, "interest")) == (125, 0)
    assert [row[3] for row in answer.tables[0].rows] == [1000 - 125 * at for at in range(1, 9)]


@settings(max_examples=examples(60))
@given(
    amount=st.integers(1, 10**9),
    rate=st.sampled_from([1e-12, 1e-6, 0.5, 4.25, 30, 1000]),
    payments=st.integers(1, 60),
    per_year=st.sampled_from([1, 12, 366]),
)
def test_paying_period_by_period_leaves_nothing(
    amount: int, rate: float, payments: int, per_year: int
) -> None:
    """In exact fractions: the payment's own rounding is all that is left at the end."""
    answer = loan(amount=amount, rate=rate, payments=payments, per_year=per_year)
    grow = 1 + Fraction(rate) / 100 / per_year
    payment = Fraction(value(answer, "payment"))
    owed = Fraction(amount)
    for row in answer.tables[0].rows:
        owed = owed * grow - payment
        assert float(owed) == pytest.approx(row[3], abs=1e-9 * float(grow**payments * amount))
        assert float(row[1] or 0) + float(row[2] or 0) == pytest.approx(float(payment), rel=1e-12)
    paid, interest = value(answer, "paid"), value(answer, "interest")
    assert paid - interest == pytest.approx(amount, rel=1e-9)


@pytest.mark.benchmark
def test_the_net_present_value_of_the_circular() -> None:
    answer = INVESTMENT.calculate(dict(INVESTMENT.example)).answer
    assert answer is not None
    assert value(answer, "net_present_value") == pytest.approx(36.01, abs=5e-3)


@pytest.mark.benchmark
def test_the_payback_of_the_handbook() -> None:
    flows = [-27000, 4820, 4760, 4700, 4700, 4700, 4760, 4820, 4820, 4820, 4760]
    answer = invested([float(one) for one in flows], 3)
    assert (value(answer, "payback"), value(answer, "discounted_payback")) == (6, 7)


@pytest.mark.benchmark
def test_the_rate_of_return_of_five_years_and_of_four() -> None:
    flows = [-70000.0, 12000, 15000, 18000, 21000, 26000]
    assert value(invested(flows), "return_rate") == pytest.approx(8.7, abs=0.05)
    assert value(invested(flows[:-1]), "return_rate") == pytest.approx(-2.1, abs=0.05)


@pytest.mark.parametrize(
    ("flows", "period"),
    [
        ([-100, 120, -50, 60], 3),  # paid back at 1, and undone at 2
        ([-100, 50, 50], 2),
        ([-100, 50, 49], None),
        ([-1, *[0.1] * 10], 10),  # ten tenths fall short of 1 by rounding alone
        ([5, 5], None),  # nothing was paid
        ([0, 0], None),
        ([100, -50], 0),
        ([-1e12, 999_999_999_999], None),
        ([-0.3, 0.1, 0.2], 2),
        ([100, -150, 60], 2),
    ],
)
def test_payback_is_when_it_stays_paid_back(flows: list[float], period: int | None) -> None:
    assert value(invested(flows), "payback") == period


@pytest.mark.parametrize(
    ("flows", "rate"),
    [
        ([-100, 110], 10),
        ([100, -110], 10),
        ([0, 0, -100, 110, 0], 10),
        ([-1, 0, 0, 0, 1e-12], -99.9),
        ([-1e-3, 9.9], 989_900),
        ([-1e-300, 1.1e-300], 10),
        ([-1e12, *[0] * 4998, 1e-313], (10 ** (-325 / 4999) - 1) * 100),
        ([-(2.0**-1074), 2.0**-1073], 100),
        ([-1, *[0] * 4998, 1], 0),
    ],
)
def test_the_rate_of_return_at_its_ends(flows: list[float], rate: float) -> None:
    assert value(invested(flows), "return_rate") == pytest.approx(rate, rel=1e-9, abs=1e-9)


@settings(max_examples=examples(60))
@given(
    paid=st.integers(1000, 10**6),
    received=st.lists(st.integers(1000, 10**6) | st.just(0), min_size=1, max_size=30).filter(any),
)
def test_at_its_rate_of_return_an_investment_is_worth_nothing(
    paid: int, received: list[int]
) -> None:
    rate = value(invested([-float(paid), *map(float, received)]), "return_rate") / 100
    back = math.fsum(flow * (1 + rate) ** -at for at, flow in enumerate(received, 1))
    assert back == pytest.approx(paid, rel=1e-6)


@pytest.mark.parametrize("flows", [[-1, 1e6], [-1e6, 1e-3]])
def test_a_rate_of_return_out_of_reach_is_e413(flows: list[float]) -> None:
    (issue,) = INVESTMENT.calculate({"flows": flows, "rate": 5}).issues
    assert (issue.code, issue.path) == ("E413", "/inputs/flows")


def test_what_it_does_not_show() -> None:
    twice = invested([-100, 230, -132])
    assert value(twice, "return_rate") is None and "change sign 2 times" in twice.not_shown[-1]
    never = invested([-100, -5])
    assert value(never, "return_rate") is None and "not some paid" in never.not_shown[-1]
    assert "sums or the times differ" in invested([-100, 110]).not_shown[-1]
    # Found in review: what money costs was told as what it earns.
    assert "a lower one is better" in invested([0, 100, -110], 5).not_shown[-1]
    assert "rounds each to a cent" in loan(amount=1, rate=1, payments=2).not_shown[-1]
    assert not any("cent" in told for told in loan(amount=1, rate=1, payments=1).not_shown)
    assert "fees" in loan(amount=1, rate=1, payments=1).not_shown[0]


def test_the_longest_and_dearest_stay_numbers() -> None:
    answer = loan(amount=1e15, rate=1000, payments=5000, per_year=1)
    assert value(answer, "payment") == pytest.approx(1e16, rel=1e-12)
    answer = invested([-1e12, *[1e12] * 4999], 1000)
    assert value(answer, "net_present_value") == pytest.approx(-0.9e12, rel=1e-12)


@pytest.mark.parametrize(
    ("flows", "rate", "period"),
    [
        ([-100.0, *[10.0] * 400], 10, None),  # for ever, these come to 100 and never reach it
        ([-100.0, *[1.0] * 3000], 1, None),
        ([-100.0, *[10.1] * 400], 10, 49),
        ([-1.0, 1.1], 10, 1),
    ],
)
def test_discounted_payback_is_never_a_matter_of_rounding(
    flows: list[float], rate: float, period: int | None
) -> None:
    """Found in review: a shortfall that shrinks for ever was taken as paid back."""
    answer = invested(flows, rate)
    assert value(answer, "discounted_payback") == period
    exact = sum(
        Fraction(repr(flow)) / (1 + Fraction(repr(rate)) / 100) ** at
        for at, flow in enumerate(flows)
    )
    assert value(answer, "net_present_value") == float(exact)
    last = answer.tables[0].rows[-1]
    assert last[4] == float(exact) and last[3] == pytest.approx(math.fsum(flows), rel=1e-12)


@pytest.mark.parametrize(
    ("amount", "rate"), [(0.3, 5e-322), (1000.7, 1e-320), (0.001, 1e-18), (95478.8, 937)]
)
def test_a_loan_at_the_ends_of_its_range(amount: float, rate: float) -> None:
    """Found in review: a rate too small for its digits gave no payment, or a wrong one."""
    answer = loan(amount=amount, rate=rate, payments=77)
    grow = 1 + Fraction(rate) / 1200
    payment = amount / 77
    if rate > 1e-300:
        payment = float(Fraction(amount) * (grow - 1) / (1 - 1 / grow**77))
    assert value(answer, "payment") == pytest.approx(payment, rel=1e-13)
    rows = answer.tables[0].rows
    assert math.fsum(float(row[2] or 0) for row in rows) == pytest.approx(amount, rel=1e-12)
    assert rows[0][2] == pytest.approx(payment / float(grow**77), rel=1e-12)
    assert str(rows[-1][3]) == "0.0"


def test_payments_are_monthly_unless_said() -> None:
    given = {"amount": 1000, "rate": 12, "payments": 1}
    assert value(loan(**given), "payment") == pytest.approx(1010)


@pytest.mark.parametrize(
    ("flows", "rate", "told"),
    [
        ([5, 5], 5, "Nothing is paid"),
        ([-5, -5], 5, "does not cover"),
        ([-100, 150, -60], 0, "or not to the end"),
        ([-100, 101], 5, "At this discount rate it has not paid back by the last period."),
        ([-1, *[10] * 400], 1000, "too little for a number to hold"),
        ([-100, 110], 5, "how soon the money is back"),
        # Found in review: "does not cover" stood beside a discounted payback, and a gain.
        ([100, -105], 10, "with it, it does"),
        ([-100, 300, -205], 10, "with it, it does"),
    ],
)
def test_what_is_said_of_payback_is_so(flows: list[float], rate: float, told: str) -> None:
    answer = invested(flows, rate)
    assert told in answer.not_shown[2]
    simple, later = value(answer, "payback"), value(answer, "discounted_payback")
    assert ("how soon" in told) == (simple is not None and later is not None)
    assert ("with it" in told) == (simple is None and later is not None)
    assert str(value(answer, "net_present_value")) != "-0.0"
    assert "-0.0" not in map(str, answer.tables[0].rows[-1])


@pytest.mark.parametrize(
    ("flows", "rate"),
    [([-0.1, 0.1], 0), ([-100, 0, 100], 0), ([-100, 100], 0), ([-100, 110], 10)],
)
def test_a_rate_of_return_is_on_the_side_its_sums_are(flows: list[float], rate: float) -> None:
    """Found in review: a hair of the root finder made money lost, or earned, of none."""
    answer = invested(flows, rate)
    assert value(answer, "return_rate") == rate and value(answer, "net_present_value") == 0


def test_the_exact_sums_take_no_longer_than_a_limit() -> None:
    """Found in review: at a rate of 5e-324 the sums took 42 seconds."""
    flows = [-1000.0, *[1.23] * 4999]
    (issue,) = INVESTMENT.calculate({"flows": flows, "rate": 5e-324}).issues
    assert (issue.code, issue.path) == ("E412", "/inputs/rate")
    start = time.perf_counter()
    invested(flows, 1.234567890123456e-9)
    assert time.perf_counter() - start < 15
