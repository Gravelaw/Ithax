# Journeys (user researcher and journey tester)

Walked on `main` e61ea2a, 2026-12-25, in the built interface (`ui/dist`) with real services, Chromium at 1280 × 800, scale 1. I simulated the roles; no real person took part. Screenshots: `/tmp/council/journeys/shots/<name>.png`.

## Verdict
A guided lesson works well, and a first model can be built without code. But two of the six journeys failed, three passed only with a workaround, and only the lesson passed cleanly. The worst failures are quiet: the app told a bakery that a second oven changes nothing, and told a clinic that doctors who are 56% busy "cannot keep up". **Fix first: JRN-1 and JRN-2, two wrong answers a beginner reaches without making a mistake.** Then sharing (JRN-6): the app cannot open the file it exports.

## Keep
1. **"Try a change"** beside a setting, with an option name in plain words, is the best route from a question to a comparison. Make it the main route.
2. The lesson loop: change, predict, run, "That is right", why.
3. Data fitting: the histogram with its curve, and the question "Does this column include time spent waiting?".
4. The plan table reads like a spreadsheet, with the goal written out underneath.
5. Palette, Enter places a block and moves focus to it. Undo names what it will undo. Save is automatic.

## Part A: what happened

Clicks include clicking away to commit a field, and my retries, so treat them as rough. The script typed for me, so I give no minutes for a person. I left out manufacturer clicks because the typing tests of JRN-8 ran in the same session.

