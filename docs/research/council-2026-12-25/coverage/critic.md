# CRI: what is wrong with the three seats' plan (critic, 2026-12-25)
Read at `520dd67`. **Ran** = I ran it today; **Read** = source named; **Judgement**. Schedules use the lanes seat's own model (`work-critic/base.py`, `s2.py`, `s3.py`); a step is the time of one M (one M23), never a date.
## Answer
1. **The seats' measurements hold; their plan does not add up yet.** The lanes seat's "everything closed at step 7.5" leaves out 17 of the coverage seat's milestones. With them in, it is about 11, and 13.5 with the eight waiting ones.
2. **At today's two slots, a seam before the beta delays the beta** from step 2.0 to 2.75 and 1.0 from 7.5 to 8.0. Split it: the document fixes now, the model-layer move on the day the beta is tagged.
3. **The widest honest coverage soonest comes from calculator-shaped domains**, because M24's registry already takes them with no shared Python source. Statistics, machine parts, rolling, alloys and gases need no seam, no canvas and no installer. The seats allow some of them early, but none orders the plan by it.
4. **Forecasting goes in the base on statsmodels, so 1.0 and the ordinary domains need no installer.** Only solid and flow physics, OpenModelica and PyTorch do.
## 1. The claims the plan leans on
| ID | Claim | Verdict | Evidence |
|---|---|---|---|
| CRI-1 | ADD-1: importing CP-SAT loads CBC, and the wheel ships only the Apache text | **Confirmed. The licence is one step short.** | Ran: importing `cp_model` maps `libCbc`, `libCgl`, `libClp`, `libOsi`, `libCoinUtils`, `libscip` and `libhighs`. EPL-2.0 was read from another build's package, not this wheel's. `licences.json` lists EPL-2.0 under `separate_process`, and spec 1 has the same rule. The owner's record of 2026-12-17 accepted "in-process" from the Apache text alone, so M31, #625 and that record are all wrong. |
| CRI-2 | ADD-2: ONNX Runtime sends usage data by default | **Confirmed as documented.** No traffic was captured. | Ran: `Privacy.md` in the 1.32.0 wheel says "ON by default", Linux included; the library holds Microsoft's event address and `ORT_DISABLE_TELEMETRY`. |
| CRI-3 | LAN-1: 105 of 215 conflicts are only lists, version lines or `TREE.md` | **Confirmed exactly** | Ran, with my own script on 418 pull request heads: 393 merges, 215 conflicted, 105 such, 56 with product code. |
| CRI-4 | LAN-3: 26 shared source files, 1,409 lines | **Confirmed**, for two domains together | Ran: `git show --numstat` on 14 M23 commits gives 29 files, less 3 that belong to the domains. "A new domain changes 26" is too strong: it is what the first two stepped domains changed. |
| CRI-5 | COV-7 to COV-12 can be gates | **Four can, one needs a source, one a stated tolerance** | Ran: Longley, airline, regulator and Net1 repeat. Read: the published pages show −3482258.63459582, −0.4018/−0.5569/244.7, −5331.252 and 127.54. COV-9's data was deleted, so I did not rerun it. **COV-10's 5216.03 has no source: not a gate.** The airline value is −0.4021 against −0.4018, so state the tolerance. For Net1, EPANET's factor 0.4333 gives 127.54 exactly. |
| CRI-6 | ADD-7: spec 6 forbids add-on work before M29 | **Partly.** | Read: it forbids "Phase 3 environment-manager work" before the Phase 2 release. It does not bind M34 or M25; spec 5 installs OpenModelica by documented apt steps. |
| CRI-7 | COV-3: seven domains are in no milestone | **Six confirmed, one wrong** | Ran: word search over the specs, decisions and all 479 issues, open and closed. Statistics, prediction, control, energy, pipes and choice: none. **Project scheduling is partly there:** M31 and #625 run PSPLIB J30, a project-scheduling set. |
| CRI-8 | COV-1: "26 can be planned now" | **Wrong by the seat's own rule** | COV section 7 says that no milestone starts without a named gate. A4, C2, D6, D8 and D10 have one "to be named"; C4, D1, D3 and D5 "to be read"; C6 waits for a legal check. About 16 are ready. |
| CRI-9 | COV-13 against ADD-4 on statsforecast | **Both right** | Read, PyPI: 2.0.1 has no pandas limit; 2.1.0 and 2.1.1 need `pandas<3`. A pin on 2.0.1 is a dead end. |
| CRI-10 | ADD-11: ready-made FMUs need not wait | **Wrong** | Read: spec 5 (#236) accepts only FMUs that Ithax built, so M25 is nothing without OpenModelica. |
| CRI-11 | The brief: "M24 has closed" | **Wrong** | #286, #784 and #766 are open and `STATUS.md` says "In progress". |
## 2. The contradictions, settled
| ID | Question | Recommendation |
|---|---|---|
| CRI-12 | Seam with or without the installer? | **Without.** The coverage seat's one milestone would hold every new domain back for something only the engine lane needs. The installer is its own milestone, just before the part check. |
| CRI-13 | statsmodels or statsforecast? | **statsmodels, in the base; statistics and choice models use it too.** Choosing among ETS forms by AICc is **not** a breach of rule 7: the engine fits every form and reports its AICc, and Ithax compares a fixed, finite list, which is orchestration. It would be a breach to compute the likelihood or search the smoothing constants ourselves. Ran on the airline series: 15 forms in 0.7 s, error over the last 12 months 4.1%; statsforecast 2.1.1's own choice gave 7.2%. One series proves nothing about quality, so the M4 gate stays, renamed "ETS chosen by AICc", with its tolerance set before the run. |
| CRI-14 | Do preview lanes before 1.0 help? | **Not at two slots** (1.0 slips from 8.0 to 8.25). **At three they help** (all of the lanes seat's list closes at 9.0 instead of 11.25, 1.0 no later). So: one, from the third slot, after the seam. "Preview" also means two things here, hidden (LAN) and public (COV). Use **hidden** for the first. |
| CRI-15 | First preview: M33 or the part check? | **M33.** One 4 MB wheel, its own folder, a published optimum, no installer, no 3D viewer. The part check is the bigger draw but needs the installer, a mesher, a GPL engine and a viewer at once. |
| CRI-16 | Do D2 to D4 replace P3-2 to P3-4? | **Yes**, but D2 is too big: a mesher, an engine, five shapes, three meshes, a viewer and a verdict. Split it (M45, M46 below). Spec 6's rows tagged P3-2 to P3-4 must be retagged in the same change. |
| CRI-17 | Does M25a need D2's viewer? | **No.** Read: spec 5 gives multibody "plots in Phase 2, the 3D preview with spec 6's viewer in Phase 3". M25a needs the seam, M21a and M23a. |
## 3. The size
- **CRI-18. The two plans were never added together.** 1.0 is about 14 M, the coverage seat's lanes about 23.5, the waiting ones about 9: **about 47 M in all.** At the lanes seat's 13 to 22 pull requests each, that is 600 to 1,000, against 413 merged so far. The first number the owner sees should be this one.
- **CRI-19. Thirty outside people is not a plan.** Nobody outside has used Ithax yet. If item 7 gates the word "covered", the front page stays empty for years; if it is dropped, the word is a claim checked only by agents. **Use two facts, not one word:** "checked" (items 1 to 6) and "used by N people", shown as 0 when it is 0. The person is wanted, never a gate, except in M26c, where the owner decided it.
- **CRI-20. One existing rule blocks full coverage.** The 1.0 record says that each milestone after 1.0 "starts with a named user". It is marked reversible. Replace "named user" by "named first question and published answer".
- **CRI-21. Cut or merge** (26 become 20, and the installer):
  - A4: contingency is M26's uncertainty study; decision trees go to M36. A5 joins prediction in M40, "learn from a table".
  - D1 joins D5, and D7 joins D8: two calculator milestones, not four. B1 becomes M39, with **staff rosters**, on M31's CP-SAT driver.
  - A6 waits until M26's own suggestion loses a published test; C6 waits for its legal check and a floor-plan editor.

- **CRI-22. What a user would still miss under "all domains".** *Judgement; I searched the specs by word.* In no spec: staff rosters; money over time (loan, investment); energy use of a building; cutting and packing; the footprint of a product. In a spec but in no row of the seats' plan: frames and trusses (spec 7, on CalculiX), the everyday civil question, and electric circuits (spec 5 names them under M25). Rosters go in M39, money in M36, frames in M45 and one circuit in M25. Buildings, packing and footprint each get a research note naming an engine, its licence and a gate before they get a row. State this list on the roadmap: "all domains" without it is not honest.
- **CRI-23. The order that widens soonest.** (1) Calculator-shaped domains now. (2) Python wheels on the seam: routing, forecasting, pipes. (3) Those that reuse CP-SAT or HiGHS: projects, energy. (4) Installed engines. In my run with three slots from the start, statistics, machine parts and alloys close by step 3.25 and everything below at 13.75. The price is 1.0 at 6.25 instead of 6.0, inside the model's error.
- **CRI-24. Four lanes: not yet.** For the list below, a fourth slot takes 1.0 from 6.25 to 6.0 and the whole from 13.75 to 12.75, while CI already queues with three milestones open (LAN-11). Go to three once the document fixes have merged. The fourth waits for LAN-15's test.
## 4. Is the seam before the beta right?
**CRI-25. No, not all of it.** With no outside user, the beta is the scarcest information the project can buy, and the seam gives a beta tester nothing. It also moves four working domains just before strangers judge whether the answers can be trusted. But waiting for M31 is worse: M24a and M26a would be written on the old code and then moved.

- **Now, 4 pull requests:** LAN-5 a, b and c: change notes in files, one format number per pre-release, the guard (#816).
- **Inside M23a and M21a:** the interface registry (h); an adapter declares its result tables (e).
- **M35, first in line when the beta is tagged, 6 to 9 pull requests:** the `Domain` object (#604), `SteppedAdapter` (#605) and domain spec files.

| Slots | Seam before the beta: beta, 1.0 | Seam at the tag: beta, 1.0 | Seam in M31: beta, 1.0 |
|---|---|---|---|
| 2 | 2.75, 8.0 | **2.0, 7.5** | 2.0, 7.5 |
| 3 | 2.0, 6.25 | **2.0, 6.0** | 2.0, 6.85 |
| 4 | 2.0, 5.5 | 2.0, 6.0 | 2.0, 6.1 |

(Ran. I set M35 at half an M because steps a, b, c, e and h leave it. The error is at least half a step; at four slots the seats' order wins.) M35's gate: every benchmark number unchanged, and a domain in an outside package loads, runs and shows results with no core edit.
## 5. Who decides
Guide rule 5 makes a change to a milestone or a guide rule a **blocking** question, which the owner or the delegated judge answers. So the session cannot simply take the table as a reading. Put it as one question, not ten.

**For the owner:**
1. **Accept this table and its pace?** A third milestone at once as soon as the document fixes merge, for calculators; the hidden M33 after M35. This lifts the waits of #315 and #308 and replaces P3-2 to P3-4. *Recommended: yes.*
2. **What may the front page say?** "Checked" and "used by N people", and who invites the people. *Recommended: the two facts; five people for the beta (#828), then one for each lane.*
3. **#848, native Windows or WSL 2.** Already open. It now decides which engines most users can install at all. *Needed before the installer starts.*

**For the session, as readings or through the judge:** CP-SAT in its own process (it applies spec 1; tell the owner that it corrects the 2026-12-17 record); statsmodels for M34; M35's place; no ONNX Runtime in the base; downloads only from publishers; the 350 and 1,000 MB budget; #605 moving to M35; paying for more CI only if the queue stays.
## 6. The corrected list, to paste
Sizes: S up to half an M23, M one, L up to two. **New** IDs start at M35. Release 1.0 keeps its content.

**Lane 1. Release 1.0** (served first)
| ID | Name | Size | Needs |
|---|---|---|---|
| – | Document and format-number fixes (4 pull requests) | S | – |
| M23a, M21a, M21b, M21c | As in the guide | M each, the last two a little under | M21b: M23a |
| Beta | `v0.2.0-beta.1` | S | The row above |
| **M35** | A new domain is a folder (#604, #605) | S | Beta tag |
| M24a, M26a, M23b | As in the guide | L, M, L | M35 |
| M30, M26, M26b, M26c | As in the guide | S, M, M, S | M26a; Beta; M23b and M26a; M26b and M26 |
| M31 | Scheduling; CP-SAT **in its own process** | M | M35 |
| M27, M28, M29 | As in the guide | S, S, S | As in the guide |

**Lane 2. Calculators and data** (may start before 1.0)
| ID | Name | Size | Needs |
|---|---|---|---|
| **M36** | Statistics, quality and money: tests, control charts, decision trees, loan and investment | M | M24 |
| **M37** | Machine parts and rolling (was P3-1) | M | M24; each example read at its source |
| **M38** | Alloys and gases: phases, flame temperature | S | M24; a named flame value |
| M34 | Forecasting on statsmodels | M | M35, M26a |
| **M40** | Learn from a table: prediction and choice | M | M26, M36 |

**Lane 3. New domains on ordinary wheels** (M33 first, hidden, before 1.0)
| ID | Name | Size | Needs |
|---|---|---|---|
| M33 | Routing | M | M35 |
| **M41** | Pipe networks (WNTR) | M | M35 |
| **M39** | Projects and staff rosters | M | M31 |
| M32 | Larger plans from files | M | M26a |
| **M43** | Energy systems (PyPSA) | M | M32; a sourced gate |
| M25a | Multibody, with plots | M | M35, M21a, M23a |
| **M44** | Spread through a network of contacts | S | M23a |

**Lane 4. Installed engines** (one at a time)
| ID | Name | Size | Needs |
|---|---|---|---|
| **INST** | Add-ons: catalogue, install, remove, offline file | M | M35, #848 |
| M25 | Physical models, one of them a circuit | M | INST, M26, M23a |
| **M42** | Controller settings | S | M25; a named example |
| **M45** | Will this part hold? Beam, frame, plate with hole, shaft; numbers and a flat picture (was P3-2) | M | INST, M21a |
| **M46** | The part in 3D, from a STEP file, with a verdict (was P3-3) | L | M45, #602 |
| **M47** | Shake, buckle, overheat (was P3-4) | M | M46 |
| **M48** | Parts pressed together, and yielding | M | M46; a named plastic case |
| **M49** | Flow and pressure loss | L | M46; the mesh trial passed |
| **M50** | Cooling with a heat sink | M | M49; a named case |

**Waiting, each for the thing named:** the coverage seat's E1 to E8 (P3-5 is E6), recipes with PyTorch, people walking, and research notes for buildings, packing, footprint and road traffic.
## 7. Not checked
COV-9 was not rerun. PSPLIB's 480 optima were not solved or counted (the repo's note says so). No traffic was captured from ONNX Runtime. The add-on prototype, package sizes, CI times and Windows claims were read, not repeated. Milestone sizes, mine included, are judgement, and the model treats lanes as equally fast and outside waiting as zero.
