"""The ``system_dynamics`` adapter on PySD through XMILE (spec 5 "System dynamics"; #440)."""

import copy
import json
import threading
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest

from ithax.engines.adapter import Progress, Results, RunIssue
from ithax.engines.registry import installed_adapters, select_adapter
from ithax.engines.system_dynamics.adapter import (
    INPUT_FILE,
    KNOWN_WARNINGS,
    PysdAdapter,
)
from ithax.engines.system_dynamics.xmile import NAMESPACE
from ithax.model.catalogue import SYSTEM_DYNAMICS_TYPES
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.runs.manager import run_experiment

ROOT = Path(__file__).resolve().parents[3]
SIR = json.loads(
    (ROOT / "benchmarks" / "spec_5" / "sir_system_dynamics" / "model.json").read_text("utf-8")
)


def sir(**experiment: Any) -> dict[str, Any]:
    document: dict[str, Any] = copy.deepcopy(SIR)
    document["experiments"][0].pop("record_interval", None)
    document["experiments"][0].update({"length": "20 d", "time_step": "0.25 d", **experiment})
    return document


def load(document: dict[str, Any]) -> Model:
    result = load_document(document)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return result.model


def run(document: dict[str, Any], workdir: Path) -> Results:
    adapter = PysdAdapter()
    adapter.translate(load(document), "base", workdir)
    adapter.run(workdir, lambda _: None, threading.Event(), 1)
    return adapter.collect(workdir)


def values(results: Results, scenario: str = "default") -> dict[str, float]:
    table = results.tables["replications"].to_pylist()
    return {row["metric"]: row["value"] for row in table if row["scenario"] == scenario}


def test_capabilities_are_the_catalogue_mit_and_in_process() -> None:
    capabilities = PysdAdapter().capabilities()
    assert capabilities.domains == ("system_dynamics",)
    assert dict(capabilities.component_types) == dict(SYSTEM_DYNAMICS_TYPES)
    assert (capabilities.licence, capabilities.invocation) == ("MIT", "in-process")
    assert capabilities.distribution == "pysd"
    assert capabilities.fidelities == ("standard",)


def test_the_adapter_is_discovered_for_the_domain() -> None:
    assert "pysd" in installed_adapters()
    selection = select_adapter("system_dynamics", None)
    assert selection.adapter is not None and selection.adapter.name == "pysd"


def test_translate_writes_xmile_with_engine_names(tmp_path: Path) -> None:
    PysdAdapter().translate(load(sir()), "base", tmp_path)
    root = ET.fromstring((tmp_path / "scenario-0.xmile").read_bytes())
    variables = root.find(f"{{{NAMESPACE}}}model/{{{NAMESPACE}}}variables")
    assert variables is not None
    names = [element.get("name") for element in variables]
    assert names == [
        "c_susceptible",
        "c_infected",
        "c_recovered",
        "c_ever_infected",
        "c_infection",
        "c__step_infection",
        "c_recovery",
        "c__step_recovery",
    ]
    infected = variables[1]
    ns = {"x": NAMESPACE}
    # Stocks move by the hidden step flows; the flows themselves are reported as auxes.
    assert [item.text for item in infected.findall("x:inflow", ns)] == ["c__step_infection"]
    assert [item.text for item in infected.findall("x:outflow", ns)] == ["c__step_recovery"]
    assert variables[4].tag == f"{{{NAMESPACE}}}aux"
    assert variables[5].findtext("x:eqn", namespaces=ns) == "c_infection * 0.25"
    specs = root.find("x:sim_specs", ns)
    assert specs is not None and specs.get("method") == "Euler"
    # The model runs in steps: 20 d at 1/4 d is 80 steps of 1 (review of PR #486).
    assert [specs.findtext(f"x:{key}", namespaces=ns) for key in ("start", "stop", "dt")] == [
        "0",
        "80",
        "1",
    ]
    # Parameters are written in as numbers.
    assert variables[4].findtext("x:eqn", namespaces=ns) == (
        "(0.5) * c_susceptible * c_infected / (1000.0)"
    )
    engine_input = json.loads((tmp_path / INPUT_FILE).read_text("utf-8"))
    assert engine_input["method"] == "Euler, step 1/4 d"


def test_the_step_reaches_pysd(tmp_path: Path) -> None:
    """PySD 3.14.3 ignored a step passed through ``params`` in the trial: the results at two
    steps differ, and Euler's error falls with the step."""
    coarse = values(run(sir(time_step="0.5 d"), tmp_path / "coarse"))
    fine = values(run(sir(time_step="0.125 d"), tmp_path / "fine"))
    assert coarse["infected.value.final"] != fine["infected.value.final"]


