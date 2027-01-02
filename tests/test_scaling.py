"""A document is read with work that grows as its size does (#566; ``docs/agents/rules.md``
"Time and memory"). Each kind of the never-raises harness (``properties.documents.KINDS``) is
read at n, 2n and 4n, and so is a list of edits. The part of the work that grows with the
square of n is bounded by itself, at most ``MOST_A_PAIR`` turns for each pair of items, so the
work each item takes alone, however large, cannot hide it (review of PR #691).

Work is counted, not timed: each turn of a loop, call and resumed generator, through
``sys.monitoring``. A count is the same on every machine and run. The texts of a JSON document
are read as ``_Text``, whose comparisons and hashes are calls too, so a list of its texts
searched for each item, or a set made of one, is counted. Other work inside one call to C, such
as ``x in a_list`` for texts the reader made itself or a set copied from a set, is not: a
reviewer still looks for those.
"""

import copy
import functools
import gc
import itertools
import json
import sys
from collections.abc import Callable
from typing import Any

import pytest

from ithax.model import indexed
from ithax.model.edits import EDIT_KINDS, apply_edits
from ithax.model.model import Model
from ithax.model.validation import system_dynamics
from ithax.templates.package import installed_types
from properties import hostile_files
from properties.documents import (
    AGENT,
    INDEXED,
    KINDS,
    PID,
    ROUTING,
    SYSTEM_DYNAMICS,
    as_json,
    finished_run,
)

#: The most turns for each pair of items. Work once for each pair, such as one set made for each
#: item, is 1; what is linear gives 0.02 or less.
MOST_A_PAIR = 0.1
_TOOL = 4  # an id the debuggers, coverage and profilers do not take

Grown = Callable[[int], bytes]


def work(read: Callable[[], object]) -> int:
    """The loop turns, calls and resumed generators of ``read()``."""
    turns = 0

    def counted(*_: object) -> None:
        nonlocal turns
        turns += 1

    monitoring = sys.monitoring
    events = monitoring.events
    kinds = (events.JUMP, events.CALL, events.PY_START, events.PY_RESUME)
    gc.collect()
    gc.disable()  # its callbacks and finalizers would be counted where they happen to run
    monitoring.use_tool_id(_TOOL, "ithax-scaling")
    try:
        for kind in kinds:
            monitoring.register_callback(_TOOL, kind, counted)
        monitoring.set_events(_TOOL, sum(kinds))
        read()
    finally:
        monitoring.set_events(_TOOL, 0)
        for kind in kinds:
            monitoring.register_callback(_TOOL, kind, None)
        monitoring.free_tool_id(_TOOL)
        gc.enable()
    return turns


def square_part(read: Callable[[Any], object], inputs: Callable[[int], Any], count: int) -> float:
    """The turns ``read`` takes for each pair of items: with the work at n items a·n² + b·n + c,
    the a, from the work at n, 2n and 4n (``b`` and ``c`` cancel)."""
    given = [inputs(times * count) for times in (1, 2, 4)]
    read(given[0])  # what is made once (caches, imports) is made here
    once, twice, four = (work(functools.partial(read, one)) for one in given)
    return (four - 3 * twice + 2 * once) / (6 * count**2)


class _Text(str):
    """A text whose comparisons and hashes are calls ``work`` sees; in a ``str``, C's own."""

    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        return str.__eq__(self, other)

    def __hash__(self) -> int:
        return str.__hash__(self)


def _counted(value: Any) -> Any:
    if isinstance(value, list):
        return [_counted(item) for item in value]
    return _Text(value) if type(value) is str else value


@pytest.fixture
def counted_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Has every reader get a JSON document's keys and texts as ``_Text``."""
    loads = json.loads

    def counted_loads(text: str, **options: Any) -> Any:
        made = options.pop("object_pairs_hook", dict)

        def make(pairs: list[tuple[str, Any]]) -> Any:
            return made([(_Text(key), _counted(value)) for key, value in pairs])

        return loads(text, object_pairs_hook=make, **options)

    monkeypatch.setattr(json, "loads", counted_loads)


def _valid(kind: str, at: int = 0) -> Any:
    return json.loads(KINDS[kind].valid()[at])


def _numbered(item: dict[str, Any], count: int, letter: str = "x") -> list[dict[str, Any]]:
    return [{**copy.deepcopy(item), "id": f"{letter}{n}"} for n in range(count)]


