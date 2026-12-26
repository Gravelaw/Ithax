"""``system_dynamics``: stocks that fill and drain over time (spec 5 "System dynamics")."""

from ithax.model.catalogue import SYSTEM_DYNAMICS_TYPES
from ithax.model.domain import Domain, Experiments
from ithax.model.sd_expressions import RESERVED
from ithax.model.validation.system_dynamics import system_dynamics_issues

_NEW = {"length": "100 d", "time_step": "0.25 d"}

DOMAIN = Domain(
    name="system_dynamics",
    words="system dynamics",
    default_engine="pysd",
    component_types=SYSTEM_DYNAMICS_TYPES,
    required=("components", "experiments", "time_unit"),
    allowed=("parameters", "objectives", "constraints"),
    experiments=Experiments(new=_NEW, stepped=True, deterministic=True),
    new_model={
        "time_unit": "d",
        "parameters": {},
        "components": [],
        "experiments": [{"id": "base", **_NEW, "record_interval": "1 d"}],
    },
    checks=(system_dynamics_issues,),
    reserved={
        word: f"'{word}' is {'the time' if word == 'time' else 'a function'} in expressions"
        for word in RESERVED
    },
    editable=("time_unit",),
    since="17",
)
