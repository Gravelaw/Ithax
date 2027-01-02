"""The process type catalogue and the distribution table (AKS-88).

Spec 1 "Validation": until the process adapter exists (M2) the model layer carries the
``process`` type catalogue from spec 2 "Block reference"; at M2 the adapter's
``capabilities()`` must equal it. Spec 1 "Components and ports" and "Distributions";
spec 2 "Block reference" and "Statistic definitions". Each test names the rule it checks.
"""

import pytest

from ithax.model.catalogue import (
    DATA_FIELDS,
    DISTRIBUTIONS,
    MEASURE_KINDS,
    MODEL_METRICS,
    PROCESS_TYPES,
    BlockType,
    FieldKind,
    MeasureKind,
    SettingKind,
    SettingSpec,
    output_ports,
)
from ithax.model.domain import PRODUCT_DOMAINS, domains
from ithax.model.units import Dimension, Quantity

TIME = Dimension.TIME

# Spec 2 "Block reference": the types, in table order; `assemble` since #354,
# `assign` since #1168, `measure` since #1172.
TYPES = [
    "source",
    "server",
    "delay",
    "assign",
    "measure",
    "branch",
    "queue",
    "batch",
    "unbatch",
    "assemble",
    "store",
    "resource_pool",
    "schedule",
    "opening_hours",
    "failure",
    "sink",
]


def spec(type_name: str, setting: str) -> SettingSpec:
    found = PROCESS_TYPES[type_name].setting(setting)
    assert found is not None, (type_name, setting)
    return found


def test_domains_are_the_phase_1_values_then_each_added_since() -> None:
    # Spec 1 "Top-level keys": `domain`, Phase 1 values `process` and `optimization`;
    # spec 5 adds `system_dynamics` and `agent` (#437), and M33 `routing` (#627).
    assert (
        PRODUCT_DOMAINS
        == tuple(domains())
        == ("process", "optimization", "system_dynamics", "agent", "routing")
    )


def test_the_catalogue_holds_the_block_types_in_spec_order() -> None:
    assert list(PROCESS_TYPES) == TYPES
    for name, block in PROCESS_TYPES.items():
        assert isinstance(block, BlockType)
        assert block.name == name


@pytest.mark.parametrize(
    ("type_name", "inputs", "outputs", "outputs_from"),
    [
        # Spec 1 "Components and ports": most have `in` and `out`; a source only `out`;
        # a sink only `in`; a branch one output port per entry of `routes`.
        ("source", (), ("out",), None),
        ("server", ("in",), ("out",), None),
        ("delay", ("in",), ("out",), None),
        ("branch", ("in",), (), "routes"),
        ("queue", ("in",), ("out",), None),
        ("batch", ("in",), ("out",), None),
        ("unbatch", ("in",), ("out",), None),
        ("store", ("in",), ("out",), None),
        # Spec 2 "Block reference": the blocks that no item flows through have none.
        ("resource_pool", (), (), None),
        ("schedule", (), (), None),
        ("opening_hours", (), (), None),
        ("failure", (), (), None),
        ("sink", ("in",), (), None),
    ],
)
def test_ports(
    type_name: str, inputs: tuple[str, ...], outputs: tuple[str, ...], outputs_from: str | None
) -> None:
    block = PROCESS_TYPES[type_name]
    assert block.inputs == inputs
    assert block.outputs == outputs
    assert block.outputs_from == outputs_from


def test_output_ports_of_a_branch_are_its_routes() -> None:
    branch = PROCESS_TYPES["branch"]
    assert output_ports(branch, ("a", "b")) == ("a", "b")
    assert output_ports(branch, ()) == ()


def test_output_ports_of_other_types_ignore_routes() -> None:
    assert output_ports(PROCESS_TYPES["server"], ("a",)) == ("out",)
    assert output_ports(PROCESS_TYPES["sink"], ()) == ()


