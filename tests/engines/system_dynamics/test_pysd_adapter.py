"""The ``system_dynamics`` adapter on PySD through XMILE (spec 5 "System dynamics"; #440)."""

import ast
import copy
import json
import threading
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest

from ithax.engines.adapter import Progress, Results, RunIssue
from ithax.engines.registry import installed_adapters, select_adapter
from ithax.engines.system_dynamics.adapter import (
    INPUT_FILE,
    KNOWN_WARNINGS,
    PysdAdapter,
    _passes,
    _run_scenario,
)
from ithax.engines.system_dynamics.checked import NUMPY_FUNCTIONS, TooDeep, checked_source
from ithax.engines.system_dynamics.xmile import NAMESPACE
from ithax.model.catalogue import SYSTEM_DYNAMICS_TYPES
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.sd_expressions import MAX_DEPTH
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
        # Third review of PR #486: each stock's initial value is a hidden auxiliary, so a
        # failure there names its stock, and c__seen has every component computed at every
        # step.
        *(f"c__initial_{stock}" for stock in ("susceptible", "infected", "recovered")),
        "c__seen",
        "c__seen_each",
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
    """PySD 3.15.0 ignores a step passed through ``params``, as 3.14.3 did: the results at two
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
    # 0 once, as the first scenario starts (spec 1 "Engine contract", #739).
    assert [report.fraction for report in progress].count(0.0) == 1 and progress[0].fraction == 0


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


def test_only_the_one_known_warning_is_filtered() -> None:
    assert [module for _, module in KNOWN_WARNINGS] == ["pysd.py_backend.utils"]


def test_a_run_through_the_manager_has_the_method_in_its_label(tmp_path: Path) -> None:
    outcome = run_experiment(PysdAdapter(), load(sir()), "base", tmp_path)
    assert outcome.state == "done" and outcome.summary is not None
    assert outcome.summary["fidelity_label"] == "Standard: Euler, step 1/4 d, 20 d"
    assert outcome.summary["replications"] == 1
    metric = outcome.summary["scenarios"]["default"]["metrics"]["infected.value.max"]
    assert metric["n"] == 1 and metric["half_width"] is None
    assert [warning["code"] for warning in outcome.summary["warnings"]] == ["W212"]  # 1/4 d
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
    lost records (KeyError); the model now runs in whole steps. Records every 1000 s keep
    the test cheap and gated (seventh review of PR #486): the adapter as it was at b4f5755
    still raised the KeyError at this length, and gave every record at 800,000 steps."""
    document = tank("0.000001", length="100000 s", time_step="0.1 s", record_interval="1000 s")
    results = run(document, tmp_path)
    rows = results.tables["timeseries"].to_pylist()
    assert len(rows) == 2 * 101  # every record, for two measures
    assert rows[100]["time_s"] == 100000.0
    assert values(results)["level.value.final"] == pytest.approx(1.1)


# --- the second review of PR #486 --------------------------------------------------------


def test_time_is_the_grid_time_correctly_rounded(tmp_path: Path) -> None:
    """P2 4912154053: time was TIME * 0.1, and 6 * 0.1 is 0.6000000000000001, so a pulse
    while time <= 0.6 ended a step early. It is now TIME * 1 / 10, the grid time."""
    document = tank("if_then_else(time <= 0.6, 1, 0)", length="1 s", time_step="0.1 s")
    document["experiments"][0]["record_interval"] = "0.1 s"
    rows = run(document, tmp_path).tables["timeseries"].to_pylist()
    level = [row["value"] for row in rows if row["metric"] == "level.value"]
    # Filled at 1 per second for the 7 steps from 0 to 0.6 s inclusive: 1 + 0.7.
    assert level[-1] == pytest.approx(1.7)


# --- the third review of PR #486: every case of the class, in one place ------------------


