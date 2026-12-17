# An input is bounded in what it costs, and outside files are decoded outside the service

## Status

Accepted, 2026-12-17. Owner decision: the owner accepted the recommendations of the code
review of 2026-12-17 (findings 1 to 4, 8, 10 and 13). The numbers marked "proposed" in
the specs are readings (reversible) until M23h measures them. The milestone and its gate
are in the build guide, row M23h.

## Context

Inputs are checked thoroughly for shape, and not for the time and memory they cost. The
review measured, at `main` d1e7332:

- a 4.9 KB `.xlsx` with one far cell holds an import request for minutes, because empty
  rows are walked without being counted;
- a 224 KB run table takes 4.2 GB in the service, because `GET .../tables/{name}` reads
  the Parquet file whole; a run folder can come from another person or a remote host;
- openpyxl, pyarrow and PySD's parser run inside the service process, and PR #539 showed
  that pyarrow can abort that process from C++, which no `except` catches;
- no request body but the data upload has a size limit, and `model.json` has none;
- two lock tables and each WebSocket listener's queue grow without limit;
- `service.log` is appended to for ever; SIGHUP ends the service without cleanup (#337).

## Decision

1. **A decode worker.** Every third-party decoder of outside input runs in a short-lived
   child process. The worker is `ithax.model.bounded_child.run_child` with its
   `ChildLimits`, the helper PR #539 built and measured for pyarrow
   (`docs/decisions/2026-12-15-parquet-in-a-child-process.md`); M23h generalises it to
   openpyxl, run tables and PySD and writes no second helper. It limits its data segment
   (`RLIMIT_DATA`, not `RLIMIT_AS`, which #539 measured and rejected), has a wall limit and
   a processor limit derived from it, runs in its own session, and hands back plain data
   in a protocol the parent checks: one JSON line, then fixed-width float64 values, both
   capped. Its death or a breached limit is one refused request
   with an existing issue code (E189, E185 or E190 by the caller), never the end of the
   service. Outside input is an uploaded file, a project folder from elsewhere with its
   run folders, and what a remote host sends back.
2. **`translate` and `collect` leave the service process.** They run in a child process
   under the run's limits, for every target. The service reads only `manifest.json`,
   `summary.json` and bounded tables.
3. **Scanned, not only kept.** The `.xlsx` reader counts every row and cell it is handed
   against the import's limits, the cells beyond the header among them.
4. **Run tables are read under a limit.** The footer is read first; a table over the row
   or size limit is refused (404, E185) before a row is decoded. Paging and a thinned time
   series come with M25a.
5. **Size limits.** Every request body and every `model.json` has one.
6. **Bounded queues and registries.** A listener's queue is capped and a slow listener is
   closed; a project's locks go when the project leaves the registry.
7. **Log rotation.** The launcher rotates `service.log` at a start when it is over its
   limit, keeping one earlier file.
8. **SIGHUP** stops the service as SIGTERM does (#337).
9. **A scaling check.** Loading at n and at 4n may not take more than about six times as
   long.

No new issue code is added: each refusal uses the code its caller already gives for a
file it cannot read. A refusal of a table that the route used to read whole is a change a
client can see; it is taken because that read could end the service.

## Consequences

- Spec 3 version 1.37: three new service rules; SIGHUP; the log's rotation; the import's
  scanned limits; the run table's read limits; six acceptance rows tagged M23h.
- Spec 1 version 1.47: "Division of labour" (where `translate` and `collect` run); "Run
  folder and results" (a run folder as outside input, footer first); a `data` column's
  decode; the E189 row; one acceptance row tagged M23h.
- The decode worker's numbers are #539's measured ones: a 4 GiB data segment with Arrow's
  system allocator and 2 threads; 300 s of wall time; processor time of (threads + 1) ×
  wall + 10 s; an answer line of at most 16 MiB and a whole answer of at most 16 MiB +
  8 × `MAX_CELLS`; a preview of at most 100,000 cells and 8 MiB of text. M23h measures
  openpyxl and PySD the same way and sets theirs.
- The proposed numbers: 8 MiB for a model, its request and an edit batch, 1 MiB for other
  bodies; 2,000,000 rows and
  256 MiB uncompressed for a run table; 1,000 events in a listener's queue; 8 MiB for
  `service.log`. M23h's research note replaces each with a measured one, in the spec.
- The order: PR #539 (Parquet import, #117) merged first, in M21 (`main` f8643aa), with
  pyarrow in its own bounded child, `run_child`, for a Parquet data file's import, fit and
  run read. M23h's decode worker is that helper, extended to openpyxl, a run's tables and
  PySD; its limits start from #539's measured ones. So the E189 clause for a stopped
  decoder holds for Parquet since M21 and for the rest from M23h.
- A refusal names the wall limit, and the memory limit only when the decoder reports it in
  Python; a native end is "cannot be read". A stop of the service ends a worker on Linux
  only today (`PR_SET_PDEATHSIG`); M23h makes the service end its workers on every
  platform (second review of PR #622; issue #638, tested on Linux with the parent-death
  signal turned off, and on macOS by the owner, since there is no macOS CI job).
- An `.xlsx` row is refused only for a cell beyond the header that holds a value, as now;
  empty cells there are counted as scanned (review of PR #622).
- Not in the specs, because they are code structure or process: the domain plug-in seam,
  the `SteppedAdapter` base, one JSON reader for duplicate keys, lazy imports at service
  start, the dependency audit job, the CI speed plan and the `ruff` target version. The
  build guide and `AGENTS.md` carry those.
- The version numbers above are re-sequenced when the pull request merges.

## Dependencies added

None.
