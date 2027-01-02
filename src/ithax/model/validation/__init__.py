"""The meaning pass (spec 1 "Validation", pass 2). Part A (AKS-89): identifiers, engines,
settings that name components, and connections. Part B (AKS-90): parameters, the values of
settings and distributions, data references, experiments and metric names.

Spec 1 "Validation": the checks across the model follow on a model that loads. Each
function here takes a ``Model`` that ``ithax.model.loading`` built without an error, so
every component, connection, experiment, scenario, objective, constraint and variable sits
at the same index as in the file, and every path below points into the file.

Rule groups, one function each, each returning ``list[Issue]``:

- ``engine_issues``: E102, the installed-adapter lookup of spec 1 "Top-level keys". The
  loader calls it before building, since a model of a domain no engine handles cannot be
  built. The installed engines are passed in: ``ithax.engines.registry`` discovers them,
  and the model layer does not import the engines package at module level.
- ``identifier_issues``: E110 (duplicate), E111 (pattern), E112 (reserved), spec 1
  "Identifiers".
- ``setting_issues``: E124 (a ``pool`` or ``target`` that names an unknown component or
  one of the wrong type), E125 (more than one ``schedule`` or ``failure`` on one target),
  and the keys of a branch's ``weights`` against its ``routes`` (E121, E122).
- ``item_type_issues``: the item types of a server or a sink (spec 2 "Item types"): none or
  two with one number (E123), a name that is no identifier (E111), a set-up time after what is
  not another type (E121).
- ``connection_issues``: E130 (unknown component or port), E131 (output port not
  connected), E132 (output port connected more than once) and E161 (a branch route that
  is not in ``routes``), spec 1 "Components and ports".

Part B, the value half (spec 1: "units of the right dimension, parameters within allowed
ranges"):

- ``parameter_issues``: E151, a parameter's ``value`` or a scenario's value for it outside
  its ``min`` and ``max``, or a ``min`` above the ``max``.
- ``reference_issues``: E150 (a ``{"$param": id}`` that names no parameter) and E152 (a
  parameter whose ``type`` does not fit the setting or field that refers to it).
- ``range_issues``: E123 for a number or time below the smallest value its setting takes
  (the catalogue's ``minimum``), a branch with no routes, weights that are all zero, and a
  shift that does not end after it starts or ends after its ``period``; and E198 for
  shifts of one schedule that overlap.
- ``distribution_issues``: E160 for distribution fields that are inconsistent (spec 1
  "Distributions" and its E160 row).
- ``data_issues``: E162 for an ``empirical`` ``data`` reference against the project's
  ``DataIndex`` (``ithax.model.data``).
- ``experiment_issues``: E170 (an experiment or its search with a value out of range),
  E171 (a search that names an unknown objective, a parameter without ``min`` and ``max``,
  no parameter at all or one parameter twice, or that sits in an experiment listing
  scenarios) and E150 (a search variable that is not a parameter).
- ``metric_issues``: E174 (an objective or constraint that names a metric spec 2 does not
  define) and E123 (a constraint ``value`` of the wrong kind for its metric).
- ``program_issues``: E175 (an ``optimization`` coefficient that names no variable;
  AKS-108).
- ``bound_issues``: E123 (an ``optimization`` variable whose ``lower`` is above its
  ``upper``; #81).
- ``decision_issues``: E179 (an ``optimization`` model with no variables, or a constraint
  with an empty ``linear``; #80).

A value that comes from a parameter is checked for every value the model gives that
parameter: its ``value``, its ``min`` and ``max`` (the range a search explores) and each
scenario's value. A check that fails names the case.

``meaning_pass`` runs every group except ``engine_issues``. E120 to E123, E140, E141, E150
for a scenario, E160 for a distribution that cannot be read, and a connection end that is
not ``<id>.<port>`` (E130) are reported by the loader, because a value of the wrong kind
cannot be built.
"""

from __future__ import annotations

