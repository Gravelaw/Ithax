"""B1 trial (#294): nonlinear and mixed-integer nonlinear engines on small cases.

Install (scratch venv, outside the repository; Ubuntu 24.04 for Ipopt):
    sudo apt-get install coinor-libipopt-dev libblas-dev liblapack-dev pkg-config
    uv venv -p 3.13 b1 && VIRTUAL_ENV=$PWD/b1 uv pip install pyscipopt==6.3.0 \
        pyomo==6.11.0 cyipopt==1.7.0 scipy highspy packaging
Run (from this folder):
    <venv>/bin/python trial_nonlinear.py > output.txt

Cases, each with a known optimum:
1. HS71 (Hock and Schittkowski 1981, problem 71): smooth NLP with a nonconvex
   constraint; f* = 17.0140173 at (1, 4.7429994, 3.8211503, 1.3794082).
2. Six-hump camel (Dixon and Szego 1978): nonconvex, six local minima; global
   f* = -1.0316285 at (0.0898, -0.7126) and (-0.0898, 0.7126). Started at (1.5, -0.5),
   next to the local minimum f = -0.2155 at (1.7036, -0.7961), to show local against
   global solvers.
3. Servers (MINLP, one integer and a division): choose s servers for arrival rate 4 and
   service rate 1 per server, cost 5 s + 40 * 4 / (s - 4); by enumeration s* = 10,
   f* = 76.6667 (the enumeration below prints it).
4. Facilities (MINLP, binaries and a convex quadratic): open at most two of three
   sites; cost sum (x_i - t_i)^2 + f_i y_i with x_i <= 3 y_i; by enumeration
   y* = (0, 1, 1), f* = 5.45.
"""

import itertools
import time

import pyomo.environ as pyo
from pyscipopt import Model, quicksum

T, F = (1.5, 2.5, 3.0), (0.8, 1.2, 2.0)


def timed(label, solve):
    start = time.perf_counter()
    try:
        result = solve()
    except Exception as error:
        result = f"failed: {type(error).__name__}: {str(error).splitlines()[0][:120]}"
    print(f"{label}: {result} ({time.perf_counter() - start:.2f} s)")


def scip(build):
    model = Model()
    model.hideOutput()
    xs = build(model)
    model.optimize()
    values = tuple(round(model.getVal(x), 4) for x in xs)
    return f"{model.getStatus()} f={model.getObjVal():.7f} x={values} gap={model.getGap():.2e}"


def hs71_scip(m):
    x = [m.addVar(lb=1, ub=5) for _ in range(4)]
    z = m.addVar(lb=None)
    m.addCons(z >= x[0] * x[3] * (x[0] + x[1] + x[2]) + x[2])
    m.addCons(x[0] * x[1] * x[2] * x[3] >= 25)
    m.addCons(quicksum(v * v for v in x) == 40)
    m.setObjective(z)
    return x


def camel_scip(m):
    x, y = m.addVar(lb=-3, ub=3), m.addVar(lb=-2, ub=2)
    z = m.addVar(lb=None)
    m.addCons(z >= (4 - 2.1 * x**2 + x**4 / 3) * x**2 + x * y + (-4 + 4 * y**2) * y**2)
    m.setObjective(z)
    return x, y


def servers_scip(m):
    s, w = m.addVar(vtype="I", lb=5, ub=30), m.addVar(lb=0)
    m.addCons(w * (s - 4) >= 4)
    m.setObjective(5 * s + 40 * w)
    return s, w


def facilities_scip(m):
    x = [m.addVar(lb=0, ub=3) for _ in T]
    y = [m.addVar(vtype="B") for _ in T]
    z = m.addVar(lb=None)
    for xi, yi in zip(x, y, strict=True):
        m.addCons(xi <= 3 * yi)
    m.addCons(quicksum(y) <= 2)
    m.addCons(
        z >= quicksum((xi - t) ** 2 + f * yi for xi, yi, t, f in zip(x, y, T, F, strict=True))
    )
    m.setObjective(z)
    return [*y, *x]


def pyomo_solve(model, solver, **options):
    result = pyo.SolverFactory(solver).solve(model, **options)
    values = tuple(round(pyo.value(v), 4) for v in model.component_data_objects(pyo.Var))
    return f"{result.solver.termination_condition} f={pyo.value(model.obj):.7f} x={values}"


def hs71_pyomo():
    m = pyo.ConcreteModel()
    m.x = pyo.Var(range(4), bounds=(1, 5), initialize={0: 1, 1: 5, 2: 5, 3: 1})
    m.obj = pyo.Objective(expr=m.x[0] * m.x[3] * (m.x[0] + m.x[1] + m.x[2]) + m.x[2])
    m.prod = pyo.Constraint(expr=m.x[0] * m.x[1] * m.x[2] * m.x[3] >= 25)
    m.norm = pyo.Constraint(expr=sum(m.x[i] ** 2 for i in range(4)) == 40)
    return m


