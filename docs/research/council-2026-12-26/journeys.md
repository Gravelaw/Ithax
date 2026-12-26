# Journeys

## Verdict
Of the 18 journeys walked, 5 pass, 5 pass with a workaround or in part, and 8 fail. The numbers behind a run agreed with my own calculations (within 2% for the one stepped model I built); what the screen says about them is often wrong or missing.
Worst: **no warning that a run records is ever shown on Results**, so the M23f fix for wrong stock-and-flow answers never reaches a person.
The bakery and the clinic, the first council's two worst failures, still get a false first answer. An impossible or negative plan and a returned project fail as before.
The new canvases, the calculators and the "Below zero" finding are real progress: my unscripted problem was solved in 20 clicks with a true headline.

## Journey table
I simulated the users with a script at 1280 × 800. Clicks and fields are counted by the script, include some retries, and are rough. "First answer" is what Results or the calculator said first, checked independently.

| # | Journey | Clicks / fields | Wrong turns and stops | First answer true? | Could the person act? | Result | Since 25 Dec |
|---|---|---|---|---|---|---|---|
| 1 | Template, run, read | 4 / 0 | An extra stop at the Runs page | The headline is "No finding rule fired at the thresholds in Settings". The table is right: 4.46 min, theory 4.5 | No | **Fail** (#595) | Same |
| 2 | Build the café | 22 / 4 | 3 red errors before typing (#597) | True (3.64 ± 0.74 min over 8 h), but the headline is `sink_1.cycle_time.mean … still uncertain`. The template says 4.46 because it runs 200 h; nothing says so | Partly | Workaround | Clicks on a new block are smoother |
| 3 | File with one "n/a" | 8 / 1 | Both columns become "text", no reason | No answer; the cleaned file fits well | Only by cleaning it elsewhere | **Fail** (#610) | Asking for the unit is new and good |
| 5 | Plan, duals, gap | 3 / 0 | None | True: 2,200; one more wood 1, labour 4 | Yes | Pass | Better: chart and table |
| 6 | Agent model, SD model, chain | about 20 / 6 (agent) | A chain cannot be made in the app | Agents true: 183 left of 500, theory 184. Chain: an error page | Agents yes, chain no | Partly | Much better: both can be drawn |
| 10 | Own problem: "5,000 L tank, 300 in, 400 out a day: when is it empty?" | 20 / 7 | None | True: "falls below zero after 50.2 d" (50) | Yes | **Pass** | New |
| 12 | 7, 9 or 10 agents against today's 8 | 26 / 11 | Options refused: above the template's hidden maximum of 5 | No: "tills 12" for every option, after a search of about 3 min. The answer (2.05 min, 43 s, 17 s) stands in the small print | No | **Fail** (#824) | Same |
| 18 | One change beyond the lesson | 11 / 2 | None | True: 4.46 to 1 min (theory 1) | Yes, but there is nowhere to write the explanation | Workaround | Same |
| 19 | Second oven | 65 / 15 | "Try a change" on the oven, then on the shift; run length on another screen | **No**: neither option adds bread | On the third try: 100 against 200 loads | **Fail** | A warning now exists, on the Model screen only |
| 20 | Clinic, 2 or 3 doctors | 106 / 31, about 15 of them my own slips | Counted visits by hour elsewhere and typed 8 pieces; "8 h" refused | **No**: "Best found: tills = 1", wait 2.28 h | After unticking a search on another screen: 2.26 h, 12.2 min, 1.9 min, all true | **Fail** | Arrivals by hour can be typed |
| 21 | Send and return | 4 / 1 | "There is no folder …CCx.zip" | n/a | No | **Fail** (#825) | Same |
| 22 | Failures to a replacement age | 13 / 2 | A list of failed and running must be split by hand (#983) | The fit runs; no age or cost follows | No | **Fail** | Fit is new |
| 23 | 4 products, 3 machines | 53 / 33 | A pasted block lands in one cell (#822) | 8,325, true, once bounds of 0 are typed; before that unbounded or negative | Not when impossible: no limit is named (#826) | **Fail** | "The plan", no longer "The best plan" |
| 24 | SIR both ways | 31 / 11 (averages, second try) | AJRN-5 spoiled the first try | True: peak 161 on day 17.8 (exact 158.5, day 17.5); agents 172 on day 19.4 | Two projects; no common chart (#800 covers plans only) | Partly | Was impossible |
| 27 | Stock of one item | 10 / 6 | "Holding cost for one period" is not explained | True: 164.4 and 423.4, equal to my own iteration | Yes | Pass | New |
| 34 | Infusion | 3 / 0 | The first chart is the bag, not the body | True: 50 mg; no "mg" anywhere on Results and no range to mark | Partly | Partly | Drawing is new |
| 37 | Cold pass | 3 / 0 | None | Agrees with the cited example (18.8 against 18.74 MN); own inputs not tried | Yes | Pass | New |
| 53 | Did it change, is it in control? | 12 / 5 | None | True: p 0.0205, interval 0.007 to 0.068, limits 4.885 and 5.271 (SciPy, by hand) | Yes | Pass | New, and the best-worded answer in the app |

## Findings
Run each as `node /tmp/council/journeys/<ID>.cjs`; each starts and stops its own service. Each was run twice with the same outcome. Screenshots: `/tmp/council/journeys/shots/<ID>.png`.

| id | severity | what a user sees | expected and actual | reproduction | NEW/TRACKED | root cause | fix | size |
|---|---|---|---|---|---|---|---|---|
| AJRN-1 | **P0** | A stock-and-flow answer 114 times too large, headed "No finding rule fired". The Model screen adds "Nothing stands out". | A 10-day cycle must stay between −1 and 1; at the step Ithax itself gives, Results shows 114. The run's file holds W212, "The results depend on the step… so they are not the model's answer". No screen shows it, nor W206 or W210. | `AJRN-1.cjs` | TRACKED BUT WRONG #805 (closed; it says "In the interface: Results") | Nothing in `ui/src/results/` or `ui/src/monitor/` reads `summary.warnings`; `ui/src/results/report.ts` neither | Show every run warning at the top of Results, on the Model screen's "Last answer" and in the PDF. W212 replaces the headline. **M21a's screens: tell that thread now** | S |
| AJRN-2 | **P0** | "The best plan reaches a goal of 7,200 (status: optimal)", with cabinets −20. | Amounts cannot be negative: 6,900. "No problems" on the Model screen, and no word on Results. | `AJRN-2.cjs` | TRACKED BUT WRONG #597: open, asked to be first, sits in M21c behind M21a and M21b; the headline no longer names the values | A blank lower bound means unlimited; `ui/src/canvas/notations/plan/Table.tsx` shows only a blank | New decisions start at 0; a blank says "no lower limit"; a finding names any negative decision with none set. Ship as a fix, not with M21c | S |
| AJRN-3 | P1 | Home, Build, "How many staff do I need?" tells a clinic that one doctor is best, with a wait of 2.28 h, and that two or three "break a constraint". | One doctor is overloaded in opening hours. Mean waits are 133, 11.7 and 1.8 min for 1, 2 and 3. The template's limit (busy at least 35%) counts the closed night, and the page never says which limit it was. | `AJRN-3.cjs`, `clinic_check.py` | TRACKED BUT WRONG #824: it covers replaced options, not a limit that rejects the right answer | `templates/how_many_machines/model.json:66`; `src/ithax/findings/rules.py:575` | Name the limit, its value and what the option reached. Turn the search off when the user adds options (#824). Drop the template's limit when arrivals follow the clock | S |
| AJRN-4 | P1 | "Two ovens" gives exactly as much bread as one. The headline praises it for cutting the "scheduled share". | 200 loads against 100 in 5 days. Since #803 neither "Try a change" on the oven nor on its shift adds an oven; both numbers must change together, which one change cannot do. | `AJRN-4.cjs`, `bakery_check.py` | NEW: #803 put the warning on the Model screen only | W206 is not shown on Results (AJRN-1). "Try a change" sets one setting: `ui/src/canvas/tryChange.ts` | "Try a change" on such a capacity raises both. Results says "this option adds no oven" | S |
| AJRN-5 | P1 | In a stock-and-flow model, type a start of 990, press Enter, click the next stock: the first now reads "990 stock_2", and the second is not selected. | The click selects. An empty Rate takes the name as a valid value, with no error. Every beginner's second step does this; nothing on screen explains it. | `AJRN-5.cjs` | NEW (a design choice in `docs/design/canvas-interactions.md:217`, whose effect was not foreseen) | `ui/src/canvas/graph/GraphCanvas.tsx:1115`, `ui/src/canvas/SettingFields.tsx:1286` | Insert only while an expression is unfinished (after an operator or an open parenthesis), never after Enter; otherwise select | S |
| AJRN-6 | P1 | A chain finishes; "See the results" opens "E185 The summary.json of the run … cannot be read". | The chain's results. The Results rail item shows the last member's numbers without naming it. No chain can be made in the app. | `AJRN-6.cjs` | NEW (#588 covers the drawing) | A chain run has no `summary.json`; `ui/src/monitor/RunMonitor.tsx:388` links to it all the same | Results of a chain lists its members, what passed between them, and a link to each. **M21a's screens** | M |
| AJRN-7 | P1 | Typed calculator inputs vanish after a look at Home. An answer has no save, copy, export or "use in a model". | My 7 failure times came back as the worked example's. Typing only failures also kept the example's ten running units, so 10 "removed" units entered the fit. | `AJRN-7.cjs` | NEW ("nothing is stored" is decision `2026-12-25-calculators-have-a-screen`; the loss is not weighed there) | `ui/src/calculators/CalculatorsScreen.tsx:41` keeps the work in the screen | Keep drafts while the app is open. Open empty, with the example behind its button. Add "Copy" and "Export PDF" with inputs and source. Later: "Use in a model" for a fit and a reorder point | M |
| AJRN-8 | P1 | One "n/a" turns a column of minutes into "text"; a timestamp is "text" too. No reason given. | Journey 3 wants the bad cell named, journey 20 arrivals by hour. | `AJRN-8.cjs` | TRACKED BUT WRONG #610: placed in M29, after the beta whose gate is journeys 3 and 20 | `docs/release/journey-map.md` ("The beta's set") against #610's milestone | Move the bad-cell message and "count per hour of day" before the beta | M |
| AJRN-9 | P2 | Type "1.5 min" in a time field and get "1.5 min s cannot be read", with the advice to write "1.5 min". | The unit is taken from the text. "Try a change" does accept "1.5 min", so the app teaches this. | `AJRN-9.cjs` | NEW | `ui/src/canvas/SettingFields.tsx:490` adds the unit to any text | Read a unit typed in the field and set the menu | S |
| AJRN-10 | P2 | No "Try a change" on a stock, a flow or a plan. | Process and agent models have it. Here a what-if needs a parameter, `$name` in a formula, another screen and a scenario; a plan has none. | `AJRN-10.cjs` | NEW for stocks and flows; plans are #835 | The expression field, `SettingFields.tsx:1252` on, has no such control | Offer it where the expression is one number | S |
| AJRN-11 | P2 | A maintenance engineer gets a fitted life and stops there. | Journey 22, staged for M24 (closed), asks for a replacement age and cost per hour. None of the 25 calculators gives one, and no open issue asks for it; #766 is about a test row. | `AJRN-11.cjs` | NEW | Never built | One calculator: age replacement from the fit and two costs | S |

Smaller, seen on the way: "Points that signal: 9" means point 9, not nine points. Inflow and outflow pipes meet at one place under a stock, so the drawing looks as if rain bypasses the tank (`shots/10a.png`). The schedule block's four squares cover its name (`shots/19d.png`). A stock-and-flow Study page offers objectives, though it says that such a model cannot search.

## Attacks that failed
- **Every number I recomputed held:** queue waits (0.5 and 0.75 load, Erlang C for 7 to 12 agents), loads per shift, waits under hourly arrivals (own simulator), three plans (SciPy), stock policy, group comparison and control limits. The SIR peak is 1.6% high at the default step.
- **Lost edits.** I suspected edits were undone between blocks; my own script had pressed Undo. Steady typing in blocks, plan tables and agents was kept.
- **Fill from a file** clears the lists it does not fill, so example numbers do not mix with a file's.

## Workflow and design changes
1. **One place for doubt on Results** (AJRN-1, AJRN-4): warnings first, then the answer. A test should fail when a warning code in a run's summary is not on the page.
2. **An option must do something** (AJRN-3, AJRN-4): when every main measure equals today's, the headline says "This option changes nothing" and why.
3. **Calculators are work, not a pop-up** (AJRN-7): keep, name and export them.
4. **A beta gate that tests the first answer.** Journeys 19, 20 and 23 pass only when it is true.
5. **Speak the user's nouns** (#612): "tills" for doctors, `server_1` for an oven, "Auxiliary", "interarrival", "replications" and "scheduled share" all stood between a user and the answer.

### Order of milestones
- **Now, as a fix beside M21a:** AJRN-1, AJRN-2, AJRN-5.
- **Into M21a, while it is building:** AJRN-1's display, AJRN-6, the per-domain layout already noted on #593, and #800 widened to two runs of any model.
- **M21c before M21b,** except #822 (paste), which belongs with M21c: #595, #597, #823, #824, #825 and #826 decide 1, 12, 19, 20, 21 and 23. The rest of M21b serves people who already succeed.
- **Before the beta:** the two parts of #610 above, and the part of #612 where a typed name makes the id (both now M29).
- **Later:** more calculators (#982, #1008) wait until answers can be kept. New domains (M38 to M50) wait until the beta's journeys pass.

## Not checked
- Keyboard-only walks, Windows and the desktop window, dark theme.
- Excel and Parquet imports; exported PDFs were not opened.
- Journeys outside the list, and any real person. Three outside testers (#126) would tell more than another simulated walk.
- The advice to lengthen the warm-up, which the simulation seat reports (ASIM-3, ASIM-6), is W210: it is in the run's file and, by AJRN-1, not on Results.
