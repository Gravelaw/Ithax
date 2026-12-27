"""The meaning pass's W214 (#823): a run that does not cover whole repeats of a model's shifts or
of its changing arrivals, so that some of their hours count more than others in its results.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from ithax.model.issues import Issue
from ithax.model.model import Component, Experiment, Model
from ithax.model.units import Dimension, Quantity
from ithax.model.validation._common import _Case, _exact, _issue, _quote, _scalar, _time_text

#: The setting that repeats, the list in it, and its level, by component type. A schedule's
#: ``shifts`` and ``period`` are its own settings; a source's are inside its ``arrival_rate``.
_LEVELS = {"schedule": ("shifts", "capacity"), "source": ("pieces", "rate")}
_DAY = Quantity(86_400.0, Dimension.TIME)
#: The longest time that a hint asks a run to cover so that two different repeats both fit.
_LONGEST = Fraction(366 * 86_400)


@dataclass(frozen=True)
class _Repeat:
    """What a component repeats every ``period``: ``spans`` of (start, end, level) that lie in
    it, all in seconds."""

    words: str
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

    def fits(self, start: Fraction, end: Fraction) -> bool:
        """Whether the time from ``start`` to ``end`` treats every hour alike: whole periods, or
        each span with a level above 0 as often as the others, and whole each time (a run of just
        the one shift, or that ends as the last day's shift does)."""
        if (end - start) % self.period == 0:
            return True
        times = {
            (self._before(end, low, high) - self._before(start, low, high)) / (high - low)
            for low, high, level in self.spans
            if level > 0
        }
        return len(times) == 1 and min(times) >= 1 and min(times).denominator == 1

    def _before(self, at: Fraction, low: Fraction, high: Fraction) -> Fraction:
        """How much of the span from ``low`` to ``high`` has passed by ``at``, all days together."""
        days, now = divmod(at, self.period)
        return days * (high - low) + min(max(now - low, Fraction(0)), high - low)


def run_length_issues(model: Model) -> list[Issue]:
    """W214 (#823) for each experiment whose observed time, its ``length`` less its ``warmup``, is
    not whole repeats of every ``schedule`` and every ``arrival_rate`` (``_Repeat.fits``). Checked
    with the parameters at their ``value`` and in each of its own scenarios; the first case that
    fails is named."""
    repeating = [
        component
        for component in model.components
        if component.type == "schedule"
        or (component.type == "source" and "arrival_rate" in component.settings)
    ]
    found: list[Issue] = []
    for index, experiment in enumerate(model.experiments) if repeating else ():
        for case in _cases(experiment):
            issue = _length_issue(model, index, experiment, repeating, case)
            if issue is not None:
                found.append(issue)
                break
    return found


def _cases(experiment: Experiment) -> list[_Case]:
    options = () if experiment.default_scenario_added else experiment.scenarios
    return [
        _Case({}, ""),
        *(_Case(each.set, f" in scenario {_quote(each.id)}") for each in options if each.set),
    ]


def _length_issue(
    model: Model, index: int, experiment: Experiment, repeating: Sequence[Component], case: _Case
) -> Issue | None:
    start, end = Fraction(experiment.warmup.magnitude), Fraction(experiment.length.magnitude)
    if not 0 <= start < end:
        return None  # E123 or E198
    repeats = [found for each in repeating if (found := _repeat(model, each, case)) is not None]
    broken = next((each for each in repeats if not each.fits(start, end)), None)
    if broken is None:
        return None
    together = _together([each.period for each in repeats])
    period = together if together <= _LONGEST else broken.period
    whole = start + math.ceil((end - start) / period) * period
    name, less = _quote(experiment.id), " after its 'warmup'" if start else ""
    return _issue(
        "W214",
        ("experiments", index, "length"),
        f"The 'length' of experiment {name} gives results over {_time_text(float(end - start))}"
        f"{less}{case.text}, but {broken.words} repeats every {_time_text(float(broken.period))}: "
        "some of its hours count more often than others.",
        f"Set 'length' to {_time_text(float(whole))}, so that the results cover every hour of it "
        "equally often.",
    )


def _together(periods: Sequence[Fraction]) -> Fraction:
    """The shortest time that is whole repeats of every one of ``periods``."""
    return Fraction(
        math.lcm(*(period.numerator for period in periods)),
        math.gcd(*(period.denominator for period in periods)),
    )


def _repeat(model: Model, component: Component, case: _Case) -> _Repeat | None:
    """What ``component`` repeats; ``None`` when it stays level, or when a value cannot be read or
    a span does not lie in the period (an error says so)."""
    is_source = component.type == "source"
    table = component.settings["arrival_rate"] if is_source else component.settings
    assert isinstance(table, Mapping)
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
        spans.append((start, end, height))
    if period is None or period <= 0:
        return None
    name = _quote(component.id)
    words = f"the 'arrival_rate' of {name}" if is_source else f"schedule {name}"
    found = _Repeat(words, period, tuple(spans))
    return None if found.is_level() else found
