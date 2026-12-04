# KN in the search: what it compares, its first stage and its rounds

## Status

Accepted, 2026-12-04, M18 (#108, #344). Reading (reversible), within the judge's decision on
#300 (`2026-12-03-ranking-and-selection-rule.md`).

## Context

The judge's decision fixes KN's constants, the rule, the wording and the fields, and reads
n₀ = `search.replications`. It leaves open which settings KN compares, how its sequential
steps map onto runs of the engine, and how the selected setting's reported metrics are made.

## Decision

- **Compared settings.** Every search candidate whose search-stage mean objective is defined,
  the baseline included. No shortlist by search-stage mean, so the claim covers every setting
  the search tried (condition 5); an undefined mean only removes a setting that could not be
  ranked.
- **First stage.** n₀ = `search.replications` fresh replications of each compared setting,
  numbered from `search.replications` (#79), the same numbers for each (common random numbers).
- **Rounds.** Each later round runs n₀ more replications of every survivor, numbered on from
  the last, as one engine run per survivor (`engine/select-<n>-<round>`). KN's screening and
  stopping are then applied one replication at a time, in replication order, using only the
  observations up to r, so its decisions are those of KN as published; replications run past
  a survivor's elimination are not used (condition 4: no batch means, no variant). The cost
  is at most n₀ − 1 unused replications per survivor per round.
- **Reported metrics.** After KN selects, the baseline and the selected setting are confirmed
  as before (the experiment's `replications`, numbered from `search.replications`), and the
  selected setting is the best. If its confirmation leaves the objective undefined, the best
  falls back to today's ranking and the selection states no guarantee (`stopped_early`).
- **Cut short.** An undefined objective in a KN run stops KN; today's top-three confirmation
  then runs, with reason `stopped_early`. A cancel ends the search as before. KN is cut short
  once a survivor has had max(1000, 10 n₀) KN replications (`KN_REPLICATION_CAP`): KN's
  decisions are exact (#362), so a zone far too small for the noise gives an astronomically
  large max N_i + 1 instead of an error, and the cap turns that into the stated fallback. The
  orchestrator accepted the cap (2026-12-04) on one condition, which is built: at the cap the
  result says so plainly, with `reason` `replication_cap`, the candidates still in
  contention (`in_contention`), a statement that there is no guarantee and that the best
  shown is the confirmation's, not a KN selection, and the remedy, a larger indifference
  zone (`test_kn_at_its_cap_names_the_settings_left_and_claims_nothing`).
- **Unit in the wording.** δ is shown in SI units with the objective metric's unit from the
  `replications` table (`s` for a time).

## Consequences

`src/ithax/runs/ranking.py` and `search.py`; spec 2 "Simulation-based optimization",
"Selection". If the owner prefers a shortlist (cheaper, narrower claim), only "Compared
settings" changes.

## Dependencies added

None.
