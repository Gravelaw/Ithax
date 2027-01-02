"""The block ``measure`` (spec 2 "Measures"; #1172), with constant times worked out by hand."""

import math
from itertools import pairwise
from typing import Any

import pytest
from conftest import ContextMaker, ModelMaker, constant, metrics_of_model, recorder

from ithax.engines.adapter import RunIssue
from ithax.engines.process.blocks import BLOCK_TYPES, Item, Measure
from ithax.engines.process.statistics import Values
from ithax.model.catalogue import PASSED_THROUGH
from ithax.model.model import Model
from ithax.model.streams import generator_for


def every(value: Any) -> dict[str, Any]:
    return {"dist": "constant", "value": value}


def block(ident: str, kind: str, **params: Any) -> dict[str, Any]:
    return {"id": ident, "type": kind, "params": params}


def line(make_model: ModelMaker, *blocks: dict[str, Any], **more: Any) -> Model:
    """An item each 10 min through ``blocks`` in a row, for 100 h."""
    source = block("in", "source", interarrival=every("10 min"), attributes={"size": every(3)})
    chain = [source, *blocks, block("exit", "sink")]
    links = [(f"{a['id']}.out", f"{b['id']}.in") for a, b in pairwise(chain)]
    return make_model(chain, links, format_version="0.23", **({"length": "100 h"} | more))


def test_a_measure_counts_what_passes_and_what_it_is_worth(make_model: ModelMaker) -> None:
    sizes = block("sizes", "measure", value="2 * size - 10")
    metrics = metrics_of_model(line(make_model, sizes, warmup="50 h"))
    found = {name: value for name, value in metrics.items() if name.startswith("sizes.")}
    # 300 arrivals from 50 h to before 100 h, and the one at 100 h.
    passed = metrics["sizes.passed"]
    assert passed in (300.0, 301.0)
    assert found == {
        "sizes.passed": passed,
        "sizes.rate": pytest.approx(passed / 180_000),
        "sizes.value.mean": -4.0,
        "sizes.value.min": -4.0,
        "sizes.value.max": -4.0,
        "sizes.value.total": -4.0 * passed,
    }


def test_a_measure_gives_the_time_since_another(make_model: ModelMaker) -> None:
    metrics = metrics_of_model(
        line(
            make_model,
            block("before", "measure"),
            block("walk", "delay", time=constant("2 min")),
            block("saw", "server", capacity=1, service=constant("3 min")),
            block("after", "measure", since="before", time_target="4 min"),
        )
    )
    for statistic in ("mean", "p50", "p90", "p95", "max"):
        assert metrics[f"after.time.{statistic}"] == pytest.approx(300.0)
    assert metrics["after.time.within_target"] == 0.0
    assert "before.time.mean" not in metrics and "before.value.mean" not in metrics


def test_an_item_that_never_came_there_has_no_time(make_model: ModelMaker) -> None:
    """The measure named stands after this one."""
    model = line(
        make_model, block("one", "measure", since="two"), block("two", "measure", since="two")
    )
    metrics = metrics_of_model(model)
    assert metrics["one.passed"] > 0
    assert math.isnan(metrics["one.time.mean"]) and math.isnan(metrics["two.time.mean"])


def test_a_measure_of_its_own_times_each_round(make_context: ContextMaker) -> None:
    context = make_context(0.0, 100.0)
    measure = Measure("again", {"since": "again"}, context, generator_for(1, 0, "again"))
    measure.connect("out", recorder(context))
    item = Item(created=0.0, arrived=0.0)

    def rounds() -> Any:
        for wait in (0.0, 4.0, 6.0):
            yield context.env.timeout(wait)
            measure.receive(item)

    context.env.process(rounds())
    context.env.run(until=50.0)
    assert measure.metrics()["time.mean"] == 5.0
    assert measure.metrics()["passed"] == 3.0


def test_each_item_of_a_batch_has_passed(make_model: ModelMaker) -> None:
    """A batch is measured once, by its first item; its items, taken apart, have passed too."""
    metrics = metrics_of_model(
        line(
            make_model,
            block("first", "measure"),
            block("pack", "batch", size=2),
            block("packed", "measure", since="first", value="size"),
            block("walk", "delay", time=constant("1 min")),
            block("unpack", "unbatch"),
            block("last", "measure", since="packed"),
        )
    )
    assert metrics["packed.time.mean"] == pytest.approx(600.0)
    assert metrics["last.time.max"] == pytest.approx(60.0)
    assert metrics["last.passed"] == pytest.approx(2 * metrics["packed.passed"], abs=2)
    assert metrics["packed.value.total"] == 3.0 * metrics["packed.passed"]


def test_values_without_an_item() -> None:
    found = Values().metrics("value")
    assert found.pop("value.total") == 0.0
    assert all(math.isnan(each) for each in found.values()) and len(found) == 3


def observed(*values: float) -> dict[str, float]:
    found = Values()
    for value in values:
        found.observe(value)
    return found.metrics("value")


