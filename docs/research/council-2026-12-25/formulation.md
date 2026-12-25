# Formulation and process chemistry

## Verdict
**The engine can already optimise nonlinear blends, and proves the answer when the recipe is small. A formulator cannot use it.** Haverly's three pooling problems and an eight-ingredient paint that I composed all came out right.
But no blending rule can be typed in the app, the model format has no idea of an ingredient or a property, and nothing learns a rule from lab data. Most paint properties have no formula, so that last gap decides whether the product is useful.
**Fix first:** let a user type a formula (FRM-1). Then build a recipe sheet and "learn a rule from my lab results". There is good open data to test it, including a real lacquer data set.

## Answer to the owner
- **How is nonlinear mixing handled today?** A limit or goal may hold an expression tree (sum, product, divide, power by a number, exp, log, sqrt, abs, sin, cos). SCIP solves it. When SCIP says `optimal`, that is the best answer anywhere for the model as written, within its tolerance. It must be written in the model file or by an assistant.
- **Is there an open data set?** Not in the repository today. I found several with a licence that allows use. See "Open data".

## Keep
1. SCIP in its own process, with `optimal` only when proven (spec 2 "Nonlinear optimization").
2. Expressions stored as data, never as code. Each node has its own error location.
3. The Plan screen reads an expression out in words. The base for editing is there.
4. The M26 choice of a scikit-learn Gaussian process with a stated error, and no PyTorch.

## What I tested
Scripts are in `/tmp/council/formulation/`. Run one with `bash r.sh <script>`. The fitting scripts (`lacquer.py`, `shift.py`, `conc.py`, `sham.py`) run with `v/bin/python` from that folder.

