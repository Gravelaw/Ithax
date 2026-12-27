"""The meaning pass's W214 (#823): a run that does not cover whole repeats of a model's shifts or
of its changing arrivals, so that some of their hours count more than others in its results.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from ithax.model.exact import to_float
from ithax.model.issues import Issue
from ithax.model.model import Component, Experiment, Model, ParamRef, SettingValue
from ithax.model.units import UNIT_SIZES, Dimension, Quantity
from ithax.model.validation._common import _Case, _exact, _issue, _quote, _scalar, _time_text

#: The list of what repeats and its level, by component type. A schedule's ``shifts`` and
#: ``period`` are its own settings; a source's are inside its ``arrival_rate``.
_LEVELS = {"schedule": ("shifts", "capacity"), "source": ("pieces", "rate")}
_DAY = Quantity(86_400.0, Dimension.TIME)
#: The longest time that a hint asks a run to cover so that two different repeats both fit.
_LONGEST = 366 * Fraction(UNIT_SIZES["d"])
_NONE = Fraction(0)

_Span = tuple[Fraction, Fraction]


@dataclass(frozen=True)
class _Repeat:
    """What a component repeats every ``period``: ``spans`` of (start, end, level) that lie in
    it, all in seconds."""

    words: str
    is_source: bool
    period: Fraction
    spans: tuple[tuple[Fraction, Fraction, Fraction], ...]

    def is_level(self) -> bool:
        """Whether the level is the same at every hour, so that no stretch differs: nothing
        within the period moves it."""
        moves: defaultdict[Fraction, Fraction] = defaultdict(Fraction)
        for start, end, level in self.spans:
            moves[start] += level
            moves[end] -= level
        return not any(move for at, move in moves.items() if 0 < at < self.period)


def run_length_issues(model: Model) -> list[Issue]:
    """W214 (#823) for each experiment whose observed time, its ``length`` less its ``warmup``,
    does not count every hour of a ``schedule`` or of an ``arrival_rate`` equally often
    (``_broken``). Checked with the parameters at their ``value`` and in each of its own
    scenarios; the first case that fails is named."""
    tables = [(each, _table(each)) for each in model.components]
    repeating = [(each, table) for each, table in tables if table is not None]
    if not repeating:
        return []
    moving = any(_has_parameter(table) for _, table in repeating)
    is_steady = any(each.type == "source" and table is None for each, table in tables)
    written = _repeats(model, repeating, _Case({}, ""))
    found: list[Issue] = []
    for index, experiment in enumerate(model.experiments):
        # Without a parameter in them, what repeats is the same in every scenario.
        for case in _cases(experiment, moving):
            repeats = _repeats(model, repeating, case) if case.values else written
            issue = _length_issue(index, experiment, repeats, is_steady, case)
            if issue is not None:
                found.append(issue)
                break
    return found


def _table(component: Component) -> Mapping[str, SettingValue] | None:
    """The settings that say what ``component`` repeats; ``None`` when it repeats nothing."""
    if component.type == "schedule":
        return component.settings
    table = component.settings.get("arrival_rate") if component.type == "source" else None
    return table if isinstance(table, Mapping) else None


def _has_parameter(value: object) -> bool:
    if isinstance(value, Mapping):
        return any(_has_parameter(each) for each in value.values())
    if isinstance(value, tuple):
        return any(_has_parameter(each) for each in value)
    return isinstance(value, ParamRef)


def _cases(experiment: Experiment, moving: bool) -> list[_Case]:
    options = experiment.scenarios if moving and not experiment.default_scenario_added else ()
    return [
        _Case({}, ""),
        *(_Case(each.set, f" in scenario {_quote(each.id)}") for each in options if each.set),
    ]


def _length_issue(
    index: int,
    experiment: Experiment,
    repeats: Sequence[_Repeat],
    is_steady: bool,
    case: _Case,
) -> Issue | None:
    start, end = _seconds(experiment.warmup.magnitude), _seconds(experiment.length.magnitude)
    if not 0 <= start < end:
        return None  # E123 or E198
    broken = _broken(repeats, is_steady, start, end)
    if broken is None:
        return None
    name, less = _quote(experiment.id), " after its 'warmup'" if start else ""
    return _issue(
        "W214",
        ("experiments", index, "length"),
        f"The 'length' of experiment {name} gives results over {_text(end - start)}"
        f"{less}{case.text}, but {broken.words} repeats every {_text(broken.period)}: "
        "some of its hours count more often than others.",
        _hint([each.period for each in repeats], broken.period, start, end),
    )


def _broken(
    repeats: Sequence[_Repeat], is_steady: bool, start: Fraction, end: Fraction
) -> _Repeat | None:
    """The first of ``repeats`` whose hours the time from ``start`` to ``end`` does not count
    equally often; ``None`` when it is whole periods of each, or when it leaves out or repeats
    only hours in which the whole model is closed (``_leaves_out_closed_hours``)."""
    uneven = [each for each in repeats if (end - start) % each.period and not each.is_level()]
    always_open = is_steady or any(
        each.is_source and each.is_level() and any(level for *_, level in each.spans)
        for each in repeats
    )
    if not uneven or (not always_open and _leaves_out_closed_hours(repeats, start, end)):
        return None
    return uneven[0]


def _leaves_out_closed_hours(repeats: Sequence[_Repeat], start: Fraction, end: Fraction) -> bool:
    """Whether each stretch of the day in which an item can arrive or a schedule has a unit at
    work is covered whole, and as often as the others: a run of just the opening hours, or one
    that ends at closing time. Only for repeats of one period."""
    period = repeats[0].period
    if any(each.period != period for each in repeats):
        return False
    opened: list[_Span] = []
    for low, high in sorted(
        (low, high) for each in repeats for low, high, level in each.spans if level > 0
    ):
        if opened and low <= opened[-1][1]:
            opened[-1] = (opened[-1][0], max(opened[-1][1], high))
        else:
            opened.append((low, high))

    def before(at: Fraction, low: Fraction, high: Fraction) -> Fraction:
        """How much of the stretch from ``low`` to ``high`` has passed by ``at``, all days
        together."""
        days, now = divmod(at, period)
        return days * (high - low) + min(max(now - low, _NONE), high - low)

    times = {
        (before(end, low, high) - before(start, low, high)) / (high - low) for low, high in opened
    }
    return len(times) == 1 and min(times) >= 1 and min(times).denominator == 1


def _hint(periods: Sequence[Fraction], broken: Fraction, start: Fraction, end: Fraction) -> str:
    """The shortest longer ``length`` that covers whole repeats of all ``periods``, or of the
    ``broken`` one alone when that would be over ``_LONGEST``."""
    together = Fraction(
        math.lcm(*(period.numerator for period in periods)),
        math.gcd(*(period.denominator for period in periods)),
    )
    fits_all = together <= _LONGEST or together == broken
    period = together if fits_all else broken
    whole = start + math.ceil((end - start) / period) * period
    if to_float(whole) is None:
        return "Give a 'length' that covers whole repeats of it."
    if fits_all:
        return (
            f"Set 'length' to {_text(whole)}, so that the results cover every hour of it "
            "equally often."
        )
    return (
        f"Set 'length' to {_text(whole)} to cover whole repeats of it; no length of up to a year "
        "does so for everything in the model that repeats."
    )


def _text(seconds: Fraction) -> str:
    """A time that a float can hold (``to_float``), as a message shows it."""
    held = to_float(seconds)
    return "a very long time" if held is None else _time_text(held)


def _seconds(magnitude: float | Fraction) -> Fraction:
    """A time to 12 figures, so that 24.001 h less 0.001 h is a day though neither is a whole
    number of seconds in a float."""
    held = to_float(magnitude)
    return _NONE if held is None else Fraction(f"{held:.12g}")


def _repeats(
    model: Model,
    repeating: Sequence[tuple[Component, Mapping[str, SettingValue]]],
    case: _Case,
) -> list[_Repeat]:
    found = (_repeat(model, component, table, case) for component, table in repeating)
    return [each for each in found if each is not None]


def _repeat(
    model: Model, component: Component, table: Mapping[str, SettingValue], case: _Case
) -> _Repeat | None:
    """What ``component`` repeats; ``None`` when a value cannot be read or a span does not lie in
    the period (an error says so)."""
    is_source = component.type == "source"
    entries, level = _LEVELS[component.type]
    period = _exact(model, _scalar(table.get("period", _DAY)), "quantity", case, Dimension.TIME)
    pieces = table[entries]
    assert isinstance(pieces, tuple)
    spans: list[tuple[Fraction, Fraction, Fraction]] = []
    for piece in pieces:
        assert isinstance(piece, Mapping)
        start, end = (
            _exact(model, _scalar(piece[key]), "quantity", case, Dimension.TIME)
            for key in ("start", "end")
        )
        height = (
            _exact(model, _scalar(piece[level]), "quantity", case, Dimension.RATE)
            if is_source
            else _exact(model, _scalar(piece[level]), "integer", case, None)
        )
        if period is None or start is None or end is None or height is None:
            return None
        if not 0 <= start < end <= period:
            return None
        if _seconds(start) < _seconds(end):
            spans.append((_seconds(start), _seconds(end), height))
    if period is None or period <= 0:
        return None
    name = _quote(component.id)
    words = f"the 'arrival_rate' of {name}" if is_source else f"schedule {name}"
    return _Repeat(words, is_source, _seconds(period), tuple(spans))
