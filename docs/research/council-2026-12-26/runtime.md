# Runtime

## Verdict
The run engine itself is strong: kills, cancels, reconnects, hostile files and web attacks did not break it.
What breaks is what surrounds a run: an older build's answers, a folder that cannot be written, and files that fail to read once.
One P0: after an update, a chain reuses a member the older build computed, so a corrected wrong answer stays, with no word.
Two faults stop the whole app: one project that cannot be written stops the start, and one that hangs stops every request within 42 looks at the list.

## Findings
Run each script as `/home/user/Ithax/.venv/bin/python /tmp/council/runtime/<script>`; each was run at least twice with the same outcome. Paths are under `src/ithax/`.

| id | sev | What a user sees | Expected and actual | Command | Status | Root cause | Fix | Size |
|---|---|---|---|---|---|---|---|---|
| ARUN-8 | **P0** | After updating Ithax, running a chain again gives the older build's wrong number. The changelog says "Run such models again" (#805), but for a chain that changes nothing. | A new project on today's build gives a mean service time of 1.313 min and a till wait of 138.3 s. The same chain first run on e61ea2a (the main of 25 December) and run again today gives 1.340 min and 149.8 s. The member is marked "reused" and no warning is given. 1.313 is also the time-weighted mean worked out by hand from the Euler formula. | `ARUN-8.py` | TRACKED BUT WRONG #815: it asks that a run record the commit, but does not say that a chain compares versions, or that the numbers are wrong | `runs/chain.py:362` `_finished`; `runs/manifest.py:156` `RESULT_KEYS` holds `product_version`, which every build writes as `0.2.0.dev0` | Put the build's commit, or a results version for each adapter, in `RESULT_KEYS`. Until then, do not reuse across service starts. Offer "run every member again". | S |
| ARUN-3 | P1 | Ithax no longer starts, for any project, because one listed project cannot be written. | A project opened from a read-only folder without `index.sqlite` (every exported zip leaves it out): a run of *another* project answers 500, and the next start ends with "Application startup failed". The same happens when a project's disk fills during a run and the user restarts. The launcher says only that the service "did not answer within 30 s" (after 1.8 s). | `ARUN-3.py readonly`; `ARUN-3b.py stop` | NEW; it also makes #812 worse, since the restart that #812 describes can fail | `service/app.py:135`, `service/run_service.py:345` `start` and `:691` `find`: no guard for each project; `runs/index.py:79`; `runs/targets.py:1070` | Catch the error for each project, log it and show the project as "cannot be written". Keep the index in memory when it cannot be saved. | S |
| ARUN-1 | P1 | Home is suddenly empty: every project has gone from the list. | Three projects before; none after one failed read of `projects.json`; the next new project saves a list of one. The folders stay on disk, but the list survives only as `projects.json.unreadable`, which nothing in the app names and a second failure replaces (read, not run). Reproduced by a local process that holds 1,100 idle connections and never sends the token (1,024 files, a common default limit). | `ARUN-1.py` | NEW | `service/projects_store.py:260` `_load` treats "could not read now" (`OSError`) as "damaged" and moves the file. `_notes` (`:288`) has the same pattern for lesson progress. | Answer an error on `OSError`, and move the file only when its content is bad. Number the kept copies. Rebuild the list from `<data>/projects/`. Limit open connections without a token. | S |
| ARUN-2 | P1 | A healthy run dies because one progress note could not be saved, and it says "running" for ever. | The disk is full for 1.5 s in the middle of a run. Expected: the run goes on, or fails with a reason. Actual: the worker is stopped, the run stays `running`, cancel is 409. A project folder renamed during a run does the same (`move.py`). | `ARUN-2.py` | TRACKED BUT WRONG #812: not only a disk that stays full, but any one failed write of the manifest, progress included | `runs/targets.py:831` lets a progress write raise; `:637` changes the state in memory before the write; `:704` then takes the run as ended | A failed progress write is logged and skipped. A final state is kept in memory and written later (as #812 says). | S |
| ARUN-11 | P1 | One folder that does not answer (a dead network drive) stops all work, also in projects already open. | At first another project's model opens in 0.02 s. After 42 looks at the list it does not answer in 5 s, nor does `/v1/system`, and the launcher reports no service. | `ARUN-11.py` (a named pipe stands in for the drive) | TRACKED BUT WRONG #844: it describes slow lookups, but each look also keeps one of the 40 request threads for good, so a time limit on the answer alone does not cure it | `service/projects_store.py:360` `entries`; `service/run_service.py:691` | Check each folder in one thread of its own, once, and answer from the last known state meanwhile. Move #844 from M29 to the beta. | M |
| ARUN-4 | P2 | The Data screen says that nothing is imported, and the next import makes that true. | Two files are listed. One extra field in `data/index.json`, as a newer version would write, or a cut file: the list answers 200 with no files. Importing a third file leaves an index of one. The declared units of the others are gone. | `ARUN-4.py newer`; `ARUN-4.py truncated` | NEW. Spec 3 says an unreadable index "is taken as empty (owner to confirm)", but not that this is silent or that an import erases it. #694 added a field and left `index_version` at 1, so a build before it empties today's index (read, not run). | `model/data.py:416` `read_data_index` | Say that the list cannot be read, refuse to write over it, and ignore unknown fields. | S |
| ARUN-6 | P2 | Two people, or two installations, on one shared project: a saved change disappears. | Every save answered 200 should be in the model. Actual: one of 20 to 23 was missing in two of four turns. | `ARUN-6.py` | NEW. The spec promises one service per user, not per folder | `service/commit.py:75`: the folder lock is inside one process; another's save between `:145` and the renames is not seen | Take a lock file in the project folder for a commit, as runs already do with `worker.lock`. | S |
| ARUN-9 | P2 | A chain fails every time after one member's result file is damaged. | Expected: the member runs again. Actual: `failed` three times out of three, with a hint about "a metric with no observations". | `ARUN-9.py` | NEW | `runs/chain.py:362` accepts a finished run without reading its `summary.json` | Reuse a run only when its summary reads. | S |
| ARUN-10 | P2 | Run on a project that may only be read gives "The service failed while answering". | Save says "cannot be written" (400); Run is a bare 500. | `ARUN-10.py` | TRACKED BUT WRONG #812 (it names a full disk only) | `runs/targets.py:563` `folder.mkdir()` is not guarded | The same E186 as a save. | S |
| ARUN-7 | P3 | Ithax cannot be opened while its service runs, if `service.json` was removed or damaged. | Exit 1 after 11 s; it lasts until the idle limit (30 min) ends the service. | `ARUN-7.py` | NEW | `service/main.py:317` finds the service only by the file | The running service writes the file again when it is missing. | S |
| ARUN-12 | P3 | An engine that is missing or broken is blamed on the model. | "The engine 'highs' stopped with an error… check the model, then run again", for a library that is not installed. | `ARUN-12.py` | NEW | `runs/targets.py:249` | Say that the engine could not start and that Ithax should be reinstalled. | S |