def test_values_whose_sum_no_float_holds_have_their_mean() -> None:
    found = observed(1.5e308, 1.5e308)
    assert math.isnan(found.pop("value.total"))
    assert set(found.values()) == {1.5e308}


def test_values_that_cancel_lose_no_digit() -> None:
    found = observed(1e16, 1.0, -1e16, 1.0)
    assert (found["value.total"], found["value.mean"]) == (2.0, 0.5)
    assert observed(5e-324, -0.0)["value.total"] == 5e-324


def rooms(kinds: tuple[str, ...]) -> list[dict[str, Any]]:
    """Two rooms of one place with no line, the second slower, and a block of each kind before
    and between them: the first is blocked half the time and the source discards."""
    given: dict[str, dict[str, Any]] = {"assign": {"set": {"area": "size"}}, "measure": {}}
    before, between = (
        [block(f"{kind}_{place}{at}", kind, **given[kind]) for at, kind in enumerate(kinds)]
        for place in "ab"
    )
    one = block("one", "server", capacity=1, queue_capacity=0, service=constant("10 min"))
    two = block("two", "server", capacity=1, queue_capacity=0, service=constant("25 min"))
    return [*before, one, *between, two]


@pytest.mark.parametrize("kinds", [("assign",), ("measure",), ("measure", "assign", "measure")])
def test_what_items_pass_through_changes_no_other_number(
    make_model: ModelMaker, kinds: tuple[str, ...]
) -> None:
    """#1172: a block put there to look on gives no room to an item that had none."""
    plain = metrics_of_model(line(make_model, *rooms(())))
    assert plain["in.discarded"] > 0 and plain["one.state.blocked"] > 0.4
    found = metrics_of_model(line(make_model, *rooms(kinds)))
    assert {name: found[name] for name in plain} == plain


@pytest.mark.parametrize("rule", ["shortest_queue", "least_busy"])
def test_a_branch_reads_the_line_behind_a_measure(make_model: ModelMaker, rule: str) -> None:
    def found(*measures: str) -> dict[str, float]:
        servers = [block(name, "server", capacity=1, service=constant("15 min")) for name in "ab"]
        links = [("in.out", "way.in"), ("a.out", "exit.in"), ("b.out", "exit.in")]
        for name in "ab":
            seen = f"seen_{name}"
            through = seen in measures
            links += [(f"way.{name}", f"{seen if through else name}.in")]
            links += [(f"{seen}.out", f"{name}.in")] if through else []
        blocks = [
            block("in", "source", interarrival=every("10 min")),
            block("way", "branch", routes=["a", "b"], rule=rule),
            *(block(name, "measure") for name in measures),
            *servers,
            block("exit", "sink"),
        ]
        return metrics_of_model(make_model(blocks, links, format_version="0.23", length="100 h"))

    plain = found()
    assert plain["b.utilization"] > 0.3
    both = found("seen_a", "seen_b")
    assert {name: both[name] for name in plain} == plain


@pytest.mark.parametrize("measures", ["", "a", "ab", "abc"])
def test_items_on_their_way_count_by_whichever_way_they_come(
    make_model: ModelMaker, measures: str
) -> None:
    """Two items leave a batch at one instant; a and b lead to one server, c to another."""
    blocks = [
        block("in", "source", interarrival=every("15 min")),
        block("pack", "batch", size=2),
        block("unpack", "unbatch"),
        block("way", "branch", routes=["a", "b", "c"], rule="least_busy"),
        *(block(f"seen_{name}", "measure") for name in measures),
        *(block(name, "server", capacity=1, service=constant("10 min")) for name in "st"),
        block("exit", "sink"),
    ]
    links = [("in.out", "pack.in"), ("pack.out", "unpack.in"), ("unpack.out", "way.in")]
    links += [("s.out", "exit.in"), ("t.out", "exit.in")]
    for name, server in zip("abc", "sst", strict=True):
        direct = name not in measures
        links += [(f"way.{name}", f"{server if direct else f'seen_{name}'}.in")]
        links += [] if direct else [(f"seen_{name}.out", f"{server}.in")]
    metrics = metrics_of_model(make_model(blocks, links, format_version="0.23", length="100 h"))
    assert metrics["s.utilization"] == pytest.approx(metrics["t.utilization"], abs=0.01)
    assert metrics["s.wait.max"] == metrics["t.wait.max"] == 0.0


def test_measures_that_lead_round_to_each_other_stop_the_run(make_model: ModelMaker) -> None:
    blocks = [
        block("in", "source", interarrival=every("10 min")),
        block("one", "measure"),
        block("two", "measure"),
        block("exit", "sink"),
    ]
    links = [("in.out", "one.in"), ("one.out", "two.in"), ("two.out", "one.in")]
    model = make_model(blocks, links, format_version="0.23", length="100 h")
    with pytest.raises(RunIssue, match="circle blocks that take no time"):
        metrics_of_model(model)


def test_the_catalogue_names_the_blocks_that_items_pass_through() -> None:
    """Validation reads the names, and the engine its classes."""
    through = {name for name, kind in BLOCK_TYPES.items() if hasattr(kind, "beyond")}
    assert through == PASSED_THROUGH