def test_every_record_from_zero_to_the_end(tmp_path: Path) -> None:
    results = run(sir(record_interval="1 d"), tmp_path)
    rows = [
        row for row in results.tables["timeseries"].to_pylist() if row["metric"] == "infected.value"
    ]
    assert [row["time_s"] for row in rows] == [day * 86_400.0 for day in range(21)]
    assert rows[0]["value"] == 1.0
    assert {row["unit"] for row in results.tables["timeseries"].to_pylist()} == {"1", "1/d"}


def test_statistics_and_their_units(tmp_path: Path) -> None:
    results = run(sir(), tmp_path)
    table = results.tables["replications"].to_pylist()
    infected = {row["metric"]: row for row in table if row["metric"].startswith("infected.")}
    assert list(infected) == [
        "infected.value.final",
        "infected.value.max",
        "infected.value.min",
        "infected.value.time_of_max",
        "infected.value.mean",
    ]
    assert infected["infected.value.time_of_max"]["unit"] == "s"
    assert infected["infected.value.min"]["value"] == 1.0
    flow = next(row for row in table if row["metric"] == "infection.value.final")
    assert flow["unit"] == "1/d"
    assert {row["replication"] for row in table} == {0}
    assert results.method == "Euler, step 1/4 d"


def test_each_scenario_has_its_parameter_values(tmp_path: Path) -> None:
    document = sir()
    document["experiments"][0]["scenarios"] = [
        {"id": "slow", "set": {"beta": 0.3}},
        {"id": "fast", "set": {"beta": 0.6}},
    ]
    results = run(document, tmp_path)
    slow, fast = values(results, "slow"), values(results, "fast")
    assert slow["infected.value.max"] < fast["infected.value.max"]


def test_a_run_in_chunks_equals_one_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    whole = run(sir(), tmp_path / "whole").tables["timeseries"]
    monkeypatch.setattr("ithax.engines.system_dynamics.adapter.CHUNK_STEPS", 7)
    progress: list[Progress] = []
    adapter = PysdAdapter()
    adapter.translate(load(sir()), "base", tmp_path / "chunks")
    adapter.run(tmp_path / "chunks", progress.append, threading.Event(), 1)
    assert adapter.collect(tmp_path / "chunks").tables["timeseries"].equals(whole)
    assert len(progress) > 2 and progress[-1].fraction == 1.0


def test_a_cancelled_run_writes_nothing(tmp_path: Path) -> None:
    adapter = PysdAdapter()
    adapter.translate(load(sir()), "base", tmp_path)
    cancel = threading.Event()
    cancel.set()
    adapter.run(tmp_path, lambda _: None, cancel, 1)
    with pytest.raises(FileNotFoundError):
        adapter.collect(tmp_path)


@pytest.mark.parametrize(
    "word", ["dt", "starttime", "stoptime", "integ", "smth1", "delay", "pulse"]
)
def test_ids_that_are_xmile_words_run(tmp_path: Path, word: str) -> None:
    """Spec 5 "Names in an engine's input": the adapter writes ``c_<id>``, so an id that
    XMILE gives a meaning runs."""
    document = sir()
    text = json.dumps(document).replace('"recovered"', f'"{word}"')
    document = dict(json.loads(text))
    results = run(document, tmp_path)
    assert f"{word}.value.final" in values(results)


def test_only_the_two_known_warnings_are_filtered() -> None:
    assert [module for _, module in KNOWN_WARNINGS] == [
        "pysd.py_backend.utils",
        "pysd.py_backend.output",
    ]


def test_a_run_through_the_manager_has_the_method_in_its_label(tmp_path: Path) -> None:
    outcome = run_experiment(PysdAdapter(), load(sir()), "base", tmp_path)
    assert outcome.state == "done" and outcome.summary is not None
    assert outcome.summary["fidelity_label"] == "Standard: Euler, step 1/4 d, 20 d"
    assert outcome.summary["replications"] == 1
    metric = outcome.summary["scenarios"]["default"]["metrics"]["infected.value.max"]
    assert metric["n"] == 1 and metric["half_width"] is None
    assert outcome.summary["warnings"] == []
    assert pq.read_table(tmp_path / "output" / "timeseries.parquet").num_rows > 0


# --- the review of PR #486 ---------------------------------------------------------------


def tank(rate: str, **experiment: Any) -> dict[str, Any]:
    """One stock filled by one flow, with ``rate``."""
    return {
        "format_version": "0.17",
        "meta": {"name": "Tank"},
        "domain": "system_dynamics",
        "time_unit": "s",
        "components": [
            {"id": "level", "type": "stock", "params": {"initial": "1"}},
            {"id": "fill", "type": "flow", "params": {"from": None, "to": "level", "rate": rate}},
        ],
        "experiments": [{"id": "base", "length": "3 s", "time_step": "1 s", **experiment}],
    }


