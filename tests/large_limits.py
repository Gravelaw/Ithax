"""Programs whose yes/no decisions are linked by a very large number (#787), with their
known optima, for the tests of both optimization adapters."""

from __future__ import annotations

from ithax.model.model import LinearConstraint, LinearObjective, LinearProgram, Variable

#: The 6 x 6 job shop FT06 of Fisher and Thompson (1963): each job's (machine, time) in
#: order. Its least makespan is 55.
FT06 = (
    ((2, 1), (0, 3), (1, 6), (3, 7), (5, 3), (4, 6)),
    ((1, 8), (2, 5), (4, 10), (5, 10), (0, 10), (3, 4)),
    ((2, 5), (3, 4), (5, 8), (0, 9), (1, 1), (4, 7)),
    ((1, 5), (0, 5), (2, 5), (3, 3), (4, 8), (5, 9)),
    ((2, 9), (1, 3), (4, 5), (5, 4), (0, 3), (3, 1)),
    ((1, 3), (3, 3), (5, 9), (0, 10), (4, 4), (2, 1)),
)


def sites(limit: float, fixed: tuple[float, ...], unit: tuple[float, ...]) -> LinearProgram:
    """Open sites at a ``fixed`` cost and ship 29 units at a ``unit`` cost each, a site
    shipping at most ``limit`` when open and nothing when closed."""
    variables: list[Variable] = []
    rows: list[LinearConstraint] = []
    for i in range(len(fixed)):
        variables.append(Variable(f"open_{i}", "binary", None, None))
        variables.append(Variable(f"ship_{i}", "continuous", 0, None))
        rows.append(LinearConstraint(f"link_{i}", {f"ship_{i}": 1, f"open_{i}": -limit}, "<=", 0))
    demand = {f"ship_{i}": 1 for i in range(len(fixed))}
    rows.append(LinearConstraint("demand", demand, ">=", 29))
    cost = {f"open_{i}": price for i, price in enumerate(fixed)}
    cost |= {f"ship_{i}": price for i, price in enumerate(unit)}
    return LinearProgram(tuple(variables), LinearObjective("minimize", cost), tuple(rows))


def job_shop(limit: float) -> LinearProgram:
    """FT06 with a yes/no variable per pair of jobs on a machine, switched by ``limit``."""
    variables = [Variable("makespan", "continuous", 0, None)]
    rows: list[LinearConstraint] = []

    def after(name: str, later: str, earlier: str, time: float) -> None:
        rows.append(LinearConstraint(name, {later: 1, earlier: -1}, ">=", time))

    for j, steps in enumerate(FT06):
        for k, (machine, _) in enumerate(steps):
            variables.append(Variable(f"s_{j}_{machine}", "continuous", 0, None))
            if k:
                before, time = steps[k - 1]
                after(f"order_{j}_{k}", f"s_{j}_{machine}", f"s_{j}_{before}", time)
        last, time = steps[-1]
        after(f"end_{j}", "makespan", f"s_{j}_{last}", time)
    times = {(j, machine): time for j, steps in enumerate(FT06) for machine, time in steps}
    for m in range(6):
        for a in range(6):
            for b in range(a + 1, 6):
                first, second, y = f"s_{a}_{m}", f"s_{b}_{m}", f"y_{m}_{a}_{b}"
                variables.append(Variable(y, "binary", None, None))
                one = {second: 1, first: -1, y: -limit}
                other = {first: 1, second: -1, y: limit}
                rows.append(LinearConstraint(f"a_{y}", one, ">=", times[a, m] - limit))
                rows.append(LinearConstraint(f"b_{y}", other, ">=", times[b, m]))
    return LinearProgram(
        tuple(variables), LinearObjective("minimize", {"makespan": 1}), tuple(rows)
    )
