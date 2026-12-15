# How the run manager runs a chain

## Status

Accepted, 2026-12-15, M23 (#444, under #285). Applies owner decision #235 (spec 5 "Owner
decisions", Q5: "its members run as ordinary runs, each with its own folder and manifest")
and `2026-12-06-chain-files.md`. Everything below is a reading (reversible, guide rule 5):
spec 5 names `chain_inputs` and reuse but not the chain run's own record. This PR is the
run manager only; `/v1`, MCP and the acceptance row follow under #444.

## Context

Spec 5 "Combining engines": the manager runs the members in order, each an ordinary run;
the downstream `manifest.json` gains `chain_inputs` (upstream run id, model SHA-256, metric,
statistic, value); an upstream run is reused when its model and experiment are unchanged;
`/v1` shows one chain run that lists its member runs.

## Decision

1. **A chain run is a run folder.** It holds the chain file as `model.json` and an
   ordinary manifest with `engine` `{name: "chain", version: <Ithax>}`, `experiment_id`
   `null`, no seed, and a `chain` record: `members`, in `Chain.order`, each
   `{id, experiment_id, run_id, reused}`. `fraction` is the share of members done before
   the current one, and 1 at the end. So the service can later list it like any run and point at its members.
2. **Values go into a copy of the member's file.** Each fed parameter's `value` is the
   upstream mean in the upstream's one scenario: `"<value> <unit>"` for a `quantity`,
   where the unit is the link's `unit` or the summary's own (`s`, `1/s`), and the number
   for a `number`. The member's own checks then apply, so a value outside its `min` or
   `max` refuses the member (E151) as it would refuse a file written by hand.
3. **`chain_inputs`.** For each fed parameter:
   `{parameter, run_id, model_sha256, member, metric, statistic: "mean", value, unit}`.
   `model_sha256` is of the upstream run's `model.json`, the bytes that ran.
4. **Reuse.** A member with no link into it is reused when a `done` run of the same
   file bytes and experiment is in the runs folder (the newest). A fed member is run
   again: its file differs whenever its inputs do, and the summary it would reuse
   depends on a seed the file already fixes, so the saving is small; this may widen later.
5. **Failure and cancel.** A refused or failed member fails the chain with that member's
   issue, its message starting "Member '<id>' of the chain was refused: " or "... failed: ".
   A cancel reaches the running member; a member created after the cancel is cancelled
   while queued and never starts. Later members are not created.
6. **No value to pass.** The upstream summary is read from disk (a reused run's may be
   old or changed), so a link whose metric has no finite mean there, or a fed-from member
   whose results cannot be read, fails the chain with E422 at `/links/<i>` (or with no
   path), "gave no value to pass on": E422 already covers "a link's value is not one
   value". Nothing is written into the downstream file.

## Consequences

- Spec 1 "Run folder and results" lists `chain_inputs` and `chain`; spec 5 "Combining
  engines" describes the run manager.
- A chain file sent to a run target directly is still E102 until the service runs chains.

## Dependencies added

None.