# --- models ------------------------------------------------------------------------------


def _servers(count: int) -> bytes:
    model = _valid("model text")
    source, server, sink = model["components"]
    servers = [server, *_numbered(server, count)]
    model["components"] = [source, *servers, sink]
    ids = [item["id"] for item in model["components"]]
    model["connections"] = [
        {"from": f"{a}.out", "to": f"{b}.in"} for a, b in itertools.pairwise(ids)
    ]
    return as_json(model)


def _parameters(count: int) -> bytes:
    model = _valid("model text")
    model["parameters"] |= {f"p{n}": {"type": "number", "value": 1.0} for n in range(count)}
    return as_json(model)


def _experiments(count: int) -> bytes:
    model = _valid("model text")
    model["experiments"] = _numbered(model["experiments"][0], count)
    return as_json(model)


def _scenarios(count: int) -> bytes:
    model = _valid("model text")
    scenarios = _numbered({"set": {"tills": 2}}, count)
    model["experiments"][0]["scenarios"] = scenarios
    return as_json(model)


def _branch(count: int, connected: bool, weights: str = "r") -> bytes:
    model = _valid("model text")
    routes = [f"r{n}" for n in range(count)]
    branch = {
        "rule": "probability",
        "routes": routes,
        "weights": {f"{weights}{n}": 1.0 for n in range(count)},
    }
    model["components"].append({"id": "fork", "type": "branch", "params": branch})
    if connected:
        model["connections"] += [{"from": f"fork.{route}", "to": "exit.in"} for route in routes]
    return as_json(model)


def _wrong_ports(count: int) -> bytes:
    """Connections from a route the branch has not, and to a block the model has not."""
    model = json.loads(_branch(count, True))
    model["connections"] += [{"from": f"fork.w{n}", "to": f"no{n}.in"} for n in range(count)]
    return as_json(model)


def _wrong_parts(count: int) -> bytes:
    model = {**_valid("model text"), "format_version": "0.12"}
    parts = {f"p{n}": 1 for n in range(count)}
    model["components"].append({"id": "join", "type": "assemble", "params": {"parts": parts}})
    model["connections"] += [{"from": f"no{n}.out", "to": f"join.w{n}"} for n in range(count)]
    return as_json(model)


def _components(kind: str, params: dict[str, Any]) -> Grown:
    """Many of one type, each with a value out of its range."""

    def grown(count: int) -> bytes:
        model = {**_valid("model text"), "format_version": "0.17"}
        model["components"] += _numbered({"type": kind, "params": params}, count, "c")
        return as_json(model)

    return grown


def _one_crew(count: int) -> bytes:
    """As many servers with one pool as blocks in the line that they all feed (#810)."""
    model = _valid("model text")
    crew = {"id": "crew", "type": "resource_pool", "params": {"capacity": 1}}
    service = {"dist": "constant", "value": "1 min"}
    model["components"] += [
        crew,
        *(
            {
                "id": f"s{n}",
                "type": "server",
                "params": {"capacity": 1, "service": service, "pool": "crew"},
            }
            for n in range(count)
        ),
        *({"id": f"q{n}", "type": "queue", "params": {"capacity": 1}} for n in range(count)),
    ]
    model["connections"] += [
        *({"from": f"s{n}.out", "to": "q0.in"} for n in range(count)),
        *({"from": f"q{n}.out", "to": f"q{n + 1}.in"} for n in range(count - 1)),
        {"from": f"q{count - 1}.out", "to": "exit.in"},
    ]
    return as_json(model)


def _open_hours(count: int) -> bytes:
    """One ``opening_hours`` block with as many openings as blocks that it opens (#823)."""
    model = _valid("model text")
    service = {"dist": "exponential", "mean": "1 min"}
    server = {"type": "server", "params": {"capacity": 1, "service": service}}
    feeder = {"type": "source", "params": {"interarrival": {**service, "mean": "9 min"}}}
    hours = [{"start": f"{2 * n} h", "end": f"{2 * n + 1} h"} for n in range(count)]
    targets = [f"{letter}{n}" for n in range(count) for letter in "sa"]
    params = {"targets": targets, "period": f"{2 * count} h", "hours": hours}
    model["format_version"] = "0.23"
    model["components"] += [
        *({"id": f"s{n}", **server} for n in range(count)),
        *({"id": f"a{n}", **feeder} for n in range(count)),
        {"id": "day", "type": "opening_hours", "params": params},
    ]
    model["connections"] += [
        *({"from": f"a{n}.out", "to": f"s{n}.in"} for n in range(count)),
        *({"from": f"s{n}.out", "to": "exit.in"} for n in range(count)),
    ]
    return as_json(model)


