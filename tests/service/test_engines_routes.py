"""``GET /v1/engines``, ``GET /v1/schema`` and ``GET /v1/schema/components/{type}``
(spec 3 "Endpoints"; spec 1 "Engine adapter interface"; AKS-110)."""

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator
from starlette.testclient import TestClient

from engine_names import ENGINE_NAMES
from ithax.engines.registry import installed_adapters
from ithax.model.catalogue import (
    AGENT_TYPES,
    PROCESS_TYPES,
    ROUTING_TYPES,
    SYSTEM_DYNAMICS_TYPES,
    SettingKind,
    SettingSpec,
)
from ithax.model.domain import PRODUCT_DOMAINS
from ithax.model.schema import model_schema, published_schema
from ithax.model.units import Dimension, Quantity
from ithax.service.engines import (
    COMPONENT_TYPES_KEY,
    DOMAINS_KEY,
    composed_schema,
    describe_component,
    describe_engine,
    describe_setting,
)
from service.service_support import assert_error

EXAMPLES = sorted((Path(__file__).resolve().parents[2] / "examples").glob("*.json"))


def test_engines_lists_the_installed_adapters(client: TestClient) -> None:
    response = client.get("/v1/engines")
    assert response.status_code == 200
    engines = response.json()
    assert [engine["name"] for engine in engines] == ENGINE_NAMES
    by_name = {engine["name"]: engine for engine in engines}
    simpy = by_name["simpy"]
    scip = by_name["scip"]
    assert scip["invocation"] == "process" and scip["licence"] == "Apache-2.0"
    assert simpy == {
        "name": "simpy",
        "version": installed_adapters()["simpy"].version,
        "domains": ["process"],
        "component_types": list(PROCESS_TYPES),
        "hardware": [],
        "parallel_modes": ["replications"],
        "licence": "MIT",
        "invocation": "in-process",
    }
    assert engines[0]["domains"] == ["optimization"]
    assert engines[0]["component_types"] == []
    assert engines[0] == describe_engine(installed_adapters()["highs"])


def test_the_engines_of_this_version_have_no_problem(client: TestClient) -> None:
    """``tests/engines/test_extensions.py`` asks a service with a broken extension (#816)."""
    response = client.get("/v1/engines/problems")
    assert (response.status_code, response.json()) == (200, [])


def test_the_schema_is_spec_1s_with_the_component_types(client: TestClient) -> None:
    """Spec 1's schema with the words and bounds the meaning pass checks (#98)."""
    schema = client.get("/v1/schema").json()
    static = published_schema()
    types = schema.pop(COMPONENT_TYPES_KEY)
    described = schema.pop(DOMAINS_KEY)
    assert schema == static
    assert [name for name in described] == list(PRODUCT_DOMAINS)
    assert described["agent"]["component_types"] == list(AGENT_TYPES)
    # Each adapter's types, adapters by name: mesa's, pysd's, pyvrp's, then simpy's (#440, #441).
    assert list(types) == [*AGENT_TYPES, *SYSTEM_DYNAMICS_TYPES, *ROUTING_TYPES, *PROCESS_TYPES]
    assert types["server"] == client.get("/v1/schema/components/server").json()


def test_the_composed_schema_is_a_valid_schema_that_accepts_what_spec_1s_accepts() -> None:
    schema = composed_schema(installed_adapters())
    Draft202012Validator.check_schema(schema)
    composed = Draft202012Validator(schema)
    static = Draft202012Validator(model_schema())
    assert EXAMPLES
    for example in EXAMPLES:
        document = json.loads(example.read_text(encoding="utf-8"))
        assert list(composed.iter_errors(document)) == []
    broken = {"format_version": "0.1", "domain": "process", "extra": 1}
    assert len(list(composed.iter_errors(broken))) == len(list(static.iter_errors(broken)))