def tank_with(
    rate: str = "1",
    initial: str = "1",
    watch: str | None = None,
    parameters: dict[str, Any] | None = None,
    **experiment: Any,
) -> dict[str, Any]:
    """``tank`` with the stock's ``initial``, an auxiliary ``watch`` no flow uses, and
    parameters."""
    document = tank(rate, **experiment)
    document["components"][0]["params"]["initial"] = initial
    if watch is not None:
        document["components"] += [
            {"id": "a_b", "type": "auxiliary", "params": {"equation": "level"}},
            {"id": "a__b", "type": "auxiliary", "params": {"equation": watch}},
        ]
    document["parameters"] = parameters or {}
    return document


TEN: dict[str, Any] = {"length": "10 s", "record_interval": "5 s"}
#: Every reviewer case of E409, all three rounds: the model, then the component and time.
NOT_FINITE: dict[str, tuple[dict[str, Any], str, str]] = {
    # First round (4911649903): raised, or wrote infinities.
    "division by zero": (tank_with("1 / (level - 1)"), "fill", "0 s"),
    "ln of 0": (tank_with("ln(level - 1)"), "fill", "0 s"),
    "exp beyond the floats": (tank_with("exp(level * 1000)"), "fill", "0 s"),
    # Second round (4912154027, 4912154041): complex values; between records.
    "complex constant": (tank_with("(0 - 8) ^ (1 / 3)"), "fill", "0 s"),
    "complex from a stock": (tank_with("(level - 2.5) ^ 0.5"), "fill", "0 s"),
    "division between records": (tank_with("1 / (time - 7)", **TEN), "fill", "7 s"),
    "ln between records": (tank_with("ln(7 - time)", **TEN), "fill", "7 s"),
    "complex between records": (tank_with("(7 - time) ^ 0.5 + 1", **TEN), "fill", "8 s"),
    # Third round: initial values (P1 line 195).
    "initial divides by time": (tank_with(initial="1 / time"), "level", "0 s"),
    "initial beyond the floats": (tank_with(initial="10 ^ 400"), "level", "0 s"),
    "initial divides by a parameter": (
        tank_with(
            initial="$n / $d",
            parameters={
                "n": {"type": "number", "value": 1},
                "d": {"type": "number", "value": 0},
            },
        ),
        "level",
        "0 s",
    ),
    # Third round: hidden intermediate values (P1 line 272).
    "infinity hidden by min": (tank_with("min(1e308 * 10, 1)"), "fill", "0 s"),
    "infinity hidden by abs": (tank_with("abs(0 - 1e308 * 10) * 0"), "fill", "0 s"),
    "infinity hidden by a division": (tank_with("1 / (1e308 * 10)"), "fill", "0 s"),
    "complex hidden by a comparison": (
        tank_with("if_then_else((0 - 8) ^ (1 / 3) > 0, 1, 0)"),
        "fill",
        "0 s",
    ),
    "not a number hidden by max": (tank_with("max(1e308 * 10 - 1e308 * 10, 0)"), "fill", "0 s"),
    "a stock beyond the floats": (tank_with("1e308"), "level", "2 s"),
    # Fourth review (P2 4915059851): the hidden step amount names its flow.
    "a step amount beyond the floats": (
        tank_with("1e308", length="20 s", time_step="10 s"),
        "fill",
        "0 s",
    ),
    # Third round: an auxiliary no flow uses, at any step (P2 line 258); its id has a
    # double underscore, which PySD's Python name drops (P2 line 312).
    "unused auxiliary, records every 1 s": (
        tank_with(watch="1 / (level - 13)", length="20 s", record_interval="1 s"),
        "a__b",
        "12 s",
    ),
    "unused auxiliary, records every 5 s": (
        tank_with(watch="1 / (level - 13)", length="20 s", record_interval="5 s"),
        "a__b",
        "12 s",
    ),
}


@pytest.mark.parametrize("case", sorted(NOT_FINITE))
def test_every_value_that_is_not_finite_stops_the_run_with_e409(case: str, tmp_path: Path) -> None:
    """Rule 8's check for the class: each case, through ``run_experiment``, stops with E409
    naming its component and the time of its step; never "done" and never another
    exception."""
    document, component, time = NOT_FINITE[case]
    with pytest.raises(RunIssue) as raised:
        run_experiment(PysdAdapter(), load(document), "base", tmp_path)
    issue = raised.value.issue
    assert (issue.code, issue.component) == ("E409", component), issue.message
    assert f"at time {time}," in issue.message, issue.message


