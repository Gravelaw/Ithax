# A process sketch runs at most five replications, a prefix of the standard run

## Status

Accepted, 2026-12-04, M18 (#253). Judge decision (owner-delegated) on #364, option A with
amendments, under `2026-12-03-judge-delegation.md`
(<https://github.com/Gravelaw/Ithax/issues/364#issuecomment-7406818366>). The owner may
overrule it.

## Context

The guide's M18 row asks that "a `sketch` preview fidelity runs" (2026-11-09 B7 item 1), but
no spec said what a process sketch reduces. #364 offered A (fewer replications only), B
(fewer replications and a shorter run) and C (a run-request option instead of the file).

## Decision

Option A. A process `sketch` runs n = min(5, `replications`) replications; `length`,
`warmup`, the seed and `record_interval` are unchanged. B is rejected: it shortens the run
into the warm-up transient and biases the answer. C is deferred: it changes `/v1` and the MCP
tool, while `run.fidelity` and E173 already exist. The amendments:

1. **Prefix.** A sketch runs replications 0 to n − 1 with the same stream keys, so they equal
   the first n of the standard run; a test shows it.
2. **Label and fields.** "Sketch (preview): <n> replications of <length>, <c>% confidence",
   with the n run; `summary.json`'s `replications` is n, and `replications_requested` is
   added; `fidelity` is `sketch`; a preview finding is always given, even when n equals the
   standard count.
3. **Search.** The search stage runs min(5, `search.replications`) per candidate; the
   confirmation min(5, `replications`), numbered from the requested `search.replications`, a
   prefix of the standard confirmation. `budget` is unchanged (no speed-up claim for
   searches). KN never runs in a sketch: "No correct-selection guarantee" with the reason
   `sketch_preview` (`2026-12-04-selection-reason-sketch.md`). `separated` as usual.
4. **Scenarios.** Every scenario runs the same n replication numbers, and so does each
   scenario's search (M5-21).
5. **Scope.** Only the process adapter declares `sketch` (`Capabilities.fidelities`);
   `optimization` stays E173. No format change; `standard` files give identical results. The
   manifest records the fidelity.
6. **Specs** 1, 2 and 4 change in the same PR.

## Consequences

`src/ithax/runs/fidelity.py`; the manager and the local target run the sketched model;
`summary.json`'s label and `replications_requested`; the manifest's `fidelity`; the finding
rule `sketch_preview`; spec 1 ("Run folder and results", E173), spec 2 ("Fidelity for process
models", "Selection") and spec 4 ("Finding rules").

## Dependencies added

None.
