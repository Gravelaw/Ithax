"""The ``assemble`` block (spec 2 "Assembly"; #354, D11; judge decision on #359).

One input port per entry of ``parts``; when every input holds its quantity, one item leaves
by ``out``: a batch of the parts, listed by port name (code point) and then in arrival
order, created at the earliest part's creation time. Parts are taken first in, first out
per input; the inputs always accept.
"""

from typing import Any

from conftest import ContextMaker, ModelMaker, constant, metrics_of_model, recorder

from ithax.engines.process.blocks import BLOCK_TYPES, Assemble, Item
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.migration import FORMAT_VERSION
from ithax.model.streams import generator_for


def kit(context: Any, parts: dict[str, int]) -> Assemble:
    return Assemble("kit", {"parts": parts}, context, generator_for(7, 0, "kit"))


def test_the_type_is_registered_with_ports_from_its_parts() -> None:
    assert BLOCK_TYPES["assemble"] is Assemble
    block = PROCESS_TYPES["assemble"]
    assert (block.inputs, block.outputs, block.inputs_from) == ((), ("out",), "parts")


def test_parts_are_taken_first_in_first_out_and_listed_by_port_name(
    make_context: ContextMaker,
) -> None:
    context = make_context(0.0, 100.0)
    block = kit(context, {"wheel": 2, "frame": 1})
    sink = recorder(context)
    block.connect("out", sink)
    wheels = [Item(created=float(t), arrived=float(t)) for t in (5, 6, 7)]
    frame = Item(created=1.0, arrived=1.0)

    def at(time: float, port: str, item: Item) -> None:
        def arrive(_event: Any) -> None:
            assert block.inlet(port).accepts()
            block.inlet(port).receive(item)

        context.env.timeout(time).callbacks.append(arrive)

    at(1.0, "frame", frame)
    for time, wheel in zip((5.0, 6.0, 7.0), wheels, strict=True):
        at(time, "wheel", wheel)
    context.env.run(until=100.0)
    [made] = sink.items
    assert sink.times == [6.0]
    assert made.contents == (frame, wheels[0], wheels[1])  # "frame" < "wheel"
    assert made.created == 1.0  # the earliest part's, not the first to arrive here
    assert block.inlet("wheel").waiting_items() == 0


def test_the_deterministic_benchmark_makes_3000_items_in_6000_minutes(
    make_model: ModelMaker,
) -> None:
    """A every 1 min (2 per item) and B every 1.5 min (1 per item), from 0: item k is made
    when A's part 2k + 1 arrives, at 2k + 1 min, so 3,000 items in [0, 6,000) min, and
    B's 4,000 parts leave 1,000 waiting."""
    components = [
        {"id": "a", "type": "source", "params": {"interarrival": constant("1 min")}},
        {"id": "b", "type": "source", "params": {"interarrival": constant("1.5 min")}},
        {"id": "kit", "type": "assemble", "params": {"parts": {"a": 2, "b": 1}}},
        {"id": "exit", "type": "sink", "params": {}},
    ]
    connections = [("a.out", "kit.a"), ("b.out", "kit.b"), ("kit.out", "exit.in")]
    model = make_model(components, connections, length="6000 min", format_version=FORMAT_VERSION)
    metrics = metrics_of_model(model)
    assert metrics["exit.count"] == 3000.0
    assert metrics["a.created"] == 6000.0
    assert metrics["b.created"] == 4000.0