_SHIFT = {"start": "0 h", "end": "8 h", "capacity": -1}
_PIECE = {"start": "0 h", "end": "8 h", "rate": "-1 1/h"}
_schedules = _components("schedule", {"target": "till", "period": "24 h", "shifts": [_SHIFT]})
_sources = _components("source", {"arrival_rate": {"period": "24 h", "pieces": [_PIECE]}})
_stores = _components(
    "store",
    {
        "initial": -1,
        "reorder_point": 5,
        "order_up_to": 3,
        "lead_time": {"dist": "constant", "value": "1 d"},
    },
)


def _program(count: int) -> bytes:
    """As many constraints as variables, each naming one."""
    model = _valid("model text", 1)
    model["variables"] += _numbered(model["variables"][0], count)
    constraints = _numbered(model["constraints"][0], count, "k")
    for n, constraint in enumerate(constraints):
        constraint["linear"] = {f"x{n}": 1.0}
    model["constraints"] += constraints
    return as_json(model)


def _wide_constraint(count: int) -> bytes:
    model = _valid("model text", 1)
    model["variables"] += _numbered(model["variables"][0], count)
    model["constraints"][0]["linear"] |= {f"x{n}": 1.0 for n in range(count)}
    return as_json(model)


def _chain(count: int) -> bytes:
    model = _valid("model text", 2)
    link = model["links"][0]
    model["models"] = _numbered(model["models"][0], count)
    model["links"] = [
        {
            **link,
            "from": {**link["from"], "model": f"x{n}"},
            "to": {**link["to"], "model": f"x{n + 1}"},
        }
        for n in range(count - 1)
    ]
    return as_json(model)


def _auxiliaries(count: int) -> bytes:
    """Each names the one before, a stock and a parameter; as many scenarios set it. The
    set of names built for each took 58.9 s at 32,000."""
    model = copy.deepcopy(SYSTEM_DYNAMICS)
    model["components"] += [
        {
            "id": f"a{n}",
            "type": "auxiliary",
            "params": {"equation": f"level * $gain + {f'a{n - 1}' if n else 'level'}"},
        }
        for n in range(count)
    ]
    model["experiments"][0]["scenarios"] = _numbered({"set": {"gain": 1.5}}, count)
    return as_json(model)


def _long_expression(count: int) -> bytes:
    model = copy.deepcopy(SYSTEM_DYNAMICS)
    model["components"][1]["params"]["rate"] = "level" + " + $gain" * count
    return as_json(model)


def _populations(count: int) -> bytes:
    model = copy.deepcopy(AGENT)
    people, infection = model["components"]
    model["components"] = _numbered(people, count, "p") + _numbered(infection, count, "t")
    for n, transition in enumerate(model["components"][count:]):
        transition["params"] = {**transition["params"], "population": f"p{n}"}
    return as_json(model)


def _literal_rates(count: int) -> dict[str, Any]:
    """The transitions of ``_populations``, none with a parameter for its rate."""
    model: dict[str, Any] = json.loads(_populations(count))
    for transition in model["components"][count:]:
        transition["params"]["rate"] = "0.3 1/d"
    return model


def _routing(count: int, *, row: bool) -> bytes:
    """Stops on a line, by coordinates or (``row``) by the depot's way to each."""
    components: list[dict[str, Any]] = [
        {"id": f"s{at}", "type": "stop", "params": {} if row else {"x": at, "y": 0}}
        for at in range(count)
    ]
    ways = {stop["id"]: 1 for stop in components}
    yard = {"distance_to": ways} if row else {"x": 0, "y": 0}
    components += [
        {"id": "yard", "type": "depot", "params": yard},
        {"id": "van", "type": "vehicle", "params": {"start": "yard"}},
    ]
    return as_json({**ROUTING, "parameters": {}, "components": components})


def _agent_scenarios(count: int) -> bytes:
    """Transitions, and scenarios that change none of their rates (review of #806)."""
    model = _literal_rates(count)
    model["parameters"] = {"other": {"type": "number", "value": 1.0}}
    model["experiments"][0]["scenarios"] = [
        {"id": f"c{n}", "set": {"other": float(n)}} for n in range(count)
    ]
    return as_json(model)


