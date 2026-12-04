# Ranking and selection after a search: KN when an indifference zone is given

## Status

Accepted, 2026-12-03, M17. Judge decision (owner-delegated, 2026-12-03) on #300, option A
reduced, under `2026-12-03-judge-delegation.md`. M18 builds it (#108).

## Context

Owner decision D1 (2026-11-13) adds ranking and selection after a search, with
fresh-random-number confirmation, the method chosen by a transparent rule. The M17 note
`docs/research/spec-2-ranking-and-selection.md` (#295) proposed a six-row rule with a new
`search` setting δ. The judge checked the statistics against Kim and Nelson (2001, ACM
TOMACS 11(3)) and Batur and Kim's F_B, and corrected the proposal: KN is valid with or
without common random numbers (Remark 2), and under CRN its constant solves
g(η) = α/(k − 1); the claim is Theorem 1 only; adding OCBA would change every existing
search's confirmed numbers, and its allocation assumes independence; Ithax always samples on
CRN (spec 1's stream key), so the "no CRN" rows were unreachable; KN's cap of 500 is a cost
limit, not a validity limit.

## Decision

Add the optional `search.indifference_zone` (format 0.4). The rule:

| δ | Constraints | k | Method and result |
|---|---|---|---|
| none | any | any | today's top-three confirmation, unchanged; "no correct-selection guarantee" |
| given | none | 2 to 500 | KN on CRN with fresh replication numbers; the Theorem 1 guarantee |
| given | present | any | today's confirmation; no guarantee, reason: constraints |
| given | none | over 500 | today's confirmation; no guarantee, reason: too many candidates |

Rinott, NSGS and OCBA are not built: Rinott's and NSGS's rows need independent sampling,
which Ithax never does; OCBA would change existing searches and assumes independence.

The judge's conditions:

1. **Format.** `indifference_zone` is optional and above 0, in the same forms as a
   constraint's `value`, converted at load. A bad value is E170. The key in a file whose
   `format_version` is below 0.4 is E100 with a hint. Spec 1 "Experiments" and "Versioning"
   and spec 2 change in the same PR. `tests/compat` shows that files at 0.0 to 0.3 load and
   give identical results.
2. **Existing behaviour.** A search without δ is unchanged: the seeded assertions and
   `benchmarks/machine_count` pass without edits.
3. **KN as published, with c = 1:** η = ½[(2α/(k − 1))^(−2/(n₀ − 1)) − 1] and
   h² = 2η(n₀ − 1); S²_il is the variance of the paired differences over the first stage;
   N_il = ⌊h²S²_il/δ²⌋; W_il(r) = max{0, (δ/2r)(h²S²_il/δ² − r)}; α = 1 − `confidence`, with
   no independent-case constant; replications are numbered from `search.replications` onward,
   identical across survivors, and recorded in `evaluations`. Reading: n₀ = `search.replications`.
4. **Batching.** If replications run in batches, a fixed-size batch mean is the observation
   (Kim and Nelson allow it), or a published justification is cited. No invented variant.
5. **Scope of the claim.** The result names the set it compared. A shortlist picked by
   search-stage means carries a guarantee only over that shortlist, never over settings not
   tried. The "best of N tried" label (#85) stays.
6. **Wording.** With the guarantee: "Compared N settings. If one of them is truly better than
   every other by at least δ <unit>, this method picks it at least <confidence>% of the time.
   This assumes replication results are roughly normal." Without: "No correct-selection
   guarantee", with the reason (no indifference zone; constraints; more than 500 candidates;
   stopped early). Never "within δ of the best" or "optimal".
7. **Fallback.** KN cut short (time limit, cancel, replication cap, an undefined objective)
   gives the no-guarantee wording.
8. **Fields.** `summary.json`'s `search` only gains fields, for example
   `selection: {procedure, guarantee, indifference_zone, confidence, compared, reason}`;
   `separated` and every existing field stay.
9. **Tests before code:** a published KN worked example or tabulated constant, cited by page,
   for η, h² and one elimination trace; a gating benchmark with known normal systems in the
   slippage configuration, on CRN and independent, with empirical PCS ≥ 1 − α within Monte
   Carlo tolerance; a hand-checked N_il and W_il case.
10. **No new dependency.** KN is a closed-form rule applied to engine output.

## Consequences

- M18 (#108) builds it, with specs 1 and 2 changed in the same PR.
- `docs/research/spec-2-ranking-and-selection.md` and `docs/research/spec-2-noise-aware-search.md`
  carry the corrections and point here.
- Constrained searches: `2026-12-03-constrained-search-selection.md`.

## Dependencies added

None.
