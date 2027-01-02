"""Part A of the meaning pass: identifiers (E110 to E112), settings that name
components (E121, E122, E124, E125) and connections (E130 to E132, E161).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.domain import domains
from ithax.model.hours import OPENING_HOURS, schedules
from ithax.model.issues import Issue
from ithax.model.model import (
    Component,
    Endpoint,
    IndexedProgram,
    Model,
)
from ithax.model.references import Reference, model_references
from ithax.model.validation._common import (
    _DEFAULT_REASON,
    _ONE_PER_TARGET,
    IDENTIFIER_PATTERN,
    RESERVED_COMPONENT_IDS,
    RESERVED_SCENARIO_ID,
    Segment,
    _first_by_id,
    _issue,
    _known_ids_hint,
    _quote,
    _text,
    _words,
)


@dataclass(frozen=True)
class _Entry:
    """One identifier in a list where ids must be unique."""

    identifier: str
    at: tuple[Segment, ...]
    component: str | None
    # How the message names the place, as in "The 'id' of component 2".
    label: str
    # How a later duplicate names this entry, as in "component 2".
    short: str


def identifier_issues(model: Model) -> list[Issue]:
    """E111 for an id that does not match ``IDENTIFIER_PATTERN``, E112 for a reserved id,
    and E110 for each later use of an id within one list.

    The lists (spec 1 "Identifiers"): components, parameters, experiments, the scenarios
    of one experiment, objectives, constraints, variables and the routes of one branch.
    Parameter ids are object keys, so a repeat is already E100 when the file is read.
    """
    issues: list[Issue] = []
    components = [
        _Entry(
            item.id,
            ("components", index, "id"),
            item.id,
            f"The 'id' of component {index + 1}",
            f"component {index + 1}",
        )
        for index, item in enumerate(model.components)
    ]
    issues += _identifier_list(components, "each component needs its own id")
    issues += _reserved(components, {**RESERVED_COMPONENT_IDS, **domains()[model.domain].reserved})
    for index, component in enumerate(model.components if model.domain == "process" else ()):
        issues += _route_issues(index, component)
        issues += _part_issues(index, component)
        issues += _attribute_name_issues(index, component)
    parameters = [
        _Entry(name, ("parameters", name), None, "The id of a parameter", f"parameter {name}")
        for name in model.parameters
    ]
    issues += _identifier_list(parameters, "each parameter needs its own id")
    issues += _identifier_list(
        _numbered(
            [item.id for item in model.experiments], ("experiments",), "experiment", "experiment"
        ),
        "each experiment needs its own id",
    )
    for index, experiment in enumerate(model.experiments):
        if experiment.default_scenario_added:
            continue
        where = f"of experiment {_quote(experiment.id)}"
        scenarios = [
            _Entry(
                item.id,
                ("experiments", index, "scenarios", number, "id"),
                None,
                f"The 'id' of scenario {number + 1} {where}",
                f"scenario {number + 1}",
            )
            for number, item in enumerate(experiment.scenarios)
        ]
        issues += _identifier_list(scenarios, f"each scenario {where} needs its own id")
        issues += _reserved(scenarios, {RESERVED_SCENARIO_ID: _DEFAULT_REASON})
    issues += _identifier_list(
        _numbered(
            [item.id for item in model.objectives], ("objectives",), "objective", "objective"
        ),
        "each objective needs its own id",
    )
    declared = model.declared
    constraints = (
        [item.id for item in declared.constraints]
        if declared is not None
        else [item.id for item in model.constraints]
    )
    issues += _identifier_list(
        _numbered(constraints, ("constraints",), "constraint", "constraint"),
        "each constraint needs its own id",
    )
    if declared is not None:
        # Declared ids, not the expanded names (`ship[north,city]`), which are no
        # identifiers (spec 2 "Indexed problems").
        issues += _identifier_list(
            _numbered(
                [item.id for item in declared.variables],
                ("variables",),
                "variable",
                "variable",
            ),
            "each variable needs its own id",
        )
        issues += _index_identifier_issues(declared)
    return issues


def _index_identifier_issues(declared: IndexedProgram) -> list[Issue]:
    """E111 for a set or table id or a set member that is not an identifier, and E110 for a
    member repeated in one set (spec 1 "Identifiers"; AKS-123). Set and table ids are
    object keys, so a repeat is already E100."""
    issues = _identifier_list(
        [
            _Entry(name, ("sets", name), None, "The id of a set", f"set {name}")
            for name in declared.sets
        ],
        "each set needs its own id",
    )
    issues += _identifier_list(
        [
            _Entry(name, ("tables", name), None, "The id of a table", f"table {name}")
            for name in declared.tables
        ],
        "each table needs its own id",
    )
    for name, members in declared.sets.items():
        if name in declared.aliases:  # its members are its set's, checked there
            continue
        issues += _identifier_list(
            [
                _Entry(
                    member,
                    ("sets", name, position),
                    None,
                    f"Member {position + 1} of the set {_quote(name)}",
                    f"member {position + 1}",
                )
                for position, member in enumerate(members)
            ],
            f"each member of the set {_quote(name)} must differ",
            hint="Remove the repeated member, or rename it.",
        )
    return issues


def _numbered(
    identifiers: Sequence[str], at: tuple[Segment, ...], noun: str, short: str
) -> list[_Entry]:
    return [
        _Entry(
            identifier,
            (*at, index, "id"),
            None,
            f"The 'id' of {noun} {index + 1}",
            f"{short} {index + 1}",
        )
        for index, identifier in enumerate(identifiers)
    ]


def _route_issues(index: int, component: Component) -> list[Issue]:
    """E111 and E110 for the routes of a branch: each route names an output port."""
    block = PROCESS_TYPES[component.type]
    if block.outputs_from is None:
        return []
    routes = component.settings[block.outputs_from]  # required, so present when built
    assert isinstance(routes, tuple)
    entries = [
        _Entry(
            route,
            ("components", index, "params", block.outputs_from, number),
            component.id,
            f"Route {number + 1} in the '{block.outputs_from}' of {_quote(component.id)}",
            f"route {number + 1}",
        )
        for number, route in enumerate(routes)
        if isinstance(route, str)
    ]
    return _identifier_list(
        entries,
        f"each route of {_quote(component.id)} names its own output port",
        hint="Remove the repeated route, or rename it.",
    )


def _part_issues(index: int, component: Component) -> list[Issue]:
    """For an assemble's ``parts`` (#354; judge decision on #359): E123 when it has no
    entry, E111 for a key that is not an identifier, and E123 for the key ``out``, the
    block's output port; each key names an input port."""
    block = PROCESS_TYPES[component.type]
    if block.inputs_from is None:
        return []
    parts = component.settings[block.inputs_from]  # required, so present when built
    assert isinstance(parts, Mapping)
    at = ("components", index, "params", block.inputs_from)
    if not parts:
        return [
            _issue(
                "E123",
                at,
                f"The '{block.inputs_from}' of {_quote(component.id)} is empty; it needs at "
                "least one part.",
                'Add a part: its input port\'s name and how many it takes, as in {"wheel": 2}.',
                component.id,
            )
        ]
    entries = [
        _Entry(name, (*at, name), component.id, f"A part of {_quote(component.id)}", "")
        for name in parts
        if name not in block.outputs
    ]
    issues = _identifier_list(entries, "")
    issues += [
        _issue(
            "E123",
            (*at, name),
            f"A part of {_quote(component.id)} is named {_quote(name)}, the name of its output "
            "port.",
            "Name the part after what it is, as in 'wheel'.",
            component.id,
        )
        for name in parts
        if name in block.outputs
    ]
    return issues