def _agent_experiments(count: int) -> bytes:
    model = _literal_rates(count)
    model["experiments"] = _numbered(model["experiments"][0], count)
    return as_json(model)


def _states(count: int) -> bytes:
    model = copy.deepcopy(AGENT)
    params = model["components"][0]["params"]
    params["states"] += [f"s{n}" for n in range(count)]
    params["initial"] |= {f"s{n}": 0 for n in range(count)}
    return as_json(model)


def _members(count: int) -> bytes:
    """A set of ``count`` members, each with a value in both tables over it."""
    model = copy.deepcopy(INDEXED)
    names = [f"d{n}" for n in range(count)]
    model["sets"]["depots"] = names
    model["tables"]["supply"]["values"] = dict.fromkeys(names, 300)
    model["tables"]["cost"]["values"] = {name: {"city": 4, "park": 9} for name in names}
    return as_json(model)


def _sparse_filter(count: int) -> bytes:
    """One combination of three sets that grow, which one limit names (#1158)."""
    names = {each: [f"{each}{n}" for n in range(count)] for each in ("i", "j", "k")}
    few = {"over": [*names], "members": [["i0", "j0", "k0"]]}
    only = {"id": "only", "for": [*names], "where": "few", "op": "<=", "rhs": 1}
    return as_json(
        {
            "format_version": "0.23",
            "meta": {"name": "Few of many"},
            "domain": "optimization",
            "sets": {**names, "few": few},
            "variables": [{"id": "x", "type": "continuous", "upper": 1}],
            "objective": {"sense": "maximize", "linear": {"x": 1}},
            "constraints": [{**only, "linear": {"x": 1}}],
            "run": {"target": "local", "fidelity": "standard"},
        }
    )


def _chained_plan(count: int) -> bytes:
    """Each of a plan's decisions feeds a parameter of another (#1159)."""
    names = [f"m{n}" for n in range(count)]
    plan = {
        "format_version": "0.23",
        "meta": {"name": "Plan"},
        "domain": "optimization",
        "parameters": {name: {"type": "number", "value": 1} for name in names},
        "sets": {"all": names},
        "variables": [{"id": "x", "type": "continuous", "over": ["all"], "upper": 1}],
        "objective": {"sense": "maximize", "terms": [{"variable": "x"}]},
    }
    links = [
        {"from": {"model": "a", "variable": f"x[{name}]"}, "to": {"model": "b", "parameter": name}}
        for name in names
    ]
    return as_json(
        {
            "format_version": "0.23",
            "meta": {"name": "Plans"},
            "domain": "chain",
            "models": [{"id": "a", "model": plan}, {"id": "b", "model": plan}],
            "links": links,
        }
    )


def _repeated_keys(count: int) -> bytes:
    """Each key twice: the loader names every place (#570)."""
    text = ",".join(f'"k{n}":1,"k{n}":2' for n in range(count))
    return f'{{"parameters":{{{text}}}}}'.encode()


def _tables_answer(count: int) -> bytes:
    keys = {f"key{n}": [n] for n in range(count)}
    return as_json({"bytes": 2, **keys}) + b"\n[]"


# --- other documents ------------------------------------------------------------------------


def _more_keys(kind: str) -> Grown:
    """The valid document with more keys, which the reader does not know."""

    def grown(count: int) -> bytes:
        return as_json({**_valid(kind), **{f"key{n}": [n] for n in range(count)}})

    return grown


def _projects(count: int) -> bytes:
    return as_json({f"{PID}{n}": f"/nowhere/{n}" for n in range(count)})


def _notes(count: int) -> bytes:
    (note,) = _valid("project-notes.json").values()
    return as_json({PID: note, **{f"{PID}{n}": note for n in range(count)}})


def _renames(count: int) -> bytes:
    return as_json({"renames": [["absent", "model.json"]] * count})


def _zipped_files(count: int) -> bytes:
    (whole, _) = KINDS["project's zip"].valid()
    held = hostile_files.XLSX.opened(whole)
    return hostile_files.XLSX.closed(held | {f"notes/{n}/a.txt": b"" for n in range(count)})


def _copied_members(count: int) -> bytes:
    manifest = _valid("manifest.json of a copy")
    return as_json({**manifest, "chain": {"members": [{"run_id": "r-1"}] * count}})