def test_the_checked_module_leaves_no_operation_unchecked(tmp_path: Path) -> None:
    """The check for the next case of the class: in the module that runs, a model using
    every operator and function has no arithmetic outside ``operation`` and no numpy call
    outside ``value``, and each numpy function PySD writes is one ``checked`` knows."""
    rate = "min(1, 2) + max(1, 2) * exp(0) - ln(1) / abs(0 - 1) ^ if_then_else(1 < 2, 1, 0)"
    document = tank_with(rate, watch="-level")
    run_experiment(PysdAdapter(), load(document), "base", tmp_path)
    tree = ast.parse((tmp_path / "checked-scenario-0.py").read_text("utf-8"))
    wrapped = {
        id(node.args[0])
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_ithax_value"
    }
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "np"
    ]
    assert {call.func.attr for call in calls if isinstance(call.func, ast.Attribute)} == set(
        NUMPY_FUNCTIONS
    )
    assert all(id(call) in wrapped for call in calls)
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.BinOp)]


# --- the fourth review of PR #486 ---------------------------------------------------------


def test_a_thousand_components_and_a_thousand_terms_run(tmp_path: Path) -> None:
    """P1 4915059817: c__seen_each, and any long sum, became a call nest as deep as
    the sum, past Python's limits at 199 terms; a run of operations is now one ``fold``,
    and c__seen_each a balanced sum."""
    document = tank_with(" + ".join(["1"] * 1000))
    document["components"] += [
        {"id": f"a{index}", "type": "auxiliary", "params": {"equation": "level"}}
        for index in range(998)
    ]
    outcome = run_experiment(PysdAdapter(), load(document), "base", tmp_path)
    assert outcome.state == "done" and outcome.summary is not None
    metric = outcome.summary["scenarios"]["default"]["metrics"]["level.value.final"]
    assert metric["mean"] == 1 + 1000 * 3


@pytest.mark.parametrize(
    "nest",
    [
        lambda depth: "(" * depth + "level" + ")" * depth,
        lambda depth: "abs(" * depth + "level" + ")" * depth,
        lambda depth: "max(1, " * depth + "level" + ")" * depth,
        lambda depth: "-" * depth + "level",
        lambda depth: " ^ ".join(["1"] * (depth + 1)),
    ],
    ids=["parentheses", "calls", "two-argument calls", "minus", "powers"],
)
def test_the_deepest_nesting_runs_and_one_more_is_e404(nest: Any, tmp_path: Path) -> None:
    """P2 4915059864: 64 levels passed validation, but PySD raised RecursionError
    from 40 nested calls; the bound is now 32, which each kind of nesting runs at when
    nested bare."""
    outcome = run_experiment(PysdAdapter(), load(tank_with(nest(MAX_DEPTH))), "base", tmp_path)
    assert outcome.state == "done"
    deeper = [issue.code for issue in load_document(tank_with(nest(MAX_DEPTH + 1))).issues]
    assert deeper == ["E404"]


# --- the fifth review of PR #486: the class, an engine that cannot take the model ---------


def chain_of(count: int) -> dict[str, Any]:
    """``fill`` needs ``a0``, which needs ``a1``, and so on ``count`` components long."""
    document = tank_with("a0")
    document["components"] += [
        {
            "id": f"a{index}",
            "type": "auxiliary",
            "params": {"equation": f"a{index + 1} + 1" if index < count - 1 else "level"},
        }
        for index in range(count)
    ]
    return document


@pytest.mark.parametrize(
    "document",
    [tank_with(" + ".join(["1"] * 10_000)), chain_of(1000)],
    ids=["a sum of 10,000 terms", "a chain of 1,000 components"],
)
def test_a_model_too_deep_for_the_engine_stops_with_e411(
    document: dict[str, Any], tmp_path: Path
) -> None:
    """Both load and validate, but PySD's translation, or CPython compiling PySD's module,
    raised RecursionError: an engine crash. It is now E411, an issue."""
    with pytest.raises(RunIssue) as raised:
        run_experiment(PysdAdapter(), load(document), "base", tmp_path)
    assert raised.value.issue.code == "E411"
    assert "nested too deeply or is too long" in raised.value.issue.message


