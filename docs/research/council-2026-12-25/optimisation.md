# Optimisation

## Verdict
The well-scaled small models I tried solve correctly, with correct dual signs and an honest status for infeasible, unbounded and gap-stopped cases. But the engine can report `optimal`, gap 0, for a plan that breaks the user's own constraints, with no warning, when a fixed-charge ("big-M") limit is large. Site selection, lot sizing and scheduling all use that form, and M30 and any big-M scheduling model depend on it. **Fix OPT-1 first.** A student or analyst can plan with Ithax today. An OR team cannot yet, because infeasibility is unexplained, plans take no parameters or scenarios, and the format is narrow.

## Keep
1. Exact status and gap logic: a plan stopped at its limit is never called optimal, and integer models report no misleading duals.
2. The W211 "other plans reach the same objective" idea (its cost needs a bound, OPT-3). Commercial tools rarely say this.
3. KN with a stated, limited guarantee. In my Monte Carlo (5 systems, slippage configuration, 300 trials) it picked the best 95.7% of the time against a promised 95%.
4. SCIP as a separate process, giving global answers: it found the global minimum of a multimodal test, −1.8996 at 5.1454.
5. Named expansion (`ship[north,city]`) and refusal of features an engine does not solve (E523).

## Findings
All scripts are in `/tmp/council/optimisation/`. Run one with `bash r.sh <script>`.