### Tracked issues, checked again
| Issue | Result |
|---|---|
| #812 | Reproduces (`full.py`): the run stays `running` after space is freed, a start is a bare 500, and each leaves an empty run folder. Worse than tracked: ARUN-2, ARUN-3 and ARUN-10. |
| #813 | Not run: 1,000 blocks need more than this seat's share of the machine. |
| #814 | Reproduces (`tracked.py`): a 40-variable market split ends with E192 at its limit, and nothing is kept. |
| #815 | Reproduces: no version in `/v1/system` or `service.json`; `layout_version` 9 is accepted and an unknown field dropped (`corrupt.py`). Worse: ARUN-8. |
| #821 | Reproduces (`ARUN-5.py`): 22.8 s for 7 evaluations, with 7 worker starts. |
| #832 | Reproduces: the token is in the browser's command line. |
| #844 | Reproduces, and is worse: ARUN-11. |

### Where the time goes
Seconds, from `cost.py`, once, on a machine shared with other seats. Start-up is the time before the first replication.

| Run | Total | Start-up | Replications | Writing |
|---|---|---|---|---|
| SimPy, coffee shop, 2 / 200 / 1,000 repeats | 1.5 / 6.8 / 38.8 | 1.0 / 0.8 / 0.9 | 0.2 / 5.1 / 35.4 | 0.3 / 0.8 / 2.4 |
| Mesa, epidemic, 2 / 10 repeats | 3.3 / 10.1 | 1.0 / 1.0 | 2.0 / 8.9 | 0.2 / 0.2 |
| PySD, drug infusion, as shipped / fine step | 1.6 / 16.0 | 1.1 / 1.1 | 0.3 / 14.6 | 0.2 / 0.2 |
| HiGHS, product mix / transport | 1.7 / 2.1 | not separated | | |

About one second of every run is start-up, which matters only in a search (#821).

## Attacks that failed
- **Kills.** `kill -9` of a worker, a search's driver, a pool process and the service, during process, search, agent and chain runs: each run ended `failed` with a code, no process stayed, and the restart was clean.
- **Cancel** at 53 moments across four engines, and 8 in a chain: always `cancelled` with no results, or `done`; at most 1.3 s. A hard integer plan took 5.2 s.
- **Leaks.** After 60 runs: 9 open files, 9 threads, 147 MB and one helper process, the same as after 36 runs.
- **Idle shutdown** waited for a running and a queued run. 25 reconnects to a run's events never went backwards.
- **Web boundary.** Wrong, doubled or missing `Host`, foreign WebSocket origins, no token, and eight path traversals were all refused.
- **Hostile imports.** A 400 MB cell in a small workbook, entity expansion, an external entity, 60 million Parquet rows, a 50 MB line and 200,000 columns were refused or read within 8 s, while the service answered in at most 0.6 s.
- **Calculators.** 274 requests at the ends of the allowed ranges: no error, none over 2.2 s.
- **Files.** A damaged run index is rebuilt, and half a manifest hides only its own run. Two services on one project kept their runs apart.
- **CSV exports** hold metric names and model ids, so I found no place for a spreadsheet formula.

## Workflow and design changes
1. Give each adapter a results version, raised by any PR that changes an answer, and use it for reuse and for "computed by an older version" on Results (ARUN-8).
2. Treat every project as untrusted at start: a fault in one becomes its own state on Home, never the service's (ARUN-3, ARUN-11).
3. One rule for the service's own files: "could not read now", "damaged" and "from a newer version" are three answers, and none of them permits an overwrite (ARUN-1, ARUN-4).
4. A run's record may fail to be written without ending the run (ARUN-2, ARUN-10).
5. Add a fault row to the tests: read-only, full, moved and unanswering folders, each at start, run, finish and restart (#843).

## Not checked
- The published alpha.2 package. Its source shows ARUN-8 when run with today's libraries, but it shipped with an older PySD and NumPy, so its runs would probably not be reused. ARUN-8 therefore concerns checkouts and builds since those upgrades, and the next betas.
- Windows and macOS, the desktop shell, a real network drive, a real SSH host.
- A clock set back during a run. With edited times, a rebuilt index lists runs by time, so the newest may not be last (`sock.py`).
- SCIP, pymoo and Optuna beyond one search; Results in a browser. That Results does not say the model has changed since the run is #592.