# (type, setting, kind, required) for every setting of spec 2 "Block reference".
SETTINGS = [
    # Required unless `arrival_rate` is given (#352).
    ("source", "interarrival", SettingKind.DISTRIBUTION, False),
    ("source", "first_arrival", SettingKind.QUANTITY, False),
    ("source", "max_items", SettingKind.NUMBER, False),
    ("source", "arrival_rate", SettingKind.OBJECT, False),
    ("server", "capacity", SettingKind.NUMBER, True),
    ("server", "service", SettingKind.DISTRIBUTION, True),
    ("server", "queue_capacity", SettingKind.NUMBER, False),
    ("server", "discipline", SettingKind.IDENTIFIER, False),
    ("server", "pool", SettingKind.IDENTIFIER, False),
    ("server", "patience", SettingKind.DISTRIBUTION, False),
    ("server", "wait_target", SettingKind.QUANTITY, False),
    ("queue", "wait_target", SettingKind.QUANTITY, False),
    ("sink", "time_target", SettingKind.QUANTITY, False),
    ("server", "types", SettingKind.OBJECT, False),
    ("sink", "types", SettingKind.OBJECT, False),
    ("delay", "time", SettingKind.DISTRIBUTION, True),
    # Expressions on the item (#1168).
    ("server", "service_factor", SettingKind.ITEM_EXPRESSION, False),
    ("server", "pools", SettingKind.OBJECT, False),
    ("server", "keep", SettingKind.IDENTIFIER, False),
    ("server", "give_back", SettingKind.IDENTIFIER, False),
    ("server", "release_at_end", SettingKind.BOOLEAN, False),
    ("server", "interrupts", SettingKind.BOOLEAN, False),
    ("delay", "give_back", SettingKind.IDENTIFIER, False),
    ("delay", "time_factor", SettingKind.ITEM_EXPRESSION, False),
    ("assign", "set", SettingKind.OBJECT, True),
    ("measure", "value", SettingKind.ITEM_EXPRESSION, False),
    ("measure", "since", SettingKind.IDENTIFIER, False),
    ("measure", "time_target", SettingKind.QUANTITY, False),
    ("branch", "conditions", SettingKind.OBJECT, False),
    ("branch", "routes", SettingKind.IDENTIFIER, True),
    ("branch", "rule", SettingKind.IDENTIFIER, True),
    ("branch", "weights", SettingKind.OBJECT, False),
    ("queue", "capacity", SettingKind.NUMBER, True),
    ("queue", "discipline", SettingKind.IDENTIFIER, False),
    ("queue", "on_full", SettingKind.IDENTIFIER, False),
    ("queue", "patience", SettingKind.DISTRIBUTION, False),
    ("batch", "size", SettingKind.NUMBER, True),
    ("batch", "timeout", SettingKind.QUANTITY, False),
    ("assemble", "parts", SettingKind.OBJECT, True),
    ("store", "initial", SettingKind.NUMBER, True),
    # Required unless `order_up_to` takes their place (#355).
    ("store", "reorder_point", SettingKind.NUMBER, False),
    ("store", "order_quantity", SettingKind.NUMBER, False),
    ("store", "lead_time", SettingKind.DISTRIBUTION, True),
    ("store", "review_period", SettingKind.QUANTITY, False),
    ("store", "order_up_to", SettingKind.NUMBER, False),
    ("store", "multiples", SettingKind.BOOLEAN, False),
    # Item attributes (#358).
    ("source", "attributes", SettingKind.OBJECT, False),
    ("server", "priority_attribute", SettingKind.IDENTIFIER, False),
    ("queue", "priority_attribute", SettingKind.IDENTIFIER, False),
    ("server", "learning_rate", SettingKind.NUMBER, False),
    ("branch", "attribute", SettingKind.IDENTIFIER, False),
    ("branch", "matches", SettingKind.OBJECT, False),
    ("resource_pool", "capacity", SettingKind.NUMBER, True),
    ("resource_pool", "absenteeism", SettingKind.OBJECT, False),
    ("schedule", "target", SettingKind.IDENTIFIER, True),
    ("schedule", "shifts", SettingKind.OBJECT, True),
    ("schedule", "period", SettingKind.QUANTITY, False),
    ("opening_hours", "targets", SettingKind.IDENTIFIER, True),
    ("opening_hours", "hours", SettingKind.OBJECT, True),
    ("opening_hours", "period", SettingKind.QUANTITY, False),
    ("failure", "target", SettingKind.IDENTIFIER, True),
    ("failure", "time_to_failure", SettingKind.DISTRIBUTION, True),
    ("failure", "time_to_repair", SettingKind.DISTRIBUTION, True),
    ("failure", "per_unit", SettingKind.BOOLEAN, False),
    ("failure", "speed", SettingKind.NUMBER, False),
    ("failure", "preventive", SettingKind.OBJECT, False),
    ("failure", "crew", SettingKind.IDENTIFIER, False),
    ("failure", "stop_at_failed", SettingKind.NUMBER, False),
    ("failure", "repair_pool", SettingKind.IDENTIFIER, False),
    ("failure", "repair_first", SettingKind.BOOLEAN, False),
]


def test_settings_table_is_complete() -> None:
    declared = {
        (block.name, setting.name) for block in PROCESS_TYPES.values() for setting in block.settings
    }
    assert declared == {(t, s) for t, s, _, _ in SETTINGS}
    # `unbatch`: settings "none".
    assert PROCESS_TYPES["unbatch"].settings == ()
    assert [setting.name for setting in PROCESS_TYPES["sink"].settings] == ["time_target", "types"]


