# Expert council review of Ithax, 2026-12-25

The owner asked for a council of experts to review the whole application: its present and planned
state, its packages, its gaps and fixes, and its journey maps. Twelve expert seats and one critic
read or ran the product at `main` e61ea2a. This page is the outcome. Each seat's report is beside
it, and every finding has an ID (`SIM-1`, `OPT-3`) that the GitHub issues name.

The seats were AI agents. No outside person has tested Ithax yet, which is itself a finding (PRO-1).

> **Second round, the same day.** The owner asked for full coverage of all domains. [The second round](coverage/README.md) plans it, and corrects this page on scope and packages where they differ.

## Verdict

**The foundations are good: the layering, the security limits, the statistics and the honest wording.
Ithax is not ready to be recommended yet, for three reasons.**

1. **It could give a wrong answer without saying so.** Seven such faults were reproduced twice, by the
   seat and again by the session that wrote this page.
2. **It stops short of real projects.** A service time cannot depend on the item, a formula cannot be
   typed into a plan, and an impossible plan does not say why.
3. **Most people cannot run it.** It runs on Linux; Windows is 76% of desktops (StatCounter,
   November 2026).

**Can it exceed existing products in every domain? No, and the plan should not depend on that.** It can
become the best free choice for one path that nothing else covers in one place: a readable file that
goes from data to a plan or a simulation, tests it under uncertainty, and says how sure it is, with no
code, no size cap and no cloud. Specialist 3D material handling, large optimisation, and specialist flow
and stress analysis stay with the products built for them.

## The seven wrong answers

| Fault | What was seen | Issue |
|---|---|---|
| A breakdown on a server with several units idles a good unit too | 1 item out where 2 is right; up to 21% of capacity lost | #786 |
| A plan is called optimal while it breaks its own limits | Cost 145 with a limit missed by 29; the true best is 675 | #787 |
| A second machine under a shift changes nothing, and the advice is wrong | 100 loads with one oven or two, until the shift is changed too | #803 |
| Results say a station "cannot keep up" when no option was overloaded | Tills 85% and 56% busy | #804 |
| System dynamics at the default step | A cycle peaks at 114.3 where 1 is right | #805 |
| Agent models at the default step | Peak 1,911 against 1,531 at a fine step, outside the stated range | #806 |
| Peaks of a stepped model miss short pulses | A dose reported as 0 | #808 |

They passed every test because one kind of check was missing: no engine's answer was checked against
its own model. #846 adds that check. The fixes are the GitHub milestone "M23f Answers you can trust",
with #786 and #787 in M23i, where their pull requests are.

## What each seat concluded

| Seat | Verdict in one line | Report |
|---|---|---|
| Solution architect | The core carries the vision; the seam for outside engines and the lack of sub-models do not | [architect](architect.md) |
| Simulation engineer | The queueing core agrees with theory; #786 aside, items need their own service times | [simulation](simulation.md) |
| Optimisation and operations research | Small plans are right; no parameters, no reasons for an impossible plan | [optimisation](optimisation.md) |
| Formulation and process chemistry | The engine already proves small nonlinear blends; a chemist cannot type one in | [formulation](formulation.md) |
| Systems, agents and assistant access | The assistant route is the best part; the step size is not yet safe | [systems](systems.md) |
| Software engineer | Strong against hostile input, weak in ordinary trouble such as a full disk or an upgrade | [software](software.md) |
| Interface designer | Accessible and consistent, but a form around a diagram: no copy, find, layout or replay | [design](design.md) |
| User researcher | Of six journeys, one passed cleanly, three with a workaround, two failed | [journeys](journeys.md) |
| Flow, stress and physics | Honest research; too many products at once. Start with one: "Will this part hold?" | [physics](physics.md) |
| Processor and graphics performance | Fine at lesson size; large runs lose their results. No use for a graphics card today | [performance](performance.md) |
| Packages, licences and platforms | Current and well recorded; releases are unsigned, and Windows is the decision to reopen | [packages](packages.md) |
| Product and competition | A real but narrow opening; no user yet; define 1.0 and put people in front of it | [product](product.md) |
| Critic | The findings hold; the first plan was too big and was cut | [critic](critic.md) |

## Blending, and modules for many industries

The owner asked three things during the review. Spec 8 holds the design.

