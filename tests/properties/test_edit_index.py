"""Property: a batch of edits gives the model and the issues it gave when every edit found
things by walking the model (#701).

``Walks`` is that walk, kept here as the oracle: ``ithax.model.edit_index.Batch`` with every
lookup, removal and connection done on the lists themselves, as the edits did before the
indexes. Models hold repeated ids, entries that are not objects, ids and ends that are not
text, and lists that are absent or of the wrong kind. The models are compared as JSON text,
so the order of entries and keys counts.
"""

import copy
import json
from collections.abc import Mapping
from typing import Any

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

import ithax.model.edits as edits_module
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.edit_index import Batch, component_of
from ithax.model.edits import EDIT_KINDS, EditOutcome, apply_edits, check_edits
from properties.profiles import examples

Json = dict[str, Any]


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

    def forget_connections(self) -> None:
        pass

    def settle(self) -> None:
        pass

    def settle_list(self, items: object) -> None:
        pass


def test_the_oracle_walks_for_every_operation() -> None:
    """An operation added to ``Batch`` and not here would be compared with itself."""
    operations = {name for name in vars(Batch) if not name.startswith("_")}
    assert operations == {name for name in vars(Walks) if not name.startswith("_")}


# --- models and edits over a few names, so that they meet ----------------------------------

NAMES = st.sampled_from(["a", "b", "c", "d"])
NOT_TEXT = st.sampled_from([None, 1, True, ["a"], {"a": 1}])
NOT_OBJECTS = st.sampled_from([None, 3, "a", ["a"], []])
ENDS = st.builds("{}{}".format, NAMES, st.sampled_from([".out", ".in", ".out", ".in", "", ".x.y"]))
PARAMETERS = st.sampled_from(["p", "q"])
SETS = st.dictionaries(PARAMETERS, st.integers(1, 3), max_size=2)
SEARCHES = st.just({"objective": "wait", "variables": ["p"], "budget": 5, "replications": 5})


def often(usual: st.SearchStrategy[Any], other: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    return st.integers(0, 7).flatmap(lambda drawn: other if drawn == 7 else usual)


def entries(item: st.SearchStrategy[Any], broken: bool, most: int = 6) -> st.SearchStrategy[Any]:
    return st.lists(often(item, NOT_OBJECTS) if broken else item, max_size=most)


def components(ids: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    server = st.fixed_dictionaries(
        {"capacity": st.integers(1, 3) | st.builds(lambda p: {"$param": p}, PARAMETERS)},
        optional={"pool": NAMES},
    )
    return st.builds(
        lambda ident, kind, params: {"id": ident, "type": kind, "params": params},
        ids,
        st.sampled_from(["server", "sink"]),
        server | st.just({}),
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
    if broken:
        lists = {key: often(value, NOT_OBJECTS) for key, value in lists.items()}
    head = {
        "format_version": st.just("0.17"),
        "meta": st.just({"name": "Index"}),
        "domain": st.just("process"),
        "parameters": st.just({n: {"value": 1, "type": "integer", "max": 9} for n in "pq"}),
    }
    if broken:
        return st.fixed_dictionaries(head, optional=lists)
    return st.fixed_dictionaries({**head, **lists})


def _edit(kind: str, **fields: st.SearchStrategy[Any]) -> st.SearchStrategy[Json]:
    return st.fixed_dictionaries({"edit": st.just(kind), **fields})


SCENARIOS = st.lists(st.builds(lambda i, v: {"id": i, "set": v}, NAMES, SETS), max_size=3)
SEARCH_PATHS = st.builds("/experiments/{}/search".format, st.integers(0, 3))
EDITS: dict[str, st.SearchStrategy[Json]] = {
    "add_component": _edit(
        "add_component", id=NAMES, type=st.sampled_from(["server", "sink"]), params=st.just({})
    ),
    "remove_component": _edit("remove_component", id=NAMES),
    "rename_component": _edit("rename_component", id=NAMES, new_id=NAMES),
    "set_setting": _edit(
        "set_setting", id=NAMES, path=st.sampled_from(["/capacity", "/pool"]), value=NAMES
    ),
    "remove_setting": _edit("remove_setting", id=NAMES, path=st.just("/pool")),
    "connect": _edit("connect", **{"from": ENDS, "to": ENDS}),
    "disconnect": _edit("disconnect", **{"from": ENDS}),
    "set_parameter": _edit(
        "set_parameter", id=PARAMETERS, value=st.integers(1, 9), type=st.just("integer")
    ),
    "remove_parameter_field": _edit("remove_parameter_field", id=PARAMETERS, field=st.just("max")),
    "remove_parameter": _edit("remove_parameter", id=PARAMETERS),
    "set_experiment": _edit("set_experiment", id=NAMES, seed=st.integers(0, 9))
    | _edit("set_experiment", id=NAMES, scenarios=often(SCENARIOS, NOT_OBJECTS)),
    "remove_experiment_field": _edit(
        "remove_experiment_field", id=NAMES, field=st.sampled_from(["scenarios", "seed"])
    ),
    "remove_experiment": _edit("remove_experiment", id=NAMES),
    "set_scenario": _edit("set_scenario", experiment_id=NAMES, id=NAMES, set=SETS),
    "remove_scenario": _edit("remove_scenario", experiment_id=NAMES, id=NAMES),
    "set_path": _edit("set_path", path=SEARCH_PATHS, value=SEARCHES),
    "remove_path": _edit("remove_path", path=SEARCH_PATHS),
    "set_ui": _edit("set_ui", id=NAMES, ui=st.builds(lambda x: {"x": x}, st.integers(0, 9))),
    "set_label": _edit("set_label", id=NAMES, label=st.sampled_from(["Till", None])),
}
BATCHES = st.lists(st.sampled_from(EDIT_KINDS).flatmap(EDITS.__getitem__), min_size=8, max_size=25)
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


def steps(batch: Batch, edits: list[Json]) -> tuple[str, list[tuple[int, str, str]]]:
    """The model after ``edits``, leaving out those refused, and what each refusal says. An
    edit refused after it changed something keeps the change, as within a batch."""
    refused = []
    for index, edit in enumerate(edits):
        try:
            edits_module._APPLY[edit["edit"]](batch, edit, PROCESS_TYPES)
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


@example(TWICE, RENAMED_ENDS)
@example(TWICE, LED_ELSEWHERE)
@example(TWICE, CONNECTED_AFTER_ITS_REMOVAL)
@example(TWICE, NAMED_BY_POSITION)
@example(TWICE, NEW_LIST)
@settings(max_examples=examples(400), deadline=None)
@given(models(broken=True) | models(broken=False), BATCHES)
def test_each_edit_does_and_refuses_what_the_walk_did(model: Json, edits: list[Json]) -> None:
    assert not check_edits(edits)
    walked = steps(Walks(copy.deepcopy(model)), edits)
    assert steps(Batch(copy.deepcopy(model)), edits) == walked


def outcome(model: Mapping[str, Any], edits: list[Json]) -> tuple[str, EditOutcome]:
    found = apply_edits(model, edits, PROCESS_TYPES)
    return json.dumps(found.model), found


@settings(max_examples=examples(200), deadline=None)
@given(models(broken=False) | models(broken=True), SHORT)
def test_a_batch_gives_the_model_or_the_issues_the_walk_gave(
    model: Json, edits: list[Json]
) -> None:
    before = json.dumps(model)
    found = outcome(model, edits)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(edits_module, "Batch", Walks)
        assert found == outcome(model, edits)
    assert json.dumps(model) == before
