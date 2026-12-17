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
   child process with an address-space limit and a deadline, in its own process group,
   handing back checked plain data. Its death or a breached limit is one refused request
   with an existing issue code (E189, E185 or E190 by the caller), never the end of the
   service. Outside input is an uploaded file, a project folder from elsewhere with its
   run folders, and what a remote host sends back.
2. **`translate` and `collect` leave the service process.** They run in a child process
   under the run's limits, for every target. The service reads only `manifest.json`,
   `summary.json` and bounded tables.
3. **Scanned, not only kept.** The `.xlsx` reader counts every row and cell it is handed
   against the import's limits, and refuses a row far wider than the header before
   converting it.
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

- Spec 3 version 1.34: three new service rules; SIGHUP; the log's rotation; the import's
  scanned limits; the run table's read limits; five acceptance rows tagged M23h.
- Spec 1 version 1.46: "Division of labour" (where `translate` and `collect` run); "Run
  folder and results" (a run folder as outside input, footer first); a `data` column's
  decode; the E189 row; one acceptance row tagged M23h.
- The proposed numbers: 2 GiB of address space above the start and a 60 s deadline for a
  decode; 8 MiB for a model and its request, 1 MiB for other bodies; 2,000,000 rows and
  256 MiB uncompressed for a run table; 1,000 events in a listener's queue; 8 MiB for
  `service.log`. M23h's research note replaces each with a measured one, in the spec.
- PR #539 (Parquet import, #117) lands through the decode worker, or after it.
- Not in the specs, because they are code structure or process: the domain plug-in seam,
  the `SteppedAdapter` base, one JSON reader for duplicate keys, lazy imports at service
  start, the dependency audit job, the CI speed plan and the `ruff` target version. The
  build guide and `AGENTS.md` carry those.
- The version numbers above are re-sequenced when the pull request merges.

## Dependencies added

None.
