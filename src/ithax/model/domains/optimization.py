"""``optimization``: the best values within limits (spec 2 "Optimization")."""

from ithax.model.domain import Domain

DOMAIN = Domain(
    name="optimization",
    words="optimization",
    default_engine="highs",
    component_types={},
    required=("variables", "objective"),
    allowed=("parameters", "constraints", "sets", "tables", "trade_off", "solver", "scenarios"),
    experiments=None,
    new_model={
        "variables": [],
        "objective": {"sense": "maximize", "linear": {}},
        "constraints": [],
    },
    program=True,
    every_check=True,
    editable=("variables", "objective", "sets", "tables", "trade_off", "solver", "scenarios"),
)
