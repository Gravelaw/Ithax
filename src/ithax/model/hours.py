"""An ``opening_hours`` block as what it does to each block it names (spec 2 "Opening hours";
#823): a schedule of all the units of a server or pool, and hours in which a source creates.
Validation and the findings read it through these, so that both know one rule for a schedule.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import replace

from ithax.model.model import Component

OPENING_HOURS = "opening_hours"


def opened(component: Component) -> tuple[str, ...]:
    """The ids that an ``opening_hours`` block names, each once; none for any other block."""
    targets = component.settings.get("targets") if component.type == OPENING_HOURS else None
    names = targets if isinstance(targets, tuple) else ()
    return tuple(dict.fromkeys(name for name in names if isinstance(name, str)))


def as_schedule(hours: Component, target: str) -> Component:
    """What ``hours`` does to ``target``, in a schedule's settings. Its shifts have no
    ``capacity``: each is of all the units there are."""
    kept = {name: hours.settings[name] for name in ("period",) if name in hours.settings}
    return replace(hours, settings={"target": target, "shifts": hours.settings["hours"], **kept})


def schedules(components: Sequence[Component]) -> Iterator[Component]:
    """Every ``schedule``, and each ``opening_hours`` block once for each block it names, as the
    schedule it is there; in file order."""
    known = {component.id for component in components}
    for component in components:
        if component.type == "schedule":
            yield component
        for name in opened(component):
            if name in known:
                yield as_schedule(component, name)
