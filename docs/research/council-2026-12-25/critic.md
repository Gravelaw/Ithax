# Critic

## Verdict
The findings are sound: none of the 12 rows below is false, though four need correcting. The plan is too big. It adds 67 issues to about 100 open ones, for one owner. M23f holds 13 (15 with #786 and #787), of which 9 belong there. About 14 are parents. Two done-when lines would pass without fixing the fault (`versions`, `infeasible`), and two would do harm if built as written (`shift`, `queue`).

## Claims checked
Scripts: `/tmp/council/critic/`. Checks ran at e61ea2a. `main` is now 8bd1b88 (green); by their titles, #774 and #776 change only looks and motion.

| Claim | Result | Evidence |
|---|---|---|
| SIM-5 deadlock | True, wider than stated | 0.01 items/h with no waiting place; with 5 places still 0.87 of 6. Unlimited queue: 5.95 |
| OPT-3 plan lost | True | 20 s run limit: E192, no summary. 10 s solver limit: `feasible`, 194, gap 23% |
| OPT-10 front vanishes | True | `mip_gap` 1% and 5%: no `trade_off` key, no issue |
| OPT-4 "HiGHS names them in one call" | **Overstated** | `getIis` returns nothing at its default. With `iis_strategy` 2 it is right for a linear plan; for a whole-number plan it returns a warning and `valid_` False |
| SYS-3 no edit sets the step | True | E184, E180, E180; a second experiment is E180 |
| SYS-4 pulse | True | Stock 100, flow maximum 0 and mean 0 |
| SWE-1 undo erases an outside edit | True through the API | Revision stays 0, `PUT` 200, edit gone |
| SWE-3 old service reused | True, **but the fix fails** | Neither file states a version. Every alpha reports `0.2.0.dev0` (release notes), so comparing versions finds nothing |
| PRF-1 large run lost | True | 1,000 x 30: replications done in 24 s, E192 at 52 s |
| PRF-2 search start-up | True | 2.7 and 4.8 times faster, same result |
| JRN-4 options replaced | True, but documented | "two" and "three" both ran 2 tills. `2026-12-04-search-within-each-scenario.md` decided this, so the record must be amended |
| ARC-1, ARC-2 | True | `KeyError('thermal')`; shipped templates become E102 |

Not verified: PKG-2 (nobody has run Windows) and mypyc's 321 tests.

## Changes to the plan

### M23f: keep it to nine, plus one new issue

| Key | Change |
|---|---|
| #786, #787 | Give both the M23f milestone. #786 lands before M24's #781 and #782, which change the same capacity code. PR #789 edits `solver.py`, `values.py`, `front.py` and `rules.py`: merge it first, then #787 and `keepup`. Its new headline says "The best plan ... (status: optimal)", so do not tag a build between the two. Close #631 with #787. |
| `shift` | P1: the engine follows its spec; the advice is wrong. Edit. Shipped `warehouse_pick_pack` has capacity 3 and shifts of 1, 3, 1, so the first line would warn on a correct model. New: "A warning names both numbers when the block's capacity is above every shift's capacity, or a shift asks for more than the block's capacity. The 12 templates stay silent." Move the field text and "Try a change" to M21c. |
| `sdstep` | Edit. Move the `solve_ivp` note to M26. Rule 7 allows it (one library call), but it is not needed now. Add: "A model that switches in time does not warn when its key numbers agree." |
| `abstep` | Edit last line: "At the suggested step the model above is within a stated tolerance of its mean-field limit." |
| `keepup` (P1), `stepedit`, `pulse`, `undo` | Keep. `stepedit` before `sdstep`. |
| **new `oracle`** | Add; see Missed 1. |
| `crew` | Move to M24a. Title: "Owner decision: are failed machines taken from the crew on shift?" It reopens the judge's decision on #359. The skill sets the default date two days out, not 2027-01-08. |
| `deadlock` | Split. M21c: "A load warning names a block that holds a pool unit while a later block, reached without an unlimited queue, needs the same pool." The cure is in `ops`. |
| `bigrun`, `planlost` | Move to M21a. They fail loudly. Split `bigrun`: writing by replication; partial results. |
| `diskfull`, `versions` | Move to beta. `versions`: "Both carry the version **and the build's commit**; the package writes the commit, and a test starts two builds of the same version." |

### Before the beta

| Key | Change |
|---|---|
| `ext` | Split. M23a: the first done-when line (S). The full contract merges into #604, placed before M31, its first real user. |
| `layout` | Split: template positions now; layout engine with M23a. |
| `find` | Move to M23b. |
| `i18n` | Split. The decimal comma joins #610 in M21c. Drop the text catalogue until a pilot asks for a language. |
| `sdwords` | Split: "stock fell below zero" finding (M23a); the name goes into #586; XMILE export into `dynwords`. |
| `frame` | Keep, after #583. |
| `levels`, `states` | Keep. `states` adds measures and must not redefine `utilization`; old runs stay comparable. |
| `overlay`, `report` | Merge into #269 and #270. |
| `domainresults` | Merge the first two lines into #595; the pinned run into #800. |
| `searchspeed` | Keep; population models in a second PR. |
| `sheet` | Split: paste (M21b); sheet as plan (M30). |
| `hours`, `optionsearch` | Keep. `optionsearch` amends the 2026-12-04 record. |
| `share` | Split: open a zip or copy; choose what is exported, and refuse links. |
| `infeasible` | Edit first line: "A linear plan names its conflicting limits, or says that none could be found. A whole-number plan never claims a minimal set; it offers the smallest change." It need not wait for `direct`. |
| `queue` | Split, and edit: "The new rule is a named choice and the default for new branches only. **An existing file gives the same numbers.**" Fitting is a separate issue. |
| `people` | Edit: "Five people first, then five more after the fixes. No false answer is seen." Drop journey 23 unless paste and `infeasible` are in. A group of ten cannot prove an 80% rate. |
| `front` | Split: README and policy files now; manual with #611. |
| `release` | Split: attestation, SBOM and pins; Python pin now; crate texts merge into #603. |
| `win` | Split. CI job, save fix and wheel **before** the beta; package in M27. |
| `bugreport`, `token`; `slowfolder` (M29) | Keep. |

### After the beta: one parent issue for each milestone
File M23b, M24a and M26a as three parents with a checklist, and write child issues when work starts.

| Key | Change |
|---|---|
| `submodel`, `replay`, `ops`, `move`, `express`, `chain`, `mcp`, `scripts` | Parents, not single PRs. |
| `history` | Split; deleting runs comes before M26. |
| `speed` | Drop. Block draws save 10 to 13%; mypyc needs a wheel per platform and breaks 321 tests. Reopen when a user reaches the limit. |
| `vary` | Keep; #800 stays the narrow comparison. |
| `direct` | Keep; it needs a decision record, because spec 2 names Pyomo. |
| `planwords` | Merge into #626, and bring #626 forward. |
| `ranges`, `byitem`, `copy`; `inputs`, `calibrate`, `resume`, `dynwords` (under #288) | Keep. |
| `update` | Split: the notice at beta; the package size in M27. |
| `installer` | Merge into #287. |
| `detach` | Merge into #128 and #617. |
| `part`, `flow`, `p3doors` | Drop as issues. Write them in spec 6 and comment on #322, #602 and #307. |
| `trust` | The same, with one edit. The usual grid-convergence procedure finds the order by a fixed-point loop when mesh ratios differ, and rule 7 bans a hand-written one. Say: "One constant refinement ratio, so the order has a closed form, or one SciPy call." |
| `teach` | Keep, once a lecturer agrees. |
| `process` | Keep only the four ordinary failures; the rest changes the guide. |

### Conflicts between seats
- **M23a before or after the beta** (design against product). Do the registry and read-only outline (#580, #581) before it and the drawings after. The beta then covers queues and plans, and says that the other domains are experimental.
- **Extension contract before M23a** (architect). Later; only the guard is urgent.
- **M32 before M30** (optimisation). Agree, for filters and lags only.

## Missed
1. **The engine P0s passed because a kind of check is missing, and no issue adds it.** `benchmarks/failure_per_unit/expected.json` tests availability only, and the owner's walkthrough repeats that number and passes. New `oracle`: "Each pair of features that share capacity (failure, shift, pool, blocking) has a check on a wait or a throughput. Each engine has a check of its answer against its own model: rows for plans, half the step for stepped models. Each benchmark names what it does not check."
2. **Nobody is told about earlier wrong answers.** Two public pre-releases hold the P0s, and nothing in `docs/release` lists known faults. Manifests record `0.2.0.dev0` for every build, so an affected run cannot be recognised. Add a known-faults page, edit both release notes, and record the commit in the manifest.
3. **The testers cannot run it.** The beta asks for ten ordinary people on a Linux-only app; Windows holds 76% of desktops. The plan puts Windows after the beta.
4. **Fixes will change stored answers, and no rule covers it.** `crew`, `queue`, #786 and the shorter steps all do. Decide once: a bug fix changes numbers and is announced; a new rule is a new setting and leaves old files alone.
5. **Privacy stops at the assistant.** Models and results read through MCP go to the assistant's provider. A search of spec 0, spec 4 and the README found no sentence saying so. Add it to #608.

## Order
The limits are the owner's attention and files that sessions share, not typing.

1. **M23f now**, service code only. M23i continues in the interface. In M24 only the calculators continue; #781 and #782 wait for #786.
2. M23i closes, then the next alpha with the known-faults note.
3. #580 and #581, then M21c, M21a and M21b, cut as above, with the Windows CI job beside them.
4. Beta: five people, fixes, five more.
5. M24a, then M26a with M30 and the small part of M32, then M31.
6. The rest of M23a, M23b, M26, then M28 and M29 as release 1.0.
7. After 1.0, one at a time, each with a named user: M34, M33, M25, the part check, M25a.

Against the proposal: most of M23a follows the beta, Windows starts before it, and real processes come before richer editing. If testers struggle with the canvas, swap steps 5 and 6.

## Owner decisions
1. **May M23f run beside M23i and M24?** Rule 2 says that an exception needs a new instruction. Default: yes, with #781 and #782 waiting.
2. **Windows (#207).** Default: native preview before the beta, package in M27, WSL 2 as the fallback.
3. **Who are the testers, and may outsiders report bugs (C3, C9)?** Only the owner can invite people. Default: five, reports yes, code no.
4. **What is 1.0?** Default: queues, plans and schedules; M25, M25a, M33, M34 and physics after it.
5. **Failed machines and the crew.** Default: option A, for machines, with today's rule as a choice.

The rest can be decision records. The name search (#102) is an owner task, not a question.