| id | sev | finding | evidence | status | fix | size | where |
|---|---|---|---|---|---|---|---|
| OPT-1 | **P0** | **An `optimal` plan can break its own constraints.** HiGHS accepts `open = 2.9e-7` as 0 (its tolerance is 1e-6). With a limit of 1e8 that lets 29 units through. Ithax then rounds `open` to 0 and computes a slack of −29, but still reports `optimal`, gap 0, no warning. | `P0_bigM.json` (4 variables): reported 145, true 675. Same result through `LocalTarget` (`e2e.py`). At a limit of 1e7, 3 of 8 random site models are wrong (`fixed.py`), and job shop FT06 is reported as 47 where the optimum is 55 (`ft06.py`). At 1e8 and 1e9 every site model is wrong. No error seen at 1e5 or 1e6. Cause: `optimize/solver.py` `_reported_values` rounds, and nothing checks the slacks afterwards. SCIP solved the three failing files I gave it correctly. | NEW | After rounding, check every row and bound against a relative tolerance. If one fails, solve again with `mip_feasibility_tolerance` 1e-9, which gave the right objective in all 8 cases tried (`fix.py`). FT06 at 1e9 still broke a row by 1, so if the check fails again, fix the integers and re-solve, or refuse to say `optimal`. Warn at load when a coefficient on a binary is over about 1e6 times the others. Apply the check to SCIP and trade-off points too. | M | Now, before beta |
| OPT-2 | **P0** | **Very small coefficients and limits are silently ignored.** `1e-10 x >= 1e-8` returns x = 0, `optimal`, "tight"; the true answer is 100. `x + y >= 5e-8` returns 0. "Tight" is an absolute 1e-6, so a limit with 5e-7 t spare is called fully used. | `cases.py`, `more.py`, `P0_tiny.json`. In `P0_tiny2.json`, a 5e-10 coefficient beside a coefficient of 1 is dropped: cost 2e9, although that model is an extreme case. Reaching this needs unusual units. | NEW | Issue a load warning when a non-zero coefficient is below 1e-9 (HiGHS's default cut-off, from memory; confirm it) or a row's numbers are below its tolerance. Scale rows before the solve. Judge "tight" relative to the row. | S | With OPT-1 |
| OPT-3 | P1 | **An answer already found can be lost.** The default solver time limit is empty while the run limit is 600 s, so a hard plan is killed with E192 and nothing is kept. The two alternate-plan probes also run before the result is written. | `lim.py`, a 10 × 10 job shop with the run limit set to 20 s: `failed`, no summary. The same model with a 10 s solver limit: a `feasible` plan, 197, gap 24%. Probes took 0.92 s to 3.72 s on a 20 × 40 site model (`probe.py`). | NEW | Default the solver limit to about 80% of the run limit. Write the answer before probing. Cap the probes at the first solve's time. | S | M21a |
| OPT-4 | P1 | **"The problem is infeasible" is the whole diagnosis.** Spec 4 promises to name limits in conflict "where the solver reports them", but the adapter never asks for them, so that text can never appear. | `finding.py`. `direct.py` calls `getIis` in the bundled HiGHS 1.16.1 and gets exactly {oven, order_b, order_c}, leaving out the irrelevant flour limit. | TRACKED BUT WRONG (M21c wording has no engine work behind it) | Call `getIis` for linear models. For all models, offer "the smallest change that makes it work" with `feasibilityRelaxation`. For unbounded models, name the variable that runs away. | M | M21c |
| OPT-5 | P1 | **M30's what-if and M34's forecast link have nothing to connect to.** An optimisation model may declare `parameters`, but no coefficient, bound or limit can refer to one, and `experiments` is refused for the domain. A study is an experiment's object, and a chain link feeds a parameter. | `gap.py`: `/experiments` is E100. `gap2.py`: `{"$param"}` is E123. M26's row covers process and system dynamics models only. | TRACKED BUT WRONG (M26, M30, M34) | Let a coefficient, a limit and a table cell take a parameter, and let a plan have scenarios. Then "today's plan against 10% more demand" is one comparison. | M | New step before M26 |
| OPT-6 | P1 | **Building the model is the bottleneck, and linopy is not the cure.** Ithax makes one Pyomo component per variable and row. | Transport, 100,000 variables, same optimum of 14,061 each way; table below. | TRACKED BUT WRONG (M32 asks only "linopy or Pyomo?") | Pass the already expanded program straight to `highspy`. It also opens IIS, ranging, tolerances and cancel callbacks. | M | Before M30 |
| OPT-7 | P1 | **The format blocks standard planning models.** Not expressible directly: lags, sparse sets, a filter on a sum, a table times a number, a constant in the objective, two-sided limits, semi-continuous variables, indicator and SOS constraints, min/max. A nonlinear expression cannot be indexed. | `gap.py`. Workarounds: 0/1 tables for lags, and hand-written big-M for indicators, which leads into OPT-1. | Partly TRACKED (M32: pairs, lags, tables from files) | Add to M32: a `where` filter, table × number × parameter, an objective constant, and semi-continuous and indicator limits with a limit derived from bounds. Add "soft limit with a penalty" and piecewise-linear cost as named constructs that Ithax expands. | L | M32, moved before M30 |
| OPT-8 | P1 | **A search cannot limit its own inputs.** `constraints` apply to simulated metrics. "Tills plus packers at most 12" or "spend at most £50,000" cannot be stated before a run. AnyLogic's OptQuest has both kinds. | Spec 2 "Simulation-based optimization"; [AnyLogic Cloud help](https://anylogic.help/cloud/experiment/optimization.html), read through search on 2026-12-25. | NEW | Add linear limits on the search variables. Drop settings that break them before simulating. | M | M26 |
| OPT-9 | P2 | **A setting is "feasible" on its average alone.** A setting truly one standard error on the wrong side passes about 16% of the time; one exactly on the limit, half the time. KN is switched off whenever a constraint exists, which is the usual business case. | Spec 2 "Feasible"; `ranking.py` `selection_reason`; `feas.py` (normal theory, not a run). | NEW | Report each constraint as met, not met, or "too close to call" from its interval. Later, a constrained selection procedure. | S, then M | M26 |
| OPT-10 | P2 | **A trade-off disappears without a word when a gap is set.** With `mip_gap` of 1% or 5% the run ends with no `trade_off` in the results and no issue. Inside a front, points that hit a limit are also dropped silently. | `gapfront.py`; `optimize/adapter.py` and `front.py` keep only `optimal` solves. | NEW | Keep `feasible` points and mark them with their gap. Say how many grid points gave no plan. | S | M21a |
| OPT-11 | P2 | **The front does not say it may be incomplete.** On an integer model, 5 points found 4 of 5 trade-offs and weighted sums found 3 of 5. Every point reported was truly non-dominated. | `front.py` against full enumeration, 3 models. | NEW | Add one sentence to the result, and an "all of them" option for two integer objectives. | S | M26 |
| OPT-12 | P2 | **No sensitivity ranges, no reduced costs, and duals carry no meaning in words.** HiGHS gives ranging in one call. | `direct.py`: on the product mix, wood's price holds from 225 to 600 and labour's from 300 to 800. | NEW | "One more hour of labour is worth 4, between 300 and 800 hours." Say so when the optimum is degenerate. For integer plans, re-solve with the limit one unit looser. | M | M21a or M30 |
| OPT-13 | P2 | **#631 is not rounding noise.** With a limit of 197, 54.999999 comes with a row broken by 1e-6: HiGHS used its tolerance. Snapping the number to 55 would hide the cause of OPT-1. | `ft06.py`: worst slack −9.99e-7 at 197, 0 at 1,000. | TRACKED BUT WRONG (#631, M29) | Close it with OPT-1's tighter solve, not a wider rounding rule. | S | With OPT-1 |
| OPT-14 | P2 | **statsforecast cannot be installed beside Ithax today.** It requires pandas below 3; `uv.lock` has 3.1.2. | `uv pip compile` fails with that reason; [PyPI](https://pypi.org/pypi/statsforecast/json). | NEW (blocks M34) | Run it as a separate process with its own environment, or use statsmodels. Decide at M29, not M34. | S | M34 note |
| OPT-15 | P3 | HiGHS 1.16 turned its parallel MIP solver on by default, while the adapter declares no parallel mode and ignores the workers setting. | [Releases](https://github.com/ERGO-Code/HiGHS/releases). Six repeats of three models gave identical plans (`det.py`), so I saw no harm. | NEW | Set `threads` from the workers setting and record it in the manifest. | S | With OPT-6 |

**OPT-6 measurement** (`perf_build.py`; one run each, 4 shared cores; import time excluded)

| Route | Build and solve | Peak memory |
|---|---|---|
| Ithax today, with probes | 13.4 s | 840 MiB |
| Ithax today, probes off | 5.5 s | 538 MiB |
| Pyomo written with indexed components | 1.7 s | 289 MiB |
| linopy 0.10.1 | 0.26 s | 226 MiB |
| `highspy` directly from arrays | 0.21 s | 123 MiB |
| `highspy` from Ithax's expanded program (`direct.py`) | 0.28 s, plus 0.7 s to load and expand | not measured |

**Cases checked and correct:** infeasible; unbounded (linear and integer); infeasible with an unbounded direction; alternate optima; equality-only with a free variable (duals 1.5, −0.5, 2.5 checked by hand); dual signs for min and max; semi-continuous through a binary; negative integers; infeasible nonlinear; gap stop.

**One SCIP case to know about:** minimising x·y with no bounds never ends on its own. With an 8 s limit it returns a "plan" of −4e16. Ask for bounds on every variable of a nonconvex model.

## Future state
**M30 to M34 are the right subjects in the wrong order.** M30's templates (lot sizing, facility location) use the form OPT-1 breaks, and its what-if has no mechanism (OPT-5). I propose:

1. **Now, before beta:** OPT-1, OPT-2, OPT-13. **M21a/M21c:** OPT-3, OPT-4, OPT-10.
2. **"Plans you can trust and vary" (new, before M26):** direct `highspy`, parameters and scenarios in plans, plan-against-plan comparison, ranges (OPT-5, 6, 12).
3. **M32 before M30.** The templates should teach lags and sparse sets, not 0/1 tables. This reopens the owner's order of 2026-12-17, which put templates first to discover what is missing; `gap.py` and the planning note already show it.
4. **M30, then M31.** Scheduling gives small manufacturers the most and should come before M25 and M25a: a shop owner needs a Gantt chart more than a multibody model. Split the Gantt view from M31 now. M31 as written is L or larger.
5. **M34, then M33.** Every plan needs a demand figure; fewer need routes. M24's calculators can stay where they are.

**Simulation-optimisation.** Exhaustive, then TPE, then KN is a sound and unusually honest mix for one objective and few settings. It is weaker than OptQuest in practice on input limits (OPT-8), constrained selection (OPT-9) and replications that adapt to noise during the search. NSGA-II needs many evaluations, so for slow models with budgets under about 200, offer a surrogate search once M26 lands. Do not add more algorithms before OPT-8.

**Where Ithax can win.** It will not beat Gurobi or Hexaly on speed or scale and should not claim to. It can be the best free choice for a planner at a small firm, or a student, who wants to optimise a plan, simulate that plan under variability, and read in plain words why it is or is not feasible. That needs OPT-1, OPT-4 and OPT-5. **Stochastic and robust planning** is best offered as that loop (solve, simulate, adjust), plus a scenario-indexed plan once parameters exist.

**Industries blocked today:** detailed scheduling and rostering with rules (needs CP-SAT); routing (PyVRP); process blending with pooling at scale (indexed nonlinear terms); energy unit commitment (lags, minimum up-times); portfolio models (indexed quadratic terms).

## Packages
| Package | Verdict | Licence | Note |
|---|---|---|---|
| highspy 1.16.1 | Keep, call directly | MIT | [PDLP](https://ergo-code.github.io/HiGHS/dev/solvers/) runs on NVIDIA GPUs, and HiPDLP on AMD too. The docs say it is unlikely to beat simplex or interior point on a CPU. Do not build GPU support for desktop-sized plans. |
| Pyomo 6.11.0 | Drop once OPT-6 lands | BSD-3-Clause | Its solver interface is a development preview, by the adapter's own docstring. |
| linopy 0.10.1 | Do not add | [MIT](https://pypi.org/pypi/linopy/json) | Fast, but pulls in xarray, dask and polars for what a short direct build does. |
| PySCIPOpt 6.3.0 | Keep | Apache-2.0 engine (repository's record) | Also useful as a cross-check on OPT-1. |
| OR-Tools 9.15 | Add at M31 | [Apache-2.0](https://pypi.org/pypi/ortools/json) | 10.0.0rc1 is out; decide which at M31. Resolves with the pandas and numpy Ithax locks. |
| PyVRP 0.14.1 | Add at M33 | [MIT](https://pypi.org/pypi/pyvrp/json) | Still 0.x; pin it. |
| stockpyl 1.0.2 | Add at M24 | MIT | Resolves with the locked pandas and numpy. |
| statsforecast 2.1.1 | Not in-process | [Apache-2.0](https://pypi.org/pypi/statsforecast/json) | OPT-14. |
| Optuna, pymoo | Keep | see `docs/DECISIONS.md` | No additions needed now. |

## Journeys
| Persona | Task | Done when |
|---|---|---|
| Production planner | A plan is impossible: find out why | The two or three limits in conflict are named, with the smallest change that fixes it |
| Small manufacturer | Compare today's plan with 10% more demand | Both plans sit side by side, with the changed decisions listed |
| OR analyst | Trust check: enter a limit of 100,000,000 on a yes/no decision | The right answer, or a clear warning; never a broken plan |
| Business user | A hard plan runs out of time | The best plan so far and its gap are shown |
| Operations manager | Find the best staffing within a fixed budget | The budget is entered before the search, and no setting tried exceeds it |
| Analyst | Optimise a plan, then simulate it with variable demand | The share of weeks in which the plan holds is stated |

## Not checked
- The interface: I tested the engine, findings and run target, not the screens.
- Whether HiGHS 1.16 ships indicator or SOS constraints; its release page does not mention them.
- OptQuest's price and its own statistical guarantees; the desktop AnyLogic help page refused access.
- OPT-1 at sizes above about 100 variables, and the running time of the tighter tolerance on hard models.
- FT10 on CP-SAT, PyVRP and stockpyl answers: I relied on the repository's planning note.
