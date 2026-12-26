"""Calculators: formulas with a published worked example, answered without a model or a run
(spec 5 "Service and MCP"; build guide rule 7; #430, #779).

``CALCULATORS`` holds each by its kind; ``GET /v1/calculators`` lists their ``entry`` and
``POST /v1/calculators/{kind}`` answers with ``calculate``. Nothing is stored, and no input
raises: what is wrong with one is an issue at its place.
"""

from ithax.calculators.bolts import BOLTED_JOINT
from ithax.calculators.calculator import Answer, Calculation, Calculator, Citation, Table, Value
from ithax.calculators.comparing import COMPARE_GROUPS
from ithax.calculators.decisions import DECISION_TREE
from ithax.calculators.ergonomics import NIOSH_LIFTING
from ithax.calculators.fault_trees import FAULT_TREE
from ithax.calculators.gears import GEAR_LIFE, GEAR_STRENGTH
from ithax.calculators.human_reliability import SPAR_H
from ithax.calculators.inventory import NEWSVENDOR, ORDER_QUANTITY, SAFETY_STOCK
from ithax.calculators.life_data import LIFE_DATA
from ithax.calculators.money import INVESTMENT, LOAN
from ithax.calculators.quality import DEFECTIVES_CHART, DEFECTS_CHART, INDIVIDUALS_CHART
from ithax.calculators.regression import LINEAR_REGRESSION
from ithax.calculators.reliability import BLOCK_DIAGRAM, REDUNDANT_MTTF
from ithax.calculators.rolling import COLD_ROLLING
from ithax.calculators.shafts import SHAFT_FATIGUE
from ithax.calculators.supply import LOT_SIZING, REORDER_POINT, SERVICE_TIMES

__all__ = [
    "CALCULATORS",
    "Answer",
    "Calculation",
    "Calculator",
    "Citation",
    "Table",
    "Value",
]

#: Every calculator by its kind, in the order they are listed.
_LISTED = (
    NIOSH_LIFTING,
    SPAR_H,
    LIFE_DATA,
    BLOCK_DIAGRAM,
    REDUNDANT_MTTF,
    FAULT_TREE,
    ORDER_QUANTITY,
    NEWSVENDOR,
    REORDER_POINT,
    SAFETY_STOCK,
    LOT_SIZING,
    SERVICE_TIMES,
    COMPARE_GROUPS,
    LINEAR_REGRESSION,
    INDIVIDUALS_CHART,
    DEFECTS_CHART,
    DEFECTIVES_CHART,
    LOAN,
    INVESTMENT,
    DECISION_TREE,
    SHAFT_FATIGUE,
    BOLTED_JOINT,
    GEAR_STRENGTH,
    GEAR_LIFE,
    COLD_ROLLING,
)
CALCULATORS: dict[str, Calculator] = {item.kind: item for item in _LISTED}