def test_an_unused_parameter_is_never_converted(tmp_path: Path) -> None:
    """P1 4911649881: an unused quantity, or an unused whole number no float holds, made
    translate raise; only the parameters an expression names are converted."""
    document = tank("1")
    document["parameters"] = {
        "pause": {"type": "quantity", "value": "2 min"},
        "huge": {"type": "integer", "value": 10**400},
    }
    run(document, tmp_path)


def test_a_used_value_no_float_holds_is_e123() -> None:
    """P1 4911649889: it passed validation, then raised in translate."""
    document = tank("$huge")
    document["parameters"] = {"huge": {"type": "integer", "value": 1}}
    document["experiments"][0]["scenarios"] = [{"id": "big", "set": {"huge": 10**400}}]
    found = [(issue.code, issue.path) for issue in load_document(document).issues]
    assert found == [("E123", "/components/1/params/rate")]


def test_a_million_steps_keep_every_record(tmp_path: Path) -> None:
    """P2 4911649896: at a step of 0.1 s over 1e6 steps, PySD's float tolerance on times
    lost records (KeyError); the model now runs in whole steps."""
    document = tank("0.000001", length="100000 s", time_step="0.1 s", record_interval="0.1 s")
    results = run(document, tmp_path)
    rows = results.tables["timeseries"].to_pylist()
    assert len(rows) == 2 * 1_000_001  # every step, for two measures
    assert rows[1_000_000]["time_s"] == 100000.0
    assert values(results)["level.value.final"] == pytest.approx(1.1)


@pytest.mark.parametrize("rate", ["1 / (level - 1)", "ln(level - 1)", "exp(level * 1000)"])
def test_a_value_that_is_not_finite_stops_the_run_with_e409(rate: str, tmp_path: Path) -> None:
    """P2 4911649903: a division by zero raised, while ln(0) and an exponential beyond the
    floats wrote infinities; each now stops the run with E409, naming the time."""
    adapter = PysdAdapter()
    adapter.translate(load(tank(rate)), "base", tmp_path)
    with pytest.raises(RunIssue) as stopped:
        adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    assert stopped.value.issue.code == "E409"
    assert "at time 0 s" in stopped.value.issue.message


# --- the second review of PR #486 --------------------------------------------------------


def stopped(document: dict[str, Any], workdir: Path) -> RunIssue:
    adapter = PysdAdapter()
    adapter.translate(load(document), "base", workdir)
    with pytest.raises(RunIssue) as raised:
        adapter.run(workdir, lambda _: None, threading.Event(), 1)
    return raised.value


@pytest.mark.parametrize("rate", ["(0 - 8) ^ (1 / 3)", "(level - 2.5) ^ 0.5"])
def test_a_complex_value_stops_the_run_with_e409(rate: str, tmp_path: Path) -> None:
    """P1 4912154027: a negative number to a power that is not whole is complex in PySD, and
    the cast to float kept its real part, so the run ended done with wrong numbers."""
    issue = stopped(tank(rate), tmp_path).issue
    assert (issue.code, issue.component) == ("E409", "fill")
    assert "at time 0 s" in issue.message


@pytest.mark.parametrize("rate", ["1 / (time - 7)", "ln(7 - time)", "(7 - time) ^ 0.5 + 1"])
def test_e409_names_the_step_and_component_between_records(rate: str, tmp_path: Path) -> None:
    """P2 4912154041: a failure mid-chunk and between records (records every 5 s, failure
    at 7 s or 8 s) is reported at its own step and component, raised or not."""
    issue = stopped(tank(rate, length="10 s", record_interval="5 s"), tmp_path).issue
    assert (issue.code, issue.component) == ("E409", "fill")
    expected = "at time 8 s" if "^" in rate else "at time 7 s"
    assert expected in issue.message, issue.message


def test_time_is_the_grid_time_correctly_rounded(tmp_path: Path) -> None:
    """P2 4912154053: time was TIME * 0.1, and 6 * 0.1 is 0.6000000000000001, so a pulse
    while time <= 0.6 ended a step early. It is now TIME * 1 / 10, the grid time."""
    document = tank("if_then_else(time <= 0.6, 1, 0)", length="1 s", time_step="0.1 s")
    document["experiments"][0]["record_interval"] = "0.1 s"
    rows = run(document, tmp_path).tables["timeseries"].to_pylist()
    level = [row["value"] for row in rows if row["metric"] == "level.value"]
    # Filled at 1 per second for the 7 steps from 0 to 0.6 s inclusive: 1 + 0.7.
    assert level[-1] == pytest.approx(1.7)
