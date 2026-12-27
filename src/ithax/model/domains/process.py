"""``process``: items that move through blocks (spec 2 "Process simulation")."""

from ithax.model.catalogue import MODEL_METRICS, PROCESS_TYPES
from ithax.model.domain import Domain, Experiments

_NEW = {"length": "24 h", "warmup": "0 s", "replications": 30}

DOMAIN = Domain(
    name="process",
    words="process",
    default_engine="simpy",
    component_types=PROCESS_TYPES,
    required=("components", "connections", "experiments"),
    allowed=("parameters", "objectives", "constraints"),
    experiments=Experiments(new=_NEW, search=True, settles=True),
    new_model={
        "parameters": {},
        "components": [],
        "connections": [],
        "experiments": [{"id": "base", **_NEW}],
    },
    every_check=True,
    model_measures=MODEL_METRICS,
)