@pytest.mark.parametrize(("type_name", "setting", "kind", "required"), SETTINGS)
def test_setting_kind_and_required(
    type_name: str, setting: str, kind: SettingKind, required: bool
) -> None:
    found = spec(type_name, setting)
    assert found.kind is kind
    assert found.required is required


def test_unknown_setting_is_none() -> None:
    assert PROCESS_TYPES["server"].setting("speed") is None


def test_quantities_and_distributions_are_times() -> None:
    for block in PROCESS_TYPES.values():
        for setting in block.settings:
            if setting.kind in (SettingKind.QUANTITY, SettingKind.DISTRIBUTION):
                assert setting.dimension is TIME, (block.name, setting.name)
            elif setting.kind is not SettingKind.OBJECT:
                assert setting.dimension is None, (block.name, setting.name)


@pytest.mark.parametrize(
    ("type_name", "setting"),
    [
        ("source", "max_items"),
        ("server", "capacity"),
        ("server", "queue_capacity"),
        ("queue", "capacity"),
        ("batch", "size"),
        ("store", "initial"),
        ("store", "reorder_point"),
        ("store", "order_quantity"),
        ("store", "order_up_to"),
        ("resource_pool", "capacity"),
    ],
)
def test_counts_and_capacities_are_whole_numbers(type_name: str, setting: str) -> None:
    assert spec(type_name, setting).integer is True


# (type, setting, minimum, exclusive) for every number or time setting (AKS-90 readings,
# docs/DECISIONS.md): a capacity, size, order quantity or `max_items` is at least 1; a
# queue capacity, stock level, shift capacity or weight at least 0; `first_arrival` and a
# shift's `start` and `end` at least 0 s; `timeout` and `period` above 0 s.
MINIMUMS = [
    ("failure", "speed", 0, False),
    ("source", "first_arrival", 0, False),
    ("source", "max_items", 1, False),
    ("server", "capacity", 1, False),
    ("server", "queue_capacity", 0, False),
    ("server", "learning_rate", 0, True),
    ("server", "wait_target", 0, True),
    ("queue", "wait_target", 0, True),
    ("sink", "time_target", 0, True),
    ("measure", "time_target", 0, True),
    ("queue", "capacity", 1, False),
    ("batch", "size", 1, False),
    ("batch", "timeout", 0, True),
    ("store", "initial", 0, False),
    ("store", "reorder_point", 0, False),
    ("store", "order_quantity", 1, False),
    ("store", "review_period", 0, True),
    ("store", "order_up_to", 1, False),
    ("resource_pool", "capacity", 1, False),
    ("schedule", "period", 0, True),
    ("opening_hours", "period", 0, True),
    ("failure", "stop_at_failed", 1, False),
]


@pytest.mark.parametrize(("type_name", "setting", "minimum", "exclusive"), MINIMUMS)
def test_number_and_time_settings_state_their_smallest_value(
    type_name: str, setting: str, minimum: int, exclusive: bool
) -> None:
    found = spec(type_name, setting)
    assert found.minimum == minimum
    assert found.exclusive_minimum is exclusive


def test_every_number_and_time_setting_has_a_minimum() -> None:
    listed = {(t, s) for t, s, _, _ in MINIMUMS}
    for block in PROCESS_TYPES.values():
        for setting in block.settings:
            if setting.kind in (SettingKind.NUMBER, SettingKind.QUANTITY):
                assert (block.name, setting.name) in listed, (block.name, setting.name)
            else:
                assert setting.minimum is None, (block.name, setting.name)


def test_minimums_inside_object_settings() -> None:
    weight = spec("branch", "weights").values
    assert weight is not None
    assert (weight.minimum, weight.exclusive_minimum) == (0, False)
    fields = {field.name: field for field in spec("schedule", "shifts").fields}
    for name in ("start", "end", "capacity"):
        assert (fields[name].minimum, fields[name].exclusive_minimum) == (0, False)


def test_a_branch_has_at_least_one_route() -> None:
    assert spec("branch", "routes").min_items == 1
    assert spec("schedule", "shifts").min_items == 0