| Journey | Step: did, expected | Happened | Result |
|---|---|---|---|
| **1. Student** (13 clicks) | Click the Learn card; expect lessons | Only the order of the templates changes; nothing says so (`1-02-learn-card`) | Fail (#613) |
| | Machine breakdowns: read 5 steps | Clear, but step 4 gives the answer (wait rises from 2 to 5 min) before any run | Pass, weak (#598) |
| | Change repair time from 10 to 5 min, predict, run | "Make the change" does it for the learner; run finished in seconds | Pass |
| | Explain the result in own words | I could: "Fewer jobs pile up behind a stopped machine." But the "before" (5.1 min) is only text, never the learner's own run, and there is nowhere to write or hand in an explanation | Pass, with gaps |
| **2. Bakery** (about 100 clicks) | Drop 6 blocks | 8 red errors before typing anything (`2-06-blocks`) | Pass, hostile (#597) |
| | Name blocks "Mixing", "Dough trays" | Accepted, "Saved". Four new errors appear only after the last other error is fixed (`2-14`) | Fail (JRN-7) |
| | Shift 06:00 to 14:00 for the oven | Typed as "6 h" and "14 h". The source cannot take a shift, so dough arrives all night | Pass, unclear |
| | Run | "oven cannot keep up", wait 5.8 h. The default run is 8 h from midnight, so it covered 2 h of the shift. Nothing says so | **Fail (JRN-3)** |
| | Follow the warning: raise the oven's capacity to 2, run | Exactly the same 4 loads. The shift's own capacity still says 1 | **Fail (JRN-1)** |
| | Use "Try a change" on the shift's capacity; run 5 days | 100 against 199 loads. The headline speaks of a wait of 1.7 days, not of twice the bread | Pass on the third try |
| **3. Clinic** (37 clicks after a clean file) | Import 862 visits with a timestamp and one "n/a" | Both useful columns become "text", with no reason given (`3-03`) | Fail (#610) |
| | Clean the file elsewhere, import, fit | Good fit. Without a unit the page says "The model has no block with a time to set", which is false | Pass with workaround (#694) |
| | Add options 2 and 3 doctors, run | "The two cannot be told apart on any measure": the template's hidden search replaced both by 4 (`3-12-res`) | **Fail (JRN-4)** |
| | Untick the search, run | Correct: 19.7 against 1.57 min. Beside it, a false "till cannot keep up" (`3-14-res`) | Pass, with a false finding (JRN-2) |
| **4. Manufacturer** (30 fields typed by hand) | Bring in 4 products × 3 machines from Excel | Imports, but can only be "fitted": it offers a lognormal through four profits (`4-02-data`). Pasting a row puts all of it in one cell | Fail (JRN-9) |
| | Type it, run | "Best found: … cabinet = -8.333" (`4-06-res`) | **Fail (JRN-5)** |
| | Set lower bounds to 0, run | 19,130, with cutting and welding fully used | Pass |
| | Break it with minimum orders; find out why | "The problem is infeasible", under the heading "The best plan". No limit is named (`4-07`). I fixed it by guessing, on the second guess | Fail, then fixed (OPT-4) |
| **5. Teacher, SIR** | Find an epidemic model or start one, both ways | Not on Home, in Build or in New project. Stopped at step 1 (`5-01-none`) | **Fail (#537, #538)** |
| | Beyond the journey: open the agent template as a folder | Loose boxes under a queue palette; it runs, with "No finding rule fired" as the headline. No way to put two models on one chart | JRN-10 |
| **6. Share** | Export PDF and zip | Both work. The PDF does not say what "two_ovens" changed or list any input (`6-pdf-1`) | Pass, weak (JRN-11) |
| | Second user opens the zip | "E185 There is no folder …My bakery.zip" (`6-03-zip`) | **Fail (JRN-6)** |
| | Unzip by hand, type the full path | Model and results open intact | Pass with workaround |
| | First user opens the returned copy | "E186 … so it is a copy; open it from one folder only" (`6-06-return`) | **Fail (JRN-6)** |

## Findings

| Id | Sev | Finding | Evidence | Status | Fix | Size | Where |
|---|---|---|---|---|---|---|---|
| JRN-1 | **P0** | **On a block with a shift, raising its capacity does nothing, yet the warning tells the user to do that.** The answer "a second oven makes no difference" is false. | Source every 5 min → server → batch 4 → oven 25 min; schedule on the oven, 6 h to 14 h, capacity 1. Oven capacity 1, then 2: both 4 loads, 0.5 per hour, busy 100%; only "scheduled share" moves, 25% to 12.5%. Shift capacity 2 over 5 days: 199 against 100. W201 says "Raise the 'capacity' of 'oven'" throughout | NEW. The replacement rule is spec 2's; the missing warning and wrong advice are not | Warn when capacity and shift capacity differ. Make the advice name the shift. Show "set by the shift" at the capacity field. Default a new shift's capacity to the block's | S | Before beta; M23i if room, else first in M21c |
| JRN-2 | **P0** | **Results state a false "cannot keep up".** The rule restates a load-time warning computed with the parameter's written value, even when no option used that value. | Clinic with `tills` = 1 as written, options 2 and 3. Busy 84% and 56%, yet "till cannot keep up. … the queue will keep growing", in the page's warning colour. `findings/rules.py`, `_unstable`: `Finding(…, None, …)` never looks at the scenarios run | NEW. Spec 1 checks each `value` and each scenario, so the spec causes it | Raise it per option that ran, from that option's values, and name the option | S | With JRN-1 |
| JRN-3 | P1 | **A new project runs for 8 h from midnight.** With a shift, most or all of the shift is missed. | `2-16-res1`: "scheduled share 25%", 4 loads, wait 5.8 h | NEW | When a schedule exists, default to whole periods; warn when the run is not a whole number of periods; show clock time | S | M21c |
| JRN-4 | P1 | **A template's search silently overrides the options the user adds.** Tables headed `two_doctors` and `three_doctors` both show 4 tills. | `3-12-res`, run 20261225T040849-XDMSOB | TRACKED BUT WRONG: #607 has the warning, in M26, after the beta. Build mode's "How many staff?" opens this very template | Move that one warning to M21c. When an option sets a searched parameter, offer "compare my options" and turn the search off | S | M21c |
| JRN-5 | P1 | **A first plan can make a negative quantity and call it "Best found".** | Four products, no lower bounds: cabinet −8.333, objective 19,140. The true best is 19,130 | TRACKED BUT WRONG: #597 has the default of 0 but describes only an "unbounded" plan. This is a plausible wrong answer | Do it first in M21c, and warn on any negative decision whose lower bound was never set | S | M21c, first |
| JRN-6 | P1 | **Sharing works one way, by hand.** The app cannot open its own zip, and refuses a returned copy. A teacher cannot have two students' versions of one project open. | `6-03-zip`, `6-06-return`. Removing the original from the list first does work, but the message does not say so | NEW. #271's folder picker solves neither | "Open a project" takes a zip. A copy offers "Open as a separate copy" (new id) or "Replace" | M | M21c, gate for beta |
| JRN-7 | P1 | **Wrong names are accepted, then rejected at the end.** Validation stops at the first kind of error, so four errors appear when the user thinks they are done. | `2-09-space` (Saved, not flagged) and `2-14` (four E111) | TRACKED BUT WRONG: #612 has the cure, in M29, after the beta | Move the part of #612 where a typed name makes its id to M21c. Until then check the id as it is entered | M | M21c |
| JRN-8 | P1 | **A saved edit wipes what is being typed in the next field.** After renaming a block, focus falls to the page and the next text is lost. In a large plan, digits are silently altered. | Rename, Tab, type a label at 120 ms per key: label empty. Plan of 126 decisions × 79 limits, Tab, first digit after 60 ms: 11 of 12 values wrong (832 → 37532); after 100 ms: 1 of 5 (545 → 245); after 120 ms: 0 of 12. Small plans: only at about 0 ms. Cause: `SettingFields.tsx`, `CommitInput` resets its text on every revision. Scripts: `repro-typing.js`, `repro-typing2.js` | NEW | Keep a draft that has focus unless its own value changed elsewhere; keep focus through a rename; queue the next commit | M | M23i, beside #696 |
| JRN-9 | P1 | **A spreadsheet cannot become a plan until M32**, about 14 milestones away, though it is how this persona holds data. | `4-02-data`, `4-05-paste`; 30 fields retyped for a 4 × 3 plan | TRACKED BUT WRONG: M32 is about 100,000 variables, not this. #610 covers simulation | Paste a block of cells into the plan table (M21b). Then "Use this sheet as a plan": rows, columns, limits. Hide "Fit" in plan projects | M | M21b, then M30 |
| JRN-10 | P2 | **Nothing compares two models or two runs.** The teacher's point (averages against individuals) and "last month against today" need it. | Results hold one run; options must share one model | NEW (architect's seat asks for the related model diff) | Pin a run from any project beside the current one, matched by chosen measures | M | M26 study screen; first use after M23a |
| JRN-11 | P2 | **The report cannot be defended in a meeting.** No inputs, assumptions or picture of the model, and options appear as `two_ovens`. | `6-pdf-1` | #270 adds charts and fonts only; the rest is NEW | One page: question, answer, what each option changes, inputs with their source, limits. Details after | M | M21a, with #270 |
| JRN-12 | P2 | **The project zip carries every imported file without saying so**, even ones the model does not use. For a clinic that is one row per patient visit. | `clinic.zip` holds `data/clinic_visits.csv`, which no setting uses | NEW | Say what is inside; tick boxes for "imported data" and "past runs" | S | With JRN-6 |
| JRN-13 | P2 | **Batches break the counts.** "1,440 created, 100 finished" reads as 93% lost; one side is trays, the other oven loads. | `2-23-cmp-full` | NEW | Name the unit after a batch ("loads of 4") and show both counts | S | M21a, with #593 |

Seen again, already filed, not repeated above: file-format wording (#596; the Experiment screen even says "Metrics are those spec 2 defines … (E174 otherwise)"), "Not yet" for identical values (#593), no Run on Experiment (#695).

## Future state
The order is broadly right. Four changes:
1. **Make the beta gate a journey gate.** The tag needs journeys 18, 19, 20, 21 and 23 below to pass with no workaround. "No P1 or P2 open" depends on what was walked.
2. **Move small pieces earlier** (JRN-4, 5, 7 and paste from JRN-9) and add sharing to M21c. If M21c grows too large, split it; do not push these past the beta.
3. **Teaching is the most winnable audience.** Free, offline and lesson-led is a real advantage, but no milestone serves a teacher: hand out, collect, compare, mark. Add a small one after the beta.
4. **Be honest about "all domains".** For small business, teaching and small-to-medium planning, "best free choice" is realistic. In CFD and FEA, Ithax can be the easiest first simulation, not the best tool for a specialist. Name the plate-with-a-hole user as the target, not the aerospace analyst.

Three outside people (#126) remain worth more than any further simulated walk. Move #126 to the beta.

## Part B: the journey-map set

Stage: **today** = can be walked now, though it may fail; otherwise the milestone after which it can first be walked. Priority: A = release gate, B = every tester round, C = when its area changes.

| # | Persona | Journey | Stage | Done when | Pri |
|---|---|---|---|---|---|
| | **Students and teachers** | | | | |
| 8 | Student | Follow a lesson and do its task | today | Learner's own before and after are shown; prediction judged; no help used | A |
| 18 | Student | Change one thing beyond the lesson and explain it | today | A second change is run, and a one-sentence explanation is saved with it | A |
| 24 | Teacher | SIR with averages and with agents, compared | M23a, comparing: JRN-10 | Both peaks and dates on one chart; the difference is explained in the lesson | A |
| 25 | Teacher | Hand out a project, collect 30 versions, mark them | not planned | 30 files open side by side; inputs and answers in one list, under 10 min | B |
| 26 | Student | Job shop FT06 on a Gantt chart | M31 | 55 reached; one move by hand shows why it is worse | C |
| | **Small business** | | | | |
| 1 | Business user | Open a template, run it, read the answer | today | Headline states the key number in the user's words | A |
| 2 | Business user | Build a small process from scratch | today | Runs with no issue; results match the template | A |
| 19 | Bakery owner | "Do I need a second oven?" with batches and a shift | today | Answer in loads per day for 1 and 2 ovens; first run is right; at most 40 clicks | A |
| 3 | Business user | Import a CSV or Excel file and use it | today | Used by a run; a bad cell is named with its row | A |
| 21 | Any | Send a project to a colleague and get it back | today | One file, opened from the app both ways; same numbers | A |
| 27 | Shop owner | How much stock of one item to hold | M24 | Reorder point and cost, with formula and source shown | B |
| | **Operations and supply chain** | | | | |
| 4 | Analyst | Compare scenarios and find the best by search | today | Best setting and its guarantee or limit are stated | B |
| 11 | Operations analyst | Fit 50,000 call lengths and use them | today | The right column is fitted and used | B |
| 12 | Manager | Three staffing levels against today's | today | Enough people, one unit, today included | A |
| 16 | Supply chain analyst | 16 warehouses, 50 customers (cap41) | today | 1,040,444.375, open sites listed without zeros | B |
| 28 | Demand planner | Forecast sales, then plan production from it | M34 | Backtest error shown; plan uses the forecast | B |
| 29 | Dispatcher | Tomorrow's delivery routes from a spreadsheet | M33 | Every stop in its window; routes printed per driver | B |
| 30 | Consultant | One-page report a client can challenge | M21a | Every input, option and limit is on it | B |
| | **OR engineers** | | | | |
| 5 | Analyst | Solve a plan, read duals and gap | today | Clear without the docs | B |
| 15 | Senior engineer | Six-month factory plan, change one machine | today; edit after M21b | One edit; old and new plan compared | B |
| 17 | Principal engineer | 100 warehouses, 1,000 customers (capa) | today; edit after M21b | Editable; gap plain; Results usable | C |
| 31 | OR engineer | Bring an existing MPS or LP model | not planned | Same optimum as its own solver; names kept | B |
| 32 | OR engineer | Optimise a plan, then test it in simulation | chain through MCP; in app after M23a | Share of weeks the plan holds, with its range | B |
| | **Healthcare** | | | | |
| 20 | Clinic manager | Visits file with timestamps; 2 or 3 doctors | today | Arrivals by hour come from the file; wait for each, inside opening hours | A |
| 33 | Emergency analyst | Urgent first, shared nurses, 4-hour target | partly; per-class numbers not planned (#616) | Share seen in 4 h, by class, with a range | B |
| 34 | Pharmacist | Infusion dose over time | M23a | Level in range is marked; matches the formula | C |
| | **Manufacturing and process** | | | | |
| 13 | Process engineer | Cheapest scrap mix | today | 8,495, and the charge can be read | B |
| 14 | Production planner | Six-month raw material plan | today | £107,843, each month readable | B |
| 23 | Small manufacturer | 4 products, 3 machines from a spreadsheet; break it, find why, fix it | today | No retyping; clashing limits named; no negative amounts | A |
| 22 | Maintenance engineer | Failure records to a replacement age | M24 | Fitted life and cost per hour, with a published check | B |
| 35 | Scheduler | One week of a small shop, from a CSV to a Gantt chart | M31 | Late jobs listed; one job moved and re-solved | A for M31 |
| 36 | Process engineer | Tank heating or pump system over time | M25 | Matches the known answer; missing engine explained | C |
| 37 | Rolling-mill engineer | Force and torque for one cold pass | P3-1 | Published worked example reproduced | B |
| | **Mechanical, FEA, CFD** | | | | |
| 38 | Design engineer | STEP bracket to peak stress | P3-3, viewer P3-4 | Known plate-with-a-hole answer; mesh check shown; under 30 min | A for Phase 3 |
| 39 | Engineer | Pressure drop in a duct (CFD) | annex B, unordered backlog | Within the stated error; "is the mesh good enough?" is answered | B |
| 40 | Robotics student | Pendulum or linkage | M25a | Period matches theory; motion is played | C |
| | **Researchers and scripters** | | | | |
| 7 | Power user | Run on a remote machine | M21a | Host set in Settings; results return | C |
| 41 | Researcher | Rerun a published model from a terminal | partly (API); one command not planned | One command, same numbers, versions recorded, citation given | B |
| 42 | Researcher | Which inputs matter: sensitivity study | M26 | Ranked inputs with error; survives a restart | B |
| | **AI-assistant users** | | | | |
| 6 | Analyst | System dynamics, agents and a chain, seen and edited | M23a; a chain is read-only | In the app, not only through MCP | B |
| 9 | Any | Assistant builds and runs a model from text | today | Same answer as the app | B |
| 43 | First-time user | Connect an assistant, then check its work | M28 | Connected in 5 min from the app; each change reviewed before it counts | B |
| | **Administrators and IT** | | | | |
| 44 | IT administrator | Install for 30 lab machines, offline, locked down | Linux today; Windows M27 | Silent install; no network traffic; licences listed; clean removal | B |
| 45 | Any | Upgrade and keep old projects | today | Last version's projects open with the same answers | A |
| | **Contributors and everyone** | | | | |
| 46 | Contributor | Clone, change one thing, open a pull request | today; terms open (#131) | Checks pass within an hour from the README alone | B |
| 47 | Engine developer | Add a domain with one block as a package | after M25 | No core edit; validates, runs, shows results | C |
| 10 | Any | Unscripted problem | today | An answer, or a filed stop | A |

**First-round set for the beta:** 1, 2, 3, 8, 10, 12, 18 to 21, 23, 45. Walk each once with the pointer and once with only the keyboard. Record clicks, typed fields, wrong turns and whether the first answer was true.

## Five journeys in full

Feelings are my reading of the persona from the walks, not interview data.

### 19. Bakery owner: "Do I need a second oven?"
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Arrive | See if this is for me | Reads two cards | Home | "I have a question, not a model" | Build offers coffee tills | "Do I need another machine?" with the user's words | Right start in 1 click |
| Describe | Draw the bakery | Drops and names blocks | Canvas | "Why is it red already?" | 8 errors; names refused late | Calm "to fill in" list; free names | 0 errors before Run |
| Real hours | Open 06:00 to 14:00 | Adds a shift | Side panel | "Where is the clock?" | Shift for one block; hours from midnight | One "opening hours" for the model | One field pair |
| First answer | Know today's output | Runs | Results | Worried: "We do keep up!" | The run missed most of the shift | Whole days; loads per day first | First answer true |
| Ask | Try two ovens | Raises capacity | Canvas | "So it makes no difference" | **Wrong conclusion** | "Try a change" on the oven sets the shift too | Right on first try |
| Decide | Is it worth it? | Compares | Results | Wants money, not waits | 1.7 days' wait; no cost | Extra loads × margin against oven cost | Decision in one sentence |

### 20. Clinic manager: from a visits file to staffing
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Bring data | Use what I have | Imports the export | Data | "It is all there" | Timestamp and "n/a" columns become text | "861 of 862 rows are numbers; ignore row 78?" | 0 trips to Excel |
| Understand | Busy hours, visit length | Fits a column | Data | Reassured by the curve | No arrivals by hour | Arrivals per hour chart, used directly | Pattern in the model |
| Build | My clinic | Uses template | Canvas | "Why does it say till?" | Shop words; 200 h nonstop | Clinic words; opening hours from the file | 0 foreign words |
| Compare | 2 or 3 doctors | Adds options | Experiment | Confident | A hidden search replaces both | Options win over a search | Both options shown as typed |
| Trust | Is it like real life? | Looks for a check | Results | Doubtful | False "cannot keep up"; no check against measured waits | "Your file says 18 min, the model says 19.7" | Difference shown |
| Persuade | Convince the board | Exports | PDF | Exposed | No inputs; zip carries patient rows | One-page report; data left out by choice | Shared with no patient data |

### 23. Small manufacturer: plan, break, understand, fix
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Bring data | Start from my sheet | Imports, pastes | Data, Canvas | "It read it. Now what?" | Only distribution fitting | Sheet to plan in one step | 0 cells retyped |
| Check | Is it my problem? | Reads the goal line | Canvas | Pleased: "that is it" | 0 is not the default minimum | Say "at least 0, any amount" in words | 0 negative plans |
| Answer | What to make | Runs | Results | "Minus 8 cabinets?" Trust gone | Nonsense stated firmly | Whole units; profit in money | Usable without editing |
| Break | Accept a big order | Sets minimums | Canvas | Hopeful | Nothing until Run | Show hours needed against available | Seen before Run |
| Diagnose | Why impossible? | Reads Results | Results | Stuck, blames self | One sentence, no cause | "Welding is 6 hours short with these three minimums" | Cause named in 10 s |
| Fix | What must give? | Guesses | Canvas | Tired | Trial and error | "Smallest change that works", one click | 1 try |

### 24. Teacher: one epidemic, two ways
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Prepare | Find an SIR model | Searches Home | Home | "Surely this has one" | Hidden; no search | Subject filter; paired lesson | Found in 30 s |
| Averages | Show flows | Draws stocks | Canvas | Expects textbook boxes | Cannot start one | Stock-and-flow notation (M23a) | Matches the textbook picture |
| Individuals | Same rates, people | Switches view | Canvas | Curious | Separate, unlinked model | "Make the agent version" with the same numbers | Same inputs, checked |
| Compare | Curves together | Overlays | Results | This is the lesson | One run per page | Smooth curve over 30 random ones | One chart |
| Teach | Let the class try | Shares | File | Nervous about 30 laptops | Zip will not open | One lesson file | Class running in 5 min |
| Mark | See who understood | Collects | none | Dread | Copies refused | A list of answers and explanations | 30 in 10 min |

### 38. Design engineer: STEP bracket to a stress I can trust (Phase 3)
| Stage | Goal | Action | Screen | Thinks or feels | Pain expected | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Install | Get the solver | Chooses "Structures" | Settings | Wary of a large download | Engine on request; licences | Size, licence and time before the click | Working in 10 min |
| Import | See my part | Opens STEP | 3D view | "Units?" | Wrong scale unnoticed | Show overall size and ask | Size confirmed |
| Name | Where held, where loaded | Clicks faces | 3D view | At ease | Names lost when shape changes | Rules that survive a rebuild | Kept after a change |
| Prepare | Will it run here? | Picks coarse or fine | Prepare | Afraid of freezing the laptop | Cost unknown | Memory and time before Run | Within a factor of 2 |
| Solve | Peak stress | Runs | Monitor, viewer | Impressed by colours | Corner peak mistaken for the answer | "This peak grows as the mesh is refined" | Singular point flagged |
| Trust | Is it right? | Refines | Results | Must sign for it | No reference | Built-in mesh check and nearest hand formula | Error stated |

## Packages
None. Nothing here needs a new dependency. A zip can be opened with Python's standard library, through the same limits on outside files that M23h set.

## Journeys
Part B replaces this section; the 30 new ones are 18 to 47.

## Not checked
- Journeys 11 to 17 (left for M23i), the AppImage window, the remote target and MCP.
- A screen reader, 200% text and a full keyboard-only walk. I tested only Enter on the palette, and Tab between fields.
- Real typing rhythm on a slow computer. JRN-8 was measured on this 4-core machine, which other seats were sharing.
- The paired SIR models: no system dynamics SIR ships, so I opened only the agent one.
- Competitors' journeys and prices; I made no claim about them.
