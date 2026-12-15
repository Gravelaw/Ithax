# A template for each of spec 5's adapters

## Status

Accepted, 2026-12-15, M23 (#442, under #285). Readings (reversible, guide rule 5): spec 5's
acceptance row "Each adapter passes its benchmarks and ships with a template" asks for a
template per new adapter, and spec 4 "Template package" was written for `process` and
`optimization` models.

## Context

Spec 4 accepts a template only when a run reproduces each `expected.json` row by
`three_se`, `exact` (four significant figures) or `sig_figs_4`, with at least one `theory`
or `benchmark` row. The loader also asked every simulation template for a warm-up, where
spec 4 asks it of a `process` model. Spec 5's SIR system dynamics run, with Euler steps of
1/64 d, gives a final size of 797.37 against the formula's 797.15, so `exact` would fail on
the step's error; spec 5's own benchmarks judge it within a tolerance instead.

## Decision

1. **System dynamics: `drug_infusion`.** A one-compartment model: a bag drains into the
   body at a constant rate and the body clears the drug at 0.2 of the amount an hour. Its
   rows are `exact` `theory`: the bag's linear emptying (Euler's method moves R dt each
   step, so 520 mg exactly), and the amount in the body at 48 h, (R/k)(1 - e^(-kt)) =
   49.9966 mg, which the run gives to four significant figures. The exercise doubles the
   drip: 99.9932 mg and 40 mg. A model whose answer Euler's method meets exactly, or within
   four figures, keeps spec 4's pass rules unchanged.
2. **Agents: `epidemic_agents`.** Spec 5's `sir_agents` benchmark (1,000 people, R0 = 2)
   cut to 150 d and 30 replications at the benchmark's 0.1 d step, since a 0.25 d step
   biased the final size (187.9 against 199.8). Its rows are `three_se` `theory`: the final
   size S(inf) = S0 exp(-R0 (N - S(inf))/N), 199.796 never infected, and in the exercise
   (contacts cut by a quarter, R0 = 1.5) 406.366. The row is `theory`, citing the formula
   and naming the benchmark: a `benchmark` row names a top-level `benchmarks/<case>`, and
   spec 5's are under `benchmarks/spec_5/`.
3. **No warm-up for a stepped model.** The loader asks a warm-up of a `process` model only,
   as spec 4 says: a stepped model follows its course from a known start. Its experiment
   still sets a `seed` and lists no scenarios.
4. Each run reports no finding at spec 4's thresholds (the finding rules read process and
   optimization results).

## Consequences

- Spec 4 "Template library" lists both; "Template package" says the experiment and the
  metrics of a stepped model's template.
- The agent template's runs take about half a minute each in `pytest -m template`.

## Dependencies added

None.