def test_word_settings_list_their_choices_and_defaults() -> None:
    # Spec 2 "Discipline": `fifo` (default) or `lifo`; `on_full` `block` (default) or
    # `discard`; branch `rule` one of five words, `attribute` from #358,
    # `least_busy` from #827 and `condition` from #1168.
    for type_name in ("server", "queue"):
        discipline = spec(type_name, "discipline")
        assert discipline.choices == ("fifo", "lifo", "priority")
        assert discipline.default == "fifo"
    assert spec("queue", "on_full").choices == ("block", "discard")
    assert spec("queue", "on_full").default == "block"
    rules = ("probability", "least_busy", "shortest_queue", "attribute", "condition")
    assert spec("branch", "rule").choices == rules
    assert spec("branch", "rule").default is None


def test_schedule_period_defaults_to_24_h() -> None:
    assert spec("schedule", "period").default == Quantity(86_400.0, TIME)
    assert spec("opening_hours", "period").default == Quantity(86_400.0, TIME)


def test_component_references_name_their_target_types() -> None:
    # Spec 2: `pool` names a resource pool; a schedule targets a server or pool; a failure
    # a server (spec 1 E124: "names an unknown component or one of the wrong type").
    assert spec("server", "pool").refers_to == ("resource_pool",)
    assert spec("schedule", "target").refers_to == ("server", "resource_pool")
    # Spec 2 "Opening hours" (#823).
    assert spec("opening_hours", "targets").refers_to == ("source", "server", "resource_pool")
    assert spec("failure", "target").refers_to == ("server",)
    assert spec("server", "discipline").refers_to == ()


def test_routes_are_a_list_of_identifiers() -> None:
    routes = spec("branch", "routes")
    assert routes.many is True
    assert routes.choices == ()


def test_weights_are_keyed_by_route_and_required_for_probability() -> None:
    weights = spec("branch", "weights")
    assert weights.keyed_by == "routes"
    assert weights.required_when == ("rule", "probability")
    assert weights.values is not None
    assert weights.values.kind is SettingKind.NUMBER
    assert weights.values.integer is False


def test_shifts_are_a_list_of_start_end_capacity_objects() -> None:
    shifts = spec("schedule", "shifts")
    assert shifts.many is True
    fields = {field.name: field for field in shifts.fields}
    assert list(fields) == ["start", "end", "capacity"]
    assert fields["start"].kind is SettingKind.QUANTITY
    assert fields["start"].dimension is TIME
    assert fields["end"].kind is SettingKind.QUANTITY
    assert fields["capacity"].kind is SettingKind.NUMBER
    assert fields["capacity"].integer is True
    assert all(field.required for field in shifts.fields)


# --- metrics (spec 2 "Statistic definitions") ---------------------------------------------


def spread(name: str) -> tuple[str, ...]:
    """Spec 2 "Percentiles" (#819)."""
    return (f"{name}.mean", f"{name}.p50", f"{name}.p90", f"{name}.p95", f"{name}.max")


@pytest.mark.parametrize(
    ("type_name", "metrics"),
    [
        (
            "server",
            (
                *spread("wait"),
                "utilization",
                "utilization.working",
                "availability",
                "scheduled_fraction",
                "queue_length.mean",
                "queue_length.max",
                "reneged",
                "state.working",
                "state.blocked",
                "state.waiting",
                "state.down",
                "state.off_shift",
                "state.idle",
            ),
        ),
        (
            "queue",
            ("queue_length.mean", "queue_length.max", *spread("wait"), "discarded", "reneged"),
        ),
        ("sink", ("throughput", *spread("cycle_time"), "count", "items")),
        ("batch", spread("wait")),
        (
            "resource_pool",
            ("utilization", "state.working", "state.blocked", "state.off_shift", "state.idle"),
        ),
        ("store", ("stock.mean", "stockouts", "orders", "queue_length.mean", "queue_length.max")),
        ("source", ("created", "discarded")),
        ("delay", ()),
        ("branch", ()),
        ("unbatch", ()),
        ("schedule", ()),
        ("opening_hours", ()),
        ("failure", ()),
    ],
)
def test_metrics_per_type(type_name: str, metrics: tuple[str, ...]) -> None:
    assert PROCESS_TYPES[type_name].metrics == metrics


def test_model_metrics() -> None:
    assert MODEL_METRICS == ("wip.mean", "wip.start", "wip.end")


def test_every_measure_has_a_kind() -> None:
    measures = {
        metric
        for block in PROCESS_TYPES.values()
        for metric in (
            *block.metrics,
            *block.metrics_if.values(),
            *(name for names in block.metrics_with.values() for name in names),
        )
    }
    of_types = {name for block in PROCESS_TYPES.values() for name in block.metrics_by_type}
    assert of_types <= measures
    assert set(MEASURE_KINDS) == measures | set(MODEL_METRICS)


