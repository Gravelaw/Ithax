"""Routing models that several tests share (``docs/specs/domains/routing.md``; #627)."""

from typing import Any


def part(ident: str, kind: str, **params: Any) -> dict[str, Any]:
    return {"id": ident, "type": kind, "params": params}


def routing(*components: dict[str, Any], **more: Any) -> dict[str, Any]:
    head = {"format_version": "0.23", "meta": {"name": "Round"}, "domain": "routing"}
    return {**head, "components": list(components), **more}


def day() -> dict[str, Any]:
    """Two stops with windows and a van, in kilometres."""
    return routing(
        part("yard", "depot", x=0, y=0),
        part("bakery", "stop", x=3, y=4, demand=2, service="5 min", earliest="1 h", latest="2 h"),
        part("school", "stop", x=-6, y=8, demand=1),
        part("van", "vehicle", start="yard", capacity=3, speed="50 1/h", time_cost="20 1/h"),
    )


def table() -> dict[str, Any]:
    """The same three places, by a table of distances and one of times."""
    minutes: dict[str, Any] = {"distance_to": {}, "time_to": {}}
    return routing(
        part("yard", "depot", distance_to={"bakery": 5}, time_to={"bakery": "6 min"}),
        part("bakery", "stop", distance_to={"yard": 5}, time_to={"yard": "7 min"}),
        part("van", "vehicle", start="yard"),
        part("far", "stop", **minutes),
    )


def changed(document: dict[str, Any], ident: str, **params: Any) -> dict[str, Any]:
    """``document`` with these settings of a component; ``None`` takes one out."""
    [component] = [item for item in document["components"] if item["id"] == ident]
    for name, value in params.items():
        component["params"].pop(name, None)
        if value is not None:
            component["params"][name] = value
    return document