def _data_files(count: int) -> bytes:
    (entry,) = _valid("data index")["files"]
    files = [{**entry, "name": f"{n}.csv"} for n in range(count)]
    return as_json({**_valid("data index"), "files": files})


def _data_columns(count: int) -> bytes:
    (entry,) = _valid("data index")["files"]
    columns = [{**entry["columns"][0], "name": f"x{n}"} for n in range(count)]
    return as_json({**_valid("data index"), "files": [{**entry, "columns": columns}]})


def _summary(count: int) -> bytes:
    summary = json.loads(finished_run()["summary.json"])
    ((_, scenario),) = summary["scenarios"].items()
    summary["scenarios"] |= {f"s{n}": scenario for n in range(count)}
    return as_json(summary)


def _csv_rows(count: int) -> bytes:
    return b"x,y\n" + b"1,a\n" * count


def _csv_columns(count: int) -> bytes:
    names = ",".join(f"x{n}" for n in range(count))
    return f"{names}\n{','.join('1' * count)}\n".encode()


def _units(count: int) -> bytes:
    return as_json({f"x{n}": "min" for n in range(count)})


def _expected(count: int) -> bytes:
    return as_json(_valid("expected.json") * count)


def _lesson(count: int) -> bytes:
    text = KINDS["lesson.md"].valid()[0].decode()
    head, step = text.split("\n## ", 2)[:2]
    rest = text[len(head) :]
    return (head + f"\n## {step}" * count + rest).encode()


GROWN: dict[str, dict[str, tuple[Grown, int]]] = {
    "model text": {
        "servers in a line": (_servers, 40),
        "parameters": (_parameters, 100),
        "experiments": (_experiments, 40),
        "scenarios": (_scenarios, 100),
        "variables and constraints": (_program, 100),
        "one wide constraint": (_wide_constraint, 100),
        "a chain's members": (_chain, 6),
        "auxiliaries and scenarios": (_auxiliaries, 60),
        "one long expression": (_long_expression, 200),
        "a filter of one combination": (_sparse_filter, 40),
        "decisions passed on by a chain": (_chained_plan, 60),
        "repeated keys": (_repeated_keys, 200),
        "servers with one pool": (_one_crew, 100),
        "blocks that open at the same hours": (_open_hours, 60),
        "a branch's connected routes": (functools.partial(_branch, connected=True), 60),
        "a branch's open routes": (functools.partial(_branch, connected=False), 60),
        "a branch's unknown weights": (
            functools.partial(_branch, connected=False, weights="w"),
            60,
        ),
        "connections from unknown routes": (_wrong_ports, 60),
        "connections to unknown parts": (_wrong_parts, 60),
        "schedules with a shift out of range": (_schedules, 40),
        "sources with a piece out of range": (_sources, 40),
        "stores with a level out of range": (_stores, 40),
    },
    "agent model": {
        "populations": (_populations, 40),
        "states": (_states, 100),
        "transitions and scenarios": (_agent_scenarios, 40),
        "transitions and experiments": (_agent_experiments, 40),
    },
    "routing model": {
        "stops": (functools.partial(_routing, row=False), 60),
        "ways from a place": (functools.partial(_routing, row=True), 60),
    },
    "indexed model": {"a set's members": (_members, 60)},
    "stored model": {"servers in a line": (_servers, 40)},
    "model beside a run's": {"servers in a line": (_servers, 40)},
    "model asked about": {"servers in a line": (_servers, 40)},
    "model that ran": {"servers in a line": (_servers, 40)},
    "model shown of a run": {"servers in a line": (_servers, 40)},
    "template's model.json": {"servers in a line": (_servers, 40)},
    "projects.json": {"projects": (_projects, 100)},
    "project-notes.json": {"notes": (_notes, 100)},
    "project's zip": {"files": (_zipped_files, 100)},
    "manifest.json of a copy": {"members": (_copied_members, 100)},
    "commit record": {"renames": (_renames, 100)},
    "data index": {"files": (_data_files, 100), "columns": (_data_columns, 100)},
    "summary.json": {"scenarios": (_summary, 20)},
    "member's summary.json": {"scenarios": (_summary, 20)},
    "earlier run's summary.json": {"scenarios": (_summary, 20)},
    "csv file": {"rows": (_csv_rows, 300), "columns": (_csv_columns, 200)},
    "units part": {"columns": (_units, 100)},
    "table reader's answer": {"unknown keys": (_tables_answer, 100)},
    "expected.json": {"rows": (_expected, 20)},
    "lesson.md": {"steps": (_lesson, 20)},
    **{
        kind: {"unknown keys": (_more_keys(kind), 100)}
        for kind in (
            "settings.json",
            "settings body",
            "service.json",
            "project.json",
            "manifest.json",
            "template.json",
            "key measure",
            "token message",
            "service's answer",
            "service's answer to the launcher",
            "run's child's report",
            "remote host's check",
            "folder on a remote host",
            "remote run's line",
            "licences.json",
        )
    },
}

