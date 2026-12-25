"""What a loan costs, and what an investment is worth (spec 5 "Statistics, quality and money";
`docs/research/m36-statistics.md`; #950).

Both are closed forms, but for the rate of return, whose root SciPy finds between stated rates.
Sums over the flows are whole numbers, from the figures as they were typed: whether an investment
has paid back is a question of a sign, which rounding would answer for sums that cancel.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

from ithax.calculators.answers import NO_ANSWER, Answer, Column, Table, Value
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Field, Number, Problems, Rows
from ithax.calculators.roots import root_between

__all__ = ["INVESTMENT", "LOAN"]

_MOST = 5000
#: The rates of return looked for, as shares a period: -99.99% and 1,000,000%.
_LEAST_RATE, _MOST_RATE = -0.9999, 1e4
#: A rate a period below which interest is less than any number: the loan is without.
_NO_RATE = 1e-300
#: The least discount rate but 0, in percent: the exact sums grow with its digits.
_LEAST_DISCOUNT = 1e-9

_ROUNDED = (
    "Payments are not rounded: a lender rounds each to a cent, and the last ones make up any "
    "difference, which grows with the rate and the number of payments."
)


def _loan(values: Mapping[str, Any], problems: Problems) -> Answer:
    amount, count = values["amount"], int(values["payments"])
    rate = values["rate"] / 100 / values["per_year"]
    growth = math.log1p(rate)
    if rate < _NO_RATE:
        payment, owed = amount / count, [amount * (count - at) / count for at in range(count + 1)]
        principal = [payment] * count
    else:
        whole = math.expm1(-count * growth)
        payment = amount * (rate / -whole)
        owed = [amount * (math.expm1((at - count) * growth) / whole) for at in range(count)]
        owed.append(0.0)
        principal = [payment * math.exp((at - count) * growth) for at in range(count)]
    interest = [before * rate for before in owed[:-1]]
    rows = tuple(
        (at, *parts) for at, parts in enumerate(zip(interest, principal, owed[1:], strict=True), 1)
    )
    return Answer(
        (
            Value("payment", "Each payment", payment),
            Value("interest", "Interest in all", math.fsum(interest)),
            Value("paid", "Paid in all", payment * count),
        ),
        (
            Table(
                "payments",
                "After each payment",
                (
                    Column("at", "Payment"),
                    Column("interest", "Of it interest"),
                    Column("principal", "Of it paid off"),
                    Column("owed", "Still owed"),
                ),
                rows,
            ),
        ),
        (
            "It leaves out fees, insurance and taxes: a loan that has any costs more than its "
            "interest.",
            "It takes the yearly rate divided by the payments in a year, the same to the end: a "
            "lender who counts days, or whose rate moves, asks for other payments.",
            *([] if count == 1 else [_ROUNDED]),
        ),
    )


def _turns(flows: Sequence[float]) -> int:
    """How often the sign changes from one flow to the next, those of 0 left out."""
    signs = [flow > 0 for flow in flows if flow]
    return sum(before != after for before, after in itertools.pairwise(signs))


def _worth(flows: Sequence[float], rate: float) -> float:
    """The net present value of ``flows`` at ``rate``, times a number above 0 that keeps it in
    range: for a rate below 0 it is the value at the last flow, not the first."""
    ordered, factor = (flows[::-1], 1 / (1 + rate)) if rate >= 0 else (flows, 1 + rate)
    total = 0.0
    for flow in ordered:
        total = total * factor + flow
    return total


def _return_rate(flows: Sequence[float]) -> float | None:
    """The rate at which ``flows``, whose sign changes once, are worth 0."""
    paid = [at for at, flow in enumerate(flows) if flow]
    # By a power of 2, so exactly, to a size from which neither a product nor a sum leaves range.
    _, size = math.frexp(max(abs(flow) for flow in flows))
    kept = [math.ldexp(flow, 900 - size) for flow in flows[paid[0] : paid[-1] + 1]]
    return root_between(lambda rate: _worth(kept, rate), _LEAST_RATE, _MOST_RATE)


def _sums(flows: Sequence[float], percent: float) -> tuple[list[float], int | None]:
    """The present values of ``flows`` at ``percent`` a period, summed so far, and the first period
    from which the sum is never below 0 again."""
    typed = [Fraction(repr(flow)) for flow in flows]
    unit = math.lcm(*(flow.denominator for flow in typed))
    grow = 1 + Fraction(repr(percent)) / 100
    ahead, behind = grow.numerator, grow.denominator
    total, scale, shrunk = 0, unit, 1  # the sum so far is total / scale, both whole
    sums, paid = [], None
    for at, flow in enumerate(typed):
        total = total * ahead + int(flow * unit) * shrunk
        sums.append(total / scale + 0.0)  # no "-0.0" of a sum too near 0 for a float
        paid = None if total < 0 else at if paid is None else paid
        scale, shrunk = scale * ahead, shrunk * behind
    return sums, paid


def _investment(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    flows, rate = values["flows"], values["rate"] / 100
    if 0 < values["rate"] < _LEAST_DISCOUNT:
        message = f"A discount rate above 0 and below {_LEAST_DISCOUNT:g} percent is not taken."
        problems.add(("inputs", "rate"), message, "Give 0 for none.")
        return None
    turns, found = _turns(flows), None
    if turns == 1:
        found = _return_rate(flows)
        if found is None:
            problems.add(
                ("inputs", "flows"),
                "The rate of return of these flows is not between -99.99% and 1,000,000% a period.",
                "Check the sizes of the flows, and the sign of each: below 0 for what is paid.",
                NO_ANSWER,
            )
            return None
        # To the digits the root is found to: -100 now and 100 later is a rate of 0.
        found = round(found * 100, 11) + 0.0
    simple, payback = _sums(flows, 0)
    discounted, later = _sums(flows, values["rate"])
    if not any(flow < 0 for flow in flows):
        payback = later = None  # nothing was paid
    present = [flow * (1 + rate) ** -at + 0.0 for at, flow in enumerate(flows)]
    return Answer(
        (
            Value("net_present_value", "Net present value", discounted[-1]),
            Value("payback", "Periods until it has paid back", payback),
            Value("discounted_payback", "Periods until it has paid back, discounted", later),
            Value("return_rate", "Rate of return a period", found, "%"),
        ),
        (
            Table(
                "flows",
                "Each period",
                (
                    Column("at", "Period"),
                    Column("flow", "Flow"),
                    Column("present", "Its present value"),
                    Column("sum", "Sum so far"),
                    Column("discounted", "Sum of present values so far"),
                ),
                tuple(zip(range(len(flows)), flows, present, simple, discounted, strict=True)),
            ),
        ),
        (
            "It takes the flows as certain: work it out again with lower ones to see what a "
            "disappointment does.",
            "Whether prices rise is not seen: give flows and a rate that both count inflation, or "
            "both leave it out.",
            _of_payback(flows, payback, later, discounted[-1]),
            _of_return_rate(flows, turns),
        ),
    )


def _of_payback(
    flows: Sequence[float], payback: int | None, later: int | None, worth: float
) -> str:
    if not any(flow < 0 for flow in flows):
        return "Nothing is paid, so there is nothing to pay back."
    if payback is None and later is not None:
        return (
            "Without the discount rate, what comes in does not cover what goes out; with it, it "
            "does, since what is paid later weighs less."
        )
    if payback is None:
        return "What comes in does not cover what goes out within these periods, or not to the end."
    if later is None:
        near = "" if worth else ": what is missing is too little for a number to hold"
        return f"At this discount rate it has not paid back by the last period{near}."
    return "Payback says how soon the money is back, and not what the investment earns after that."


def _of_return_rate(flows: Sequence[float], turns: int) -> str:
    if turns == 0:
        return "There is no rate of return, since the flows are not some paid and some received."
    if turns > 1:
        return (
            f"The flows change sign {turns:,} times, so several rates of return may fit, or "
            "none, and the answer gives none: go by the net present value."
        )
    if next(flow for flow in flows if flow) > 0:
        return (
            "The money comes in first and is paid after, as with a loan: the rate of return is "
            "what it costs a period, so a lower one is better."
        )
    return (
        "The higher rate of return is not always the better investment, when the sums or the "
        "times differ: compare two by their net present value."
    )


LOAN = Calculator(
    kind="loan",
    title="Loan payments",
    summary=(
        "The level payment that pays off a loan, the interest in all, and what is still owed "
        "after each payment."
    ),
    domain="money",
    fields=(
        Field("amount", "Amount borrowed", Number(1e-6, 1e15)),
        Field("rate", "Yearly rate in percent", Number(0, 1000)),
        Field("payments", "Number of payments", Number(1, _MOST, whole=True)),
        Field(
            "per_year",
            "Payments in a year",
            Number(1, 366, whole=True),
            required=False,
            default=12,
        ),
    ),
    citation=Citation(
        formula=(
            "Level payment: amount * i / (1 - (1 + i)^-n), with i the yearly rate over the "
            "payments in a year and n their number"
        ),
        example=(
            "Consumer Financial Protection Bureau, sample Loan Estimate H-24(B): 162,000 over 30 "
            "years at 3.875%, 761.78 a month, 15,773 of it paid off in 5 years"
        ),
        url=(
            "https://files.consumerfinance.gov/f/"
            "201403_cfpb_loan-estimate_fixed-rate-loan-sample-H24B.pdf"
        ),
    ),
    example={"amount": 162000, "rate": 3.875, "payments": 360, "per_year": 12},
    compute=_loan,
)

INVESTMENT = Calculator(
    kind="investment",
    title="Investment",
    summary=(
        "What a row of payments and receipts is worth today, how soon it pays back, and its rate "
        "of return."
    ),
    domain="money",
    fields=(
        Field(
            "flows",
            "Flows, one a period",
            Rows(Number(-1e12, 1e12), _MOST, fewest=2),
            "The first is now. Below 0 for what is paid, above 0 for what comes in.",
        ),
        Field(
            "rate",
            "Discount rate in percent per period",
            Number(0, 1000),
            "What the money would earn elsewhere.",
        ),
    ),
    citation=Citation(
        formula=(
            "Net present value and internal rate of return: OMB Circular A-94 (1992), Appendix A; "
            "payback: NIST Handbook 135 (2020), equation 6-11"
        ),
        example=(
            "Circular A-94, Appendix B: the net flows of ten years, from the end of the first, at "
            "7% are worth 36.01"
        ),
        url=(
            "https://www.whitehouse.gov/wp-content/uploads/legacy_drupal_files/omb/circulars/A94/"
            "a094.pdf"
        ),
    ),
    example={"flows": [0, -10, -20, -25, -20, 10, 30, 35, 35, 35, 20], "rate": 7},
    compute=_investment,
    rows="periods",
)
