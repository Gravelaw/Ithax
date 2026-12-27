"""``agent``: populations of individuals that change state (spec 5 "Agent-based models")."""

from ithax.model.catalogue import AGENT_TYPES
from ithax.model.domain import Domain, Experiments
from ithax.model.validation.agent_steps import agent_step_issues
from ithax.model.validation.agents import agent_issues

_NEW = {"length": "100 d", "time_step": "1 d", "replications": 30}

DOMAIN = Domain(
    name="agent",
    words="agent",
    default_engine="mesa",
    component_types=AGENT_TYPES,
    required=("components", "experiments"),
    allowed=("parameters", "objectives", "constraints"),
    experiments=Experiments(new=_NEW, stepped=True),
    new_model={
        "parameters": {},
        "components": [],
        "experiments": [{"id": "base", **_NEW}],
    },
    checks=(agent_issues,),
    warnings=(agent_step_issues,),
    since="17",
)