_CHILD = "decoded in a child process with a time and memory limit, which this count cannot see"
NOT_COUNTED = {
    "parquet file": _CHILD,
    "xlsx file": _CHILD,
    "run table": _CHILD,
    "decoder's answer": "one line of at most ANSWER_LINE_BYTES, then arrays read whole",
    "run sent to a host": "an archive read by tarfile, within the helper's size limit",
}
#: The grown documents a reader refuses, with an issue for each thing grown or for the whole.
REFUSED = {
    ("model text", "repeated keys"),
    ("model text", "a branch's open routes"),
    ("model text", "a branch's unknown weights"),
    ("model text", "connections from unknown routes"),
    ("model text", "connections to unknown parts"),
    ("model text", "schedules with a shift out of range"),
    ("model text", "sources with a piece out of range"),
    ("model text", "stores with a level out of range"),
    ("settings body", "unknown keys"),
    ("template.json", "unknown keys"),
}
#: The cases known to fail, with what each waits for; strict, so that its fix takes it out.
WAITING: dict[tuple[str, str], str] = {}


def _case(kind: str, what: str, *values: str) -> Any:
    why = WAITING.get((kind, what))
    marks = [pytest.mark.xfail(strict=True, raises=AssertionError, reason=why)] if why else []
    return pytest.param(*values, id=f"{kind}: {what}", marks=marks)


CASES = [_case(kind, what, kind, what) for kind, ways in GROWN.items() for what in ways]


def test_every_kind_of_document_has_a_scaling_case() -> None:
    assert set(GROWN) | set(NOT_COUNTED) == set(KINDS)
    assert not set(GROWN) & set(NOT_COUNTED)


def case_square_part(kind: str, what: str) -> float:
    grown, count = GROWN[kind][what]
    return square_part(KINDS[kind].read, grown, count)


@pytest.mark.parametrize("kind", GROWN)
def test_a_grown_document_is_read_to_its_end(kind: str) -> None:
    """One refused early would show no growth."""
    for what, (grown, count) in GROWN[kind].items():
        assert KINDS[kind].read(grown(count)) == ((kind, what) not in REFUSED), what


@pytest.mark.usefixtures("counted_texts")
@pytest.mark.parametrize(("kind", "what"), CASES)
def test_the_work_to_read_a_document_grows_as_its_size(kind: str, what: str) -> None:
    found = case_square_part(kind, what)
    assert found <= MOST_A_PAIR, f"{found:.2f} turns for each pair of {what}"


def _search(budget: int) -> dict[str, Any]:
    return {"objective": "wait", "variables": ["tills"], "budget": budget, "replications": 5}


def _edited(count: int) -> Any:
    """A model with ``count`` of each thing an edit names."""
    model = json.loads(_servers(count))
    model["parameters"] |= {
        f"{letter}{n}": {"type": "number", "value": 1.0, "min": 0.0}
        for n in range(count)
        for letter in "pq"
    }
    shifts = [{"start": "0 h", "end": "8 h", "capacity": {"$param": f"q{n}"}} for n in range(count)]
    model["components"].append(
        {"id": "rota", "type": "schedule", "params": {"target": "till", "shifts": shifts}}
    )
    model["objectives"] = _numbered({"metric": "exit.count", "sense": "minimize"}, count, "g")
    experiments = _numbered(model["experiments"][0], count, "e")
    model["experiments"] += [{**item, "search": _search(1)} for item in experiments]
    model["experiments"][0]["scenarios"] = _numbered({"set": {"tills": 2}}, count, "s")
    return model


def _add(ident: str) -> dict[str, Any]:
    return {"edit": "add_component", "id": ident, "type": "sink", "params": {}}


