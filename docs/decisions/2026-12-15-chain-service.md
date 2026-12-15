# How the service starts and shows a chain run

## Status

Accepted, 2026-12-15, M23 (#444, under #285). Follows `2026-12-15-chain-runs.md` (the run
manager, #519). Every item is a reading (reversible, guide rule 5): spec 5 says "`/v1`
shows one chain run that lists its member runs" and spec 3 had no chain.

## Context

The run manager (`ithax.runs.chain`) runs a chain's members as ordinary runs, but the
service refused a chain with E102 and had no way to show one. The orchestrator's review of
#519 asked that the service stop a chain as it stops a run, and that the restart check
still run before any chain starts.

## Decision

1. **Starting.** `POST /v1/projects/{pid}/runs` on a project whose model is a chain file
   starts one `ChainRun`. The request names neither `experiment_id` nor `target`: each
   member runs its own experiment on its own `run.target`. Naming either is 400 with E184
   at that key, and nothing is created. A chain that does not load is 422 with its issues,
   as a model is. The chain run takes one place in the run queue; its members run one by
   one inside that place. Each member is made, and a reuse checked, in the project's
   `settled` hold with the project's data read then, as a run's start is, so a data import
   between members reaches the later one (review of #525). Only the reading is in the
   hold: a remote member's host check runs after it (`LocalTarget.prepare`, then `start`),
   as a run's does (#493), and each remote member's host is checked afresh when it is
   made, not by the submit's answer (review of #525). A member made whose record in the project then fails is
   cancelled and forgotten, and the chain ends E190.
2. **Listing.** The chain run is added to the project's runs when accepted. Each member
   run is added when the chain creates it, so the list reads chain, then members in
   order. A member is an ordinary run: `GET /v1/runs/{rid}` shows it, and its states reach
   the project's `run` events. It has no progress feed of its own, so its `message` is
   `""`; the chain run's feed shows the chain's progress as each member starts, its
   `fraction` the share of members done and its `message` "Running member '<id>' (k of n)"
   or "Reusing ...". A member cannot be cancelled on its own id: that is 409 with E188
   naming its chain run, which cancelling cancels the member (review of #525).
3. **Showing.** A run as the run endpoints show it gains `chain`: the chain run's
   `{members}` from its manifest, each `{id, experiment_id, run_id, reused}`, and `null`
   for any other run or a record changed outside the product. MCP's `get_run_status`
   returns that body unchanged, so `/v1` and MCP agree (a parity test).
4. **Stopping.** `ChainRun.interrupt`, which the service's `stop` calls as it calls
   `LocalRun.interrupt`, ends a running chain `failed` with E191 and interrupts its
   running member, which also ends with E191. A queued chain ends with E191 at once, and
   runs no member.
5. **Restart check.** The service runs `recover_interrupted` for a project before it
   starts any run of it (`RunService._project`, called by `submit`), so this holds for a
   chain too. A chain run holds its `worker.lock` (#519), so a live chain is never marked
   E191.

## Consequences

- Spec 3 "Endpoints" notes, spec 4 "MCP tools" and spec 5 "Combining engines" say so. The
  acceptance row "A chained model, system model feeding process model, runs from one
  file" runs end to end through `/v1` and MCP.
- A chain file given to a run target directly is still E102 at `/domain`: only a chain run
  runs one.

## Dependencies added

None.
