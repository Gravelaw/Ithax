"""One failure process per unit, and preventive replacement (spec 2 "Failure"; #357, D13,
#239; judge decision on #359, ``docs/decisions/2026-12-04-m19-format-shapes.md``).

With ``per_unit`` a failure runs one process per unit of its target's nominal capacity,
drawing from the block's one stream in event order (process 0 to c - 1 at time 0). With
``preventive`` ``{age, duration}`` a process that has run ``age`` since its last renewal
without failing takes its unit down for a drawn ``duration`` and starts afresh; the
``time_to_failure`` drawn for that cycle is dropped.
"""

from typing import Any

from conftest import ModelMaker, constant, metrics_of_model

from ithax.model.migration import FORMAT_VERSION


def source(every: str = "1000 s") -> dict[str, Any]:
    return {"id": "arrivals", "type": "source", "params": {"interarrival": constant(every)}}


def server(capacity: int = 2) -> dict[str, Any]:
    params = {"capacity": capacity, "service": constant("1 s")}
    return {"id": "till", "type": "server", "params": params}


def failure(up: Any, down: Any, **settings: Any) -> dict[str, Any]:
    params = {"target": "till", "time_to_failure": up, "time_to_repair": down, **settings}
    return {"id": "wear", "type": "failure", "params": params}


SINK = {"id": "exit", "type": "sink", "params": {}}
LINE = [("arrivals.out", "till.in"), ("till.out", "exit.in")]


def run(make_model: ModelMaker, *components: dict[str, Any], length: str) -> dict[str, float]:
    model = make_model(list(components), LINE, length=length, format_version=FORMAT_VERSION)
    return metrics_of_model(model)


def test_each_unit_fails_on_its_own(make_model: ModelMaker) -> None:
    """Capacity 2, up 60 s and down 20 s each: both units fail at 60 s and are repaired at
    80 s, so the server has no unit up over [60, 80), [140, 160) and so on: five times in
    400 s. Without ``per_unit`` one unit fails at a time and one is always up."""
    each = failure(constant("60 s"), constant("20 s"), per_unit=True)
    metrics = run(make_model, source(), server(), each, SINK, length="400 s")
    assert metrics["till.availability"] == (400 - 5 * 20) / 400
    one = failure(constant("60 s"), constant("20 s"))
    assert (
        run(make_model, source(), server(), one, SINK, length="400 s")["till.availability"] == 1.0
    )


def test_per_unit_on_one_unit_is_the_same_as_one_process(make_model: ModelMaker) -> None:
    """Judge decision on #359: with capacity 1, ``per_unit`` true gives the same results."""
    exponential = [{"dist": "exponential", "mean": m} for m in ("300 s", "60 s")]
    alone = run(make_model, source("50 s"), server(1), failure(*exponential), SINK, length="10 h")
    each = run(
        make_model,
        source("50 s"),
        server(1),
        failure(*exponential, per_unit=True),
        SINK,
        length="10 h",
    )
    assert each == alone


def test_preventive_replacement_at_an_age(make_model: ModelMaker) -> None:
    """Up 100 s before a failure, replaced at age 60 s for 10 s: the unit is down over
    [60, 70), [130, 140), ..., ten times in 700 s; it never fails."""
    preventive = {"age": "60 s", "duration": constant("10 s")}
    wear = failure(constant("100 s"), constant("50 s"), preventive=preventive)
    metrics = run(make_model, source(), server(1), wear, SINK, length="700 s")
    assert metrics["till.availability"] == (700 - 10 * 10) / 700


def test_a_failure_before_the_age_is_repaired_as_usual(make_model: ModelMaker) -> None:
    """Up 50 s, repair 20 s, age 60 s: it fails at 50 s each cycle of 70 s."""
    preventive = {"age": "60 s", "duration": constant("10 s")}
    wear = failure(constant("50 s"), constant("20 s"), preventive=preventive)
    metrics = run(make_model, source(), server(1), wear, SINK, length="700 s")
    assert metrics["till.availability"] == (700 - 10 * 20) / 700
