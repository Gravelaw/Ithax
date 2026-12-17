# The run count of a search is its plan

## Status

Accepted, 2026-12-17. A reversible reading, settled by the orchestrating session after four
review rounds on the same question (reviews r635a to r635d of PR #635, #111); listed under
"Readings" in the PR. Not an owner decision: the owner can reverse it.

## Context

The Experiment screen shows, before a run, how many runs an experiment asks for (owner
decision B6). A plain experiment's count is exact: scenarios × repeat runs. A search is
adaptive (`ithax.runs.search`), and four reviews in a row found the screen's figure for it
off what the service runs:

- KN, when the candidates are within its indifference zone, runs to its cap of 1,000 repeat
  runs a setting: about 1,060 shown, 50,620 run.
- The confirmation adds groups of three until one holds: a late confirmation ran 3.2 × the
  figure.
- Optuna stops after 10 × `budget` asks when the settings it proposes repeat: 0.13 × the
  figure.
- KN compares only candidates whose objective is defined, and confirms the baseline alone
  when it chooses it.

"At least" was wrong both ways, and "about" with a factor-of-two tolerance hid a real drift
(a confirmation group of 2 passed every test). An adaptive search cannot be forecast.

## Decision

- **The screen shows the plan, not a forecast.** For a search the count reads "Planned: N
  runs", and one sentence names each stage that can change it, from a fixed list:
  - "KN can run more, up to 1,000 repeat runs a setting" (10 × the search's repeat runs past
    100 of them);
  - "KN confirms only the baseline when it chooses it";
  - "the confirmation can add groups of 3";
  - "Optuna can stop sooner when settings repeat" (a search that does not run every
    combination);
  - "settings with no value for the objective, or that break a constraint, are not run
    again".

  The list adds "KN confirms only the baseline when it chooses it" to the orchestrating
  session's four, and names a broken constraint beside an undefined objective: without them
  two of the reviewers' cases (KN choosing the baseline, the top three confirming fewer
  feasible candidates) would differ from the plan with no caveat that says why.
- A front keeps "Up to N runs": its plan is a ceiling no run passes. It names no caveat.
- The time estimate of a search says "for the planned runs".
- **One source of truth for the plan.** `ithax.runs.search.planned_replications(model,
  experiment_id)` gives one scenario's plan by stage (`PlannedRuns`: the search stage, KN's
  first stage, the first confirmation). The search's progress bar weighs its evaluations
  against it, and `ui/src/experiment/runCount.ts` computes the same plan. Each scenario
  listed is searched on its own, so the plan is per scenario × the scenarios; a sketch's plan
  is taken on the model as the sketch runs it.
- **A check that fails at the next drift.** `tests/runs/test_search_run_counts.py` runs the
  real search over the reviewers' 16 cases and writes the plan and the runs, by stage, to
  `tests/fixtures/run_counts.json`, failing when the file is stale. The interface's test
  reads the file: its plan must equal the service's exactly in every case; a front's runs must
  be no more than its plan in each stage; and for every other search, each stage whose runs
  are more (or fewer) than planned must be named by a caveat that can add (or remove) runs
  there.

### Review r635e (2026-12-17)

- Each caveat is shown only where it can apply to the search: the KN caveats when KN is
  planned; "KN can run if the search finds 500 settings or fewer" when KN's rule is met but
  the budget plans more than 500 candidates and Optuna can stop short (KN then runs though
  the plan leaves it out); further groups only with more candidates than the first
  confirmation holds; "or that break a constraint" only with constraints. The interface's
  test checks each shown caveat against its case.
- A deterministic domain (`system_dynamics`) runs one replication, so its count is
  scenarios × 1, not spec 1's default of 30.
- The fixture adds a system dynamics model, KN after Optuna stops short, KN with
  constraints, in a sketch and with one candidate, few feasible candidates, and budgets of
  500 and 501.


### Review r635f (2026-12-17)

The interface had re-derived when a stage can depart from the plan, and drifted from the
service: a search of 501 combinations, one with an undefined objective, left KN 500 settings
to compare and ran it, with no caveat that adds selection runs. So the service decides:
`planned_replications` returns, with the plan, the departures that can apply, as keys of
`ithax.runs.search.DEPARTURES` (`kn_more`, `baseline_only`, `kn_if_short`, `groups_more`,
`optuna_short`, `undefined_fewer`, `constraint_fewer`), from the predicates the search uses
(`_kn_rule`, shared with the plan, and `ranking.selection_reason`). The fixture records them
for each case; the interface maps each key to its sentence, computes the same keys from the
model, and its test requires them to equal the service's in every case. "KN can run if the
search compares 500 settings or fewer" applies whenever KN's rule is met with more than 500
candidates, every combination run or not, and an undefined objective and a broken constraint
are two departures. Every constant the interface mirrors (the deterministic domains, the
departures, the confirmation group, KN's limits, the front's, the sketch's) is held equal by a
test.

### Review r635g (2026-12-17)

- With one candidate, the baseline, which is always run and confirmed, Optuna stopping
  short, an undefined objective and a broken constraint change nothing: those three
  departures need more than one candidate, on both sides.
- The fixture records, for each case, the departures the run took, read from the search's
  own result (KN's later rounds, KN confirming the baseline alone, KN run though planned
  out, further groups, Optuna stopping short, candidates left out as undefined or
  infeasible). Each stage whose runs differ from the plan must be explained by a departure
  taken, of the right direction, and every departure taken must be among those planned; the
  catch-all of an undefined objective no longer covers every fewer.
- KN run though planned out confirms the baseline and its choice, not the best three: that
  departure can also make the confirmation fewer.
- The sync test reads every entry of a mirrored array, failing on one it cannot parse, and
  holds the defaults (replications, budget, search replications) equal too.
## Consequences

- The figure on the screen is exact about what it says (the plan), and the sentence under it
  says honestly that the run can differ, and where.
- A change to the search's rules (a confirmation group, KN's first stage, the front's limit)
  changes `planned_replications`, the fixture and the interface together, or fails.
- The progress bar's total now includes KN's first stage and a front's confirmation, and a
  single candidate's confirmation of the baseline alone; it still grows when a run takes more
  than planned (`_Progress`).

## Dependencies added

None.
