"""Inventory calculators with a closed form: the economic order quantity, the newsvendor and the
safety stock for a service level (spec 5 "Inventory"; `docs/research/m24-calculators.md`; #630).

"Snyder and Shen" is Fundamentals of Supply Chain Theory, 2nd edition, Wiley, 2019. Costs and
quantities are plain numbers, and every rate and time is over one period, the same throughout.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from ithax.calculators.answers import Answer, Value
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Field, Number, Problems

__all__ = ["BOOK", "BOOK_URL", "COST", "NEWSVENDOR", "ORDER_QUANTITY", "RATE", "SAFETY_STOCK"]

BOOK = "Snyder and Shen (2019), Fundamentals of Supply Chain Theory, 2nd edition"
BOOK_URL = "https://doi.org/10.1002/9781119584445"

#: A cost or a rate above 0. The range keeps every product and quotient of three finite.
COST = Number(1e-9, 1e12)
RATE = Number(1e-9, 1e12)
_MEAN = Number(0, 1e12)


def _order_quantity(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    fixed, holding, demand = values["fixed_cost"], values["holding_cost"], values["demand"]
    quantity = math.sqrt(2 * fixed * demand / holding)
    return Answer(
        (
            Value("quantity", "Order quantity", quantity),
            Value("cost", "Ordering and holding cost per period", quantity * holding),
            Value("orders", "Orders per period", demand / quantity),
        )
    )


ORDER_QUANTITY = Calculator(
    kind="order_quantity",
    title="Economic order quantity",
    summary=(
        "The order size that costs least when demand is steady and orders arrive at once: large "
        "orders are placed seldom, small ones hold less stock."
    ),
    domain="inventory",
    fields=(
        Field("fixed_cost", "Cost of placing an order", COST, "However much is ordered."),
        Field("holding_cost", "Holding cost", COST, "To hold one item for one period."),
        Field("demand", "Demand per period", RATE),
    ),
    citation=Citation(
        formula=f"{BOOK}, equations 3.4 and 3.5",
        example="Example 3.1: order 304.05, cost 68.41",
        url=BOOK_URL,
    ),
    example={"fixed_cost": 8, "holding_cost": 0.225, "demand": 1300},
    compute=_order_quantity,
)


def _normal_quantile(share: float) -> float:
    from scipy.special import ndtri  # imported at the first use: the service starts without it

    return float(ndtri(share))


def _newsvendor(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    over, short, spread = values["holding_cost"], values["shortage_cost"], values["demand_sd"]
    ratio = short / (over + short)
    # The quantile from the smaller side: 1 minus a small share would lose its digits.
    z = _normal_quantile(ratio) if over >= short else -_normal_quantile(over / (over + short))
    stock = values["demand_mean"] + z * spread
    if stock < 0:
        problems.add(
            ("inputs", "demand_sd"),
            "The best stock comes out below 0: a normal demand this wide around its mean is often "
            "negative, which no demand is.",
            "Give a smaller deviation, or a larger mean.",
        )
        return None
    density = math.exp(-z * z / 2) / math.sqrt(2 * math.pi)
    return Answer(
        (
            Value("order_up_to", "Order up to", stock),
            Value("cost", "Expected cost per period", (over + short) * density * spread),
            Value("ratio", "Share of periods with enough", ratio),
        )
    )


NEWSVENDOR = Calculator(
    kind="newsvendor",
    title="Order for one period (newsvendor)",
    summary=(
        "How much to stock before a demand that is not known yet, when what is left over and what "
        "is short each cost something. The demand is normal."
    ),
    domain="inventory",
    fields=(
        Field("holding_cost", "Cost of an item left over", COST),
        Field("shortage_cost", "Cost of an item short", COST),
        Field("demand_mean", "Mean demand", _MEAN),
        Field("demand_sd", "Standard deviation of demand", RATE),
    ),
    citation=Citation(
        formula=f"{BOOK}, equations 4.30 and 4.37",
        example="Example 4.3: order up to 56.60, cost 2.00",
        url=BOOK_URL,
    ),
    example={"holding_cost": 0.18, "shortage_cost": 0.7, "demand_mean": 50, "demand_sd": 8},
    compute=_newsvendor,
)


def _safety_stock(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    lead = values["lead_time"]
    stock = _normal_quantile(values["service_level"]) * values["demand_sd"] * math.sqrt(lead)
    return Answer(
        (
            Value("safety_stock", "Safety stock", stock),
            Value("reorder_point", "Reorder point", values["demand_mean"] * lead + stock),
        )
    )


SAFETY_STOCK = Calculator(
    kind="safety_stock",
    title="Safety stock for a service level",
    summary=(
        "The stock to hold above the mean demand of the lead time so that a chosen share of order "
        "cycles ends without a shortage. The demand of each period is normal and independent of "
        "the others."
    ),
    domain="inventory",
    fields=(
        Field("demand_mean", "Mean demand per period", _MEAN),
        Field("demand_sd", "Standard deviation of demand per period", _MEAN),
        Field("lead_time", "Lead time, in periods", Number(0, 1e6)),
        Field(
            "service_level",
            "Share of cycles without a shortage",
            Number(0.5, 0.999999999),
            "0.95 for 95%.",
        ),
    ),
    citation=Citation(
        formula=(
            "Gallien (2004), (R,Q) Parameters, 15.760B Introduction to Operations Management, MIT "
            "OpenCourseWare, lecture 6"
        ),
        example=(
            "The lecture's inventory example: weekly demand N(400, 80), two weeks, 95%: reorder "
            "point 986 (it rounds the quantile to 1.65)"
        ),
        url=(
            "https://www.ocw.mit.edu/courses/15-760b-introduction-to-operations-management-"
            "spring-2004/6d87c4feb476f9109fdf14e69fa9ed74_lec6_inv_ex.pdf"
        ),
    ),
    example={"demand_mean": 400, "demand_sd": 80, "lead_time": 2, "service_level": 0.95},
    compute=_safety_stock,
)