- **How is nonlinear mixing handled?** The engine solves it today through SCIP. Haverly's three pooling
  problems gave 400, 600 and 750, the known best profits, and an eight-ingredient paint matched an
  independent search. With 20 ingredients or more the plans were good but not proven. A formula can
  only be written in the model file or by an assistant (#853).
- **Is there open data?** Yes for pooling (MINLPLib), coatings (65 lacquers), concrete, all CC BY
  4.0 and listed in [formulation](formulation.md), and for copper concentrate in the paper the owner sent
  (Cheng and others 2020, CC BY 4.0). Its small case loads and solves today, though only well in two steps
  joined by a script (spec 8 "The copper case"). No open set of full paint recipes was found. The benchmarks
  are #854.
- **New modules on the canvas, generic or for one industry?** Both, in two layers. Six generic modules
  (material, stockpile or tank, blender, property rule, quality limits, demand or feed) are built and
  tested once (#855). Industry packs put names, units, example rules, data and lessons on top, and hold no
  code (#857). Each smelter blends by its own rules, so the rules are the company's own file and not part
  of the product. Metals come first, then paint.

## Packages

No known vulnerability was found in the locked Python run-time or npm packages. All 23 direct Python
packages can stay for now, Pyomo until M26a.

| Action | Package | Why |
|---|---|---|
| Drop, in M26a | Pyomo | 54 MB for one file's use; HiGHS can be called directly (#852) |
| Update now | The bundled Python 3.13.16 | 3.13.18 has security fixes, and nothing watched it (#831) |
| Add when needed | scikit-learn, pyDOE, SALib, FMPy, MuJoCo, OR-Tools, PyVRP | Permissive licences (FMPy's is BSD-2-Clause, `spec-5-fmpy.md`). OR-Tools' wheel also loads EPL-2.0 parts |
| Do not bundle | BoFire, BayBE, Ax, BoTorch | They need PyTorch, which is larger than Ithax |
| Rethink | statsforecast, stockpyl | One cannot install beside today's pandas; the other brings about 50 packages (#628, #630) |
| Avoid | reliability, VTK in the service | Little maintained; 139 MB where vtk.js is enough |
| Clarify first | Gmsh 5.0.0 | Its licence statements conflict (#307) |

[packages](packages.md) has every package with its version, licence and verdict.

## The roadmap

The council compared the build guide's table with what users need. It added six GitHub milestones and
57 issues, and left notes on 32 existing issues.

| Step | Milestone | What a user gets |
|---|---|---|
| 1 | **M23f** Answers you can trust (new), beside M23i | No silent wrong answer |
| 2 | M23a's first steps, M21c, M21a, M21b | Opening hours, service levels, reasons for an impossible plan, a file that can be sent and returned |
| 3 | Beta | Five outside people, fixes, five more; a first native Windows build if #848 allows |
| 4 | **M24a** Process models for real projects (new) | Times by product, set-ups, priorities, transport |
| 5 | **M26a** Plans you can vary (new), with M30 | Formulas, what-if on a plan, a plan tested in a simulation |
| 6 | **M23b** Editing at scale (new) | Copy, find, sub-models, replay |
| 7 | **M26b** Blending modules and recipe sheet (new) | One set of blocks for every blending trade |
| 8 | M26, then **M26c** Industry packs (new) | Rules learned from lab data; copper, steel, zinc, then paint |
| 9 | M31, M28, M29 | Schedules, safer assistant access, release 1.0 |
| 10 | M34, M33, M32, M25, M25a, then one physics slice | One at a time, each with a named user |

M24 runs now, beside M23i. M27 depends on #848, and M32's filters and lags move into M26a, the rest of it
after 1.0.

The guide's table takes the new rows. On 2026-12-25 the owner chose what 1.0 holds:
queues, plans, blending and schedules. The table's order after the beta follows it (#849). Still the owner's are native Windows (#848), failed machines and the crew (#809),
and who may report bugs and test the beta (#126, #131).

## Journeys

`docs/release/journey-map.md` now holds 52 journeys, with the stage at which each can first be walked.
`docs/design/journeys.md` holds seven in full: bakery, clinic, small manufacturer, teacher, design
engineer, copper blend planner and paint formulator.

## How it was done, and what was not checked

Four rounds: a brief and eleven seats; reproduction of every claim of a wrong answer; a formulation seat
after the owner's question; and a critic who tested the claims and cut the plan. Together the first eleven
seats wrote 155 findings, and formulation added ten.

Not checked: Windows (nobody has run Ithax there), a screen reader, a slow computer, and competitors'
products, which were read about and not run. Each report ends with its own list. Paths under
`/tmp/council` in the reports were working folders and no longer exist. Issue #854 turns the blending
cases into benchmarks.