from ithax.model.data import EMPTY_DATA_INDEX, DataIndex
from ithax.model.domain import domains
from ithax.model.issues import Issue, issue_limit
from ithax.model.model import Model
from ithax.model.validation._common import (
    IDENTIFIER_PATTERN,
    RESERVED_COMPONENT_IDS,
    RESERVED_SCENARIO_ID,
    DataReference,
    data_references,
)
from ithax.model.validation.engines import (
    InstalledEngine,
    engine_issues,
)
from ithax.model.validation.experiments import (
    experiment_issues,
    metric_issues,
)
from ithax.model.validation.item_types import item_type_issues
from ithax.model.validation.passes import APPLIED, PASSES, Pass
from ithax.model.validation.program import (
    bound_issues,
    coefficient_issues,
    decision_issues,
    program_issues,
)
from ithax.model.validation.run_length import run_length_issues
from ithax.model.validation.structure import (
    connection_issues,
    identifier_issues,
    setting_issues,
)
from ithax.model.validation.system_dynamics import system_dynamics_issues
from ithax.model.validation.values import (
    data_issues,
    distribution_issues,
    parameter_issues,
    range_issues,
    reference_issues,
)
from ithax.model.validation.warnings import (
    clipping_issues,
    distribution_mean,
    failure_capacity_issues,
    flow_rates,
    load_issues,
    locking_pool_issues,
    ran_case,
    shift_capacity_issues,
    silent_source_issues,
    stop_issues,
    unknown_attribute_issues,
    unreachable_issues,
    unsure_servers,
    unused_parameter_issues,
)

__all__ = [
    "APPLIED",
    "IDENTIFIER_PATTERN",
    "PASSES",
    "RESERVED_COMPONENT_IDS",
    "RESERVED_SCENARIO_ID",
    "DataReference",
    "InstalledEngine",
    "Pass",
    "bound_issues",
    "clipping_issues",
    "coefficient_issues",
    "connection_issues",
    "data_issues",
    "data_references",
    "decision_issues",
    "distribution_issues",
    "distribution_mean",
    "empty_model_issues",
    "engine_issues",
    "experiment_issues",
    "failure_capacity_issues",
    "flow_rates",
    "identifier_issues",
    "item_type_issues",
    "load_issues",
    "locking_pool_issues",
    "meaning_pass",
    "metric_issues",
    "parameter_issues",
    "program_issues",
    "ran_case",
    "range_issues",
    "reference_issues",
    "run_length_issues",
    "setting_issues",
    "shift_capacity_issues",
    "silent_source_issues",
    "stop_issues",
    "system_dynamics_issues",
    "unknown_attribute_issues",
    "unreachable_issues",
    "unsure_servers",
    "unused_parameter_issues",
]

from ithax.model.validation.warnings import empty_model_issues


def value_issues(model: Model) -> list[Issue]:
    """The checks of single values (#92): parameters (E151), setting ranges (E123),
    distribution fields (E160) and clipping (W202). Each looks at one parameter or one
    component's own settings and skips a reference it cannot read, so it can run on a
    ``process`` model of only the components that built while others have errors; the
    checks across the model (identifiers, connections, reachability, loads) cannot."""
    return [
        *parameter_issues(model),
        *range_issues(model),
        *distribution_issues(model),
        *clipping_issues(model),
    ]


def meaning_pass(model: Model, data: DataIndex | None = EMPTY_DATA_INDEX) -> list[Issue]:
    """The meaning pass: part A (identifiers, settings that name things, connections),
    then part B (parameters, references, ranges, distributions, data, experiments,
    metrics), then the warnings (W200 to W204, W206 to W209, W500, W501, W520). ``data`` is the
    project's data index (default: nothing imported); ``None`` leaves the data references
    unchecked, for a model whose data was read before. A caller never takes
    issues out by their code instead: past ``issue_limit`` one issue stands for several codes.

    E102 is not here: the loader checks it before building (``engine_issues``).

    The groups and their order are ``PASSES`` (``ithax.model.validation.passes``): a
    model of a domain without ``every_check`` runs the rows marked ``APPLIED``, its own checks
    among them, and those that read distributions when its settings take them; each other row
    says why it does not apply.
    """
    domain = domains()[model.domain]
    with issue_limit() as listed:
        return list(
            listed(
                issue
                for row in PASSES
                if row.applies(domain) and not (data is None and row.reads_data)
                for issue in row.check(model, EMPTY_DATA_INDEX if data is None else data)
            )
        )
