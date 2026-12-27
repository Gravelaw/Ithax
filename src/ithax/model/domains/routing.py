"""``routing``: which vehicle visits which stops, and in what order
(``docs/specs/domains/routing.md``)."""

from ithax.model.catalogue import ROUTING_TYPES
from ithax.model.domain import Domain
from ithax.model.validation.routing import demand_issues, routing_issues

DOMAIN = Domain(
    name="routing",
    words="routing",
    default_engine="pyvrp",
    component_types=ROUTING_TYPES,
    required=("components",),
    allowed=("parameters",),
    experiments=None,
    new_model={"parameters": {}, "components": []},
    checks=(routing_issues,),
    warnings=(demand_issues,),
    since="23",
)