| Test | Result | Independent check |
|---|---|---|
| Haverly 1, 2, 3 (`haverly.py`), pooling with sulphur limits | 400, 600, 750, all `optimal`, under 0.2 s | The known best profits. [MINLPLib](https://www.minlplib.org/haverly.html) confirms 400 for the first; 600 and 750 are the values in the task |
| Paint, 8 ingredients (`paint.py`): log-viscosity with interaction terms and a crowding term, PVC against CPVC, density by volume, hiding power, VOC per litre, four "absent or above a minimum" ingredients | Cost per litre 1.5665, `optimal`, 1.0 s. Cost per kg 1.1127, 0.6 s | SciPy, 16 on/off patterns × 12 starts (`paint_ms.py`): 1.5665 and 1.1127, same recipes. Other starts stopped at worse local answers, up to 1.5765 and 1.1297 |
| Quadratic Scheffé model, NIST yarn data (`scheffe.py`) | Best elongation 17.384 at 29.4% / 0 / 70.6% | Grid search and hand calculus agree |
| Three goals as one desirability score | 0.5906, `optimal`, 1.5 s | Grid 0.5906 |
| Made-up blends of 10, 20, 40, 80 ingredients (`scale.py`, 40 s limit) | 10 is proven in 4.8 s. The rest are `feasible`, with gaps of 137%, 477% and 7,851% | The 20 and 40 plans beat a 25 s random multi-start (`pool2.py`), so the plans are good but unproven |

The paint is my own composition with plausible numbers, not a published recipe. Cheapest per litre and cheapest per kg are **different recipes** (0.357 against 0.296 latex). Paint is sold by the litre, so the app must ask which one is meant.

## Findings

| id | sev | finding | evidence | status | fix | size | where |
|---|---|---|---|---|---|---|---|
| FRM-1 | **P1** | **A nonlinear rule cannot be entered or changed in the app.** Nor can the engine be chosen there. | Driven in the built app (`ui.cjs`, `Emulsion_Y.png`): "Change an expression in the model file or with an assistant." The new-plan form has linear coefficients only. `ui/src/canvas/expression.ts:4` | NEW as work (#414 chose read-only) | A formula box per goal and limit, for example `exp(4.6*latex + 6*latex*glycol)`. Text is parsed to today's tree. `model/sd_expressions.py` already has a safe parser. Offer SCIP when a formula appears. | M | M26a |
| FRM-2 | **P1** | **No rule can be learned from lab data.** Real mixing rules come from 10 to 100 trials. M26's surrogate is fitted only from Ithax's own runs, not from a table of measurements. | Spec 5: a surrogate is fitted "from a `done` run whose `study.kind` is `design`" | TRACKED BUT WRONG (M26) | Let the same fit read a project data table. Offer linear, quadratic Scheffé and Gaussian process. Show cross-validated error and the range covered. | M | M26 |
| FRM-3 | P1 | **There is no recipe object.** Shares that sum to 100%, ingredient properties, mass against volume, a property as a named result, and "absent or above 2%" must all be built by hand. | My paint needed 8 extra limits and 4 yes/no variables for four optional ingredients. PVC, density and viscosity do not appear in the results, only the slack of their limits. | NEW | A recipe sheet that Ithax expands into a plan (issue C). | L | New M26b |
| FRM-4 | P1 | **Indexed plans cannot carry indexed nonlinear terms.** A `for` repeats the same expression unchanged, and a table cannot appear in an expression. | `index.py`: `w` over a set is E175; a `$table` node is E520. With `for`, `c[a]` and `c[b]` both got `w[a]²`. A pooling or multi-product model must be written out name by name. | TRACKED BUT WRONG (M32 covers linear pairs and lags only) | Let an expression hold an indexed sum, a member of the current index and a table value. Refuse an unindexed expression under a `for`, or warn. | M | M26a, with "planning words" |
| FRM-5 | P2 | **Several goals and a nonlinear rule cannot be combined, and the two hints contradict.** HiGHS says "set the engine to scip"; SCIP then says "set the engine to highs". | `hints.py`: two E523s. I had to make the trade-off by hand with one run per cost level. | NEW | Run ε-constraint points through SCIP too: each is an ordinary solve. Until then, one message: "no engine does both". | S to M | Hint now; M26a |
| FRM-6 | P2 | **Solver noise is shown as amounts of an ingredient.** | `gap.py`, Haverly 1: "Best found: a = -0.000000009374 … px = -0.000000009709". A recipe with a negative amount destroys trust. | TRACKED (#631), wider than its example | Clip a value to its bound when it is within the solver's tolerance, then recheck every limit (the check OPT-1 asks for). | S | With OPT-1 |
| FRM-7 | P2 | **The words hide a proof and dress up a failure.** A proven global answer and a stopped one both start "Best found". An 80-ingredient blend can be "within 7,850% of the best possible". | `gap.py` printed "within 2,420% of the best possible" for a 40-ingredient blend stopped at 5 s | NEW | Proven: "No other recipe in these limits does better, for the rules as entered." Gap above about 50%: "Good plan found; not proven. The solver can only say the best is no lower than X." | S | M21c |
| FRM-8 | P2 | **A learned Gaussian process cannot be optimised with proof.** | `lacq_opt.py`: with 55 or 65 lacquers, SCIP found a sensible recipe but its gap was 13,300% to 54,800% after 20 s. The quadratic rule was proven in 0.3 s. | NEW | Quadratic rule goes to SCIP ("proven for this rule"). Gaussian process goes to a many-start search ("best found"). Never blur the two. | S | M26 |
| FRM-9 | P2 | **Uncertainty in the rule is not carried to the recipe.** | NIST yarn (`shift.py`): best share 29.4%, but the 95% range is 10% to 38%, from 15 measurements | NEW | Show the range, and offer "keep a safety margin": meet each limit with a stated probability. | M | M26 |
| FRM-10 | P3 | A limit of an unused ingredient is called "fully used". | Paint result: `talc_min` and `talc_max` are "Yes" with talc at 0 | NEW | Goes away with FRM-3 | S | M26b |

No P0 found: every answer I could check was right.

## Future state
**Ranked for a formulator**
1. Type a formula; see each property as a result (FRM-1, FRM-3).
2. Learn a rule from lab data, with its error (FRM-2).
3. Recipe sheet: ingredient table, mass and volume, sum to 100%, optional ingredients, VOC and similar caps.
4. Plan the trials: mixture designs with bounds, and D-optimal designs for a restricted region.
5. Several goals: trade-off curve first, desirability second. Desirability hides the trade, so show the parts.
6. Suggest the next 1 to 5 trials.
7. Safety margin for uncertain rules and weighing error.
8. Round a recipe to batch size and pack sizes, then recheck every limit. This is a small whole-number model.

**Refuse or defer**
- Regulatory compliance claims. Offer user-entered caps with a source field, never "compliant".
- Colour matching. Kubelka-Munk needs measured K and S for the user's own pigments and instrument. Leave it to a later calculator.
- Scale-up of mixing (shear, heat). It needs physics; say so.
- Predicting properties from molecules, safety data sheets, lab notebooks, recipe version control as a system of record.
- Built-in paint constants without a cited source.

**Where it goes.** Do not put it all in M26. FRM-5's hint and FRM-7 go to M21c. Formula entry and indexed nonlinear terms go to the proposed **M26a** ("plans you can vary"). Fitting from a table, mixture designs and next trial go to **M26** as study kinds. The recipe sheet and its template form a small new milestone, **M26b "Recipes"**, after both. M30 is for planning over time and should not hold it. This respects "wrap engines": SciPy, scikit-learn, pyDOE and SCIP do the mathematics.

**Can Ithax win here?** It will not match JMP or Design-Expert in design-of-experiments depth soon. It can be the best free tool for one path that they and the Python libraries leave broken: lab table → rule with honest error → proven or best-found recipe → production simulation, with no code. Small paint, adhesive, cosmetics and food makers are the named users.

## Packages
Versions, dates and licences read from PyPI on 2026-12-25.

| Package | Verdict | Licence | Reason |
|---|---|---|---|
| [scikit-learn 1.10.0](https://pypi.org/pypi/scikit-learn/json) (9 Dec 2026) | **Use** (already chosen for M26) | BSD-3-Clause | Enough for 10 to 1,000 trials on a processor |
| [pyDOE 1.8.0](https://pypi.org/pypi/pyDOE/json) (27 Nov 2026) | **Add** in M26 | BSD-3-Clause | NumPy and SciPy only. Has simplex lattice, centroid, mixture-process and D-optimal functions (listed from the installed package; not tested) |
| [BoFire 0.6.0](https://pypi.org/pypi/bofire/json) (2 Dec 2026) | Best fit in features; **do not bundle** | BSD-3 | Supports sum-to-one and "at most k ingredients" ([docs](https://experimental-design.github.io/bofire/)). In my test even its random strategy failed without PyTorch. Offer later as an optional process |
| [BayBE 0.16.0](https://pypi.org/pypi/baybe/json) (18 Dec 2026) | Do not bundle | Apache-2.0 | Requires PyTorch and BoTorch |
| [Ax 1.4.0](https://pypi.org/pypi/ax-platform/json), [BoTorch 0.19.0](https://pypi.org/pypi/botorch/json) (23 Dec 2026) | Do not bundle | MIT | PyTorch: 223 MB compressed for the processor-only file, 547 MB plus NVIDIA libraries for the default Linux one |
| [Optuna 5.1.0](https://pypi.org/pypi/optuna/json) | Keep for searches | MIT | Check its GP sampler's needs before use; I did not |
| [SMT 2.15.1](https://pypi.org/pypi/smt/json) | Not needed | BSD-3-Clause | Overlaps scikit-learn |
| [OMLT 1.2.2](https://pypi.org/pypi/omlt/json) (Mar 2025) | No | Licence text on PyPI starts with a copyright notice; not read in full | Needs Pyomo, which OPT-6 wants to drop |
| [ENTMOOT 2.1.1](https://pypi.org/pypi/entmoot/json) | No | none stated on PyPI | Requires Gurobi's package |
| [Summit 0.8.9](https://pypi.org/pypi/summit/json) (Feb 2023) | No | MIT | Requires NumPy below 2 |

Next-trial suggestion can be expected improvement: a short, citable formula over scikit-learn's prediction, maximised by SciPy. That is a calculator, not a solver.

## Open data
Licences were read at the source on 2026-12-25.

| Data | Tests | Size | Licence | Known answer | In the repo? |
|---|---|---|---|---|---|
| **1. Haverly and other pooling cases**, [MINLPLib](https://www.minlplib.org/) (Haverly, Ben-Tal, Adhya, Foulds) | Nonlinear blending, global optimum | Small text files | CC BY 4.0 (site footer) | Yes: [Haverly 400](https://www.minlplib.org/pooling_haverly1tp.html), [Ben-Tal 4: 450](https://www.minlplib.org/pooling_bental4tp.html), [Adhya 1: 549.803](https://www.minlplib.org/pooling_adhya1tp.html), [Foulds 2: 1,100](https://www.minlplib.org/pooling_foulds2tp.html) | Yes, credited |
| **2. NIST yarn mixture**, [e-Handbook 5.5.4.2](https://www.itl.nist.gov/div898/handbook/pri/section5/pri542.htm) | Scheffé fit and optimum | 15 measurements | NIST staff works are generally free of US copyright ([NIST terms](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)). Data origin inside the handbook not traced | Yes: my least-squares fit gives NIST's six coefficients exactly. NIST reads "75 to 80%" polypropylene off a plot; the exact optimum of its own equation is 70.6% | Yes, credited |
| **3. PURformance lacquers**, [Zenodo 13742098](https://zenodo.org/records/13742098) | A real coating: hiding, gloss, cupping, scratch hardness, film thickness | 65 lacquers, 4 inputs scaled 0 to 1 | CC BY 4.0 | No optimum; compare errors | Yes, one small table, **with the warning below** |
| **4. Shampoo formulations**, [article](https://pmc.ncbi.nlm.nih.gov/articles/PMC11222379/), data on Figshare (item 25451878) | 18 ingredients, stable or not, turbidity, viscosity class | 812 recipes, 294 stable, 1.5 MB | CC0 | No; hard and honest | Yes |
| **5. Concrete strength**, [UCI 165](https://archive.ics.uci.edu/dataset/165/concrete+compressive+strength) | Learn, then minimise cost at a strength | 1,030 rows, 427 distinct mixes | CC BY 4.0 | No; well known | Yes |
| Concrete slump, [UCI 182](https://archive.ics.uci.edu/dataset/182/concrete+slump+test) | Three responses at once | 103 rows | CC BY 4.0 | No | Optional |
| Drilling fluids, [Zenodo 23338689](https://zenodo.org/records/23338689) | Rheology of 13 inputs | 620 recipes | CC BY 4.0 | No | Optional; not opened |
| Pigment mixtures, [Bath 183](https://researchdata.bath.ac.uk/183/) | Kubelka-Munk later | Spectra of binary mixes of four pigments | CC BY 4.0 | Known mix ratios | Later |
| Wine quality, [UCI 186](https://archive.ics.uci.edu/dataset/186/wine+quality) | Not a formulation set | 4,898 rows (as listed) | CC BY 4.0 | No | No |

**Recommend 1 to 5**: 1 and 2 as benchmarks, 3 as the lesson, 4 and 5 as learning tests. I found no open data set of full architectural paint recipes with viscosity, PVC and cost. Say so plainly on the website.

**What a quick fit gave** (Q² is the share of variation predicted on held-out trials; 1 is perfect)

| Lacquers, 10-fold twice (`lacquer.py`) | Hiding | Cupping | Gloss | Scratch |
|---|---|---|---|---|
| Quadratic, all 65 | 0.55 | 0.32 | 0.51 | 0.12 |
| Gaussian process, all 65 | 0.69 | 0.33 | 0.52 | 0.19 |
| Quadratic, 55 without sheet `i2` | 0.88 | 0.84 | 0.66 | 0.60 |
| Gaussian process, 55 without sheet `i2` | 0.92 | 0.85 | 0.75 | 0.42 |

**The published lacquer file probably has an error.** In sheet `i2`, rows 1 and 2 have identical settings but gloss 45.6 and 84.5. If the settings are moved up one row, a model trained on the other 55 lacquers predicts cupping with an error of 0.96 instead of 6.42, and gloss 13.7 instead of 34.2 (`shift.py`). I noticed the sheet before leaving it out, so the better scores are partly hindsight; the shift test is the stronger evidence. The authors have not confirmed it. **This is the feature to build:** "these ten rows do not fit the rest; check them".

Optimising the fitted lacquer rule in Ithax (most scratch hardness with hiding ≥ 92, cupping ≥ 5, gloss ≥ 70) gave 15.56, `optimal`, in 0.3 s for both versions of the data. The recipes differ a lot, though: crosslinker setting 1.00 against 0.75. Hardness is the least predictable property, so this is a suggestion to test, not a result.

Other fits: concrete Gaussian process error 4.3 MPa with random folds but **6.1 MPa** when all ages of a mix stay together (`conc.py`). Ithax should group repeats by default. Shampoo turbidity is poorly predicted (Q² 0.22 to 0.33). Stable or not is right 79% of the time, against 64% for always saying "unstable" (`sham.py`).

## Journeys

| Persona | Task | Done when |
|---|---|---|
| Paint formulator, small firm | Cut the cost of a white emulsion without losing hiding or breaking the VOC cap | Enters ingredients and rules in a sheet; the recipe sums to 100%, each property is shown beside its limit, cost is per litre, and the app says whether it is proven |
| Coatings lab chemist | Has 65 test panels in a spreadsheet: which recipe next? | Sees how far to trust each property, is warned about rows that do not fit, and gets three trials to run with the reason for each |
| Refinery or food blending planner | Blend through a shared tank to meet quality limits | The published pooling answer is reproduced from a template, then with their own numbers |

## Proposed issues
**A. Type a formula in a plan** (M26a; Plan screen)
Why: the engine solves nonlinear plans, but only a file editor or an assistant can write one.
- A goal or limit takes a typed formula, stored as today's tree; an error points at the character.
- The paint and Haverly 1 can be built from a blank plan in the app, with the same answers as the files.
- The app offers SCIP when a formula appears. A trade-off with a formula either runs or gives one clear message (FRM-5).
- An expression can sum over a set and read a table (FRM-4). An unindexed expression under a `for` warns.

**B. Learn a rule from a table of trials** (M26; Data, then the study screen)
Why: most properties have no formula.
- Pick inputs and results from an imported table. Linear, quadratic and Gaussian process are compared by held-out error, with repeats kept together.
- Rows that do not fit are listed, never removed.
- NIST's six coefficients are reproduced as a benchmark.
- A quadratic rule can be sent to a plan. Results outside the tested range are refused or marked.

**C. Recipe sheet and paint template** (M26b; Canvas, as a view of a plan)
Why: ingredients, shares and properties are how a formulator thinks.
- An ingredient table with cost, density and user columns; the total is held at 100%; an ingredient may be "absent or between a and b".
- Mass, volume, cost per kg and cost per litre are named and never mixed.
- Properties appear as results beside their limits.
- A template with a lesson, every constant cited or marked "example value", plus a pooling template at 400, 600 and 750.
- Rounding to a batch size rechecks every limit.

**D. Plan the next trials** (M26; study screen)
Why: each trial costs a day, and the design matters more than the model.
- Mixture designs with bounds and extra limits, exported as a run sheet in random order with repeats.
- Up to five suggested trials, each with predicted value, range and reason.
- Replayed on the lacquer and concrete data against random choice, with the result published whichever way it goes.

FRM-6 and FRM-7 are small. Add them to #631 and to M21c's wording work.

## Not checked
- BoFire, BayBE, Ax and Optuna's GP sampler were not run on data. pyDOE's mixture functions were not run.
- The other three pooling cases were not solved in Ithax; their values are MINLPLib's.
- GitHub activity of the libraries: the session's access refused it, so health is judged by release dates.
- Design-Expert and JMP prices: vendor and review pages refused access; search extracts disagree, so none is quoted.
- Whether the 20-ingredient gap shrinks with a better-written model or a longer run. Runs were single, on a shared machine.
- Kaggle, Hugging Face and Materials Data Facility were not searched one by one.