@pytest.mark.parametrize("depth", [24, MAX_DEPTH])
def test_calls_around_runs_of_operations_run_to_the_bound(depth: int, tmp_path: Path) -> None:
    """P2 of the sixth review: with runs of up to 8 operations kept as nested calls, the
    checked module nested up to ten times deeper than this expression; every run of two or
    more is now one ``fold``, so it runs, at 24 levels and at the bound."""
    rate = "abs(" * depth + "level" + (" + 1" * 8 + ")") * depth
    outcome = run_experiment(PysdAdapter(), load(tank_with(rate)), "base", tmp_path)
    assert outcome.state == "done"


DEEP = "-" * 600 + "1"  # CPython parses it; a walk of its tree passes the recursion limit


@pytest.mark.parametrize(
    ("source", "name"),
    [
        (f'@component.add(name="c_a")\ndef c_a():\n    return {DEEP}\n', "c_a"),
        (f'@component.add(units="1")\ndef c_a():\n    return {DEEP}\n', None),
        (f"@cache\ndef helper():\n    return {DEEP}\n", None),
        (f"x = {DEEP}\n", None),
        ("x = " + "(" * 300 + "1" + ")" * 300 + "\n", None),  # past CPython's own parser
    ],
    ids=["a named component", "no name", "another function", "no function", "unparsed"],
)
def test_a_module_too_deep_for_cpython_names_the_component_it_can(
    source: str, name: str | None
) -> None:
    with pytest.raises(TooDeep) as raised:
        checked_source(source)
    assert raised.value.name == name


def test_an_operation_that_makes_no_new_float_is_left_as_written() -> None:
    assert checked_source("x = 7 % (a + b)\n").endswith("x = 7 % _ithax_operation('Add', a, b)\n")


# --- a step that is too long (#805) and values between records (#808) ---------------------


def emptying(rate: float, **experiment: Any) -> dict[str, Any]:
    """One stock of 100 that empties at ``rate`` per second of what it holds."""
    document = tank(f"0 - {rate!r} * level", **{"length": "10 s", **experiment})
    document["components"][0]["params"]["initial"] = "100"
    return document


def warnings_of(document: dict[str, Any], workdir: Path) -> list[Any]:
    outcome = run_experiment(PysdAdapter(), load(document), "base", workdir)
    assert outcome.state == "done" and outcome.summary is not None
    found: list[Any] = outcome.summary["warnings"]
    return found


def test_a_step_that_moves_the_key_numbers_warns_and_gives_both(tmp_path: Path) -> None:
    """SYS-1: Euler at a step of 0.25 s ends a stock that empties at 10 a second at 1.1e9."""
    document = emptying(10, time_step="0.25 s", record_interval="1 s")
    document["experiments"][0]["scenarios"] = [{"id": "one", "set": {}}, {"id": "two", "set": {}}]
    [warning] = warnings_of(document, tmp_path)
    assert (warning["code"], warning["severity"]) == ("W212", "warning")
    assert warning["path"] == "/experiments/0/time_step"
    message = warning["message"]
    assert "Euler, step 1/4 s" in message
    assert "is 1.106e+09, and" in message and "at half the step" in message
    assert "scenario 'one'" in message and "scenario 'two'" in message
    # 1 + 1.5 of the stock a step, wanted at a tenth: 25 times shorter, 40 on the 2-4-5 scale.
    assert "by 40, to 0.00625 s" in warning["hint"]
    assert warnings_of(emptying(10, time_step="0.00625 s"), tmp_path / "short") == []


def test_a_short_step_warns_of_nothing(tmp_path: Path) -> None:
    assert warnings_of(emptying(10, time_step="0.001 s"), tmp_path) == []


