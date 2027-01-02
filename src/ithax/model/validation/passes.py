"""The meaning pass as one table (#437): every group of checks, in the order it runs, and
whether a model of every domain runs it.

A domain with ``every_check`` (``process``, ``optimization``) runs every row. A model of any
other, a stepped one (spec 5) or an extension's, runs the rows marked ``APPLIED``; every other
row gives the reason it does not apply, with the spec line that says so. A new group of checks
is a new row here: ``tests/model/test_validation_passes.py`` fails for a public ``*_issues``
function of ``ithax.model.validation`` that is in no row, and for an applied row that a
stepped model does not run.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ithax.model.data import DataIndex
from ithax.model.domain import PRODUCT_DOMAINS, Check, Domain, domains
from ithax.model.extensions import in_words
from ithax.model.issues import Issue
from ithax.model.model import Model
from ithax.model.validation.experiments import experiment_issues, metric_issues
from ithax.model.validation.item_expressions import item_expression_issues
from ithax.model.validation.item_types import item_type_issues
from ithax.model.validation.kept_units import kept_unit_issues, pool_issues
from ithax.model.validation.program import (
    bound_issues,
    coefficient_issues,
    decision_issues,
    program_issues,
)
from ithax.model.validation.repairs import repair_issues
from ithax.model.validation.run_length import run_length_issues
from ithax.model.validation.structure import (
    absenteeism_issues,
    connection_issues,
    identifier_issues,
    setting_issues,
)
from ithax.model.validation.values import (
    data_issues,
    distribution_issues,
    parameter_issues,
    range_issues,
    reference_issues,
)
from ithax.model.validation.warnings import (
    clipping_issues,
    empty_model_issues,
    failure_capacity_issues,
    load_issues,
    locking_pool_issues,
    shift_capacity_issues,
    silent_source_issues,
    stop_issues,
    unknown_attribute_issues,
    unreachable_issues,
    unused_parameter_issues,
)

__all__ = ["APPLIED", "PASSES", "Pass"]

#: A row's ``stepped`` when a stepped model runs it.
APPLIED = "applied"

_NO_BLOCKS = (
    "it reads process blocks, and no stepped component type is one (spec 5 'Model file "
    "for the new domains': each domain has its own component types)"
)
_NO_DISTRIBUTIONS = (
    "it reads distributions, which only process blocks take (spec 1 'Distributions'); no "
    "stepped component type has one"
)
_NO_PROGRAM = "it reads an optimization model's program (spec 2), which a stepped model has none of"


@dataclass(frozen=True)
class Pass:
    """One group of checks: its function's name, how to run it, ``APPLIED`` or the reason a
    stepped model does not run it, whether it reads the project's data index, and whether a
    domain whose settings take distributions runs it all the same."""

    name: str
    check: Callable[[Model, DataIndex], list[Issue]]
    stepped: str
    reads_data: bool = False
    reads_distributions: bool = False

    def applies(self, domain: Domain) -> bool:
        """Whether a model of ``domain`` runs it."""
        return (
            domain.every_check
            or self.stepped == APPLIED
            or (self.reads_distributions and domain.takes_distributions)
        )


def _row(check: Callable[[Model], list[Issue]], stepped: str) -> Pass:
    return Pass(check.__name__, lambda model, _data: check(model), stepped)


def domain_issues(model: Model) -> list[Issue]:
    """The domain's own checks (``Domain.checks``)."""
    return _own(model, domains()[model.domain].checks)


def domain_warnings(model: Model) -> list[Issue]:
    """The domain's own warnings (``Domain.warnings``)."""
    return _own(model, domains()[model.domain].warnings)


def _own(model: Model, checks: Sequence[Check]) -> list[Issue]:
    """What ``checks`` find. One of an extension that raises stops the model, not Ithax."""
    own = model.domain in PRODUCT_DOMAINS
    issues: list[Issue] = []
    for check in checks:
        try:
            issues += check(model) if own else _issues_of(check(model))
        except KeyboardInterrupt:  # the user's
            raise
        except BaseException as error:  # sys.exit() in a check, a panic in a Rust one
            if own:
                raise
            issues.append(
                Issue(
                    "E104",
                    None,
                    "/domain",
                    f"A check of the domain '{model.domain}' failed: {in_words(error)}.",
                    "Update the package that brings the domain, and tell its author.",
                )
            )
    return issues


def _issues_of(found: object) -> list[Issue]:
    """What an extension's check gave, when it is a list of issues; else ``TypeError``."""
    if isinstance(found, list) and all(isinstance(issue, Issue) for issue in found):
        return found
    raise TypeError("it did not give a list of issues")


PASSES: tuple[Pass, ...] = (
    _row(identifier_issues, APPLIED),
    _row(setting_issues, APPLIED),
    _row(item_type_issues, _NO_BLOCKS + "; the item types of a server or a sink"),
    _row(item_expression_issues, _NO_BLOCKS + "; the expressions on an item"),
    _row(absenteeism_issues, _NO_BLOCKS + "; a pool's 'absenteeism' and its schedule"),
    _row(
        connection_issues,
        "spec 5 'Model file for the new domains': 'connections' is not allowed in "
        "'agent' and 'system_dynamics', E100 in the schema pass",
    ),
    _row(parameter_issues, APPLIED),
    _row(reference_issues, APPLIED),
    _row(domain_issues, APPLIED),
    _row(range_issues, APPLIED),
    Pass(
        "distribution_issues",
        lambda model, _data: distribution_issues(model),
        _NO_DISTRIBUTIONS,
        reads_distributions=True,
    ),
    Pass(
        "data_issues",
        data_issues,
        _NO_DISTRIBUTIONS + " ('empirical' 'data')",
        reads_data=True,
        reads_distributions=True,
    ),
    _row(experiment_issues, APPLIED),
    _row(metric_issues, APPLIED),
    _row(program_issues, _NO_PROGRAM),
    _row(bound_issues, _NO_PROGRAM),
    _row(decision_issues, _NO_PROGRAM),
    _row(coefficient_issues, _NO_PROGRAM),
    _row(unreachable_issues, _NO_BLOCKS + "; W200 walks connections"),
    _row(load_issues, _NO_BLOCKS + "; W201 reads servers and pools"),
    _row(locking_pool_issues, _NO_BLOCKS + "; W213 reads servers and pools"),
    _row(repair_issues, _NO_BLOCKS + "; the 'repair_first' of a failure"),
    _row(pool_issues, _NO_BLOCKS + "; the pools of a server"),
    _row(kept_unit_issues, _NO_BLOCKS + "; W213, W215 and W216 read servers and pools"),
    _row(run_length_issues, _NO_BLOCKS + "; W214 reads schedules and sources"),
    _row(clipping_issues, _NO_DISTRIBUTIONS + "; W202"),
    _row(failure_capacity_issues, _NO_BLOCKS + "; W203 reads failures"),
    _row(stop_issues, _NO_BLOCKS + "; W208 reads failures"),
    _row(shift_capacity_issues, _NO_BLOCKS + "; W206 reads schedules"),
    _row(
        empty_model_issues,
        "W204 is for a process model with no blocks (spec 1's W204 row; owner decision "
        "#188, option A)",
    ),
    _row(domain_warnings, APPLIED),
    _row(unused_parameter_issues, APPLIED),
    _row(silent_source_issues, _NO_BLOCKS + "; W500 reads sources"),
    _row(unknown_attribute_issues, _NO_BLOCKS + "; W501 reads item attributes"),
)