def test_measure_kinds() -> None:
    # Spec 2 "Statistic definitions": waits and cycle times are times; throughput,
    # orders and discards are "divided by the period", so rates; the rest plain numbers.
    times = {name for name, kind in MEASURE_KINDS.items() if kind is MeasureKind.TIME}
    rates = {name for name, kind in MEASURE_KINDS.items() if kind is MeasureKind.RATE}
    assert times == {*spread("wait"), *spread("cycle_time"), *spread("time")}
    assert rates == {"throughput", "rate", "orders", "discarded", "reneged", "interrupted"}


# --- distributions (spec 1 "Distributions") -----------------------------------------------


def fields_of(dist: str) -> list[list[tuple[str, FieldKind, bool]]]:
    return [
        [(field.name, field.kind, field.many) for field in form]
        for form in DISTRIBUTIONS[dist].forms
    ]


Q = FieldKind.QUANTITY
N = FieldKind.NUMBER


def test_the_eight_distributions_in_spec_order() -> None:
    assert list(DISTRIBUTIONS) == [
        "constant",
        "exponential",
        "uniform",
        "triangular",
        "normal",
        "lognormal",
        "weibull",
        "empirical",
    ]
    for name, distribution in DISTRIBUTIONS.items():
        assert distribution.name == name


@pytest.mark.parametrize(
    ("dist", "forms"),
    [
        ("constant", [[("value", Q, False)]]),
        ("exponential", [[("mean", Q, False)]]),
        ("uniform", [[("min", Q, False), ("max", Q, False)]]),
        ("triangular", [[("min", Q, False), ("mode", Q, False), ("max", Q, False)]]),
        ("normal", [[("mean", Q, False), ("sd", Q, False)]]),
        ("lognormal", [[("mean", Q, False), ("sd", Q, False)]]),
        # `shape` is a plain number; `scale` has the setting's dimension.
        ("weibull", [[("shape", N, False), ("scale", Q, False)]]),
        # `values` inline, or `data` = {file, column}: exactly one of the two.
        ("empirical", [[("values", Q, True)], [("data", FieldKind.DATA, False)]]),
    ],
)
def test_distribution_fields(dist: str, forms: list[list[tuple[str, FieldKind, bool]]]) -> None:
    assert fields_of(dist) == forms


@pytest.mark.parametrize(
    ("dist", "positive"),
    [
        # Spec 1 E160: `sd`, `shape`, `scale` or the `mean` of a positive distribution
        # (exponential, lognormal, weibull) must be greater than zero.
        ("constant", set()),
        ("exponential", {"mean"}),
        ("uniform", set()),
        ("triangular", set()),
        ("normal", {"sd"}),
        ("lognormal", {"mean", "sd"}),
        ("weibull", {"shape", "scale"}),
        ("empirical", set()),
    ],
)
def test_fields_that_must_be_above_zero(dist: str, positive: set[str]) -> None:
    found = {field.name for form in DISTRIBUTIONS[dist].forms for field in form if field.positive}
    assert found == positive


def test_fields_in_order() -> None:
    # Spec 1 E160: `min` above `max`; a triangular `mode` lies from `min` to `max`.
    ordered = {name: spec.ordered for name, spec in DISTRIBUTIONS.items() if spec.ordered}
    assert ordered == {"uniform": ("min", "max"), "triangular": ("min", "mode", "max")}


def test_field_names_of_a_distribution() -> None:
    assert DISTRIBUTIONS["triangular"].field_names() == ("min", "mode", "max")
    assert DISTRIBUTIONS["empirical"].field_names() == ("values", "data")


def test_a_data_reference_has_file_and_column() -> None:
    assert DATA_FIELDS == ("file", "column")


def test_every_process_type_has_a_one_sentence_description() -> None:
    """Spec 1 "Engine adapter interface" and spec 3 ``GET /v1/schema/components/{type}``:
    a type's description includes one sentence summarising its Behaviour in spec 2's
    "Block reference" (AKS-110)."""
    for name, block in PROCESS_TYPES.items():
        assert block.description, name
        assert block.description.endswith("."), name
        assert block.description.count(". ") == 0, name


def test_a_failure_speed_is_below_1_and_a_learning_rate_at_most_1() -> None:
    """#356, #781: the only settings with a largest value; a speed may not reach it."""
    found = spec("failure", "speed")
    assert (found.maximum, found.exclusive_maximum) == (1, True)
    found = spec("server", "learning_rate")
    assert (found.maximum, found.exclusive_maximum) == (1, False)
    others = [
        (block.name, setting.name)
        for block in PROCESS_TYPES.values()
        for setting in block.settings
        if setting.maximum is not None
    ]
    assert others == [("server", "learning_rate"), ("failure", "speed")]
