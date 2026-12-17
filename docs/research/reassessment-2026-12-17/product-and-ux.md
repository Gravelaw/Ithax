# Ithax reassessment: product and user experience

Tested 2026-12-17 on `origin/main` at d1e7332 (version 0.2.0.dev0), the built interface served by
`python -m ithax.launcher`, driven with Playwright in headless Chromium at 1280×800 (also 900,
1024 and 1920 wide, dark theme, 200% text). Screenshots are in
`/tmp/claude-0/s/872385440431/scratchpad/ux/` (named below as `ux/<file>`).

Limits of this pass:

- The Tauri desktop shell and the AppImage were not run; everything below is the interface in a browser.
- One person-equivalent walked it, an agent, not a student or a business owner. Where a point is my judgement and not an observed failure, it is marked "opinion".
- **#412 has no comments.** The owner's walkthrough findings asked for are not on the issue (`gh api repos/Gravelaw/Ithax/issues/412/comments` returns `[]`; the issue is closed). The only walkthrough findings on record are the ones the session filed while writing the guide (#413 to #427). So there is still no recorded human observation of the product.
- The Canvas itself (drawing, ports, layout, new model kinds) is left to the #538 redesign. Canvas points appear only where they affect other findings.

## Verdict

The engine side is ahead of the experience side. Everything I tried ran, quickly and without a crash: ten templates, a model built from nothing, a CSV fitted and used, a comparison, a search, a plan. The foundations are unusually careful (autosave, undo across screens, review of outside changes, plain statistics wording, accessibility settings).

What is weak is the last step for each audience in spec 0:

- **Student.** The path to a first result works in about 13 clicks and a few seconds of run time. But the lesson is read, not done: the learner presses Next through text, never runs the starting model, and sees the "before" number only as a sentence. After the lesson there is nowhere to go next (no glossary, no help, no second step).
- **Small or medium business.** This audience is served least. Build mode is a template picker that ends on a canvas showing someone else's numbers, with no guidance on what to replace. The Results headline often misses the business question (5 of the 7 simulation templates lead with something other than the lesson's own point). Timestamps cannot be imported. Names must be `lower_case_ids`. Error text speaks the file format. The exported PDF is a text list with no chart.
- **Academic group.** Out of reach in the interface for now by design (remote and cluster targets are "not available"), and the scripting and assistant route is real but invisible from the app.

Spec 0 says both students and businesses are first-class from Phase 1. Today the student path is a working demo and the business path is a set of capable screens without a guided route through them. I would put the next interface effort there before adding more model kinds to the views.

## Findings, ranked by user impact

Sizes: S is under a day of product code, M is a PR or two, L is a spec change and several PRs.

### 1. The Results headline often misses the point of the model (High, M)

**What happens.** Run each template as shipped and read the headline card:

| Template | Headline shown | What the lesson is about |
| --- | --- | --- |
| Coffee shop (exercise) | "No finding rule fired at the thresholds in Settings." | The wait fell from 4.5 min to 15 s |
| Machine breakdowns | "No finding rule fired at the thresholds in Settings." | Availability 89.9% and what it costs |
| Warehouse pick and pack | "No finding rule fired at the thresholds in Settings." | Batching and the night shift |
| Clinic patient flow | "treatment_rooms is idle 79% of the time." | Nurses (80% busy), not rooms, are what patients wait for |
| Inventory reorder point | "The estimates for sold.cycle_time.mean are still uncertain: sold.cycle_time.mean is 30.8 min plus or minus 3.88 min. About 50 replications would be needed for a 10% interval." | 133 stockouts in 3,800 customers |
| Three-machine line | "weld is the bottleneck: busy 90% of the time." | Matches |
| How many machines? | "Best found: tills = 2. The average wait … improved from 4.36 min to 14.6 s." | Matches |

Screenshots: `ux/09-learn-results.png`, `ux/20-inventory-reorder-point-results.png`, `ux/20-clinic-patient-flow-results.png`, `ux/20-machine-breakdowns-results.png`.

