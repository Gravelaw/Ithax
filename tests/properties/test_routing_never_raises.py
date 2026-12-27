"""Property: no routing model that is accepted makes PyVRP's adapter raise, but for a plan it
refuses (E524), and a plan it gives visits every stop once (``docs/specs/domains/routing.md``;
#627). The numbers are small, large and between, and any setting may be left out."""

import threading
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

import ithax.engines.routing.solver as solver
from ithax.engines.adapter import RunIssue
from ithax.engines.routing.adapter import PyvrpAdapter
from ithax.model.loading import load_document
from properties.documents import ROUTING_ENGINES
from properties.profiles import examples

AMOUNTS = st.sampled_from([0, 1, 2.5, 0.1, 40, 1e-9, 1e-10, 1e9, 1e12, 1e13, -1, 10**400])
TIMES = st.sampled_from(["0 s", "1 s", "5 min", "8 h", "20000 d", "1e12 s", "1e300 s", "1e-9 s"])
RATES = st.sampled_from(["0 1/h", "50 1/h", "1 1/s", "1e-9 1/s", "1e12 1/s", "1e-300 1/s"])
STOPS = ("a", "b", "c")


def some(**settings_of: st.SearchStrategy[Any]) -> st.SearchStrategy[dict[str, Any]]:
    return st.fixed_dictionaries({}, optional=settings_of)


def places(tables: bool) -> dict[str, st.SearchStrategy[Any]]:
    if not tables:
        return {}
    to = st.sampled_from(["yard", *STOPS])
    return {"distance_to": st.dictionaries(to, AMOUNTS), "time_to": st.dictionaries(to, TIMES)}


@st.composite
def models(draw: st.DrawFn) -> dict[str, Any]:
    ways = places(draw(st.booleans()))
    at = {"x": st.integers(-9, 9) | AMOUNTS, "y": st.integers(-9, 9)}

    def place(**more: st.SearchStrategy[Any]) -> dict[str, Any]:
        return draw(st.fixed_dictionaries(at, optional={**ways, **more}))

    stop = {"demand": AMOUNTS, "service": TIMES, "earliest": TIMES, "latest": TIMES}
    limits = {"capacity": AMOUNTS, "max_distance": AMOUNTS, "max_time": TIMES}
    shift = {"earliest": TIMES, "latest": TIMES, "speed": RATES}
    prices = {"fixed_cost": AMOUNTS, "distance_cost": AMOUNTS, "time_cost": RATES}
    van = {"start": "yard", "count": draw(st.sampled_from([1, 2, 10**15, 10**400]))}
    van |= draw(some(**limits, **shift, **prices))
    components = [
        {"id": "yard", "type": "depot", "params": place()},
        *({"id": name, "type": "stop", "params": place(**stop)} for name in STOPS),
        {"id": "van", "type": "vehicle", "params": van},
    ]
    head = {"format_version": "0.23", "meta": {"name": "Round"}, "domain": "routing"}
    return {**head, "components": components}


@settings(max_examples=examples(100), deadline=None)
@given(models())
def test_an_accepted_model_runs_or_is_refused_with_an_issue(document: dict[str, Any]) -> None:
    adapter = PyvrpAdapter()
    model = load_document(document, engines=ROUTING_ENGINES).model
    if model is None or adapter.validate(model):
        return
    with TemporaryDirectory() as name:
        folder = Path(name)
        adapter.translate(model, None, folder)
        short = partial(solver.solve, patience=50)
        try:
            with patch.object(solver, "solve", short):
                adapter.run(folder, lambda _: None, threading.Event(), 1)
        except RunIssue as refused:
            assert refused.issue.code == "E524"
            return
        found = adapter.collect(folder).solution
    assert found is not None
    if found["status"] == "feasible":
        visited = [visit["stop"] for route in found["routes"] for visit in route["visits"]]
        assert sorted(visited) == list(STOPS)
