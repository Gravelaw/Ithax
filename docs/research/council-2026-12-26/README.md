# Adversarial council, 2026-12-26

The owner asked for an adversarial review of the design, the features, the journeys, the engineering, both
workflows, the running of the engines and the interface, and later for the feasibility of JAX. Six seats tried
to break `main` at 840411f, and a critic then tried to refute them. The seats were AI agents. This page is the
outcome. **Where it and a report differ, this page holds.**

Finding IDs (`ASIM-1`, `AJRN-1`) name rows in the reports. The scripts that reproduce them are in the project's
files, `council-2026-12-26/scripts/`, not here; `/tmp/council` paths in the reports no longer exist.

## Verdict

- **The engines hold.** An independent simulator agreed on 4,875 of 4,900 random process models, and of the
  25 others 21 were explained by the order of events at one instant or by the seat's own errors. About 2,000 plans
  agreed with SciPy, but for one where SciPy was wrong; its solver is also HiGHS, so this tests Ithax's handling. Kills, cancels, hostile files and web attacks did no damage.
- **What the screen says about the numbers does not hold.** Warnings that a run records are on no screen, a
  headline praises changes that gain nothing, and "one more is worth 33.33" can mean 0.
- **Eight of 18 journeys fail,** among them the bakery and the clinic, whose first answer is still false. Five
  pass, and five pass in part.
- **A fix is not done until the screen shows it.** #803 and #805 were closed while the line "In the interface:
  Results" was not met.

## What is fixed first

The critic ran every script behind a P0 or P1. None was false. It lowered ten severities and rejected several
proposed fixes, for example changing the format's defaults or withdrawing a stored mean.

| Order | Fault | Finding | Issue | Milestone |
|---|---|---|---|---|
| 1 | Results shows no warning that a run recorded | AJRN-1, AJRN-4 | #1017 | M23f |
| 2 | "Goal change per unit more" promises a gain that may not exist | AOPT-2 | #1018 | M23f |
| 3 | A chain keeps an older build's answer, and an older remote host is accepted | ARUN-8, critic | #1019 | M23f |
| 4 | A plan with blank lower bounds makes −20 cabinets | AJRN-2 | #1020 | M23f |
| 5 | A trade-off over whole numbers lists a beaten plan | AOPT-1 | #1021 | M23f |
| 6 | "Cannot keep up" after all work was done; no word on lost customers | ASIM-2, ASIM-4 | #1022 | M23f |
| 7 | The headline praises a change that gains nothing | ASIM-1 | #1023, #887 | M23f |
| 8 | A dose shorter than the step vanishes | ASIM-5 | #1024 | M23f |
| 9 | A click writes a stock's name into a finished value | AJRN-5 | #1025 | M23f |
| 10 | A trade-off never shows its decisions; a finished chain opens an error page | AOPT-3, AJRN-6 | #1026, #1027 | M21a |
| 11 | "Try a change" adds no oven under a shift | AJRN-4 | #1035 | M21c |
| 12 | Tiny text and no new fit on the Canvas; calculators lose typed numbers | AUX-1, AUX-4, AJRN-7 | #1030, #1031 | M21c |
| 13 | One project that cannot be written stops the start; a bad cell has no name | ARUN-1, 3 and 4, AJRN-8 | #1028, #1029 | Beta |
| 14 | Calculators answer outside their method without a word | AOPT-5 to 7 | #1032 | Later |

Findings that an open issue already covers went there as comments: #593, #596, #597, #601, #610, #615, #812,
#815, #819, #823, #824, #835, #837, #844, #850, #853 and #855. ASIM-8 (a documented choice), AJRN-11 (a new
calculator), ARUN-6, ARUN-7 and ARUN-12 (rare), AUX-6 and AUX-9 (polish) have no issue and are kept here.

**The order of the milestones changes in one place:** M21c comes before M21b, because a person who gets a wrong
first answer never reaches the editing of indexed models. #822 (paste cells) moves to M21c, and #844 to the beta.
What release 1.0 holds does not change.

## Workflow

1. **Simulation.** One verdict line for every comparison: items finished and lost, then time in the system, then a
   station's wait (#1023). Steadiness is judged from the run, with three outcomes: steady, still settling,
   overloaded (#1022, #819).
2. **Optimisation.** A point of a trade-off is a plan that can be opened (#1026) and that nothing beats (#1021).
   What one more unit is worth is a bound, and is worded as one (#1018).
3. **Running the engines.** The code that computed an answer is part of the answer's identity (#1019). A fault in
   one project stays in that project (#1028).
4. **Interface.** Doubt first, then the answer, the main picture and the numbers (#1017, #593).

## The interface: a larger step

The owner said that "design changes look limited". The design seat agrees: version 3 improved states, panes and
charts, and left the frame of the Model and Results screens as it was. Its strongest proposal gives the drawing
about 88% of the window, against 46% today, with the block types in a slim strip and the answer on the drawing. A mock
is `docs/design/preview/model-screen.html`. The owner chose it on 2026-12-26, for M21c (#1064;
`docs/decisions/2026-12-26-the-drawing-takes-the-window.md`); no user has tested it.

## JAX

Not now (`docs/decisions/2026-12-26-no-jax-for-now.md`; [jax](jax.md)). The agent engine is slow, and NumPy arrays
cure that as well as JAX does (#1033).

## Not checked

Windows, macOS, the desktop window, a real screen reader, a real remote host or network drive, a graphics card,
the assistant's route through MCP (#601), and any real person.