@pytest.mark.parametrize("type_name", list(PROCESS_TYPES))
def test_every_process_type_is_described(client: TestClient, type_name: str) -> None:
    response = client.get(f"/v1/schema/components/{type_name}")
    assert response.status_code == 200
    described = response.json()
    block = PROCESS_TYPES[type_name]
    assert described["type"] == type_name
    assert described["domain"] == "process"
    assert described["engine"] == "simpy"
    assert described["description"] == block.description
    assert described["description"].endswith(".")
    assert described["inputs"] == list(block.inputs)
    assert described["outputs"] == list(block.outputs)
    assert described["outputs_from"] == block.outputs_from
    assert [setting["name"] for setting in described["settings"]] == [
        spec.name for spec in block.settings
    ]
    assert described["metrics"] == list(block.metrics)


def test_a_type_with_an_expression_says_how_to_write_one(client: TestClient) -> None:
    """#807: a client learned a function's name only from the hint of E404."""
    for type_name in ("stock", "flow", "auxiliary"):
        written = client.get(f"/v1/schema/components/{type_name}").json()["expression"]
        assert "if_then_else(a < b, c, d)" in written["functions"]
        assert set(written) == {"grammar", "functions", "comparisons", "example"}
    assert "expression" not in client.get("/v1/schema/components/server").json()


def test_a_server_is_described_in_full(client: TestClient) -> None:
    server = client.get("/v1/schema/components/server").json()
    time = {"kind": "distribution", "required": False, "dimension": "time"}
    pools = {
        "kind": "identifier",
        "required": False,
        "many": True,
        "refers_to": ["resource_pool"],
    }
    assert server["settings"] == [
        {"name": "capacity", "kind": "number", "required": True, "integer": True, "minimum": 1},
        {"name": "service", "kind": "distribution", "required": True, "dimension": "time"},
        {
            "name": "queue_capacity",
            "kind": "number",
            "required": False,
            "integer": True,
            "minimum": 0,
        },
        {
            "name": "discipline",
            "kind": "identifier",
            "required": False,
            "choices": ["fifo", "lifo", "priority"],
            "default": "fifo",
        },
        {"name": "pool", "kind": "identifier", "required": False, "refers_to": ["resource_pool"]},
        {
            "name": "pools",
            "kind": "object",
            "required": False,
            "keys_refer_to": ["resource_pool"],
            "keys_needed": True,
            "values": {
                "name": "units",
                "kind": "number",
                "required": True,
                "integer": True,
                "minimum": 1,
            },
        },
        {"name": "keep", **pools},
        {"name": "give_back", **pools},
        {"name": "release_at_end", "kind": "boolean", "required": False},
        {"name": "patience", "kind": "distribution", "required": False, "dimension": "time"},
        {
            "name": "priority_attribute",
            "kind": "identifier",
            "required": False,
            "required_when": ["discipline", "priority"],
        },
        {"name": "interrupts", "kind": "boolean", "required": False},
        {
            "name": "learning_rate",
            "kind": "number",
            "required": False,
            "minimum": 0,
            "exclusive_minimum": True,
            "maximum": 1,
        },
        {
            "name": "wait_target",
            "kind": "quantity",
            "required": False,
            "dimension": "time",
            "minimum": 0,
            "exclusive_minimum": True,
        },
        {
            "name": "types",
            "kind": "object",
            "required": False,
            "fields": [
                {"name": "attribute", "kind": "identifier", "required": True},
                {"name": "setup", **time},
                {
                    "name": "each",
                    "kind": "object",
                    "required": True,
                    "values": {
                        "name": "type",
                        "kind": "object",
                        "required": True,
                        "fields": [
                            {"name": "equals", "kind": "number", "required": True},
                            {"name": "service", **time},
                            {"name": "setup", **time},
                            {
                                "name": "setup_after",
                                "kind": "object",
                                "required": False,
                                "values": {"name": "set-up", **time},
                            },
                        ],
                    },
                },
            ],
        },
        {"name": "service_factor", "kind": "item_expression", "required": False},
    ]
    assert "size" in server["item_expression"]["example"]
    assert server["metrics_if"] == {
        "wait_target": "wait.within_target",
        "types": "state.setup",
        "interrupts": "interrupted",
    }
    assert server["metrics_by_type"] == [
        "wait.mean",
        "wait.p50",
        "wait.p90",
        "wait.p95",
        "wait.max",
        "wait.within_target",
    ]
    assert server["inputs"] == ["in"]
    assert server["outputs"] == ["out"]
    assert server["outputs_from"] is None


