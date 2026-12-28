"""Property: a batch of edits gives the model and the issues it gave when every edit found
things by walking the model (#701, #717).

``Walks`` is that walk, kept here as the oracle: ``ithax.model.edit_index.Batch`` with every
lookup, removal, connection and rename done on the model itself, as the edits did before the
indexes; ``culprit`` is the walk that found the edit to blame, a schema pass after each one.
``one_at_a_time`` is a second one: a new ``Batch`` for each edit, which has nothing to keep
right. After every edit the indexes a batch kept are compared with new ones of the model that
way gives (review of PR #734). Models hold repeated ids, entries that are not objects, ids and
ends that are not text, and lists that are absent or of the wrong kind. The models are compared
as JSON text, so the order of entries and keys counts.
"""

import copy
import json
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

import ithax.model.edits as edits_module
from ithax.model.catalogue import PROCESS_TYPES, ROUTING_TYPES, SYSTEM_DYNAMICS_TYPES
from ithax.model.edit_index import WHOLE, Batch, component_of
from ithax.model.edit_parts import SchemaProblems
from ithax.model.edits import EDIT_KINDS, EditOutcome, apply_edits, check_edits
from ithax.model.references import Reference, references
from ithax.model.schema import known_keys, problem_count, schema_pass
from ithax.model.sd_expressions import renamed
from properties.documents import KINDS
from properties.profiles import examples

Json = dict[str, Any]


def rekey(holder: Json, old: str, new: str) -> None:
    """The key ``old`` called ``new`` in its place; a ``new`` there before goes."""
    entries = [(name, item) for name, item in holder.items() if name != new]
    holder.clear()
    holder.update((new if name == old else name, item) for name, item in entries)


class Walks(Batch):
    """Every operation as a walk of the list, with nothing remembered between edits."""

    def first(self, items: object, ident: str) -> Json | None:
        if not isinstance(items, list):
            return None
        return next(
            (item for item in items if isinstance(item, dict) and item.get("id") == ident), None
        )

    def append(self, items: list[Any], item: Json) -> None:
        items.append(item)

    def remove_first(self, items: list[Any], ident: str) -> None:
        items.remove(self.first(items, ident))

    def rename_first(self, items: list[Any], old: str, new: str) -> None:
        found = self.first(items, old)
        assert found is not None
        found["id"] = new

    def connect(self, connections: list[Any], start: str, to: str) -> None:
        kept: list[Any] = []
        replaced = False
        for connection in connections:
            if not (isinstance(connection, dict) and connection.get("from") == start):
                kept.append(connection)
            elif not replaced:
                connection["to"] = to
                kept.append(connection)
                replaced = True
        if not replaced:
            kept.append({"from": start, "to": to})
        connections[:] = kept

    def disconnect(self, connections: list[Any], start: str) -> None:
        connections[:] = [
            item
            for item in connections
            if not (isinstance(item, dict) and item.get("from") == start)
        ]

    def disconnect_component(self, connections: list[Any], ident: str) -> None:
        connections[:] = [
            item
            for item in connections
            if not isinstance(item, dict)
            or ident not in (component_of(item.get("from")), component_of(item.get("to")))
        ]

    def rename_uses(self, old: str, new: str, types: Any) -> None:
        uses = [
            use
            for use in references(self.model, types)
            if (use.kind, use.target) == ("component", old)
        ]
        for use in uses:
            *above, last = use.path
            holder: Any = self.model
            for step in above:
                holder = holder[step]
            if use.how == "expression":
                holder[last] = renamed(holder[last], old, new)
            elif use.how in ("end", "metric"):
                holder[last] = new + holder[last][len(old) :]
            elif use.how == "key":
                rekey(holder, old, new)
            else:
                holder[last] = new

    def rename_parameter(self, old: str, new: str, types: Any) -> None:
        uses = references(self.model, types)
        for use in [use for use in uses if (use.kind, use.target) == ("parameter", old)]:
            *above, last = use.path
            holder: Any = self.model
            for step in above:
                holder = holder[step]
            if use.how == "expression":
                holder[last] = renamed(holder[last], old, new, parameter=True)
            elif use.how == "param":
                holder[last] = {"$param": new}
            elif use.how == "key":
                rekey(holder, old, new)
            else:
                holder[last] = new
        rekey(self.model["parameters"], old, new)

    def add_parameter(self, ident: str) -> None:
        self.model["parameters"][ident] = {}

    def remove_parameter(self, ident: str) -> None:
        del self.model["parameters"][ident]

    def drop_keys(self, ident: str, types: Any) -> None:
        for use in list(references(self.model, types)):
            if (use.kind, use.target, use.how) == ("component", ident, "key"):
                holder: Any = self.model
                for step in use.path[:-1]:
                    holder = holder[step]
                del holder[ident]

    def first_use(self, parameter: str, types: Any) -> Reference | None:
        uses = references(self.model, types)
        return next(
            (use for use in uses if (use.kind, use.target) == ("parameter", parameter)), None
        )

    def position(self, items: object, position: int) -> int | None:
        return position if isinstance(items, list) and position < len(items) else None

    @contextmanager
    def changing(self, *_: object, gone: bool = False) -> Iterator[None]:
        yield

    def entered(self, *_: object) -> None:
        pass

    def left(self, *_: object) -> None:
        pass

    def settle(self) -> None:
        pass

    def settle_list(self, items: object) -> None:
        pass