def _attribute_name_issues(index: int, component: Component) -> list[Issue]:
    """E111 for a source's attribute name that is not an identifier (#358)."""
    attributes = component.settings.get("attributes") if component.type == "source" else None
    if not isinstance(attributes, Mapping):
        return []
    at = ("components", index, "params", "attributes")
    return names_not_identifiers(
        component.id, f"An attribute of {_quote(component.id)}", attributes, at
    )


def names_not_identifiers(
    component: str, label: str, names: Iterable[str], at: tuple[Segment, ...]
) -> list[Issue]:
    """E111 for each key of an object of a component's that is not an identifier."""
    return _identifier_list([_Entry(name, (*at, name), component, label, "") for name in names], "")


def _identifier_list(
    entries: Sequence[_Entry], rule: str, *, hint: str = "Rename one of them."
) -> list[Issue]:
    issues: list[Issue] = []
    first: dict[str, _Entry] = {}
    for entry in entries:
        if IDENTIFIER_PATTERN.fullmatch(entry.identifier) is None:
            issues.append(
                _issue(
                    "E111",
                    entry.at,
                    f"{entry.label} is {_quote(entry.identifier)}, which is not a valid "
                    "identifier: an identifier starts with a lower-case letter from a to z "
                    "and holds only lower-case letters, digits and underscores, 64 "
                    "characters at most.",
                    "Use lower-case letters, digits and '_', starting with a letter, as in "
                    "'till_2'.",
                    entry.component,
                )
            )
        earlier = first.setdefault(entry.identifier, entry)
        if earlier is not entry:
            issues.append(
                _issue(
                    "E110",
                    entry.at,
                    f"{entry.label} is {_quote(entry.identifier)}, which {earlier.short} "
                    f"already uses; {rule}.",
                    hint,
                    entry.component,
                )
            )
    return issues