The same sentence is then repeated directly below under "Findings". "No finding rule fired at the thresholds in Settings" is the product's internals, not an answer.

**Why it matters.** Spec 3 puts "plain-language findings first" and spec 0 promises businesses "plain-language findings". The headline is the product's answer to the user's question. On most templates it is empty, off the point, or a statistics caveat with a raw metric id (`sold.cycle_time.mean`).

**Fix.**
- Always state the answer: when no rule fires, the headline names the model's main measures ("Customers wait 14.6 s on average; the till is busy 37% of the time"). Never show the "no rule fired" sentence as a headline.
- Let a template (and later a project) name its key measure, so the headline leads with it (stockouts for the inventory model, availability for breakdowns).
- Add a "busiest shared resource" finding below the bottleneck threshold when a pool is what holds work up (the clinic's nurses).
- Demote "Not enough runs" from headline to a caveat line, word it with the display name ("the average time in the system"), say "repeat runs" as the rest of the page does, and add a button: "Run again with 50 repeat runs".
- Do not repeat the headline as the first finding.

### 2. Build mode does not help a business user build (High, L)

**What happens.** Home → Build → "How much stock should I hold?" → "No, I will estimate" → Continue. The app opens the Inventory template on the Canvas. The side panel shows "Parameters: No parameters yet" and an "Add parameter" form (Id, Type integer/number/quantity). Nothing says which numbers are the template's and should be replaced with the user's own (`ux/82-build-estimate.png`). Spec 4 says this lands on "the Canvas with the template's parameters open", but only two of the ten templates have parameters.

With "Yes, import a file" the user lands on an empty Data screen with one button and no hint of what data this model needs (`ux/81-build-data.png`).

**Why it matters.** This is the business entry point of spec 0 ("starts from the user's own data and question"). After two questions the user is left exactly where a blank template leaves them.

**Fix (a redesign, see "Recommended redesigns").** Give each template a short "your numbers" sheet: the three to six inputs that matter, in plain words with units ("A customer arrives every … minutes", "Stock on the shelf at the start", "Reorder when stock falls to …", "Delivery takes … days"), each bound to a model setting, each with "use my data" beside it. Fill it in, press Run, read the answer. The canvas stays one click away.

### 3. Lessons are read, not done (High for students, M)

**What happens.** Coffee shop lesson: four cards of text, Next, Next, Next, then "Make the change", pick a prediction, "Run the exercise" (`ux/05-learn-step1.png`, `ux/06-learn-step4.png`). The learner never runs the starting model. The "before" (4.5 minutes) is asserted in the text; Results after the exercise show only the "after" (14.6 s) (`ux/09-learn-results.png`). The side panel under the step card opens on Id, Label and Position x/y; the setting the step talks about is below the fold.

**Why it matters.** Spec 0's student need is "understand a method by building and running a model". Predict-then-run is a good device, but it is used once, at the end, and the comparison the lesson is about is never on screen.

**Fix.**
- Add a "Run it" step before the exercise, so the learner sees 4.5 minutes come out of their own run.
- Make the exercise a two-option run (the app already has "Try a change", which makes a baseline and an option), so Results show before and after side by side with the difference.
- During a lesson, open the side panel at the setting the step names and fold Id, Label and Position away.
- After the result, offer a next step other than "Try another lesson": a second exercise, or "change it yourself".

### 4. Error and guidance text speaks the file format (High, M)

**What happens.** Examples seen:

- New project with no name: "E184 The request field 'name' is empty. Give it at least one character. at /name" (`ux/31-new-project-empty-submit.png`).
- A block just dropped on the canvas: "Component 'source_1' is missing the required setting 'interarrival', or 'arrival_rate' in its place. Add 'interarrival' to the 'params' of 'source_1'. … at /components/0/params/interarrival". The field it refers to is labelled "Interarrival (optional)" (`ux/33-three-blocks.png`, `ux/36-capacity-abc.png`).
- Empty plan: "The plan has no decisions: 'variables' is empty … Add a variable to 'variables'". The screen calls them Decisions, Goal and Limits; the errors call them variables, objective, constraints and 'linear' (`ux/70-plan-empty.png`).
- Ticking "Search for the best parameter values": two E171 errors about `'objectives'` and `'variables'`.
- Experiment screen: "Metrics are those spec 2 defines for each block (E174 otherwise)."
- Settings: "Findings thresholds (proposals)".

One error is also shown up to three times at once: at the top of the side panel with its JSON pointer, under the field, and in the Problems list (`ux/36-capacity-abc.png`).

**Why it matters.** Spec 0's promise is "without writing code". These messages are correct for an assistant or a script (and should stay so in the API), but in the interface they ask the user to think in JSON.

**Fix.** Keep the service's messages for `/v1` and MCP. In the interface, map each code that the interface itself can cause to a sentence in the screen's own words, with the field's label ("Say how often items arrive: choose a distribution for Interarrival"). Hide the JSON pointer behind "Details". Show an error once near the field and once in Problems. Label a setting "optional" only when the block is valid without it (for "one of two" settings say "Interarrival or Arrival rate: one is needed"). Remove "spec 2" and "(proposals)" from the screens.

### 5. A new block or decision starts broken, and the defaults mislead (High, S to M)

**What happens.**
- Dropping Source, Server, Sink gives three red errors before the user has done anything (`ux/33-three-blocks.png`). The empty process canvas has a friendly guide, but an empty plan starts with a red error (`ux/70-plan-empty.png`).
- A time field defaults to seconds: typing 2 for the mean gives "every 2 s" (`ux/34-source-mean.png`).
- A new decision has no lower bound. A first plan (maximize 2·bread + 5·cake, oven: bread + 3·cake ≤ 24) returns "The objective can be improved without limit: a bound or a constraint is missing", because both amounts may go negative (`ux/74-plan-unbounded-results.png`). The message does not say which decision is unbounded.
- "Add objective" saves "source_1: items created, minimize" as the default objective.
- Ticking "Search" saves an invalid search at once, which disables Run until three more things are set, one of them on another screen (finding 7).

**Why it matters.** The first minute of building from scratch is spent clearing errors the user did not make. The unbounded plan is a trap for every beginner.

**Fix.** This departs from spec 3's "Add" rule (a block writes only what the model needs), so it needs an owner decision. Options: (a) keep the rule but show an unset required field as a calm "to fill in" state, not an error, until the first Run attempt; (b) write starting values on add (capacity 1, exponential with a mean the user must confirm). Either way: default a new decision's lower bound to 0; default time units to minutes, or to the unit last used in the model; name the unbounded decision in the finding; make "Add objective" and "Search" open a small form that saves only when complete.

### 6. Indexed plans and plan data cannot be edited in the interface (High for business, L; owner decision #546 is open)

**What happens.** Transport plan and Staff rota open with: "This plan is indexed … change their sets, tables and terms in the model file or with an assistant" (`ux/20-transport-plan-canvas.png`). The user cannot change a depot's supply, a customer's demand or a route's cost. The Data screen on a plan imports a file and fits a distribution, but a plan has no setting to use it for.

**Why it matters.** Two of the three "Business" plan templates are read-only demonstrations. A business user's own transport or rota problem is exactly "my table of costs and demands".

**Fix.** At the least, an editable grid for each table and a list editor for each set (values only, not structure), and "fill this table from a CSV" on the Data screen. This is the highest-value part of #546 for the business audience (opinion: do tables before terms).

### 7. Setting up a search is a hunt across screens (Medium, M)

**What happens.** Experiment → tick "Search for the best parameter values". Two errors appear. The fix needs: Add objective (pick the metric), choose it under Search, then give a parameter a Min and a Max. The screen says "No parameter has both a min and a max" but has no field or link for it; they are on the Canvas, in the side panel that shows only when nothing is selected (`ux/44-search-click.png`, `ux/47-parameters-panel.png`).

Also seen: with scenarios that set the same parameter the search varies, the search runs once per scenario and reports "The searches in option two_ovens and option baseline picked the same setting … cannot be told apart" after 33 s (`ux/50-search-results.png`). Nothing warned that the scenarios were redundant. And a search for the shortest wait with no limit and no cost always picks the largest capacity; the screen does not suggest adding a limit.

**Fix.** A short guided form: "What should be best?" (metric, smaller or larger), "What may change?" (tick parameters, min and max inline, or pick a block setting and the app makes the parameter, as "Try a change" does), "Any limit?" (for example busy share at least 60%), then Run. Warn when a scenario sets a searched parameter.

### 8. No run size or time estimate before a run, and no time left during it (Medium, M)

**What happens.** The Experiment screen has no Run button and no count of runs. I set 2 scenarios × 400 repeat runs × 2,000 h and pressed Run on the Canvas with no warning; the monitor showed "1% Scenario 1 of 2, replication 8 of 400" after 5 s, with no elapsed time and no estimate (`ux/110-experiment-big.png`, `ux/111-monitor-long.png`). Spec 3 "Screens" item 4 says the Experiment screen "shows the run count (scenarios × replications) and an estimated time … and past a threshold suggests a search" (#111). It is not in the interface at d1e7332 (no such text in `ui/src/experiment/`).

Related, on the same flow:
- After Done the user must press "See the results"; nothing opens by itself.
- While a run goes on, no other screen shows that one is running.
- Results opened during a run show the previous run without saying a newer one is under way, and never say when the model has changed since the run shown.
- Cancel discards the finished repeat runs (16 were done).
- Runs are listed by ids such as `20261217T021302-VUCSA3`, oldest first, with nothing saying what differed.

**Fix.** Show "2 options × 400 repeat runs = 800 runs" beside Run on both screens, and an estimate once one run has been timed (a sketch run gives it). In the monitor show elapsed time and time left. Put a small "running" mark on the Run monitor item of the rail. On Results, say "the model has changed since this run" and "a newer run is in progress". List runs newest first with a readable label (time, experiment, options, repeat runs).

### 9. Data import stops at one use: a column of durations (Medium to High for business, M to L)

**What happens.** A CSV with a timestamp column (`2026-01-01 09:00`) reads the column as "text"; there is no way to turn arrival times into gaps between arrivals (`ux/61-data-imported.png`). A column with a decimal comma (`1,5`) or one bad cell is "text" with no word on why (`ux/64-data-after-bad.png`). Imported data can feed only a distribution setting of a block.

**Why it matters.** Spec 0: a business needs "import of their own data". Real logs are timestamps, and the first thing wanted is "arrivals per hour by time of day" and "service time".

**Fix.** Recognise date-time columns and offer "gaps between rows" (interarrival) and "count per hour of day" (an arrival-rate profile, which M19 already runs). Offer a decimal-comma option. For a text column say "3 of 200 rows are not numbers (first: row 2, 'abc')" with "ignore those rows". Later: fill parameters and plan tables from a file (finding 6).

What is good here and should stay: the auto-detected delimiter, the encoding help ("a CSV saved by Excel on Windows is usually Windows-1252"), the fit table with a chart, and the question "Does this column include time spent waiting?".

### 10. The assistant route is invisible from the app (Medium, S to M)

**What happens.** The interface tells the user twice to make a change "in the model file or with an assistant" (Plan view). Nothing in the app says what an assistant is here, that an MCP server exists, or how to connect one. Settings has no section for it. Help is only "Open source licences" (`ux/160-help.png`). The README has one sentence: "`ithax-mcp` is the MCP server for an AI assistant."

**Why it matters.** AI access is a headline of spec 0 and one of its six success measures. A user who is told "use an assistant" has no next step.

**Fix.** A "Connect an assistant" page under Settings or Help: what it does, the command and the configuration snippet to copy for the common clients, the project folder it works in, and a "test the connection" line showing when a client last connected. Link it from every "with an assistant" sentence. Keep and show off the review of outside changes (see "What works well").

### 11. There is no help (Medium, M)

**What happens.** No glossary, no "what is this block", no explanation of terms the screens use ("likely range", "repeat runs", "settling-in time", "busy share", "told apart", "fidelity", "sketch", "indifference zone"). Palette blocks have a name only. Help holds licences.

**Fix.** A one-line description on each palette block and at the top of its side panel; an "i" beside each statistics term opening one sentence; a Help page with a glossary and "how do I" entries, written once and reused by lessons. Opinion: this is the cheapest way to move the "cognitive load" measure.

### 12. Results page: long, noisy, and not built for comparing (Medium, M)

- Key numbers list every metric of every block, including ones that carry nothing ("availability 100% ± 0%", "scheduled share 100% ± 0%", "left the queue 0 per hour ± 0 per hour"): 13 rows for a three-block model, 21 for the clinic. Hide a metric that is at its trivial value in every option, behind "show all".
- Options are stacked as separate tables, so comparing means scrolling; at 1920 wide more than half the page is empty beside them (`ux/120-results-1920.png`). Use one table with a column per option and a difference column.
- The "Repeat runs" table holds 390 rows inline (11,144 px of table in a scroll box) (`ux/10-results-footer.png`). Collapse it by default.
- Units change within one page for the same quantity: headline "from 3.28 min to 0.199 min" beside a table saying "11.9 s" (`ux/43-compare-results.png`); "from 5.61 h to 0.0199 h" beside "1.19 min". Format each value in its own best unit, or pick one unit per metric for the page.
- Rates are always "per hour", which gives "orders placed 0.00333 per hour" for a model run in days (`ux/20-inventory-reorder-point-results.png`). Choose the rate unit from the run length.
- "Told apart? Not yet" is shown for differences that are exactly 0 ± 0 (items created). Say "the same".
- A bar chart with one bar (busy share of the only server) fills the width (`ux/10-results-charts.png`). Skip a one-bar chart.
- Plan results: "The objective is 2,690" with no meaning or unit; "tight" is jargon ("fully used" is already used in the table below); "Best found: bread = 24, and 1 other at 0" for a two-decision plan; an infeasible plan sits under the heading "The best plan" with no hint which limits clash and no way back to the plan (`ux/77-plan-infeasible-results.png`).
- The option's typed name "Two ovens" is shown everywhere as `two_ovens`.

### 13. Names must be identifiers everywhere (Medium, M)

**What happens.** Blocks, parameters, experiments, scenarios, decisions and limits are named by id: "A lower-case letter, then lower-case letters, digits or _." Typing "oven hours" as a limit's name gives E111 (`ux/72-plan-badname.png`). Blocks have an optional Label, but results, findings and charts show the id (`server_1`, `two_ovens`). "New experiment id", "New scenario id" are field labels.

**Fix.** Let the user type a name; derive the id (as "Try a change" already does) and show the name on every screen, in findings and in exports. Keep the id visible only under "Details".

### 14. Home and projects (Medium, S to M)

- Clicking the Learn card only reorders the gallery and moves focus to the "Templates" heading; nothing visibly changes (`ux/02-home.png` against `ux/04-home-learn.png`). Opinion: it reads as a dead button. Make Learn scroll to and mark the gallery, or drop the card and put "Start here: Coffee shop queue" on top.
- A template can be opened only as a lesson. Once started, the card says "Resume the lesson" for good; a fresh copy needs "Remove from the list" first. Add "Open without the lesson" and "Start again".
- Recent projects show the full path of a folder named by a UUID under each name (`ux/30-home-with-recents.png`). Show the path on demand. There is no delete, duplicate or "save a copy as".
- With ten projects, "New empty project" and "Open a project folder" sit below the list, off screen (`ux/31-new-project-empty-submit.png`). Put them above it.
- "Open a project folder" is a text box for "the full path of a folder that holds a project.json" (`ux/101-open-folder.png`). In the desktop shell this should be the system's folder chooser (not verified in the shell).
- The rail's Canvas, Data, Experiment, Run monitor and Results look the same disabled as enabled before a project is open, and the reason ("Open a project first.") is a hidden description, not a visible tooltip (`ux/03-rail-hover-noproject.png`).
- An unknown address (`#/canvas/not-a-project`, `#/nonsense`) lands on Home silently.
- The gallery hides Drug infusion and Epidemic among people (#537) without a word; a line "2 more templates need the assistant for now" would be honest (ties to #538).

### 15. Layout and visual defects (Low to Medium, S each)

- Results: the whole document scrolls as well as the page body, 1,393 px into blank space (`document.documentElement.scrollHeight` 2,193 against a 800 px window; two scrollbars; `ux/10-results-overtime.png`).
- The rail label "Run monitor" wraps to two lines when it is the current screen and pushes Results and Settings down (`ux/112-cancelled.png`).
- Canvas at 1280×800: the palette's Kind and Order boxes are cut off and it has a horizontal scrollbar; the Problems panel keeps about 150 px for "No problems"; the canvas itself gets about 675×590 (`ux/05-learn-step1.png`). Collapse Problems when empty.
- Data screen at 1280: the Columns table scrolls sideways so the column names are hidden, "Fit this column" is cut, the Delimiter label overlaps its box, and the "time spent waiting" question has its answers pushed to the far edge with an empty box (`ux/62-data-fit.png`, `ux/63-data-usefor.png`).
- The side panel's Blocks table breaks words: "customer s", "Sourc e", "Selec t", "Problem s" (`ux/82-build-estimate.png`).
- The review's Accept and Reject buttons are unstyled browser buttons (`ux/140-external-edit.png`); a block added from outside lands off screen with no "show me".
- Settings: "Memory limit 8.434253824 GB"; "Bottleneck at busy 85% of the time (0 to 1)"; thresholds "in seconds" and "per second"; "Takes effect at the next start of the engine service" with no way offered to restart it; "Runs at once 1" on a 4-core machine with no word on why (`ux/90-settings.png`).
- Home with the service down says "The Build form needs the templates, and none are installed yet", which is wrong for that case (`ux/162-service-down-home.png`).
- Exported files are named by run id only (`20261217T021332-OZIXYW.pdf`), without the project's name.

### 16. Accessibility (Low to Medium, S to M)

Good base: `lang` set, landmarks, labelled controls (every field had a usable accessible name), visible 2 px focus ring, theme, text size, motion and colour-blind chart settings, "Show as table" under every chart, a non-drag way to connect blocks ("out goes to").

Problems:
- At 200% text on 1280×800 the canvas is about 200 px tall and its zoom controls and minimap cover the blocks; icons stay small (`ux/131-canvas-200.png`).
- The page title is "Ithax" on every screen, and a screen change is not announced by title.
- Disabled rail items give a sighted mouse user no reason (finding 14).
- Not tested: a screen reader, and keyboard-only block placement and connection. Spec 0 asks for agent walkthroughs; a keyboard-only one would be a cheap addition.

### 17. The PDF is a text dump (Low to Medium, M)

The exported PDF lists every key number as a line of text over two pages: no chart, no table, no picture of the model, no list of the inputs and assumptions that produced the numbers (`/tmp/claude-0/s/872385440431/scratchpad/files/20261217T021332-OZIXYW.pdf`). A business user's use of a PDF is to show someone else. Fix: one page with the headline, the findings, a compact comparison table, one chart, and a "what was modelled" box (run length, repeat runs, the changed inputs per option).

## Gaps against spec 0's success measures

| Measure | Spec 0's method | What exists | Gap |
| --- | --- | --- | --- |
| Functionality and flow | Agent walkthroughs in roles in every phase (C1); one or two people at v0.1.0 (C2); three outside testers in Phase 3 (C3) | The tester script; an installer timed in a container; the Phase 2 walkthrough guide | No human has been recorded using it: #412 has no comments, and `docs/research/usability.md` says "No tester has run the script". The script times only the scripted Learn path (press Next until Results), which cannot fail in an interesting way; it does not test building, data or reading a result. I found no role-based agent walkthrough record for Phase 2 (not searched exhaustively). |
| Correctness | `pytest -m benchmark` | 57 benchmarks at M20, all templates checked | Met for the engines. Not covered: whether the headline finding states the template's point (finding 1). A check "the headline of each template names its key measure" would close that. |
| Cognitive load | Agent walkthroughs in roles | "None recorded yet" | Nothing measured. This report is a first, informal reading: the load is high wherever the format shows through (findings 4, 5, 13) and low on the template and comparison paths. Proposed proxies below. |
| MCP parity | Parity test per feature; trial with a different assistant each phase | Ten templates built by an assistant (M10) | Parity is tested one way (the interface's actions exist in MCP). The reverse gap is growing: duals were MCP-only until #415, indexed plans and system dynamics and agent models are MCP-only now (#538, #546). And the user cannot discover the route from the app (finding 10). |
| Speed and responsiveness | `pytest -m perf` | Budgets met | Felt fast throughout: load about 1.1 s, a template opens in about 1.4 s, edits save in well under a second. No complaint. One point: every edit blocks the next until saved, which I did not feel at this speed. |
| Speed of runs | Timed template runs | 20 runs in 37.2 s | Templates run in 2 to 7 s; "How many machines?" 20 s; a 4-candidate search on a small model 33 s for two scenarios. Fine, but the user is never told how long a run will take (finding 8). |

Proposed cheap proxies for cognitive load, usable by an agent walkthrough now and by testers later (opinion):

1. Clicks and typed fields from Home to a first result of the user's own numbers (not a lesson).
2. Count of words on screen that are format or statistics terms without an explanation (a fixed word list, checked by a test over the interface's strings).
3. Count of error codes shown to a user who follows the happy path of "build source, server, sink" (today: 3 errors, 6 messages).
4. Whether the headline answers the task's question (yes or no per template).

## Recommended improvements and redesigns (beyond the Canvas)

### Onboarding

- Replace the three-paragraph Welcome with a choice that does something: "Show me (5 minutes)" starts the Coffee shop lesson; "I have a question about my own process" starts Build. Keep the estimate and licence lines as a footer.
- Rewrite the tester script to include one unscripted task ("the shop adds a second till; how long do people wait now?").

### Navigation

- The rail mixes a workflow (Canvas → Data → Experiment → Run monitor → Results) with places (Home, Settings). Opinion: rename and group it as steps of one project, "Model, Data, Experiment, Results", with the run monitor folded into Results as its "running" state (it is a progress bar and a run list). That removes one screen, the "See the results" click and the stale-results problem together.
- Put the project name and a project menu (rename, duplicate, export, open folder) in the top bar; put Run on every project screen, with the run count beside it.
- One Help entry on the rail: glossary, block reference, "Connect an assistant", licences.

### Results

- A fixed order: the answer (one sentence, always present), what to watch out for (caveats: not enough runs, cannot keep up), the comparison (one table, options as columns), charts, then details collapsed.
- A "key measure" per project, chosen by the template or by the user on first run ("What do you most want to know?"), which drives the headline, the first chart and the search's default objective.
- Actions on findings: "Run again with 50 repeat runs", "Try one more at weld" (opens "Try a change" on that block), "Use trial 3" (exists for searches; keep).
- Names, not ids, throughout (finding 13).

### Data

- A column role step after import: "service or process times", "arrival timestamps", "demand per day", "a table for a plan". Each role knows where it can be used.
- Keep the fit view as it is.

### Learn mode

- Three kinds of step, not one: read, do (the app waits until the learner has done it: select the till, run the model), and predict. Today only the last step is "do".
- Before and after in one result (finding 3).
- A lesson index with progress, and a "what next" at the end of each lesson (the next template that builds on it: Coffee shop → How many machines? → Three-machine line).
- "15 min" on the Coffee shop card is generous: it took under two minutes to click through. Either add the "do" steps or state the real time.

### Build mode

- The "your numbers" sheet of finding 2: one form per template, 3 to 6 inputs in plain words, bound to model settings, with data import inline. This is the single change I would rank first for the business audience. It also gives the assistant and the interface a shared, small surface ("inputs") that an MCP tool can list and set.
- The seventh question the spec already holds back, "compare options", is now cheap: "Try a change" does it.

### Assistant integration

- The "Connect an assistant" page (finding 10).
- When a model kind or feature is assistant-only, say so with the link, at the point of need (gallery, Plan view's indexed note).
- Opinion: show a short activity line when an outside client is connected ("An assistant is connected to this project"), since the review of outside changes is the product's most distinctive screen and users will not find it by accident.

### Consistency rules worth adopting once (they would have prevented several findings)

- One vocabulary per screen, also in its errors (Decisions, Goal, Limits; repeat runs; options).
- No file-format word, JSON pointer, error code or spec reference in primary text; codes under "Details".
- Nothing invalid is saved by a single click (Search, Add objective).
- Every disabled control shows its reason where a mouse user can see it.

## What works well (keep)

- **Speed and stability.** No crash or blank screen in the whole pass; loads and saves feel instant; templates run in seconds.
- **Autosave with a visible state**, named undo steps ("Undo: connect server_1.out to sink_1.in"), one undo history across Canvas, Data and Experiment.
- **"Try a change".** From a field to a named option, a baseline and a comparison in three inputs. The best flow in the product; Build mode and lessons should lean on it.
- **The comparison headline with its cause**: "Option two_ovens cuts the average wait at server_1 from 5.61 h to …, because server_1 is the bottleneck".
- **Warnings before a run**: W201 "the queue will grow without limit" with what to do, on the canvas before any run; and "Cannot keep up" after.
- **Plain statistics wording**: "likely range", "repeat runs", "told apart", "settling-in time", and the honest "No correct-selection guarantee".
- **The search results view**: the trials chart, the table, "Use trial n".
- **The Plan table view**: Decisions "what you can choose", Goal "what counts as best", Limits "what holds you back", with the sentence form of the goal under it (`ux/73-plan-ready.png`).
- **Data**: delimiter and encoding handling with useful advice, the fit comparison with the chart, the "includes waiting?" check, fitted or as-is.
- **Review of outside changes**: a notice naming the client, marks on the canvas, accept or reject per change (`ux/140-external-edit.png`).
- **Loss of the service** on the Canvas: "Lost contact with the engine service", then "Not saved: the service is not answering. Retrying." and no lost state (`ux/161-service-down-edit.png`).
- **The empty process canvas** guide, and the Run button that says why it is unavailable ("2 errors. Fix them to run.").
- **Accessibility groundwork**: theme, text size, motion, colour-blind charts, tables behind every chart, labelled controls, a solid dark theme (`ux/91-canvas-dark.png`).
- **The results footer and export labels** (model, run, fidelity, repeat runs, engine and version, the estimate line), with the different line for an optimization.
- **The gallery cards**: a one-paragraph problem statement, audience and time.
- **Lesson texts**: short, concrete, with the theory value to check against.

## Suggested order (opinion)

1. Findings 1, 4 and 5: the headline, the error wording and the starting state. Small to medium, and they change every session of every user.
2. Finding 3 and the Learn changes: makes the student path real.
3. Finding 2 with the "your numbers" sheet, then 9 and 6: makes the business path real. This is the largest piece and needs a spec 4 change and owner decisions.
4. Findings 8, 10, 11, 12, 13, then the smaller ones.
5. In parallel and cheap: get one real person through the app and write down what they did. Nothing above replaces that.
