# How format 0.17 reads a stepped experiment

## Status

Accepted, 2026-12-06, M23 (#437, under #285). Readings (reversible, guide rule 5) of spec 5
"Model file for the new domains", "Experiments". Format 0.17 and the codes E401 and E407
were assigned by the orchestrating session for the parallel milestones
(`2026-12-06-parallel-m21-m22-m23.md`).

## Context

Spec 5 version 0.3 says which experiment keys the stepped domains (`system_dynamics`,
`agent`) take and that the step checks are exact, "on the written decimals and the units'
sizes, never on floats". It leaves open:

1. which code a `time_step` of 0 s or less is;
2. how a key that a domain does not allow inside an experiment is reported;
3. how a time is read exactly when its written exponent puts it far beyond a float;
4. what a component of a stepped domain is before that domain has component types (#438,
   #439 add them).

## Decision

1. **A `time_step` not above 0 s is E170**, as a `record_interval` not above 0 s already is
   (spec 1 "Experiments"). The step checks wait for it.
2. **A key a domain does not allow inside an experiment is E100 at that key**, as a
   top-level key of another domain is. The message names the domain, and the hint says
   why: a process model is not stepped, a system dynamics model is deterministic, a search
   runs on process models only. The schema forbids these keys per domain.
3. **Exact times come from the written string**: its decimal number times the unit's exact
   size (`ithax.model.units.exact_magnitude`), so `"0.015625 d"` is 1350 s exactly. A time
   whose decimal exponent is beyond 330 is not read exactly (it would be hundreds of
   digits). Such a time is infinite as a float, which is E141, or 0 s as a float while the
   written time is not (`"1e-400 s"`), which is E170 at that key: the step checks compare
   written times, so a time they cannot read is refused, never skipped (review of PR #456).
4. **The default `record_interval`** is k × `time_step` for the smallest divisor k of n =
   `length` / `time_step` with k × `time_step` ≥ `length` / 200, as spec 5 says. It is
   found as n / d for the largest divisor d of n up to 200, so at most 200 candidates are
   tried, however long the run.
5. **Component types per domain.** The model layer's catalogue is keyed by domain
   (`COMPONENT_TYPES`, #234 item 3). Until #438 and #439 add the types of
   `system_dynamics` and `agent`, any component there is E120, whose hint says that the
   domain has no component types in this version. A stepped model's meaning pass runs the
   rows of `ithax.model.validation.passes.PASSES` marked applied: identifiers, parameters
   and their references, experiments and the metrics of objectives and constraints. Every
   other row is exempt with its reason and spec line (process blocks, distributions, an
   optimization program); each domain's own checks join the table with its types.

## Consequences

- Spec 1 version 1.29 and spec 5 version 0.4 record these, each with a dated line.
- `tests/model/test_stepped_experiments.py` covers each case, with engines named for the
  two domains, since no adapter handles them until #440 and #441. The issue-code fixtures
  for E401 and E407 join `tests/model/fixtures/issues/` with the first adapter, when
  `load_document` can find an engine for the domain.

## Dependencies added

None.