def _reserved(entries: Sequence[_Entry], reserved: dict[str, str]) -> list[Issue]:
    return [
        _issue(
            "E112",
            entry.at,
            f"{entry.label} is {_quote(entry.identifier)}, which is reserved: "
            f"{reserved[entry.identifier]}.",
            "Choose another id.",
            entry.component,
        )
        for entry in entries
        if entry.identifier in reserved
    ]


def absenteeism_issues(model: Model) -> list[Issue]:
    """E123 for the ``shift`` of a pool's ``absenteeism`` when a schedule targets the pool:
    its shifts are then the schedule's, and the length would be read by nothing (#782)."""
    of_pools = {each.settings.get("target"): each for each in schedules(model.components)}
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        absence = component.settings.get("absenteeism")
        if not isinstance(absence, Mapping) or "shift" not in absence:
            continue
        found = of_pools.get(component.id)
        if found is None:
            continue
        schedule = f"{found.type.replace('_', ' ')} {_quote(found.id)}"
        issues.append(
            _issue(
                "E123",
                ("components", index, "params", "absenteeism", "shift"),
                f"{_quote(component.id)} has a 'shift' in its 'absenteeism' and is the target "
                f"of the {schedule}, whose shifts are the pool's shifts.",
                f"Remove 'shift', or remove the {schedule}.",
                component.id,
            )
        )
    return issues


def setting_issues(model: Model) -> list[Issue]:
    """Settings that name other components or other settings' entries.

    - E124: a setting that names a component (``pool`` of a server, ``target`` of a
      schedule or failure, the ``targets`` of opening hours) names an unknown id, or a
      component of a type the setting does not take (spec 2 "Block reference").
    - E125: a block is the target of more than one ``schedule`` or ``opening_hours``, or a
      server of more than one ``failure`` (spec 2 "Targets"); reported at each later one.
    - E123: ``opening_hours`` name a source with an ``arrival_rate`` (#823).
    - E121 for a ``weights`` key that is not one of the branch's ``routes``, and E122 for
      a route without a weight (spec 2: ``weights`` is an object keyed by route).
    """
    issues: list[Issue] = []
    by_id = _first_by_id(model.components)
    domain = domains()[model.domain]
    # (kind of the naming block, target id) -> the first place naming it.
    targeted: dict[tuple[str, str], tuple[Reference, Component]] = {}
    # The components each setting names, read by the one reference walker (#485).
    named: dict[tuple[Segment, ...], list[Reference]] = {}
    for ref in model_references(model):
        if ref.kind == "component" and ref.how in ("text", "item", "key"):
            named.setdefault(ref.path[:4], []).append(ref)
    for index, component in enumerate(model.components):
        block = domain.component_types[component.type]
        for spec in block.settings:
            at = ("components", index, "params", spec.name)
            for ref in named.get(at, ()):
                name = ref.target
                wrong = _name_issue(ref, spec.name, component, by_id.get(name))
                if wrong is not None:
                    issues.append(wrong)
                    continue
                issues += _target_issues(ref, spec.name, component, by_id[name], targeted)
            if spec.keyed_by is not None:
                issues += _keyed_issues(index, component, spec.name, spec.keyed_by)
    return issues