def test_a_model_that_switches_in_time_does_not_warn(tmp_path: Path) -> None:
    """A supply that is on until 5 s fills the same at either step, though its flow jumps."""
    rate = "if_then_else(time < 5, 2, 0)"
    document = tank(rate, length="100 s", time_step="0.25 s", record_interval="1 s")
    assert warnings_of(document, tmp_path) == []


def test_a_pulse_no_step_falls_in_warns(tmp_path: Path) -> None:
    """#1024: a dose of 100 a second from 1.3 to 1.35 s is worth 5, and a run at 0.25 s has
    none of it, nor has one at half of that."""
    dose = "if_then_else(time < 1.3, 0, if_then_else(time < 1.35, $dose, 0))"
    document = tank(dose, time_step="0.25 s")
    document["parameters"] = {"dose": {"type": "number", "value": 100}}
    [warning] = warnings_of(document, tmp_path)
    assert (warning["code"], warning["path"]) == ("W212", "/experiments/0/time_step")
    assert "'fill' has a value of its own between 1.3 and 1.35 s" in warning["message"]
    assert "no step falls there" in warning["message"]
    # The pulse is a fifth of the step, and ten steps are wanted in it.
    assert "by 50, to 0.005 s" in warning["hint"]
    document["experiments"][0]["time_step"] = "0.005 s"
    assert warnings_of(document, tmp_path / "short") == []


@pytest.mark.parametrize(
    "rate",
    [
        # 0.7 + 0.1 is a hair below 0.8, and 0.1 + 0.2 a hair above 0.3.
        "if_then_else(time < 0.7 + 0.1, 1, 0) + if_then_else(time >= 0.8, 1, 0)",
        "if_then_else(time <= 0.1 + 0.2, 1, 0) + if_then_else(time > 0.3, 1, 0)",
        # A sum 1,000 levels deep on one side of a comparison.
        "if_then_else(time < 0" + " + 0.001" * 1000 + ", 1, 1)",
    ],
)
def test_one_time_written_in_two_ways_is_no_pulse(rate: str, tmp_path: Path) -> None:
    assert warnings_of(tank(rate, time_step="0.05 s", length="2 s"), tmp_path) == []


@pytest.mark.parametrize(
    ("rate", "time"),
    [
        ("if_then_else(time == 1.3, 5, 0)", "1.3"),
        ("if_then_else(time == 1, 5, 0)", "1"),  # on a step, where halving halves its worth
        ("if_then_else(time == 1.3, 5, 0) - 3 * level", "1.3"),
    ],
)
def test_a_value_at_one_time_is_told_to_last(rate: str, time: str, tmp_path: Path) -> None:
    """No step mends it: the value lasts one step, so its worth falls with the step, and a much
    shorter one would divide the value away together with the warning."""
    [warning] = warnings_of(tank(rate, time_step="0.25 s"), tmp_path)
    if time == "1.3":
        assert "'fill' has a value of its own at 1.3 s" in warning["message"]
    assert f"'fill' gives a value at one time only, {time} s." in warning["hint"]
    assert "If that is a pulse, give it a start and an end" in warning["hint"]


def test_a_guard_at_one_time_does_not_hide_that_the_step_is_too_long(tmp_path: Path) -> None:
    """The rate at 0 s keeps the rest from dividing by zero; what moves is the growth."""
    rate = "if_then_else(time == 0, 1, (1 - exp(-time)) / time) + 2 * level"
    [warning] = warnings_of(tank(rate, time_step="0.25 s"), tmp_path)
    assert (
        "If it only guards that time, as against dividing by zero, divide the exp"
        in (warning["hint"])
    )


def test_a_short_pulse_s_ends_are_told_apart(tmp_path: Path) -> None:
    rate = "if_then_else(time < 1.3, 0, if_then_else(time < 1.300001, 5, 0))"
    [warning] = warnings_of(tank(rate, time_step="0.25 s"), tmp_path)
    assert "between 1.3 and 1.300001 s" in warning["message"]
    assert warning["hint"].endswith("can be trusted once this warning is gone.")


