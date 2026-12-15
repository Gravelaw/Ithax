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
   the current one, and 1 at the end. Like a run, it holds its folder's `worker.lock`
   from creation until it is final, so the restart check (E191) leaves a live chain alone
   and fails one whose process is gone (review of #519). So the service can later list it
   like any run and point at its members.
2. **Values go into a copy of the member's file.** Each fed parameter's `value` is the
   upstream mean in the upstream's one scenario: `"<value> <unit>"` for a `quantity`,
   where the unit is the link's `unit` or the summary's own (`s`, `1/s`), and the number
   for a `number`. The member's own checks then apply, so a value outside its `min` or
   `max` refuses the member (E151) as it would refuse a file written by hand.
3. **`chain_inputs`.** For each fed parameter:
   `{parameter, run_id, model_sha256, member, metric, statistic: "mean", value, unit}`.
   `model_sha256` is of the upstream run's `model.json`, the bytes that ran.
4. **Reuse.** A member with no link into it is reused when a `done` run in the runs
   folder (the newest) has the same file bytes and the same result record: the manifest
   keys that, with the file, decide a run's results (`manifest.RESULT_KEYS`: the
   experiment, the engine and generator versions, Ithax's version, the format, every
   `data` file's entry with its digest, the fidelity and a search's optimizer). The
   target computes the record a new run would have without creating it
   (`LocalTarget.result_record`), from the same helper its runs' manifests are written
   from, so the two cannot drift (review of #519: a re-imported data file reused a stale
   run). A member the target would refuse is never reused. A fed member is run
   again: its file differs whenever its inputs do, and the summary it would reuse
   depends on a seed the file already fixes, so the saving is small; this may widen later.
5. **Failure and cancel.** A refused or failed member fails the chain with that member's
   issue, its message starting "Member '<id>' of the chain was refused: " or "... failed: ",
   its path moved under `/models/<i>/model` as loading reports a member's issues
   (`ithax.model.loading.chain.in_member`). An experiment the target refuses is E422 at
   `/models/<i>/experiment`; a failed member whose error cannot be read is E190. A cancel
   reaches the running member; a member created after the cancel is cancelled while
   queued and never starts; a cancel as the last member ends, or while it is reused,
   leaves the chain `cancelled`. Later members are not created.
6. **No value to pass.** The upstream summary is read from disk (a reused run's may be
   old or changed), so a link whose metric has no finite mean there, or a fed-from member
   whose results cannot be read, fails the chain with E422 at `/links/<i>` (or with no
   path), "gave no value to pass on": E422 already covers "a link's value is not one
   value". Nothing is written into the downstream file.
7. **The chain's own errors.** Anything else that raises while the chain runs (a full
   disk while a member is created or the manifest written) ends the chain `failed` with
   E190 and the traceback in the chain folder's `log.txt`, and a member it created but
   did not start is cancelled, as `LocalRun.execute` does for a run (AKS-112). Every
   `error` the chain records is a whole issue object.

## Consequences

- Spec 1 "Run folder and results" lists `chain_inputs` and `chain`; spec 5 "Combining
  engines" describes the run manager.
- A chain file sent to a run target directly is still E102 until the service runs chains.

## Dependencies added

None.