def _target_issues(
    ref: Reference,
    setting: str,
    component: Component,
    target: Component,
    targeted: dict[tuple[str, str], tuple[Reference, Component]],
) -> list[Issue]:
    """E125 for a target that an earlier setting has (``targeted``, by the kind of block that
    names it), and E123 for opening hours on a source with an ``arrival_rate``."""
    kind, name, rule = _ONE_PER_TARGET.get(component.type, ("", "", ""))
    if setting != name:
        return []
    is_list = component.type == OPENING_HOURS
    says = "One of the 'targets'" if is_list else "The 'target'"
    if is_list and "arrival_rate" in target.settings:
        return [
            _issue(
                "E123",
                ref.path,
                f"{says} of {_quote(component.id)} is {_quote(target.id)}, whose 'arrival_rate' "
                "says already at which hours items arrive.",
                f"Take {_quote(target.id)} out of the 'targets', or give it an 'interarrival' in "
                "place of its 'arrival_rate'.",
                component.id,
            )
        ]
    earlier, by = targeted.setdefault((kind, target.id), (ref, component))
    if earlier is ref:
        return []
    if by is component:
        message = f"The 'targets' of {_quote(component.id)} name {_quote(target.id)} twice."
        hint = "Remove one of them."
    else:
        message = (
            f"{says} of {_quote(component.id)} is {_quote(target.id)}, which the "
            f"{by.type.replace('_', ' ')} {_quote(by.id)} already targets; {rule}."
        )
        hint = f"Combine them into {_quote(by.id)}, or remove {_quote(component.id)}."
        if is_list:
            hint = f"Take {_quote(target.id)} out of the 'targets' of one of the two."
    return [_issue("E125", ref.path, message, hint, component.id)]


def _name_issue(
    ref: Reference, setting: str, component: Component, target: Component | None
) -> Issue | None:
    """E124 when the component that a setting names is not there, or is of a type it does not
    take."""
    kinds = _words([f"a {kind}" for kind in ref.allowed], quote=False)
    names = f"The '{setting}' setting of {_quote(component.id)} names {_quote(ref.target)}"
    if target is None:
        message = f"{names}, but no component has that id."
        hint = f"Name {kinds} that is in the model, or add one called {_quote(ref.target)}."
    elif target.type not in ref.allowed:
        message = f"{names}, which is {_a(target.type)}; it must name {kinds}."
        hint = f"Name {kinds} instead of {_quote(ref.target)}."
    else:
        return None
    return _issue("E124", ref.path, message, hint, component.id)


def _keyed_issues(index: int, component: Component, setting: str, keyed_by: str) -> list[Issue]:
    """E121 for a key of ``setting`` that is not an entry of ``keyed_by``; E122 for an
    entry with no key. Nothing when ``setting`` is absent (the loader reports it missing
    where it is required)."""
    values = component.settings.get(setting)
    entries = component.settings.get(keyed_by)
    if not isinstance(values, Mapping) or not isinstance(entries, tuple):
        return []
    names = dict.fromkeys(entry for entry in entries if isinstance(entry, str))
    known = _words(list(names)) if names else ""  # once: it can be as long as the file
    at = ("components", index, "params", setting)
    issues = [
        _issue(
            "E121",
            (*at, key),
            f"The '{setting}' of {_quote(component.id)} has a key {_quote(key)}, which is "
            f"not one of its '{keyed_by}' ({known})."
            if names
            else f"The '{setting}' of {_quote(component.id)} has a key {_quote(key)}, but "
            f"its '{keyed_by}' is empty.",
            f"Remove {_quote(key)} from '{setting}', or add it to '{keyed_by}'.",
            component.id,
        )
        for key in values
        if key not in names
    ]
    issues += [
        _issue(
            "E122",
            (*at, name),
            f"The '{setting}' of {_quote(component.id)} has no entry for {_quote(name)}, "
            f"which is one of its '{keyed_by}'.",
            f"Add {_quote(name)} to '{setting}'.",
            component.id,
        )
        for name in names
        # The last route takes what no condition before it takes (#1168).
        if name not in values and not (setting == "conditions" and name == entries[-1])
    ]
    return issues