def test_a_difference_that_is_only_rounding_does_not_warn(tmp_path: Path) -> None:
    """A flow that balances to 0 is 1e-17 at one step and 0 at the other."""
    rate = "1000 * (0.1 + 0.2 - 0.3) + if_then_else(level > 1.05, 1e-16, 0)"
    assert warnings_of(tank(rate, time_step="0.1 s"), tmp_path) == []


def test_a_run_that_stops_at_half_the_step_says_so(tmp_path: Path) -> None:
    """At 1 s no step falls at 1.5 s, where the rate divides by zero; at half of it one does."""
    [warning] = warnings_of(tank("1 / (time - 1.5)", time_step="1 s"), tmp_path)
    assert warning["code"] == "W212"
    assert "at half the step the run stops: " in warning["message"]
    assert "at time 1.5 s" in warning["message"]
    assert "Divide" not in warning["hint"]  # a shorter step would meet it too


@pytest.mark.parametrize("chunk", [40_000, 101, 7])
def test_e409_says_the_step_is_too_long_when_the_values_swung(
    chunk: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SYS-16: a stock that empties too fast for the step was blamed on a division by zero."""
    monkeypatch.setattr("ithax.engines.system_dynamics.adapter.CHUNK_STEPS", chunk)
    with pytest.raises(RunIssue) as raised:
        run(emptying(50, length="1000 s"), tmp_path)
    issue = raised.value.issue
    assert (issue.code, issue.path) == ("E409", "/experiments/0/time_step")
    assert "the step is too long" in issue.message and "step of 1 s" in issue.message
    assert "division" not in issue.message
    assert issue.hint == "Divide the experiment's 'time_step' by 100, to 0.01 s."


def test_e409_keeps_its_words_when_the_values_only_grew(tmp_path: Path) -> None:
    with pytest.raises(RunIssue) as raised:
        run(tank("level * 10", length="1000 s"), tmp_path)
    assert "division by zero" in raised.value.issue.message


def test_a_pulse_between_two_records_is_in_the_statistics(tmp_path: Path) -> None:
    """SYS-4: 400 a day for one step puts 100 in the stock, and the flow said 0 and 0."""
    document = tank(
        "if_then_else(time >= 2.25, if_then_else(time < 2.5, 400, 0), 0)",
        length="10 s",
        time_step="0.25 s",
        record_interval="1 s",
    )
    document["components"][0]["params"]["initial"] = "0"
    results = run(document, tmp_path)
    found = values(results)
    assert found["level.value.final"] == 100.0
    assert (found["fill.value.max"], found["fill.value.mean"]) == (400.0, 10.0)
    assert found["fill.value.time_of_max"] == 2.25
    curve = [
        row["value"]
        for row in results.tables["timeseries"].to_pylist()
        if row["metric"] == "fill.value"
    ]
    assert curve == [0.0] * 11
    assert results.warnings == []


def cycle(*others: dict[str, Any]) -> dict[str, Any]:
    """Two stocks in a cycle of 10 s, at the step of a new project."""
    document = tank("0.6283185307179586 * other", length="20 s", time_step="0.25 s")
    document["components"] += [
        {"id": "other", "type": "stock", "params": {"initial": "0"}},
        {
            "id": "pull",
            "type": "flow",
            "params": {"from": "other", "to": None, "rate": "0.6283185307179586 * level"},
        },
        *others,
    ]
    return document


@pytest.mark.parametrize(
    "other",
    [
        {"id": "avogadro", "type": "auxiliary", "params": {"equation": "6.022e23"}},
        {"id": "money", "type": "stock", "params": {"initial": "1e10"}},
        {"id": "moles", "type": "auxiliary", "params": {"equation": "level * 6.022e23"}},
    ],
)
def test_a_large_value_beside_it_hides_no_wrong_answer(
    other: dict[str, Any], tmp_path: Path
) -> None:
    """P1 of the review of #805: rounding was judged by the largest value in the model."""
    [warning] = warnings_of(cycle(other), tmp_path)
    assert "'level.value.max'" in warning["message"] or "'moles.value" in warning["message"]


def test_progress_ends_at_exactly_1_for_every_count_of_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P1 of the review of #805: at 27 steps the last fraction was 1.0000000000000002, which
    ``Progress`` refuses, so the run failed at its end."""
    monkeypatch.setattr("ithax.engines.system_dynamics.adapter._load", lambda *_: object())
    monkeypatch.setattr(
        "ithax.engines.system_dynamics.adapter._chunk",
        lambda _model, place, _columns, _input: np.zeros((place.upto - place.done + 1, 1)),
    )
    common = {"steps_per_record": 1, "step_exact": [1, 1], "step_s": [1, 1]}
    measures = [{"name": "c_a", "measure": "a.value", "stock": True}]
    for total in (1, 2, 3, 7):
        scenarios = [{"id": "s", "file": "a", "half": "b", "terms": [[{}, 0]]}] * total
        for steps in (*range(1, 220), 5_001, 90_001):
            engine_input = {**common, "steps": steps, "scenarios": scenarios, "measures": measures}
            seen: list[Progress] = []
            for index, scenario in enumerate(scenarios):
                for each in _passes(engine_input, scenario, index):
                    _run_scenario(tmp_path, engine_input, each, threading.Event(), seen.append)
            told = [report.fraction for report in seen]
            assert told[0] == 0.0 and told[-1] == 1.0 and told == sorted(told)


def test_the_hint_of_a_growing_stock_clears_the_warning(tmp_path: Path) -> None:
    """P3 of the review of #805: the step suggested for x' = 0.3 x just missed."""
    document = tank("0.3 * level", length="20 s", time_step="0.25 s")
    [warning] = warnings_of(document, tmp_path)
    assert "to 0.0125 s" in warning["hint"]
    document["experiments"][0]["time_step"] = "0.0125 s"
    assert warnings_of(document, tmp_path / "again") == []


# --- a stock that falls below zero (#818) --------------------------------------------------


def warehouse(sales: str, **params: Any) -> dict[str, Any]:
    """A stock of 100 with ``sales`` a second for 30 s, in steps of a quarter of a second."""
    document = tank(f"0 - ({sales})", length="30 s", time_step="0.25 s", record_interval="5 s")
    document["format_version"] = "0.22"
    document["components"][0]["params"] = {"initial": "100", **params}
    return document


def test_a_stock_that_falls_below_zero_is_named_with_the_time(tmp_path: Path) -> None:
    """SYS-5: 100 less 15 a second is 0 at 6.67 s, so the step at 6.75 s is the first below."""
    results = run(warehouse("15"), tmp_path)
    assert results.below_zero == {"default": {"level": 6.75}}
    assert values(results)["level.value.min"] == pytest.approx(-350)


@pytest.mark.parametrize(
    "document",
    [
        warehouse("15", can_be_negative=True),
        warehouse("3"),  # 10 are left
        warehouse("if_then_else(time < 10, 10, 0)"),  # it reaches zero and stays there
    ],
    ids=["marked", "enough", "empty"],
)
def test_a_stock_that_may_be_negative_or_never_is_gives_nothing(
    document: dict[str, Any], tmp_path: Path
) -> None:
    assert run(document, tmp_path).below_zero == {"default": {}}


def test_the_summary_holds_the_time_for_the_scenario_it_happens_in(tmp_path: Path) -> None:
    document = warehouse("$sales")
    document["parameters"] = {"sales": {"value": 3, "type": "number"}}
    document["experiments"][0]["scenarios"] = [
        {"id": "now", "set": {}},
        {"id": "more", "set": {"sales": 15}},
    ]
    outcome = run_experiment(PysdAdapter(), load(document), "base", tmp_path)
    assert outcome.summary is not None
    scenarios = outcome.summary["scenarios"]
    assert "below_zero" not in scenarios["now"]
    assert scenarios["more"]["below_zero"] == {"level": 6.75}


def test_a_stock_that_can_be_negative_needs_format_0_22() -> None:
    document = warehouse("15", can_be_negative=True)
    document["format_version"] = "0.21"
    [issue] = load_document(document).issues
    assert (issue.code, issue.path) == ("E100", "/components/0/params/can_be_negative")
