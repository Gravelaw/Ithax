"""A document is read with work that grows as its size does (#566; ``docs/agents/rules.md``
"Time and memory"). Each kind of the never-raises harness (``properties.documents.KINDS``) is
read at n and at 4n, and so is a list of edits; the work may grow at most ``MOST`` times.

Work is counted, not timed: each turn of a loop, call and resumed generator, through
``sys.monitoring``. A count is the same on every machine and run, so the bound is close to 4 and
catches a set rebuilt for each item, which a timing with room for noise finds only at sizes that
take seconds. What is not counted is the work inside one call to C, such as ``x in a_list`` or
``list.index``: a reviewer still looks for those.
"""

import copy
import gc
import itertools
import json
import sys
from collections.abc import Callable
from typing import Any

import pytest

from ithax.model.edits import apply_edits
from ithax.templates.package import installed_types
from properties.documents import (
    AGENT,
    KINDS,
    PID,
    SYSTEM_DYNAMICS,
    as_json,
    finished_run,
)

#: The most the work may grow when the input grows 4 times: a little over, since an id's
#: number has more digits.
MOST = 4.4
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


def _states(count: int) -> bytes:
    model = copy.deepcopy(AGENT)
    params = model["components"][0]["params"]
    params["states"] += [f"s{n}" for n in range(count)]
    params["initial"] |= {f"s{n}": 0 for n in range(count)}
    return as_json(model)


def _repeated_keys(count: int) -> bytes:
    """Each key twice: the loader names every place (#570)."""
    text = ",".join(f'"k{n}":1,"k{n}":2' for n in range(count))
    return f'{{"parameters":{{{text}}}}}'.encode()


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
        "repeated keys": (_repeated_keys, 200),
    },
    "agent model": {"populations": (_populations, 40), "states": (_states, 100)},
    "stored model": {"servers in a line": (_servers, 40)},
    "model asked about": {"servers in a line": (_servers, 40)},
    "model that ran": {"servers in a line": (_servers, 40)},
    "template's model.json": {"servers in a line": (_servers, 40)},
    "projects.json": {"projects": (_projects, 100)},
    "project-notes.json": {"notes": (_notes, 100)},
    "commit record": {"renames": (_renames, 100)},
    "data index": {"files": (_data_files, 100), "columns": (_data_columns, 100)},
    "summary.json": {"scenarios": (_summary, 20)},
    "member's summary.json": {"scenarios": (_summary, 20)},
    "csv file": {"rows": (_csv_rows, 300), "columns": (_csv_columns, 200)},
    "units part": {"columns": (_units, 100)},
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
            "token message",
            "service's answer",
            "remote host's check",
            "remote run's line",
            "licences.json",
        )
    },
}

_CHILD = "decoded in a child process with a time and memory limit, which this count cannot see"
NOT_COUNTED = {
    "parquet file": _CHILD,
    "xlsx file": _CHILD,
    "run table": "decoded by pyarrow, within limits on its rows and bytes (run_table)",
    "decoder's answer": "one line of at most ANSWER_LINE_BYTES, then arrays read whole",
    "run sent to a host": "an archive read by tarfile, within the helper's size limit",
}
#: The grown documents a reader refuses, with an issue for each key or for the whole.
REFUSED = {
    ("model text", "repeated keys"),
    ("settings body", "unknown keys"),
    ("service.json", "unknown keys"),
    ("template.json", "unknown keys"),
}
CASES = [
    pytest.param(kind, what, id=f"{kind}: {what}")
    for kind, ways in GROWN.items()
    for what in ways
]


def growth(read: Callable[[Any], object], small: object, large: object) -> float:
    read(small)  # what is made once (caches, imports) is made here
    return work(lambda: read(large)) / work(lambda: read(small))


def test_every_kind_of_document_has_a_scaling_case() -> None:
    assert set(GROWN) | set(NOT_COUNTED) == set(KINDS)
    assert not set(GROWN) & set(NOT_COUNTED)


@pytest.mark.parametrize(("kind", "what"), CASES)
def test_the_work_to_read_a_document_grows_as_its_size(kind: str, what: str) -> None:
    grown, count = GROWN[kind][what]
    small, large = grown(count), grown(4 * count)
    # A document refused early would show no growth.
    assert KINDS[kind].read(large) == ((kind, what) not in REFUSED)
    found = growth(KINDS[kind].read, small, large)
    assert found <= MOST, f"{found:.2f} times the work for {len(large) / len(small):.2f} the size"


EDITS: dict[str, Callable[[int], dict[str, Any]]] = {
    "add": lambda n: {"edit": "add_component", "id": f"n{n}", "type": "sink", "params": {}},
    "set": lambda n: {
        "edit": "set_setting",
        "id": "till",
        "path": "/capacity",
        "value": n + 1,
    },
    "parameter": lambda n: {"edit": "set_parameter", "id": f"p{n}", "type": "number", "value": n},
}


@pytest.mark.parametrize("name", EDITS)
def test_the_work_to_apply_edits_grows_as_their_number(name: str) -> None:
    model = _valid("model text")
    types = installed_types("process")

    def edit(count: int) -> None:
        outcome = apply_edits(model, [EDITS[name](n) for n in range(count)], types)
        assert outcome.model is not None, outcome.issues

    assert growth(edit, 40, 160) <= MOST


def test_work_that_grows_with_the_square_is_found() -> None:
    def rebuilt_for_each(names: list[str]) -> bool:
        return all(name in {other for other in names} for name in names)

    def built_once(names: list[str]) -> bool:
        known = {other for other in names}
        return all(name in known for name in names)

    small, large = [[f"n{n}" for n in range(count)] for count in (50, 200)]
    assert growth(rebuilt_for_each, small, large) > 10
    assert growth(built_once, small, large) <= MOST
