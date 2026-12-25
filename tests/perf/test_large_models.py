"""Spec 3 "Performance targets", large models (#696, #752): a plan of 100,000 decisions opens,
saves one edit and shows its Results within a time budget, and so does a model of 9,001
parameters with 5,873 problems. The interface once drew every row and compared each with every
problem (26 s to open the second), and the service loaded the same model twice for one edit; the
stages are in ``docs/research/perf-large-models.md``.

Run with ``taskset -c 0-3 pytest -m perf`` after ``npm ci`` and ``npm run build`` in ``ui/``, as
``test_interface.py``. The nightly run compares each time with its last ones too.

The plan has the shape of the one it was found with, OR-Library's capacitated warehouse location
problem of 100 sites and 1,000 customers: 100,000 amounts to ship and 100 sites. Its costs come
from a formula, and each site may be opened in part and hold everything, so that it solves in
seconds: what is measured is how it is opened and read, not solved. Its Results are opened as
from Home, so the project's model is read and checked while the results are.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from perf.test_interface import run_in_browser
from perf.test_service import Service, machine
from service.test_runs import wait_until

pytestmark = pytest.mark.perf

#: Milliseconds from the press to the first frame with everything drawn, the largest of three:
#: about twice what the machine of the research note takes, for the slower cores of a laptop.
BUDGETS_MS = {
    "open_ms": 3000,
    "edit_ms": 3000,
    "results_ms": 5000,
    "parameters_open_ms": 2000,
}
#: The most page elements a screen holds; the lists held 229,000 and 506,000.
MOST_ELEMENTS = 3000

SITES = 100
CUSTOMERS = 1000
PARAMETERS = 9001
PROBLEMS = 5873
SOLVE_LIMIT_S = 300.0


def table(over: list[str], values: object) -> dict[str, object]:
    return {"over": over, "values": values}


def large_plan() -> dict[str, Any]:
    """Which sites ship how much to each customer, at the least cost."""
    sites = [f"w{number + 1}" for number in range(SITES)]
    customers = [f"c{number + 1}" for number in range(CUSTOMERS)]
    costs = {
        site: {
            customer: 100 + (row * 37 + column * 91) % 1009 * 1.2345678901
            for column, customer in enumerate(customers)
        }
        for row, site in enumerate(sites)
    }
    ship: dict[str, object] = {"variable": "ship"}
    return {
        "format_version": "0.4",
        "meta": {"name": "100 sites and 1,000 customers"},
        "domain": "optimization",
        "sets": {"site": sites, "customer": customers},
        "tables": {
            "cost": table(["site", "customer"], costs),
            "demand": table(
                ["customer"], {name: 10 + at * 37 % 90 for at, name in enumerate(customers)}
            ),
            "holds": table(["site"], dict.fromkeys(sites, -100_000)),
        },
        "variables": [
            {"id": "ship", "type": "continuous", "lower": 0, "over": ["site", "customer"]},
            {"id": "open", "type": "continuous", "lower": 0, "upper": 1, "over": ["site"]},
        ],
        "objective": {
            "sense": "minimize",
            "terms": [{**ship, "coefficient": {"$table": "cost"}}],
        },
        "constraints": [
            {
                "id": "supply",
                "for": ["site"],
                "terms": [ship, {"variable": "open", "coefficient": {"$table": "holds"}}],
                "op": "<=",
                "rhs": 0,
            },
            {
                "id": "demand",
                "for": ["customer"],
                "terms": [ship],
                "op": ">=",
                "rhs": {"$table": "demand"},
            },
        ],
    }


def many_parameters() -> dict[str, Any]:
    """A shop of three blocks with ``PARAMETERS`` parameters, ``PROBLEMS`` of them out of range."""
    minutes = {"dist": "exponential", "mean": "1 min"}
    return {
        "format_version": "0.1",
        "meta": {"name": "9,001 parameters"},
        "domain": "process",
        "parameters": {
            f"p{at + 1}": {
                "type": "integer",
                "value": 5,
                "min": 1,
                "max": 3 if at < PROBLEMS else 9,
            }
            for at in range(PARAMETERS)
        },
        "components": [
            {"id": "arrivals", "type": "source", "params": {"interarrival": minutes}},
            {"id": "till", "type": "server", "params": {"capacity": 2, "service": minutes}},
            {"id": "exit", "type": "sink", "params": {}},
        ],
        "connections": [
            {"from": "arrivals.out", "to": "till.in"},
            {"from": "till.out", "to": "exit.in"},
        ],
        "experiments": [{"id": "base", "length": "8 h", "warmup": "0 s", "replications": 30}],
        "run": {"target": "local", "fidelity": "standard"},
    }


def project(client: httpx2.Client, model: dict[str, Any], problems: int) -> str:
    """A new project holding ``model``, checked once, so that no later check finds the model as
    loaded at its save: every opening here loads it from its file."""
    name = {"name": model["meta"]["name"], "domain": model["domain"]}
    pid: str = client.post("/v1/projects", json=name).raise_for_status().json()["id"]
    client.put(f"/v1/projects/{pid}/model", json=model).raise_for_status()
    checked = client.post(f"/v1/projects/{pid}/validate").raise_for_status().json()
    assert len(checked["issues"]) == problems, checked["issues"][:3]
    return pid


def finished_run(client: httpx2.Client, pid: str) -> str:
    rid: str = client.post(f"/v1/projects/{pid}/runs", json={}).raise_for_status().json()["run_id"]

    def ended() -> bool:
        return client.get(f"/v1/runs/{rid}").json()["state"] not in ("queued", "running")

    wait_until(ended, SOLVE_LIMIT_S)
    assert client.get(f"/v1/runs/{rid}").json()["state"] == "done"
    return rid


def test_a_large_model_opens_saves_and_shows_its_results_within_the_budgets(
    tmp_path: Path, perf_record: Callable[[dict[str, Any]], None]
) -> None:
    running = Service(tmp_path)
    try:
        first_start_seen = {"interface": {"first_start_seen": True}}
        running.client.put("/v1/settings", json=first_start_seen).raise_for_status()
        plan = project(running.client, large_plan(), 0)
        case = {
            "plan": plan,
            "run": finished_run(running.client, plan),
            "parameters": project(running.client, many_parameters(), PROBLEMS),
            "problems": f"{PROBLEMS:,} errors",
            "budgets": BUDGETS_MS,
        }
        finished, measured = run_in_browser(
            running, tmp_path, "large.perf.ts", {"ITHAX_PERF_CASE": json.dumps(case)}
        )
    finally:
        running.stop()
    record = {
        "check": "A plan of 100,100 decisions and a model of 9,001 parameters in the interface",
        **measured,
        "budgets": BUDGETS_MS,
        **machine(),
    }
    perf_record(record)
    assert finished.returncode == 0, finished.stdout[-4000:] + finished.stderr[-4000:]
    for name, budget in BUDGETS_MS.items():
        assert max(measured[name]) < budget, record
    for screen in ("plan", "results", "parameters"):
        assert measured[f"{screen}_elements"] < MOST_ELEMENTS, record
