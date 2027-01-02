"""What the loader's reading, building and entry points share: the load result, the
model's defaults and the type aliases.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

from ithax.model.issues import Issue, quoted
from ithax.model.model import (
    Filter,
    Model,
    Table,
)
from ithax.model.schema import (
    LINEAR_OPS,
    METRIC_OPS,
    PARAMETER_TYPES,
    SENSES,
    VARIABLE_TYPES,
)
from ithax.model.validation._common import _words

# A seed the file leaves out is drawn from 0 to SEED_LIMIT - 1 (spec 1 "Experiments": chosen
# at random and recorded in the manifest), so that it fits a signed 64-bit integer.
SEED_LIMIT = 2**63


# Spec 1 "Experiments" defaults.
_REPLICATIONS = 30


_CONFIDENCE = 0.95


_RECORD_INTERVALS = 200  # record_interval defaults to length / 200


_SEARCH_BUDGET = 50


_SEARCH_REPLICATIONS = 10


_DEFAULT_SCENARIO = "default"


# Spec 1 "Top-level keys": `run` defaults.
_DEFAULT_TARGET = "local"


_DEFAULT_FIDELITY = "standard"


# The words of the enumerated keys (spec 1 "Parameters", "Metric names"; spec 2
# "Mathematical optimization in the model file").
# The words spec 1 allows, shared with the published schema (#98).
_PARAMETER_TYPES = PARAMETER_TYPES


_SENSES = SENSES


_METRIC_OPS = METRIC_OPS


_LINEAR_OPS = LINEAR_OPS


_VARIABLE_TYPES = VARIABLE_TYPES


# How messages name the objective, the one owner of terms that has no 'for'.
OBJECTIVE = "the objective"


SeedSource = Callable[[], int]


_T = TypeVar("_T")


Segment = str | int


Segments = tuple[Segment, ...]


@dataclass(frozen=True)
class _Index:
    """What a term or a ``$table`` of an indexed model may name: the sets, the tables that
    loaded, the ids of every table written (one with issues is reported where it is
    declared, not at each use), and each variable's sets (``None`` when its ``over`` has
    issues, so nothing is checked against them)."""

    sets: Mapping[str, tuple[str, ...]]
    tables: Mapping[str, Table]
    table_names: frozenset[str]
    variables: dict[str, tuple[str, ...] | None]
    #: Each alias set and the set whose members it has (format 0.4; #258).
    aliases: Mapping[str, str] = field(default_factory=dict)
    #: The tables made for products of tables (#835), by the name they have.
    made: dict[str, Table] = field(default_factory=dict)
    #: The filters that loaded, and the ids of every one written (#1158).
    filters: Mapping[str, Filter] = field(default_factory=dict)
    filter_names: frozenset[str] = frozenset()

    def base(self, name: str) -> str:
        """The set ``name`` stands for: the set an alias names, or ``name`` itself."""
        return self.aliases.get(name, name)


@dataclass(frozen=True)
class LoadResult:
    """The outcome of loading: the model, or ``None`` when any issue is an error."""

    model: Model | None
    issues: tuple[Issue, ...]

    @property
    def errors(self) -> tuple[Issue, ...]:
        """The issues of severity ``error``."""
        return tuple(issue for issue in self.issues if issue.severity == "error")

    @property
    def warnings(self) -> tuple[Issue, ...]:
        """The issues of severity ``warning``."""
        return tuple(issue for issue in self.issues if issue.severity == "warning")


@dataclass(frozen=True)
class _Partial:
    """What a ``process`` document with build errors still builds (#92): the model of the
    entries that built, and for each list that dropped some (``components``,
    ``experiments``, ...) the index in the file of each entry kept."""

    model: Model
    kept: Mapping[str, tuple[int, ...]]


def _built(items: Sequence[_T | None]) -> tuple[tuple[_T, ...], tuple[int, ...]]:
    """The items built, and each one's index in the file; ``None`` stands for one with an
    issue."""
    return _present(items), tuple(index for index, item in enumerate(items) if item is not None)


def _present(items: Iterable[_T | None]) -> tuple[_T, ...]:
    """The items that were built; each ``None`` stands for one with an issue."""
    return tuple(item for item in items if item is not None)


def _show(value: object) -> str:
    """A JSON value as a message quotes it; never a long or unprintable one."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return quoted(value)
    if isinstance(value, int) and value.bit_length() > 64:
        return "a very large whole number"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, list):
        return "an array"
    return "an object"


def _missing_hint(noun: str, name: str, known: Collection[str], key: str) -> str:
    """The hint for a name that is not among ``known``, the ids of ``key``."""
    if not known:
        return f"The model has no {key}; add a {noun} {quoted(name)} to '{key}'."
    listed = sorted(known)
    if len(listed) > _LISTED_NAMES:
        return f"Correct the name to one of the {key}, or add a {noun} {quoted(name)} to '{key}'."
    return (
        f"Correct the name to one of the {key}, {_words(listed)}, or add {quoted(name)} to '{key}'."
    )


# A hint lists at most this many names.
_LISTED_NAMES = 12