#: Each case: the edits made for the n-th of the things ``_edited`` holds. First one case for
#: each kind, by its name, in ``EDIT_KINDS`` order; then mixtures and repeats.
EDITS: dict[str, Callable[[int], list[dict[str, Any]]]] = {
    "add_component": lambda n: [_add(f"n{n}")],
    "remove_component": lambda n: [{"edit": "remove_component", "id": f"x{n}"}],
    "rename_component": lambda n: [{"edit": "rename_component", "id": f"x{n}", "new_id": f"y{n}"}],
    "set_setting": lambda n: [
        {"edit": "set_setting", "id": f"x{n}", "path": "/capacity", "value": n + 1}
    ],
    "remove_setting": lambda n: [{"edit": "remove_setting", "id": f"x{n}", "path": "/capacity"}],
    "connect": lambda n: [{"edit": "connect", "from": f"x{n}.out", "to": "exit.in"}],
    "disconnect": lambda n: [{"edit": "disconnect", "from": f"x{n}.out"}],
    "set_parameter": lambda n: [
        {"edit": "set_parameter", "id": f"new{n}", "type": "number", "value": n}
    ],
    "remove_parameter_field": lambda n: [
        {"edit": "remove_parameter_field", "id": f"p{n}", "field": "min"}
    ],
    "remove_parameter": lambda n: [{"edit": "remove_parameter", "id": f"p{n}"}],
    "rename_parameter": lambda n: [{"edit": "rename_parameter", "id": f"q{n}", "new_id": f"r{n}"}],
    "set_experiment": lambda n: [{"edit": "set_experiment", "id": f"new{n}", "seed": n}],
    "remove_experiment_field": lambda n: [
        {"edit": "remove_experiment_field", "id": f"e{n}", "field": "seed"}
    ],
    "remove_experiment": lambda n: [{"edit": "remove_experiment", "id": f"e{n}"}],
    "set_scenario": lambda n: [
        {"edit": "set_scenario", "experiment_id": "base", "id": f"new{n}", "set": {"tills": 3}}
    ],
    "remove_scenario": lambda n: [
        {"edit": "remove_scenario", "experiment_id": "base", "id": f"s{n}"}
    ],
    "set_path": lambda n: [
        {"edit": "set_path", "path": f"/experiments/{n}/search", "value": _search(n + 1)}
    ],
    "remove_path": lambda n: [{"edit": "remove_path", "path": f"/experiments/{n + 1}/search"}],
    "set_ui": lambda n: [{"edit": "set_ui", "id": f"x{n}", "ui": {"x": n}}],
    "set_label": lambda n: [{"edit": "set_label", "id": f"x{n}", "label": "Till"}],
    "add and remove one id": lambda n: [_add("n"), {"edit": "remove_component", "id": "n"}],
    "connect one end again": lambda n: [{"edit": "connect", "from": "till.out", "to": f"x{n}.in"}],
    "remove, connect and add": lambda n: [
        {"edit": "remove_component", "id": f"x{n}"},
        _add(f"x{n}"),
        {"edit": "connect", "from": "till.out", "to": f"x{n}.in"},
    ],
    "remove_experiment, then set_path": lambda n: [
        {"edit": "remove_experiment", "id": f"e{n}"},
        {"edit": "set_path", "path": "/experiments/0/search", "value": _search(n + 1)},
    ],
    "rename_component, then connect and measure it": lambda n: [
        {"edit": "rename_component", "id": f"x{n}", "new_id": f"y{n}"},
        {"edit": "connect", "from": "till.out", "to": f"y{n}.in"},
        {"edit": "set_path", "path": f"/objectives/{n}/metric", "value": f"y{n}.throughput"},
    ],
    "use a parameter, then remove it": lambda n: [
        {"edit": "set_setting", "id": f"x{n}", "path": "/capacity", "value": {"$param": f"p{n}"}},
        {"edit": "set_setting", "id": f"x{n}", "path": "/capacity", "value": 1},
        {"edit": "remove_parameter", "id": f"p{n}"},
    ],
    "replace a use in one list, then remove_parameter": lambda n: [
        {"edit": "set_setting", "id": "rota", "path": f"/shifts/{n}/capacity", "value": 1},
        {"edit": "remove_parameter", "id": f"q{n}"},
    ],
    "set_path into one search": lambda n: [
        {"edit": "set_path", "path": "/experiments/1/search/variables/-", "value": f"p{n}"}
    ],
}