def culprit(model: Mapping[str, Any], edits: Sequence[Any], types: Any) -> int:
    replay = copy.deepcopy(dict(model))
    passing = -1
    for index, edit in enumerate(edits):
        edits_module._APPLY[edit["edit"]](Walks(replay), edit, types)
        if not schema_pass(replay):
            passing = index
    return passing + 1


def operations(of: type) -> set[str]:
    """What the class offers, without the changed copies the weekly mutation run adds to it."""
    return {name for name in vars(of) if not name.startswith("_") and "__mutmut_" not in name}


def test_the_oracle_walks_for_every_operation() -> None:
    """An operation added to ``Batch`` and not here would be compared with itself."""
    assert operations(Batch) == operations(Walks)


# --- models and edits over a few names, so that they meet ----------------------------------

#: Names no model that passes validation has, which an edit still takes: a dot is an end's or a
#: metric's too, a rename writes the others into expressions, and ``p`` is a parameter's name.
ODD_NAMES = ("a.b", "$p", "p", "c + a", "")
NAMES = st.integers(0, 7).flatmap(lambda n: st.sampled_from(ODD_NAMES if n == 7 else "abcd"))
NOT_TEXT = st.sampled_from([None, 1, True, ["a"], {"a": 1}])
NOT_OBJECTS = st.sampled_from([None, 3, "a", ["a"], []])
ENDS = st.builds("{}{}".format, NAMES, st.sampled_from([".out", ".in", ".out", ".in", "", ".x.y"]))
PARAMETERS = st.sampled_from(["p", "q"])
SETS = st.dictionaries(PARAMETERS, st.integers(1, 3), max_size=2)
SEARCHES = st.just({"objective": "wait", "variables": ["p"], "budget": 5, "replications": 5})


def unshared(drawn: Any) -> Any:
    """As read from JSON: no object is in it twice, as one ``st.just`` gives would be."""
    return json.loads(json.dumps(drawn))