def connection_issues(model: Model) -> list[Issue]:
    """Spec 1 "Components and ports": every output port connects to exactly one input port;
    an input port accepts any number of connections.

    - E130: a connection end names an unknown component, a ``from`` end names a port that
      is not an output port of its component, or a ``to`` end one that is not an input
      port.
    - E161: the ``from`` end names a branch and a port that is not in its ``routes``
      (instead of E130).
    - E132: an output port named by the ``from`` end of an earlier connection; reported
      at each later connection.
    - E131: an output port that no connection names, at the component (spec 1's example
      path ``/components/1``), or at the route's entry in ``routes`` for a branch.

    A connection whose ``from`` end is valid connects that output port, whatever its
    ``to`` end says, so a wrong ``to`` end gives one issue (a wrong ``from`` end also leaves
    the port it meant unconnected, E131).
    """
    issues: list[Issue] = []
    by_id = _first_by_id(model.components)
    ends = _Ends(by_id)
    connected: dict[tuple[str, str], int] = {}
    for index, connection in enumerate(model.connections):
        origin = connection.origin
        if _end_issue(issues, index, "from", origin, ends):
            key = (origin.component, origin.port)
            first = connected.setdefault(key, index)
            if first != index:
                issues.append(
                    _issue(
                        "E132",
                        ("connections", index, "from"),
                        f"The 'from' end of connection {index + 1} is "
                        f"{_quote(_text(origin))}, which connection {first + 1} already "
                        "connects; an output port connects to exactly one input port.",
                        "Remove one of the two connections; to send items several ways, "
                        "put a branch after the port.",
                    )
                )
        _end_issue(issues, index, "to", connection.destination, ends)
    for index, component in enumerate(model.components):
        if by_id[component.id] is not component:
            continue  # a repeated id (E110): its ports are the first component's
        block = PROCESS_TYPES[component.type]
        first_at: dict[str, int] = {}
        for number, port in enumerate(component.output_ports):
            first_at.setdefault(port, number)
        for port, number in first_at.items():
            if (component.id, port) in connected:
                continue
            if block.outputs_from is None:
                issues.append(
                    _issue(
                        "E131",
                        ("components", index),
                        f"The {_quote(port)} port of {_quote(component.id)} is not connected "
                        "to anything.",
                        "Connect it to another block or to a sink.",
                        component.id,
                    )
                )
            else:
                issues.append(
                    _issue(
                        "E131",
                        ("components", index, "params", block.outputs_from, number),
                        f"The route {_quote(port)} of {_quote(component.id)} is not "
                        f"connected to anything; each entry of '{block.outputs_from}' is an "
                        "output port.",
                        f"Connect {_quote(_text(Endpoint(component.id, port)))} to another "
                        f"block, or remove {_quote(port)} from '{block.outputs_from}'.",
                        component.id,
                    )
                )
    return issues


class _Ends:
    """The components the connections' ends name, and what a wrong end's hint lists, made
    once: each can be as long as the file, and so can the list of wrong ends (#717)."""

    def __init__(self, by_id: dict[str, Component]) -> None:
        self.by_id = by_id
        self._ports: dict[tuple[str, str], str] = {}

    @cached_property
    def known_ids(self) -> str:
        return _known_ids_hint(list(self.by_id))

    def ports(self, component: Component, key: str) -> str:
        """The ports a connection's ``key`` end may name at ``component``, in words."""
        at = (component.id, key)
        if at not in self._ports:
            ports = component.output_ports if key == "from" else component.input_ports
            self._ports[at] = _words(list(ports))
        return self._ports[at]


def _end_issue(
    issues: list[Issue],
    index: int,
    key: str,
    end: Endpoint,
    ends: _Ends,
) -> bool:
    """Append the issue of one connection end, if any; true when the end is valid."""
    at = ("connections", index, key)
    opening = f"The '{key}' end of connection {index + 1} is {_quote(_text(end))}"
    component = ends.by_id.get(end.component)
    if component is None:
        issues.append(
            _issue(
                "E130",
                at,
                f"{opening}, but no component has the id {_quote(end.component)}.",
                ends.known_ids,
            )
        )
        return False
    block = PROCESS_TYPES[component.type]
    if key == "from":
        ports, direction, valid = component.output_ports, "output", component.has_output(end.port)
    else:
        ports, direction, valid = component.input_ports, "input", component.has_input(end.port)
    if valid:
        return True
    if key == "from" and block.outputs_from is not None:
        issues.append(
            _issue(
                "E161",
                at,
                f"{opening}, but {_quote(end.port)} is not one of the "
                f"'{block.outputs_from}' of {_quote(component.id)}.",
                f"Use one of its routes ({ends.ports(component, key)}), or add {_quote(end.port)} "
                f"to its '{block.outputs_from}'."
                if ports
                else f"Add {_quote(end.port)} to the '{block.outputs_from}' of "
                f"{_quote(component.id)}.",
            )
        )
        return False
    issues.append(
        _issue(
            "E130",
            at,
            f"{opening}, but {_quote(component.id)} (a {component.type}) has no {direction} "
            f"port {_quote(end.port)}.",
            f"Use {ends.ports(component, key)}, the {direction} "
            f"port{'s' if len(ports) > 1 else ''} of a {component.type}."
            if ports
            else f"A {component.type} has no {direction} port; connect another block.",
        )
    )
    return False


def _a(noun: str) -> str:
    """``noun`` with its indefinite article: "a stock", "an auxiliary"."""
    return f"{'an' if noun[:1] in 'aeiou' else 'a'} {noun}"
