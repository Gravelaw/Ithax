# A run records the digest of the code that made it

## Status

Accepted, 2026-12-26, M23f. Reading (reversible), from the adversarial council of 2026-12-26 (ARUN-8, ARUN-9; #1019).

## Context

Every build between two releases calls itself `0.2.0.dev0`. A chain reuses a finished part when its versions agree, so
after an update it kept an answer that the older build had wrong: a mean of 1.340 min where the new code gives 1.313. A
remote host with an older build passed the same check.

## Decision

- **The digest of the `.py` files of `ithax` and of `ithax_scip_driver`,** which ships beside it, goes into each
  manifest, into what decides on reuse and into the remote host's `check` line (`ithax.code_digest`). It needs no build
  step and no Git, works in an editable install, and takes about 20 ms.
- **Any change counts,** also one that cannot change a number, such as one in the service. Telling the two apart would need
  a list that someone must keep right; a part run once too often costs time, a stale one costs a wrong answer.
- **Runs without the digest are not reused,** and a host that sends none is said to have an older build.
- **A part whose `summary.json` cannot be read is run again,** where the chain failed with E422 at each attempt.

## Consequences

The first run of each chain after an update runs all its parts. A remote host has to be updated together with the
machine that uses it. Results already shown are not marked as made by an older build.

## Dependencies added

None.