def test_every_kind_of_edit_has_a_scaling_case() -> None:
    assert tuple(EDITS)[: len(EDIT_KINDS)] == EDIT_KINDS
    for kind in EDIT_KINDS:
        assert [edit["edit"] for edit in EDITS[kind](0)] == [kind]


def edits_square_part(name: str, refused: bool) -> float:
    """``refused``: the schema refuses the batch's result, so the edit to blame is looked for."""
    types = installed_types("process")

    def given(count: int) -> Any:
        edits = [edit for n in reversed(range(count)) for edit in EDITS[name](n)]
        if refused:
            edits.append({"edit": "set_path", "path": "/meta/name", "value": 1})
        return json.loads(json.dumps([_edited(count), edits]))

    def apply(both: Any) -> None:
        model, edits = both
        outcome = apply_edits(model, edits, types)
        assert (outcome.model is None) == refused, outcome.issues

    return square_part(apply, given, 20)


@pytest.mark.usefixtures("counted_texts")
@pytest.mark.parametrize("refused", [False, True], ids=["applied", "refused by the schema"])
@pytest.mark.parametrize("name", [_case("edits", name, name) for name in EDITS])
def test_the_work_to_apply_edits_grows_as_their_number(name: str, refused: bool) -> None:
    """Each batch is of as many edits as the model it changes has things to name, the last
    named first: a walk to the first is short."""
    found = edits_square_part(name, refused)
    assert found <= MOST_A_PAIR, f"{found:.2f} turns for each pair of {name} edits"


# --- the check itself: each quadratic form #566 found, put back alone --------------------------


def _names_made_for_each_component(monkeypatch: pytest.MonkeyPatch) -> None:
    fixed = system_dynamics._name_issues

    def old(model: Model, index: int, component: Any, refs: Any, known: Any, beyond: Any) -> Any:
        known = {item.id for item in model.components}
        return fixed(model, index, component, refs, known, beyond)

    monkeypatch.setattr(system_dynamics, "_name_issues", old)


def _scenarios_read_for_each_name(monkeypatch: pytest.MonkeyPatch) -> None:
    fixed = system_dynamics._name_issues

    def old(model: Model, index: int, component: Any, refs: Any, known: Any, beyond: Any) -> Any:
        for ref in refs:
            [
                scenario.set[ref.target]
                for experiment in model.experiments
                for scenario in experiment.scenarios
                if ref.target in scenario.set
            ]
        return fixed(model, index, component, refs, known, beyond)

    monkeypatch.setattr(system_dynamics, "_name_issues", old)


def _sets_mapped_for_each_constraint(monkeypatch: pytest.MonkeyPatch) -> None:
    fixed = indexed._linear

    def old(program: Any, linear: Any, terms: Any, bound: Any, constraint: Any, over: Any) -> Any:
        over = {variable.id: variable.over for variable in reversed(program.variables)}
        return fixed(program, linear, terms, bound, constraint, over)

    monkeypatch.setattr(indexed, "_linear", old)


@pytest.mark.parametrize(
    ("put_back", "what"),
    [
        (_names_made_for_each_component, "auxiliaries and scenarios"),
        (_scenarios_read_for_each_name, "auxiliaries and scenarios"),
        (_sets_mapped_for_each_constraint, "variables and constraints"),
    ],
)
def test_each_form_that_was_fixed_fails_alone(
    put_back: Callable[[pytest.MonkeyPatch], None], what: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    put_back(monkeypatch)
    assert case_square_part("model text", what) >= 0.9


def test_work_that_grows_with_the_square_is_found_beside_much_that_does_not() -> None:
    def names(count: int) -> list[str]:
        return [_Text(f"n{n}") for n in range(count)]

    def much(name: str) -> bool:
        return sum(1 for _ in range(2_000)) > 0 and bool(name)

    def set_for_each(given: list[str]) -> bool:
        return all(much(name) and name in set(given) for name in given)

    def list_searched(given: list[str]) -> bool:
        return all(much(name) and name in given for name in given)

    def built_once(given: list[str]) -> bool:
        known = set(given)
        return all(much(name) and name in known for name in given)

    assert square_part(set_for_each, names, 50) >= 0.9
    assert square_part(list_searched, names, 50) >= 0.4  # half the list, on average
    assert square_part(built_once, names, 50) <= MOST_A_PAIR