def often(usual: st.SearchStrategy[Any], other: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    return st.integers(0, 7).flatmap(lambda drawn: other if drawn == 7 else usual)


def entries(item: st.SearchStrategy[Any], broken: bool, most: int = 6) -> st.SearchStrategy[Any]:
    return st.lists(often(item, NOT_OBJECTS) if broken else item, max_size=most)


USES = st.builds(lambda p: {"$param": p}, PARAMETERS)
EXPRESSIONS = st.sampled_from(
    ["a + $p", "b * (a - c)", "$q", "a + ", "max(b, $p) + b", "p + $p", 3]
)
METRICS = st.builds("{}.{}".format, NAMES, st.sampled_from(["wait", "x.y"])) | st.just("a")
GOALS = st.builds(
    lambda ident, metric: {"id": ident, "metric": metric, "sense": "minimize"}, NAMES, METRICS
)


def components(ids: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    """Servers, sinks and, for the names an expression holds, auxiliaries and flows."""
    server = st.fixed_dictionaries(
        {"capacity": st.integers(1, 3) | USES}, optional={"pool": NAMES, "patience": USES}
    )
    rota = st.fixed_dictionaries(
        {"shifts": st.lists(st.builds(lambda use: {"capacity": use}, USES | st.just(2)))},
        optional={"target": NAMES},
    )
    flow = st.fixed_dictionaries({"rate": EXPRESSIONS}, optional={"from": NAMES, "to": NAMES})
    ways = st.fixed_dictionaries(
        {}, optional={"distance_to": st.dictionaries(NAMES, st.integers(1, 3) | USES, max_size=3)}
    )
    drawn = {
        "stop": ways,
        "server": server | st.just({}),
        "sink": st.just({}),
        "schedule": rota,
        "auxiliary": st.builds(lambda text: {"equation": text}, EXPRESSIONS),
        "flow": flow,
    }
    return st.sampled_from(["server", "server", "sink", *drawn]).flatmap(
        lambda kind: st.builds(
            lambda ident, params: {"id": ident, "type": kind, "params": params}, ids, drawn[kind]
        )
    )


def models(broken: bool) -> st.SearchStrategy[Json]:
    """Models of the shape the schema wants, or (``broken``) with parts of the wrong kind."""
    ids = often(NAMES, NOT_TEXT) if broken else NAMES
    ends = often(ENDS, NOT_TEXT) if broken else ENDS
    scenario = st.builds(lambda ident, values: {"id": ident, "set": values}, ids, SETS)
    scenarios = entries(scenario, broken, 4)
    experiment = st.fixed_dictionaries(
        {"id": ids, "length": st.just("8 h")},
        optional={
            "scenarios": often(scenarios, NOT_OBJECTS) if broken else scenarios,
            "search": SEARCHES,
        },
    )
    lists = {
        "components": entries(components(ids), broken),
        "connections": entries(
            st.builds(lambda start, to: {"from": start, "to": to}, ends, ends), broken
        ),
        "experiments": entries(experiment, broken, 4),
    }
    goals = entries(GOALS, broken, 3)
    if broken:
        lists = {key: often(value, NOT_OBJECTS) for key, value in lists.items()}
    head = {
        "format_version": st.sampled_from(["0.17", "0.17", "0.9"]),
        "meta": st.just({"name": "Index"}),
        "domain": st.just("process"),
        "parameters": st.just({n: {"value": 1, "type": "integer", "max": 9} for n in "pq"}),
    }
    if broken:
        return st.fixed_dictionaries(
            head, optional={**lists, "objectives": often(goals, NOT_OBJECTS)}
        ).map(unshared)
    return st.fixed_dictionaries({**head, **lists}, optional={"objectives": goals}).map(unshared)


def _edit(kind: str, **fields: st.SearchStrategy[Any]) -> st.SearchStrategy[Json]:
    return st.fixed_dictionaries({"edit": st.just(kind), **fields})


SCENARIOS = st.lists(st.builds(lambda i, v: {"id": i, "set": v}, NAMES, SETS), max_size=3)
SEARCH_PATHS = st.builds(
    "/experiments/{}/search{}".format,
    st.integers(0, 3),
    st.sampled_from(["", "", "", "/variables", "/variables/0", "/variables/-", "/x", "/x/y"]),
)
OTHER_PATHS = st.sampled_from(
    "/meta /meta/name /meta/x /meta/y /objectives /objectives/0 /objectives/- /constraints "
    "/objectives/1/metric /objectives/0/id /objectives/0/x /run".split()
)
SETTINGS = st.sampled_from(
    "/capacity /pool /target /rate /equation /x /y /capacity/$param /capacity/x /capacity/y "
    "/distance_to /distance_to/a /distance_to/c "
    "/shifts /shifts/0 /shifts/1 /shifts/- /shifts/0/capacity /patience /from /from/0".split()
)
VALUES = st.one_of(NAMES, USES, EXPRESSIONS, st.lists(USES | NAMES, max_size=2), PARAMETERS)
ADDED = {"server": st.builds(lambda use: {"capacity": use}, USES), "sink": st.just({})}
EDITS: dict[str, st.SearchStrategy[Json]] = {
    "add_component": st.sampled_from(list(ADDED)).flatmap(
        lambda kind: _edit("add_component", id=NAMES, type=st.just(kind), params=ADDED[kind])
    ),
    "remove_component": _edit("remove_component", id=NAMES),
    "rename_component": _edit("rename_component", id=NAMES, new_id=NAMES),
    "set_setting": _edit("set_setting", id=NAMES, path=SETTINGS, value=VALUES),
    "remove_setting": _edit("remove_setting", id=NAMES, path=SETTINGS),
    "connect": _edit("connect", **{"from": ENDS, "to": ENDS}),
    "disconnect": _edit("disconnect", **{"from": ENDS}),
    "set_parameter": _edit(
        "set_parameter", id=PARAMETERS, value=st.integers(1, 9), type=st.just("integer")
    ),
    "remove_parameter_field": _edit("remove_parameter_field", id=PARAMETERS, field=st.just("max")),
    "remove_parameter": _edit("remove_parameter", id=PARAMETERS),
    "rename_parameter": _edit("rename_parameter", id=PARAMETERS, new_id=st.sampled_from("pqr")),
    "set_experiment": _edit("set_experiment", id=NAMES, seed=st.integers(0, 9))
    | _edit("set_experiment", id=NAMES, scenarios=often(SCENARIOS, NOT_OBJECTS))
    | _edit("set_experiment", id=NAMES, search=often(SEARCHES, NOT_OBJECTS)),
    "remove_experiment_field": _edit(
        "remove_experiment_field", id=NAMES, field=st.sampled_from(["scenarios", "seed"])
    ),
    "remove_experiment": _edit("remove_experiment", id=NAMES),
    "set_scenario": _edit("set_scenario", experiment_id=NAMES, id=NAMES, set=SETS),
    "remove_scenario": _edit("remove_scenario", experiment_id=NAMES, id=NAMES),
    "set_path": _edit("set_path", path=SEARCH_PATHS, value=SEARCHES | PARAMETERS)
    | _edit(
        "set_path",
        path=OTHER_PATHS,
        value=GOALS | METRICS | st.lists(GOALS) | st.just({"name": "N"}),
    ),
    "remove_path": _edit("remove_path", path=SEARCH_PATHS | OTHER_PATHS),
    "set_ui": _edit("set_ui", id=NAMES, ui=st.builds(lambda x: {"x": x}, st.integers(0, 9))),
    "set_label": _edit("set_label", id=NAMES, label=st.sampled_from(["Till", None])),
}


@st.composite
def _on_one_experiment(draw: st.DrawFn) -> list[Json]:
    """A scenario removed, then an edit that takes the experiment's scenarios as a whole."""
    ident, scenario = draw(NAMES), draw(NAMES)
    named = {"experiment_id": ident, "id": scenario}
    whole: list[Json] = [
        {"edit": "remove_experiment", "id": ident},
        {"edit": "set_experiment", "id": ident, "scenarios": draw(SCENARIOS)},
        {"edit": "remove_experiment_field", "id": ident, "field": "scenarios"},
    ]
    return [
        {"edit": "set_experiment", "id": ident, "seed": 1},
        {"edit": "set_scenario", **named, "set": {draw(PARAMETERS): 1}},
        {"edit": "remove_scenario", **named},
        draw(st.sampled_from(whole)),
    ]


@st.composite
def _on_one_end(draw: st.DrawFn) -> list[Json]:
    """A block renamed to a name that connections lead from already, then one of them led on."""
    old, new = draw(NAMES), draw(NAMES)
    ends = draw(st.permutations([f"{old}.out", f"{new}.out"]))
    return [
        *({"edit": "connect", "from": end, "to": draw(ENDS)} for end in ends),
        {"edit": "rename_component", "id": old, "new_id": new},
        {"edit": "connect", "from": f"{new}.out", "to": draw(ENDS)},
    ]


ONE = st.sampled_from(EDIT_KINDS).flatmap(EDITS.__getitem__).map(lambda edit: [edit])
#: Edits of every kind, and now and then a few on one thing, which edits drawn alone seldom are.
BATCHES = st.lists(
    st.one_of(ONE, ONE, ONE, ONE, _on_one_experiment(), _on_one_end()), min_size=6, max_size=20
).map(lambda runs: [edit for run in runs for edit in run])
# The first edit refused ends a batch: these are the kinds that are seldom refused.
SHORT = st.lists(
    st.sampled_from(
        ["connect", "disconnect", "set_experiment", "add_component", *EDIT_KINDS]
    ).flatmap(EDITS.__getitem__),
    min_size=1,
    max_size=6,
)


def test_every_kind_of_edit_is_drawn() -> None:
    assert tuple(EDITS) == EDIT_KINDS


#: The types of two domains together: the walk looks at the type and not at the domain.
TYPES = {**PROCESS_TYPES, **SYSTEM_DYNAMICS_TYPES, **ROUTING_TYPES}


def steps(batch: Batch, edits: list[Json]) -> tuple[str, list[tuple[int, str, str]]]:
    """The model after ``edits``, leaving out those refused, and what each refusal says. An
    edit refused after it changed something keeps the change, as within a batch."""
    refused = []
    for index, edit in enumerate(edits):
        try:
            edits_module._APPLY[edit["edit"]](batch, edit, TYPES)
        except edits_module._Rejected as rejected:
            refused.append((index, rejected.message, rejected.hint))
    batch.settle()
    return json.dumps(batch.model), refused


TWICE: Json = {
    "components": [{"id": "a", "n": 1}, 3, {"id": ["a"]}, {"id": "a", "n": 2}, {"id": "b"}],
    "connections": [
        {"from": "a.out", "to": "b.in"},
        {"from": 1, "to": "a.in"},
        {"from": "a.out", "to": "c.in"},
        {"from": "b.out", "to": ["a.in"]},
    ],
    "experiments": [{"id": "a"}, {"id": "b"}, {"id": "a", "seed": 1}],
}
#: What each index must get right, one batch each: a case the drawn batches seldom hold.
RENAMED_ENDS = [
    {"edit": "connect", "from": "a.out", "to": "b.in"},
    {"edit": "rename_component", "id": "a", "new_id": "c"},
    {"edit": "connect", "from": "c.out", "to": "d.in"},
    {"edit": "remove_component", "id": "c"},
    {"edit": "set_label", "id": "a", "label": "The second"},
]
LED_ELSEWHERE = [
    {"edit": "connect", "from": "a.out", "to": "d.in"},
    {"edit": "remove_component", "id": "b"},
    {"edit": "add_component", "id": "d", "type": "sink", "params": {}},
    {"edit": "remove_component", "id": "d"},
]
CONNECTED_AFTER_ITS_REMOVAL = [
    {"edit": "remove_component", "id": "b"},
    {"edit": "connect", "from": "a.out", "to": "d.in"},
    {"edit": "add_component", "id": "b", "type": "sink", "params": {}},
    {"edit": "connect", "from": "b.out", "to": "a.in"},
]
NAMED_BY_POSITION = [
    {"edit": "remove_experiment", "id": "a"},
    {"edit": "set_path", "path": "/experiments/1/search/x/y", "value": 1},
    {"edit": "set_path", "path": "/experiments/1/search", "value": {}},
    {"edit": "remove_experiment", "id": "a"},
    {"edit": "set_path", "path": "/experiments/1/search", "value": {}},
]
NEW_LIST = [
    {"edit": "set_scenario", "experiment_id": "a", "id": "a", "set": {}},
    {"edit": "remove_scenario", "experiment_id": "a", "id": "a"},
    {"edit": "set_experiment", "id": "a", "scenarios": [{"id": "a", "set": {}}]},
    {"edit": "set_scenario", "experiment_id": "a", "id": "a", "set": {}},
    {"edit": "remove_scenario", "experiment_id": "a", "id": "a"},
]
#: A stop's distances name a block that is gone, and another block takes its name.
KEYED: Json = {
    "format_version": "0.17",
    "meta": {"name": "Index"},
    "domain": "process",
    "parameters": {},
    "components": [
        {"id": "a", "type": "stop", "params": {"distance_to": {"b": 1, "c": 2}}},
        {"id": "b", "type": "server", "params": {"capacity": 1}},
    ],
    "connections": [],
    "experiments": [],
}
ONTO_A_KEY = [{"edit": "rename_component", "id": "b", "new_id": "c"}]


#: ``p`` is used by a scenario, ``q`` by a search and ``r`` by nothing; ``a`` is named by nothing.
USED: Json = {
    "parameters": {name: {"value": 1, "type": "integer"} for name in "pqr"},
    "components": [
        {"id": "a", "type": "sink", "params": {}},
        {"id": "b", "type": "server", "params": {"capacity": 1}},
        {"id": "f", "type": "flow", "params": {"rate": "1"}},
        {"id": "z", "type": "sink", "params": {}},
    ],
    "experiments": [
        {"id": "e", "length": "8 h"},
        {
            "id": "x",
            "scenarios": [{"id": "s", "set": {"p": 1}}],
            "search": {"variables": ["q"]},
        },
    ],
    "objectives": [{"id": "m", "metric": "b.wait"}, {"id": "n", "metric": "b.wait"}],
}
#: Each edit that takes a use away or brings one, with what it decides after it.
CHANGED_USES = [
    ({"edit": "set_scenario", "experiment_id": "x", "id": "s", "set": {"r": 1}}, "p"),
    ({"edit": "set_scenario", "experiment_id": "e", "id": "s", "set": {"r": 1}}, "r"),
    ({"edit": "remove_scenario", "experiment_id": "x", "id": "s"}, "p"),
    ({"edit": "set_experiment", "id": "x", "scenarios": []}, "p"),
    ({"edit": "remove_experiment_field", "id": "x", "field": "scenarios"}, "p"),
    ({"edit": "remove_experiment_field", "id": "x", "field": "search"}, "q"),
    ({"edit": "remove_experiment", "id": "x"}, "q"),
    ({"edit": "set_path", "path": "/experiments/1/search/variables/0", "value": "r"}, "q"),
    ({"edit": "set_path", "path": "/experiments/1/search/variables/-", "value": "r"}, "r"),
    ({"edit": "remove_path", "path": "/experiments/1/search/variables/0"}, "q"),
    ({"edit": "set_path", "path": "/objectives/1/metric", "value": "a.wait"}, "a"),
    ({"edit": "set_path", "path": "/objectives/1", "value": {"metric": "a.wait"}}, "a"),
    ({"edit": "set_path", "path": "/objectives", "value": [{"metric": "a.wait"}]}, "a"),
    ({"edit": "set_setting", "id": "b", "path": "/pool", "value": "a"}, "a"),
    ({"edit": "set_setting", "id": "f", "path": "/rate", "value": "2 * a + $r"}, "a"),
    ({"edit": "set_setting", "id": "f", "path": "/rate", "value": "2 * a + $r"}, "r"),
    ({"edit": "add_component", "id": "d", "type": "flow", "params": {"rate": "a + $r"}}, "a"),
    ({"edit": "add_component", "id": "d", "type": "flow", "params": {"rate": "a + $r"}}, "r"),
]


@pytest.mark.parametrize(("change", "name"), CHANGED_USES)
def test_an_edit_keeps_the_uses_right(change: Json, name: str) -> None:
    """The uses are indexed before the change; what follows it reads them."""
    after = (
        {"edit": "remove_parameter", "id": name}
        if name in USED["parameters"]
        else {"edit": "rename_component", "id": name, "new_id": "c"}
    )
    edits = [{"edit": "rename_component", "id": "z", "new_id": "y"}, change, after]
    walked = steps(Walks(copy.deepcopy(USED)), edits)
    assert steps(Batch(copy.deepcopy(USED)), edits) == walked


@example(TWICE, RENAMED_ENDS)
@example(TWICE, LED_ELSEWHERE)
@example(TWICE, CONNECTED_AFTER_ITS_REMOVAL)
@example(TWICE, NAMED_BY_POSITION)
@example(TWICE, NEW_LIST)
@example(KEYED, ONTO_A_KEY)
@settings(max_examples=examples(400, at_most=10_000), deadline=None)
@given(models(broken=True) | models(broken=False), BATCHES)
def test_each_edit_does_and_refuses_what_the_walk_did(model: Json, edits: list[Json]) -> None:
    assert not check_edits(edits)
    walked = steps(Walks(copy.deepcopy(model)), edits)
    assert steps(Batch(copy.deepcopy(model)), edits) == walked


#: What the schema refuses in a model, and an edit that puts it right.
REPAIRS: list[tuple[Json, Json]] = [
    (
        {"components": [{"id": "a", "type": "sink", "params": {}, "ui": 1}]},
        {"edit": "set_ui", "id": "a", "ui": {}},
    ),
    (
        {"components": [{"id": "a", "type": "sink", "params": {}, "label": 1}]},
        {"edit": "set_label", "id": "a", "label": "A"},
    ),
    (
        {"components": [{"id": "a", "type": "sink", "params": {}, "label": 1}]},
        {"edit": "set_label", "id": "a", "label": None},
    ),
    ({"parameters": {"p": {"value": 1}}}, {"edit": "set_parameter", "id": "p", "type": "number"}),
    ({"parameters": {"p": {"value": 1}}}, {"edit": "remove_parameter", "id": "p"}),
    (
        {"format_version": "0.9", "parameters": {"p": {"value": 1, "type": "number", "unit": "s"}}},
        {"edit": "remove_parameter_field", "id": "p", "field": "unit"},
    ),
    (
        {"connections": [{"from": "a.out", "to": 1}]},
        {"edit": "connect", "from": "a.out", "to": "b.in"},
    ),
]


@pytest.mark.parametrize(("broken", "edit"), REPAIRS)
def test_an_edit_that_puts_a_model_right_leaves_no_problem(broken: Json, edit: Json) -> None:
    lists: Json = {"components": [], "connections": [], "experiments": []}
    model = {"format_version": "0.17", "meta": {"name": "N"}, "domain": "process", **lists}
    model |= copy.deepcopy(broken)
    problems = SchemaProblems(model)
    assert problems.count > 0
    edits_module._APPLY[edit["edit"]](Batch(model, problems), edit, TYPES)
    assert problems.count == 0


def _index_all(batch: Batch) -> None:
    """Makes every index the batch has not made yet."""
    experiments = batch.model.get("experiments")
    for entry in experiments if isinstance(experiments, list) else ():
        batch.first(entry.get("scenarios") if isinstance(entry, dict) else None, "")
    batch.first(batch.model.get("components"), "")
    batch.first(experiments, "")
    if isinstance(connections := batch.model.get("connections"), list):
        batch._ends(connections)
    batch._used(TYPES)


def _held(model: Json, path: Sequence[str | int]) -> Any:
    held: Any = model
    for step in path:
        held = held[step]
    return held


def contents(batch: Batch) -> Json:
    """The model as it stands, without what was removed, and what each index made says of it,
    with the entries of a list told by their positions."""
    found: Json = {}
    at: dict[int, int] = {}  # each entry's position among those still in its list, by identity

    def standing(name: str, items: Any) -> Any:
        if not isinstance(items, list):
            return items
        held: Any = batch._by_id.get(id(items))
        if name == "connections":
            held = batch._connections
        if held is not None:
            places = iter(lambda: held.position(len(left)), None)
            left: list[Any] = []
            left.extend(items[place] for place in places)
            items = left
        at.update({id(item): n for n, item in enumerate(items)})
        if held is not None and name != "connections":
            found[name] = {ident: [at[id(i)] for i in same] for ident, same in held._held.items()}
        return items

    lists = ("components", "connections", "experiments", "objectives", "constraints")
    model = {
        key: standing(key, value) if key in lists else value for key, value in batch.model.items()
    }
    if batch._parameters is not None:
        model["parameters"] = dict(batch._parameters.items())
    if isinstance(model.get("experiments"), list):
        model["experiments"] = [
            {**entry, "scenarios": standing(f"scenarios of {n}", entry["scenarios"])}
            if isinstance(entry, dict) and "scenarios" in entry
            else entry
            for n, entry in enumerate(model["experiments"])
        ]
    if (ends := batch._connections) is not None:
        for name, index in (("from", ends._from), ("at", ends._at)):
            found[name] = {
                key: [at[id(held[order])] for order in sorted(held)] for key, held in index.items()
            }
    if (uses := batch._uses) is not None:
        # A parameter's object, by its place among all that the components hold.
        values = [
            use
            for use in references(batch.model, TYPES)
            if use.how == "param" and at.get(id(_held(batch.model, use.path[:2]))) is not None
        ]
        at.update({id(_held(batch.model, use.path)): n for n, use in enumerate(values)})
        found["places"] = {
            " ".join(name): sorted(
                (p.kind, at[id(p.item)], p.path, p.how, p.uses) for p in held.values()
            )
            for name, held in uses._places.items()
        }
    return {**found, "model": json.dumps(model)}


def one_at_a_time(model: Json, edit: Json) -> str | None:
    """The simple way: ``edit`` on indexes made for it alone. What a refusal says, if any."""
    batch = Batch(model)
    refused = refusal(batch, edit)
    batch.settle()
    return refused


def refusal(batch: Batch, edit: Json) -> str | None:
    try:
        edits_module._APPLY[edit["edit"]](batch, edit, TYPES)
    except edits_module._Rejected as rejected:
        return f"{rejected.message} {rejected.hint}"
    return None


def check_kept(model: Json, edits: list[Json], *, all_made: bool) -> None:
    """After each of ``edits``, the indexes and counts a batch kept are those made anew.
    ``all_made``: every index is made before the first edit, not when an edit needs it."""
    kept_model, simple = copy.deepcopy(model), copy.deepcopy(model)
    problems = SchemaProblems(kept_model)
    batch = Batch(kept_model, problems)
    for edit in edits:
        if all_made:
            _index_all(batch)
        assert refusal(batch, edit) == one_at_a_time(simple, edit), edit
        kept = contents(batch)
        new = Batch(simple)
        _index_all(new)
        anew = contents(new)
        assert kept == {key: anew.get(key) for key in kept}, edit
        assert problems.count == problem_count(simple), edit
        assert (problems.count == 0) == (schema_pass(simple) == []), edit


@settings(max_examples=examples(250, at_most=5_000), deadline=None)  # about 50 ms each
@given(models(broken=True) | models(broken=False), BATCHES, st.booleans())
def test_the_indexes_kept_are_those_made_anew_after_every_edit(
    model: Json, edits: list[Json], all_made: bool
) -> None:
    check_kept(model, edits, all_made=all_made)


def _experiment(ident: str, *scenarios: str) -> Json:
    return {
        "id": ident,
        "length": "8 h",
        "scenarios": [{"id": name, "set": {"w": 2}} for name in scenarios],
    }


#: A model that passes, with a use of each kind.
SHOP: Json = {
    "format_version": "0.17",
    "meta": {"name": "Shop"},
    "domain": "process",
    "parameters": {name: {"value": 1, "type": "integer"} for name in "wp"},
    "components": [
        {"id": "a", "type": "sink", "params": {}},
        {"id": "till", "type": "server", "params": {"capacity": 1, "pool": "staff"}},
        {"id": "staff", "type": "pool", "params": {}},
        {"id": "f", "type": "flow", "params": {"rate": "a+1"}},
        {"id": "g", "type": "flow", "params": {"rate": "a*2"}},
        {"id": "z", "type": "sink", "params": {}},
    ],
    "connections": [{"from": "till.in", "to": "till.in"}],
    "experiments": [_experiment("e1", "s"), _experiment("e2", "t")],
    "objectives": [{"id": "m", "metric": "a.w", "sense": "minimize"}],
}


def _rename(old: str, new: str) -> Json:
    return {"edit": "rename_component", "id": old, "new_id": new}


_INDEXED = _rename("z", "y")  # makes the uses' index
_GONE = {"edit": "remove_scenario", "experiment_id": "e1", "id": "s"}
_UNUSED = {"edit": "remove_parameter", "id": "w"}
_BAD = {"edit": "set_path", "path": "/meta/bad", "value": 1}
_LABEL = {"edit": "set_label", "id": "a", "label": "A"}
#: Each way the review of PR #734 found an index to differ from the model.
FOUND: dict[str, list[Json]] = {
    "a removed scenario, then its experiment": [
        _INDEXED,
        _GONE,
        {"edit": "remove_experiment", "id": "e1"},
        _UNUSED,
    ],
    "a removed scenario, then its list set": [
        _INDEXED,
        _GONE,
        {"edit": "set_experiment", "id": "e1", "scenarios": []},
        _UNUSED,
    ],
    "a removed scenario, then its list removed": [
        _INDEXED,
        _GONE,
        {"edit": "remove_experiment_field", "id": "e1", "field": "scenarios"},
        _UNUSED,
    ],
    "the edit to blame after a removed scenario": [
        {"edit": "set_experiment", "id": "e1", "scenarios": [{"id": "s"}]},
        _GONE,
        {"edit": "remove_experiment", "id": "e1"},
        _LABEL,
        _BAD,
    ],
    "a setting removed after a rename": [
        _rename("staff", "people"),
        {"edit": "remove_setting", "id": "till", "path": "/pool"},
        _rename("people", "crew"),
    ],
    "a metric removed after a rename": [
        _INDEXED,
        {"edit": "remove_path", "path": "/objectives/0/metric"},
        _rename("a", "c"),
    ],
    "a connection from a block to itself": [_rename("till", "till.2")],
    "a new id with a dot in a metric": [
        _rename("a", "x.y"),
        _rename("staff", "x"),
        _rename("x", "k"),
    ],
    "a new id that is an expression": [
        _rename("a", "c + z"),
        _rename("z", "e"),
        _rename("staff", "c"),
        _rename("c", "k"),
    ],
    "a new id that is a parameter": [_rename("a", "$p"), {"edit": "remove_parameter", "id": "p"}],
    "an expression that becomes a list": [
        _INDEXED,
        {"edit": "set_setting", "id": "f", "path": "/rate", "value": ["a"]},
        _rename("a", "c"),
    ],
}


@pytest.mark.parametrize("all_made", [False, True])
@pytest.mark.parametrize("name", FOUND)
def test_the_indexes_stay_right_where_a_review_found_them_wrong(name: str, all_made: bool) -> None:
    check_kept(SHOP, FOUND[name], all_made=all_made)
    walked = steps(Walks(copy.deepcopy(SHOP)), FOUND[name])
    assert steps(Batch(copy.deepcopy(SHOP)), FOUND[name]) == walked
    check_as_walked(SHOP, FOUND[name])


def _placed(value: object, at: tuple[str | int, ...] = ()) -> Iterator[tuple[str | int, ...]]:
    yield at
    entries = (
        value.items()
        if isinstance(value, dict)
        else enumerate(value)
        if isinstance(value, list)
        else ()
    )
    for key, item in entries:
        yield from _placed(item, (*at, key))


#: A model of each domain, and an optimization model with every key the format gives one.
FORMS: list[Json] = [
    *(json.loads(raw) for raw in (*KINDS["model text"].valid(), *KINDS["agent model"].valid())),
    {
        "format_version": "0.18",
        "meta": {"name": "Every key"},
        "domain": "optimization",
        "sets": {"s": ["a", "b"], "t": {"alias": "s"}},
        "tables": {"cost": {"over": ["s"], "values": {"a": 1, "b": 2}}},
        "variables": [{"id": "x", "type": "integer", "over": ["s"], "lower": {"table": "cost"}}],
        "objective": {"sense": "minimize", "terms": [{"variable": "x", "coefficient": 1}]},
        "constraints": [
            {
                "id": "k",
                "for": ["s"],
                "op": "<=",
                "rhs": 1,
                "terms": [{"variable": "x", "index": []}],
            },
            {"id": "n", "op": "<=", "rhs": 1, "expression": {"+": [1, 2]}},
        ],
        "solver": {"time_limit": 1},
    },
]
KEYS = [*sorted(known_keys() - {"format_version", "domain"}), "x", "y"]
ANYTHING = st.sampled_from(
    [None, 1, 10**5000, "a", "2 1/h", [], ["a", 1], {}, {"alias": 1}, {"id": 1}]
)


@settings(max_examples=examples(400), deadline=None)
@given(st.data())
def test_a_change_at_any_place_changes_the_count_by_that_of_its_part(data: st.DataObject) -> None:
    """Of any key the format names and any it does not, in a file of any minor."""
    model = copy.deepcopy(data.draw(st.sampled_from(FORMS)))
    model["format_version"] = data.draw(st.sampled_from(["0.18", "0.5", "0.1", "9.0", 1]))
    problems = SchemaProblems(model)
    batch = Batch(model, problems)
    for _ in range(data.draw(st.integers(1, 6))):
        places = [at for at in _placed(model) if at and at[0] not in ("format_version", "domain")]
        if not places:
            return  # the steps before took out every key there was to change
        *above, key = data.draw(st.sampled_from(places))
        holder: Any = model
        for step in above:
            holder = holder[step]
        value = copy.deepcopy(data.draw(ANYTHING | st.sampled_from(places).map(lambda at: at[-1])))
        how = data.draw(st.sampled_from(["set", "add", "remove"]))
        if how == "add":
            key = len(holder) if isinstance(holder, list) else data.draw(st.sampled_from(KEYS))
        gone = how == "remove" and isinstance(holder, list)
        with batch.changing(WHOLE, model, *above, key, gone=gone):
            if how == "remove":
                del holder[key]
            elif isinstance(holder, list) and key == len(holder):
                holder.append(value)
            else:
                holder[key] = value
        assert problems.count == problem_count(model), (*above, key)
        assert (problems.count == 0) == (schema_pass(model) == [])


def outcome(model: Mapping[str, Any], edits: list[Json]) -> tuple[str, EditOutcome]:
    found = apply_edits(model, edits, TYPES)
    return json.dumps(found.model), found


def check_as_walked(model: Json, edits: list[Json]) -> None:
    before = json.dumps(model)
    found = outcome(model, edits)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(edits_module, "Batch", Walks)
        patch.setattr(edits_module, "_schema_culprit", culprit)
        assert found == outcome(model, edits)
    assert json.dumps(model) == before


@settings(max_examples=examples(200), deadline=None)
@given(models(broken=False) | models(broken=True), SHORT)
def test_a_batch_gives_the_model_or_the_issues_the_walk_gave(
    model: Json, edits: list[Json]
) -> None:
    check_as_walked(model, edits)
