"""W207: an ``agent`` experiment whose ``time_step`` is long for the model's rates (spec 5
"Agent-based models", Steps that are too long; #806).

The hazards are held for a whole step, so the answer depends on the step unless the rate at
which an agent leaves its state, times the step, is small. ``LeavingRates`` works those rates
out once for a model; a scenario then costs only the states whose rates it changes, so many
scenarios or experiments of a large model stay quick to check.
"""

from __future__ import annotations

from collections import ChainMap, Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction

from ithax.model.issues import Issue
from ithax.model.model import Component, Experiment, Model, ParameterValue, ParamRef
from ithax.model.steps import shorter_step, step_share, step_unit
from ithax.model.units import UNIT_SIZES, Dimension, Quantity
from ithax.model.validation._common import (
    _Case,
    _figures,
    _fits,
    _issue,
    _quote,
    _resolve,
    _words,
)

__all__ = ["LeavingRates", "LongStep", "agent_step_issues"]

#: The largest rate times step at which a step is taken as short. A product above it by less
#: than a thousandth, which four figures would show as 0.1, does not warn.
_LIMIT = Fraction(1, 10)
_WARNS_ABOVE = _LIMIT * Fraction(1001, 1000)
#: The transitions a message names, before "and N more".
_NAMED = 3
_AS_WRITTEN = _Case({}, "")

State = tuple[str, str]  # a population and one of its states


@dataclass
class _Leaving:
    """The transitions out of one state, their rates added up by the state they need contact
    with (``None`` for no contact): the literal ones, and how often each parameter is one."""

    names: list[tuple[str, str | None]] = field(default_factory=list)
    literal: dict[str | None, Fraction] = field(default_factory=dict)
    parameters: dict[str | None, Counter[str]] = field(default_factory=dict)

    def reach(self, values: Mapping[str, Fraction]) -> tuple[Fraction, str | None]:
        """The largest rate at which an agent can leave, and the contact it is reached with:
        the rates without a contact, and those of the one contact state that every other agent
        would be in, since the shares of a population's states add up to 1."""
        sums = dict(self.literal)
        for contact, counts in self.parameters.items():
            sums[contact] = sum(
                (values[name] * count for name, count in counts.items()),
                sums.get(contact, Fraction(0)),
            )
        always = sums.pop(None, Fraction(0))
        most = max(sums, key=lambda contact: sums[contact], default=None)
        return always + (sums[most] if most is not None else 0), most


@dataclass(frozen=True)
class LongStep:
    """A step that is long for the rates: ``reach`` is the largest rate out of ``state``, by
    ``transitions``, times the step."""

    population: str
    state: str
    transitions: tuple[str, ...]
    reach: Fraction
    where: str  # the scenario, as a message says it
    step: Fraction

    @property
    def share(self) -> int:
        """What to divide the step by, so that ``reach`` no longer warns."""
        return step_share(self.reach / _WARNS_ABOVE, most=None)

    @property
    def shorter(self) -> str:
        """The step to use, as a person types it: "0.05 d"."""
        unit = step_unit(self.step / self.share)
        return shorter_step(self.step / UNIT_SIZES[unit], self.share, unit)


class LeavingRates:
    """How fast an agent can leave each state of an ``agent`` model."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.states: dict[State, _Leaving] = {}
        self.users: dict[str, dict[State, None]] = {}  # the states each parameter bears on
        for item in model.components:
            self._add(model, item)
        self.values = {
            name: Fraction(_resolve(model, ParamRef(name), _AS_WRITTEN)) for name in self.users
        }
        written = [(key, *state.reach(self.values)) for key, state in self.states.items()]
        #: The states as the model is written, the fastest to leave first.
        self.ranked = sorted(written, key=lambda found: -found[1])

    def _add(self, model: Model, item: Component) -> None:
        """Adds a transition, unless it leaves an agent where it is or another check refuses
        its rate."""
        settings = item.settings
        rate = settings.get("rate")
        if (
            item.type != "transition"
            or settings.get("from") == settings.get("to")
            or not isinstance(rate, Quantity | ParamRef)
            or not _fits(model, rate, "quantity", Dimension.RATE)
        ):
            return
        key = (str(settings.get("population")), str(settings.get("from")))
        contact = settings.get("contact")
        other = contact if isinstance(contact, str) else None
        state = self.states.setdefault(key, _Leaving())
        state.names.append((item.id, other))
        if isinstance(rate, ParamRef):
            state.parameters.setdefault(other, Counter())[rate.parameter] += 1
            self.users.setdefault(rate.parameter, {})[key] = None
        else:
            state.literal[other] = state.literal.get(other, Fraction(0)) + Fraction(rate.magnitude)

    def _fastest(
        self, changed: Mapping[str, ParameterValue]
    ) -> tuple[State, Fraction, str | None] | None:
        """The state an agent can leave fastest with the values of a scenario."""
        used = [name for name in changed if name in self.users]
        touched = {key: None for name in used for key in self.users[name]}
        found = next((each for each in self.ranked if each[0] not in touched), None)
        if not used:
            return found
        case = _Case(changed, "")
        own = {name: Fraction(_resolve(self.model, ParamRef(name), case)) for name in used}
        values = ChainMap(own, self.values)
        for key in touched:
            each = (key, *self.states[key].reach(values))
            if found is None or each[1] > found[1]:
                found = each
        return found

    def long_step(self, experiment: Experiment) -> LongStep | None:
        """The largest rate times step over the scenarios ``experiment`` runs, when it is
        above the limit; ``None`` when none is."""
        step = experiment.grid.time_step if experiment.grid is not None else None
        if step is None or step <= 0:
            return None
        found: LongStep | None = None
        for scenario in experiment.scenarios:
            fastest = self._fastest(scenario.set)
            if fastest is None:
                return None  # no transition moves an agent
            key, rate, contact = fastest
            if rate * step > (found.reach if found else _WARNS_ABOVE):
                names = tuple(
                    name for name, other in self.states[key].names if other in (None, contact)
                )
                where = f" in scenario {_quote(scenario.id)}" if scenario.set else ""
                found = LongStep(*key, names, rate * step, where, step)
        return found


def agent_step_issues(model: Model) -> list[Issue]:
    """W207 for each experiment of an ``agent`` model whose step is long for its rates."""
    if model.domain != "agent":
        return []
    rates = LeavingRates(model)
    issues: list[Issue] = []
    for index, experiment in enumerate(model.experiments):
        found = rates.long_step(experiment)
        if found is None:
            continue
        more = len(found.transitions) - _NAMED
        names = (
            ", ".join(_quote(name) for name in found.transitions[:_NAMED]) + f" and {more:,} more"
            if more > 0
            else _words(found.transitions, last="and")
        )
        issues.append(
            _issue(
                "W207",
                ("experiments", index, "time_step"),
                f"The 'time_step' of experiment {_quote(experiment.id)} is long for the "
                f"model's rates{found.where}: the rate out of {_quote(found.state)} of "
                f"{_quote(found.population)} ({names}) times "
                f"the step can reach {_figures(found.reach)}, above 0.1. The counts can then be "
                "far from those at a short step, and the range over the replications does not "
                "show it.",
                f"Use a 'time_step' of {found.shorter} or shorter.",
            )
        )
    return issues