def camel_pyomo():
    m = pyo.ConcreteModel()
    m.x = pyo.Var(bounds=(-3, 3), initialize=1.5)
    m.y = pyo.Var(bounds=(-2, 2), initialize=-0.5)
    x, y = m.x, m.y
    m.obj = pyo.Objective(expr=(4 - 2.1 * x**2 + x**4 / 3) * x**2 + x * y + (-4 + 4 * y**2) * y**2)
    return m


def facilities_pyomo():
    m = pyo.ConcreteModel()
    m.i = pyo.RangeSet(0, 2)
    m.x = pyo.Var(m.i, bounds=(0, 3))
    m.y = pyo.Var(m.i, domain=pyo.Binary)
    m.link = pyo.Constraint(m.i, rule=lambda m, i: m.x[i] <= 3 * m.y[i])
    m.count = pyo.Constraint(expr=sum(m.y[i] for i in m.i) <= 2)
    m.obj = pyo.Objective(expr=sum((m.x[i] - T[i]) ** 2 + F[i] * m.y[i] for i in m.i))
    return m


def enumerations():
    servers = min((5 * s + 40 * 4 / (s - 4), s) for s in range(5, 31))
    facilities = min(
        (
            sum(0.0 if y else t * t for y, t in zip(ys, T, strict=True))
            + sum(f * y for y, f in zip(ys, F, strict=True)),
            ys,
        )
        for ys in itertools.product((0, 1), repeat=3)
        if sum(ys) <= 2
    )
    print(
        f"enumeration: servers s*={servers[1]} f*={servers[0]:.7f}; facilities y*={facilities[1]} f*={facilities[0]:.7f}"
    )


def cyipopt_direct(objective, start, bounds, constraints=()):
    import numpy as np
    from cyipopt import minimize_ipopt

    result = minimize_ipopt(
        objective,
        np.array(start, dtype=float),
        bounds=bounds,
        constraints=constraints,
        options={"print_level": 0},
    )
    return (
        f"status={result.status} f={result.fun:.7f} x={tuple(round(float(v), 4) for v in result.x)}"
    )


def hs71_direct():
    def f(x):
        return x[0] * x[3] * (x[0] + x[1] + x[2]) + x[2]

    cons = [
        {"type": "ineq", "fun": lambda x: x[0] * x[1] * x[2] * x[3] - 25},
        {"type": "eq", "fun": lambda x: sum(v * v for v in x) - 40},
    ]
    return cyipopt_direct(f, (1, 5, 5, 1), [(1, 5)] * 4, cons)


def camel_direct():
    def f(v):
        x, y = v
        return (4 - 2.1 * x**2 + x**4 / 3) * x**2 + x * y + (-4 + 4 * y**2) * y**2

    return cyipopt_direct(f, (1.5, -0.5), [(-3, 3), (-2, 2)])


def main():
    import cyipopt
    import pyscipopt

    model = Model()
    print(
        f"pyscipopt {pyscipopt.__version__}, SCIP {model.version()}, pyomo {pyo.__version__ if hasattr(pyo, '__version__') else __import__('pyomo').__version__}, cyipopt {cyipopt.__version__}"
    )
    enumerations()
    for name, build in [
        ("hs71", hs71_scip),
        ("camel", camel_scip),
        ("servers", servers_scip),
        ("facilities", facilities_scip),
    ]:
        timed(f"SCIP {name}", lambda build=build: scip(build))
    timed("cyipopt (scipy interface) hs71", hs71_direct)
    timed("cyipopt (scipy interface) camel from (1.5, -0.5)", camel_direct)
    timed("Pyomo+cyipopt hs71", lambda: pyomo_solve(hs71_pyomo(), "cyipopt"))
    timed("Pyomo+cyipopt camel from (1.5, -0.5)", lambda: pyomo_solve(camel_pyomo(), "cyipopt"))
    timed("Pyomo+ipopt (executable) hs71", lambda: pyomo_solve(hs71_pyomo(), "ipopt"))
    timed("Pyomo+scip (executable) facilities", lambda: pyomo_solve(facilities_pyomo(), "scip"))
    timed(
        "Pyomo MindtPy (HiGHS + cyipopt) facilities",
        lambda: pyomo_solve(
            facilities_pyomo(), "mindtpy", mip_solver="appsi_highs", nlp_solver="cyipopt"
        ),
    )


if __name__ == "__main__":
    main()