def test_nested_and_quantity_settings_are_described(client: TestClient) -> None:
    schedule = {
        s["name"]: s for s in client.get("/v1/schema/components/schedule").json()["settings"]
    }
    assert schedule["period"]["default"] == "86400 s"
    assert schedule["period"]["exclusive_minimum"] is True
    assert [field["name"] for field in schedule["shifts"]["fields"]] == ["start", "end", "capacity"]
    assert schedule["shifts"]["many"] is True
    branch = {s["name"]: s for s in client.get("/v1/schema/components/branch").json()["settings"]}
    assert branch["weights"]["keyed_by"] == "routes"
    assert branch["weights"]["values"]["name"] == "weight"
    assert branch["weights"]["required_when"] == ["rule", "probability"]
    assert branch["routes"]["min_items"] == 1
    assert client.get("/v1/schema/components/branch").json()["outputs_from"] == "routes"


def test_a_fractional_quantity_default_keeps_its_digits() -> None:
    spec = SettingSpec(
        "wait",
        SettingKind.QUANTITY,
        False,
        dimension=Dimension.TIME,
        default=Quantity(1.5, Dimension.TIME),
    )
    assert describe_setting(spec)["default"] == "1.5 s"


def test_an_unknown_component_type_is_404_with_e185(client: TestClient) -> None:
    response = client.get("/v1/schema/components/conveyor")
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    assert "'conveyor'" in response.json()["error"]["message"]


def test_describe_component_names_its_engine_and_domain() -> None:
    described = describe_component("sink", PROCESS_TYPES["sink"], "simpy", "process")
    assert described["engine"] == "simpy"
    assert [setting["name"] for setting in described["settings"]] == ["time_target", "types"]
    assert described["metrics_if"] == {"time_target": "cycle_time.within_target"}


def test_an_extension_does_not_take_the_types_of_a_default_engine() -> None:
    adapters = installed_adapters()
    both = replace(
        adapters["simpy"].capabilities(),
        domains=("process", "agent"),
        component_types={**PROCESS_TYPES, **AGENT_TYPES},
    )
    another = SimpleNamespace(capabilities=lambda: both)
    types = composed_schema({"another": another, **adapters})[COMPONENT_TYPES_KEY]
    assert types == composed_schema(adapters)[COMPONENT_TYPES_KEY]
    alone = composed_schema({"another": another})[COMPONENT_TYPES_KEY]
    assert (alone["population"]["domain"], alone["population"]["engine"]) == ("agent", "another")


def test_a_population_names_the_setting_its_measures_come_from(client: TestClient) -> None:
    """#503: a population's measures are its states with the stepped statistics, so the
    schema serves ``metrics_from``; a type whose measures are fixed serves ``null``."""
    population = client.get("/v1/schema/components/population").json()
    assert population["metrics_from"] == "states"
    assert population["metrics"] == []
    assert client.get("/v1/schema/components/server").json()["metrics_from"] is None


@pytest.mark.parametrize(
    ("component_type", "domain", "engine"),
    [
        ("stock", "system_dynamics", "pysd"),
        ("flow", "system_dynamics", "pysd"),
        ("auxiliary", "system_dynamics", "pysd"),
        ("population", "agent", "mesa"),
        ("transition", "agent", "mesa"),
    ],
)
def test_spec_5_s_component_types_are_served(
    client: TestClient, component_type: str, domain: str, engine: str
) -> None:
    """#445: ``GET /v1/schema/components/{type}`` serves the new types, with the keys every
    type has, ``metrics_from`` among them."""
    response = client.get(f"/v1/schema/components/{component_type}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["type"], body["domain"], body["engine"]) == (component_type, domain, engine)
    assert set(body) == {
        "type",
        "domain",
        "engine",
        "description",
        "inputs",
        "outputs",
        "outputs_from",
        "inputs_from",
        "settings",
        "metrics",
        "metrics_from",
        "metrics_if",
        "metrics_by_type",
        "metrics_with",
        *(["expression"] if domain == "system_dynamics" else []),
    }
    assert body["metrics_from"] == ("states" if component_type == "population" else None)
