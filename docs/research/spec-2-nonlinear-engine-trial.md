# Spec 2 research: nonlinear and mixed-integer nonlinear engine trial (B1)

## Question

Owner decision B1 (2026-11-13) adds nonlinear and mixed-integer nonlinear objectives in
Phase 2, after an engine trial, "for example Ipopt or SCIP through Pyomo". HiGHS, today's
optimization engine, solves linear, mixed-integer linear and convex quadratic models only.
Which engine solves small nonlinear (NLP) and mixed-integer nonlinear (MINLP) cases with
known optima, installs into the Linux package, and passes spec 1's engine licence rule?
(#294; the choice is #291, decided by the judge.)

## Finding

Run on 2026-12-03 in the agent container (Ubuntu 24.04, Python 3.13) with
`docs/research/spec-5-trials/nonlinear/trial_nonlinear.py`; its output is `output.txt` beside it.

- **Candidates and installs** (PyPI JSON, read 2026-12-03):
  - PySCIPOpt 6.3.0, MIT, with wheels that bundle SCIP 10.0 (Apache-2.0 since SCIP 9). One
    `pip install`; no system library.
  - cyipopt 1.7.0, EPL-2.0, source only. It needed Ipopt from apt (`coinor-libipopt-dev`
    3.11.9, while Ipopt's current series is 3.14), BLAS and LAPACK development files, and a
    compile. The first build failed at the link step until `libblas-dev` and
    `liblapack-dev` were installed.
  - Pyomo 6.11.0, BSD-3-Clause, a modelling layer. Its `ipopt` and `scip` routes need solver
    executables, which pip does not install; its `cyipopt` route and the MindtPy MINLP
    decomposition need the compiled `pynumero_ASL` extension. None of the four Pyomo runs
    started (`output.txt`).
- **Results** against the known optima:

  | Case | Known optimum | SCIP (PySCIPOpt) | Ipopt (cyipopt) |
  | --- | --- | --- | --- |
  | HS71 (Hock and Schittkowski 1981, problem 71), NLP | 17.0140173 | optimal 17.0140165, gap 0, 0.13 s | 17.0140173, 0.03 s |
  | Six-hump camel (Dixon and Szegő 1978), nonconvex NLP from (1.5, −0.5) | −1.0316285 | optimal −1.0316290, gap 0, 0.11 s | −0.2154638, the local minimum next to the start |
  | Servers: 5s + 40·4/(s − 4), s whole | 76.6667 at s = 10 (enumerated) | optimal 76.6666666 at s = 10 | cannot: an integer variable |
  | Facilities: at most two of three sites, convex quadratic cost | 5.45 at y = (0, 1, 1) (enumerated) | optimal 5.4499998 | cannot |

- **What SCIP claims.** SCIP solves NLP and MINLP by spatial branch and bound and reports a
  proven global optimum with a gap, or a gap when stopped; Ipopt gives a local optimum. A
  stopped SCIP solve fits M20's `feasible` status with its gap, as HiGHS's does.
- **How HiGHS is driven today.** The HiGHS adapter builds its model through Pyomo
  (`src/ithax/engines/optimize/solver.py`, `pyomo.contrib.solver`'s `SolverFactory("highs")`),
  not through `highspy`'s own API. Whether M20 builds SCIP's model through Pyomo or through
  PySCIPOpt's API is a reversible reading for that milestone (judge decision on #291).
- **Wheels.** PyPI lists PySCIPOpt 6.3.0 wheels for CPython 3.9 to 3.15 on manylinux 2.28
  x86_64 and aarch64, including `cp312` and `cp313` (PyPI JSON, read 2026-12-03).
- **What the wheel bundles.** The `cp313` x86_64 wheel (SHA-256 `0761e4cd…ef3b`, equal to
  PyPI's digest) holds `pyscipopt/scip.cpython-313-x86_64-linux-gnu.so` and, in
  `pyscipopt.libs/`, `libscip-d031042e.so.10.0`, `libgfortran-e2a3c254.so.5.0.0` and
  `libquadmath-80a2a415.so.0.0.0`. Its only licence file is PySCIPOpt's MIT `LICENSE`
  ("Copyright (c) 2025 Zuse Institute Berlin"). The version strings in `libscip` (`strings`)
  and its build paths (`scipoptsuite-deploy/scip-10.0.2`) show what was compiled in; PaPILO is
  "not available", GMP is off and Boost is absent:

  | Component | Version (from the binary) | Licence | Checked against |
  | --- | --- | --- | --- |
  | SCIP | 10.0.2 | Apache-2.0 | `LICENSE` at tag `v10.0.2`; `CHANGELOG`: "Changed license to Apache 2.0" in SCIP 8.0.3 |
  | SoPlex | 8.0.2 | Apache-2.0 | `LICENSE` on `scipopt/soplex` master (the `release-802` path did not resolve) |
  | Ipopt | 3.14.19 | EPL-2.0, **no secondary licence designated** | `LICENSE` at `releases/3.14.19`: Exhibit A is the blank template |
  | MUMPS (Ipopt's linear solver) | 5.x (the string is garbled) | CeCILL-C, from general knowledge | not checked: MUMPS's own file was not read; coin-or's ThirdParty-Mumps build files are EPL-2.0 |
  | METIS | not in the strings | Apache-2.0 | `LICENSE` on `KarypisLab/METIS` master |
  | Nauty | 2.8.8 | Apache-2.0 | its home page, pallini.di.uniroma1.it |
  | sassy | 2.1 | MIT | `LICENSE` on `markusa4/sassy` main |
  | CppAD | 20180000.0 | EPL-2.0 OR GPL-2.0-or-later today | `readme.md` on master; the 2018 release's own notice not read |
  | zlib | 1.2.11 | Zlib | from general knowledge |
  | libgfortran, libquadmath | GCC's | GPL-3.0 with the GCC Runtime Library Exception; LGPL-2.1-or-later | from general knowledge |

- **Licence rule.** Spec 1 lets an engine be imported into the service process only when its
  licence is recorded as compatible with AGPL-3.0 for a combined work. Ipopt's EPL-2.0 has no
  secondary licence designated, and EPL-2.0 alone is not GPL-compatible, so the combined
  library is not shown compatible. The adapter is therefore `invocation: process`: the service
  and the run worker never import `pyscipopt`; a separate process imports it, reads a model
  file the adapter wrote (SCIP reads CIP, MPS, OSiL and other formats) and writes the solution
  to a file. This is the rule as written and F4's "engines run as separate processes
  exchanging files", so it is met cleanly and needs no new owner question. MUMPS's CeCILL-C
  and the bundled Ipopt go on F4's list for the deferred legal review.

## Sources

- PyPI JSON for `pyscipopt`, `pyomo` and `cyipopt`, <https://pypi.org/pypi/<name>/json>,
  read 2026-12-03; the wheel
  `pyscipopt-6.3.0-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`.
- Upstream licence files, read 2026-12-03 from `raw.githubusercontent.com`:
  `scipopt/scip` `v10.0.2` (`LICENSE`, `CHANGELOG`), `scipopt/soplex` master,
  `coin-or/Ipopt` `releases/3.14.19`, `coin-or/CppAD` master `readme.md`,
  `KarypisLab/METIS` master, `markusa4/sassy` main; nauty's home page
  <https://pallini.di.uniroma1.it/>.
- Hock, W. and Schittkowski, K. (1981). *Test Examples for Nonlinear Programming Codes*.
  Lecture Notes in Economics and Mathematical Systems 187, Springer: problem 71.
- Dixon, L. C. W. and Szegő, G. P. (eds.) (1978). *Towards Global Optimisation 2*.
  North-Holland: the six-hump camel function.
- `docs/DECISIONS.md` 2026-11-13, B1; guide "Milestones" M20.

## Decision

Judge decision (owner-delegated, 2026-12-03) on #291, recorded in
`docs/decisions/2026-12-03-nonlinear-engine.md`: SCIP from the PySCIPOpt wheel is the only NLP
and MINLP engine, with no separate Ipopt and no cyipopt. The trial supports it: SCIP solved all
four cases to a proven optimum from one wheel; Ipopt found only a local optimum on the
nonconvex case, cannot solve the mixed-integer cases and needed a system library; Pyomo's
solver routes need binaries pip does not provide. The adapter is `invocation: process`
(above). For M20: status `optimal` only when SCIP proves it, otherwise `feasible` with the gap;
a function SCIP cannot handle is refused with an issue code, never approximated (rule 7); the
Linux package lists every component above with its notice and source pointer, and
`pytest -m package` solves a small NLP and a small MINLP with no network.

## Tested

- The trial script, run once; every number above is from `output.txt`.
- The wheel inventory: `unzip` of the `cp313` wheel, `readelf -d` and `strings` of
  `libscip`, and the upstream files listed under Sources.
- Not tested: larger models or time limits; SCIP's handling of functions other than
  polynomials and division (`exp`, `log`); SCIP run in a separate process from a file (M20
  builds that); the `cp312` wheel's contents (assumed equal to `cp313`'s); MUMPS's and the
  2018 CppAD's own licence files; Ipopt 3.14 through cyipopt (only apt's 3.11.9); Pyomo with
  solver executables installed.
