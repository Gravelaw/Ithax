# Ithax: reassessment of the plan and the specs

Date: 2026-12-17. Read at `origin/main` d1e7332 (2026-12-15), which the local checkout is 37 commits behind.
Sources: `docs/specs/` (guide and specs 0 to 7), `docs/STATUS.md`, `docs/decisions/` (88 records), `docs/retrospective/`, `docs/sessions/` M17 to M22, `docs/research/phase-2-milestones.md`, `AGENTS.md`, the 54 open issues, the 193 closed issues, PR #539's review threads, and spot checks in `src/` and `ui/src/`.
Not done: I did not run the app, the tests or CI. I read specs 1 to 4 and 6 to 7 by section, acceptance table and change log, not line by line (specs 1 to 3 are about 150 KB each). I did not check the WSL 2 claims against a Windows machine.

## Verdict

The engine side of Phase 2 is in good shape: M17 to M20 and M22 are closed with benchmarks, and M23's features are merged. The plan has three structural problems.

1. **The interface is not in the plan for spec 5.** Rows M23 to M26 name adapters, benchmarks and templates, and no row names a screen. Spec 5 promises a canvas style for each new domain, and M29's acceptance row needs agents to build one model of each new domain in the app. #538 is the first symptom, and M24 to M26 will each produce another.
2. **M21 is not a milestone.** It is a list of about 30 unrelated items with no acceptance row in any spec. It has taken 37 merged PRs and still has seven feature issues, five bugs and three follow-ups open.
3. **Nothing has been released.** The repository has no tag and no release. v0.1.0 has waited on the owner since 2026-11-13 (#102, #103), and the next planned release is M29, at the end of nine more milestones.

The specs are accurate where a PR touched them, but they grow by addition. Old sentences stay beside the new ones, so each spec now contradicts itself in places a new session will read first.

## Findings, ranked

Sizes: S is one PR under a day, M is two to four PRs, L is a milestone.

### F1. No milestone builds the interface for spec 5's domains (critical)

- Evidence:
  - Spec 5 "New engine adapters" (`5-systems-and-design.md:21-30`) has a "Canvas style" column for all four domains: "Stock-and-flow diagram", "Populations and rules", "Component diagram with physical connectors", "Bodies and joints".
  - Guide rows M23 to M26 (`build-guide.md:138-141`) ask only for adapters, benchmarks and templates.
  - `ui/src/api/types.ts:31` is `export type Domain = "process" | "optimization"`.
  - #538 says "Not in any milestone yet". `docs/decisions/2026-12-15-gallery-shows-openable-domains.md` hides the two M23 templates from Home.
  - Spec 5's acceptance row for M29: "Agent walkthroughs in the student and business-analyst roles (C1) build and run one model of each new domain". This cannot pass without a canvas for each.
  - Chains (M23), calculators (M24), studies and surrogates (M26) have routes decided (#430) and no screen named anywhere in spec 3.
- Fix: add an interface milestone for the canvas redesign and the stepped domains straight after M23, and add an "Interface" sentence to each of rows M24 to M26 (the calculator form, the component diagram, the study screen). Add a spec 3 section "Domains the interface opens" with one row per domain and its state.
- Size: L for the canvas milestone (the other agent's design), S for the plan and spec text.

### F2. M21 has no gate and no end (critical)

- Evidence:
  - Rule 10 (`build-guide.md:23`) says a milestone's gates are the acceptance rows tagged with it. Specs 1 to 4 have no row tagged M18, M19, M20 or M21. The only Phase 2 rows are the remote target (spec 1) and WSL 2 (spec 3).
  - The M21 row (`build-guide.md:136`) lists about 30 items, says "for example Parquet", and grew by #413 to #427 on 2026-12-06.
  - 37 commits titled `M21:` between 2026-12-06 and 2026-12-15, against 5, 13 and 18 for M18 to M20.
  - Still open under M21: #111, #116, #117 (PRs #539 and #543), #118, #269, #270, #271; follow-ups #506, #507, #508; bugs #511, #512, #515, #516, #524. No stabilisation ticket exists.
  - The reading that made M21 one row was "Each is small, and together they touch the same screens" (`phase-2-milestones.md`, Readings, item 3). The second half is what hurt: #488, #489 and #490 all changed `docs/specs/3-desktop-app.md` and each merge sent the others back through merge and review (`2026-12-13-coding-session-practice.md`).
- Fix: close M21 now at what is merged plus #117, and move the rest into two small named milestones (table below). Give every milestone from here on its tagged rows in a spec acceptance table before it starts.
- Size: S for the plan change, then the two small milestones.

### F3. The remote target is done in the service and "not available" in the app (high)

- Evidence:
  - STATUS marks M22 "Done 2026-12-14".
  - `ui/src/settings/SettingsScreen.tsx:179-181` shows "remote (SSH): Not available in this version". No code in `ui/src` sends a run `target`.
  - Spec 3 contradicts itself: line 94 defines the `remote` setting, line 284 says Settings lists "the remote and cluster targets as not available in this version".
  - M22's summary lists the Settings field under "Left" as "the screen is M21's". No issue tracks it.
- Fix: file the issue; put "set the remote host in Settings, choose the target beside Run" in the Run monitor milestone; correct spec 3 line 284. This is C6's parity rule in reverse: an assistant can do it and a person cannot.
- Size: S to M.

### F4. No release exists, and the first checkpoint is nine milestones away (high)

- Evidence:
  - `gh api repos/Gravelaw/Ithax/tags` and `/releases` return nothing.
  - #102 (owner checks) and #103 (the tag) are open since 2026-11-13. `release/0.1` holds 0.1.0 untagged since 2026-11-16 (STATUS, M16 row).
  - The format has gone from 0.3 to 0.18 since then (`src/ithax/model/migration.py:60`), all under a compatibility promise that only binds "a released version" (`build-guide.md:104`).
  - The one hands-on walkthrough of Phase 2 (#412) produced 15 bugs in a day (#413 to #427).
- Fix: tag a pre-release at every milestone close from the CI AppImage (`v0.2.0-alpha.N`, not announced), and add a beta checkpoint once the stepped domains draw and the remote target is in the app (after M21b in the table below). Decide what happens to 0.1.0 (owner decision 2).
- Size: S for each tag; the checkpoint itself is a walkthrough and a stabilisation ticket.

### F5. Untrusted files are decoded by a native library inside the service process (high)

- Evidence:
  - PR #539 took three review rounds in about two and a half hours and is still open. Round 1: a 169 KB file decodes to gigabytes. Round 2: a 475-byte file peaked at 2,125 MiB; a date out of range answered 500. Round 3 (P1): the fix's own footer check makes pyarrow call `std::terminate`, so a 725-byte file kills the whole service with SIGABRT.
  - The research note for it is ten lines (`docs/research/m21-data-import.md:78-87`) and covers types and limits on rows and cells only. It does not mention decoded size, the process that decodes, or what a C++ error does.
  - `AGENTS.md` "Treat as P1" covers input that "makes a code path raise". It has no line for input that ends the process or exhausts memory, which `except Exception` cannot catch.
  - No `setrlimit` or `RLIMIT_AS` anywhere in `src`.
  - The same class is reachable elsewhere: the adapters read a run folder's Parquet with `pq.read_table` (`engines/process/adapter.py:99`), and for a remote run that folder comes back from another machine.
- Fix: one helper that decodes any imported file in a child process with an address-space limit and a deadline, and maps a signal death to an issue code. Add the gate in "Process improvements", item 1.
- Size: M.

### F6. The specs accumulate; replaced text stays beside its replacement (high)

- Evidence, each a contradiction inside one file:
  - Spec 1 line 113 says both "At M3 only `local` can run" and "The `remote` target is built at M22". Line 460 still says "a `run.target` other than `local` is E172". The run-target table (lines 105-111) describes `python -m ithax.runs.worker` invoked over SSH with the folder "synced"; the build uses `python -m ithax.runs.remote_host` and an archive on standard input (line 117).
  - Spec 3 lines 94 and 284 (F3). Line 48: "live key numbers in Phase 2", with #545 decided on 2026-12-17.
  - Spec 4 line 7 says "All ten templates are written"; line 33 names twelve, and `templates/` holds twelve.
  - Spec 5's version line says 0.12; the warning under it (line 7) says "Version 0.3 is detailed from...". Lines 9, 181, 230, 241 and 353 say "Proposed... Do not build it until that decision is recorded" for #234 item 6. The judge decided it on 2026-12-06 (#430: S1, G1, C3). No record for it exists under `docs/decisions/`, and spec 5 does not mention #430.
  - Spec 0 lines 178-179 keep two open items that #121 and #315 closed. Lines 122 and 169 send new records to the frozen `DECISIONS.md`.
- Cause: specs 1 to 4 hold one paragraph per line. Spec 3's longest line is 7,335 characters, and six lines exceed 3,000. A reviewer cannot see what a sentence replaced, and git reports a conflict for any two PRs that touch the same paragraph.
- Fix: see "Spec fixes" and "Process improvements", items 3 and 4.
- Size: M (mechanical reflow, then a contradiction pass per spec).

### F7. The build guide contradicts itself and the owner's current practice (high)

- Evidence (`build-guide.md`):
  - Rule 2 (line 8): "Two or three milestones per session", with two parallel exceptions. The owner now runs one milestone at a time.
  - Line 150: a milestone closes after a stabilisation ticket. Line 170: "A milestone closes when its last PR merges".
  - Lines 23, 27, 107 and 184 tell sessions to write to `DECISIONS.md`, frozen since M17 (line 67).
  - Rule 6 (line 14): the version "is bumped when a review or a milestone closes". Practice, and `2026-12-06-parallel-m21-m22-m23.md`, bump it in every PR: spec 1 went from 1.28 to 1.45 and spec 3 from 1.6 to 1.32 in M21 to M23.
  - Rule 5 names the owner; `2026-12-03-judge-delegation.md` sends blocking questions to a judge, and says "The guide's rule 5 text is unchanged".
  - "Repository layout" (lines 70-88) omits `engines/system_dynamics`, `engines/agent`, `engines/nonlinear`, `templates/`, `launcher/` and `runs/remote*.py`.
  - The guide has no version line of its own.
- Fix: text in "Spec fixes".
- Size: S.

### F8. Performance is a release gate that nothing measures (medium)

- Evidence:
  - M29: "The performance budgets hold (C4)" (`build-guide.md:144`). Spec 3 line 288: the values "are baselines, not gates, until targets are set after Phase 3 (#206)". No list of budgets exists.
  - `checks.yml` has no perf job; `check.sh` excludes `perf` by design.
  - `pytest -m perf` was not run at the close of M20 or M22 (both summaries, "Not verified"). The stabilisation ticket's list (#544) has no perf and no package step.
  - No perf note since `perf-M9.md`. Every figure is from the agent container; the owner's low-tier confirmation (#102) is open since M3.
- Fix: a nightly `perf` workflow that writes its numbers and fails on a regression of more than a stated factor against the last recorded value; add perf and package to the stabilisation step; reword the M29 row.
- Size: S.

### F9. The gate gets slower every milestone (medium)

- Evidence: the `checks` job's limit went 20 to 30 to 45 minutes in two days (#497, `2026-12-14-checks-job-timeout-30.md`, #540). Coverage on `main` was 99.08% against a 99% gate at M22's close, so an unrelated PR can fail on coverage. Tests grew from 4,941 (M17) to 7,048 (M22).
- Fix: take the options `docs/research/ci-checks-job-time.md` already lists (benchmarks and templates in their own job), shard pytest in three, and report coverage per package so the cause of a drop is visible.
- Size: S.

### F10. Decided questions stay open, and verdicts are missing from the record (medium)

- Evidence: #359 (judge verdict 2026-12-04, record `2026-12-04-m19-format-shapes.md`) and #430 (verdict 2026-12-06, no record) are open. #104 is open though spec 5's research merged. #64 (Phase 1a epic) is open with M12 to M16 done. #276 says "under guide milestone M26" twice; it is M29. #106 carries a superseded comment ("ship the Windows installer unsigned") above a body that says WSL 2.
- Fix: close #359, #430 after writing its record, #104 and #64; correct #276. Add "close the issue" to the judge procedure.
- Size: S.

### F11. Orphans: work no row or issue names (medium)

| Item | Evidence | Proposed home |
| --- | --- | --- |
| Canvas for `system_dynamics`, `agent`, and a chain view | #538 | M23a |
| Remote host in Settings, target beside Run | M22 summary "Left"; F3 | M21a |
| Interface for calculators, studies, surrogates, physical and multibody | F1 | rows M24 to M26 |
| An "assign" block, preemptive priority, per-class metrics | M19 summary "Left" | Phase 3 backlog, one issue |
| Memory limit not enforced on a remote run | M22 "Not verified" | one issue, M28 or Phase 4 |
| SIGHUP cleanup | #337, no label, no milestone | next stabilisation ticket |
| `set_parameter` stores a value of the wrong kind | #524, bug | M21 close |
| Flaky `canvas.spec.ts:177` | #516 | M21 close |
| Review baseline bugs | #511, #512, #515 | M21b |
| Spec 5 trial's pool workers | #317 | close as not planned, or fold into M26 |
| A scan of bundled licences at build time | #322 item 10 | M27 or M29, before any public release |
| `tests/compat/models/` has no 0.3 folder | #322 item 21 | next stabilisation ticket |
| M24 to M26 sub-issues | only parents #286 to #288 exist | filed at each milestone start |

No GitHub milestone is used on any issue; the mapping lives only in titles and the guide row.

### F12. Acceptance checks that cannot be verified as written (medium)

| Row | Problem | Rewording |
| --- | --- | --- |
| Guide M21 | No test, no "checked by", "for example" | Replace by tagged rows in spec 3 (one per feature, with its e2e test name) |
| Guide M29 "The performance budgets hold (C4)" | No budgets defined; spec 3 says baselines are not gates | "`pytest -m perf` passes on 4 cores, and no recorded baseline is more than 1.5 times its last value" |
| Guide M29, spec 4 "Agent walkthroughs... pass" | No script, no pass rule | Name the script (`docs/release/phase-2-walkthrough.md`), the roles, and "every step done with no P1 or P2 defect open" |
| Spec 5 rows M19 and M23 | "Evidence" is empty although the work is merged | Fill with the test names at each close; make an empty Evidence cell fail `close-milestone` |
| Spec 5 M26 surrogate row "loads on the low tier... owner confirms" | Depends on an owner machine | Split: agent on the capped container as the gate; the owner's check listed, not gated |
| Spec 3 "Fresh install... on Windows, through WSL 2" | "agent on a WSL runner where one is available, otherwise owner" | Decide at M27's research note which it is, and write one |
| Spec 2 "under one minute... owner confirms" | Pending since M3 (AKS-82, now #102) | Drop "owner confirms" from the row; keep it on #102 |

### F13. Review cost on documents (low)

- Evidence: the local branch holds nine "answer the review of #492" commits for a docs-only change to `AGENTS.md`. #488, #489 and #490 were re-reviewed after each other's merges because every head pushed needs its own review.
- Fix: a docs-only PR that changes no rule, spec behaviour or milestone merges on CI and one review, with at most two rounds; later findings become a follow-up issue.
- Size: S (a guide line, owner approval under D18).

## Proposed milestone plan from M21 onward

One milestone at a time. Numbers M24 to M29 are kept because issues #285 to #288, #274 to #276 and the spec rows use them; new rows take a letter. `tests/test_phase_2_milestones.py` matches rows with `^\| M\d+ \|`, so the pattern needs `[a-z]?` in the same PR.

| Order | # | Milestone | Done when (short) | Change and reason |
| --- | --- | --- | --- | --- |
| 1 | M21 | Data import and the walkthrough fixes | What is merged, plus #117 (PRs #539, #543) through the decode helper of F5, plus #524 and #516; stabilisation ticket; STATUS row | **Cut.** It closes on what is 90% done. The 37 merged PRs get a status row and a summary now. |
| 2 | M23 | System dynamics, agents, chaining | #544 as filed; spec 5's M23 Evidence cells filled | Unchanged; already in stabilisation. |
| 3 | M23a | Canvas for the new domains (#538) | Spec 3 says how each domain is drawn; the Canvas opens `system_dynamics`, `agent` and shows a chain's members; Home lists the two hidden templates; an e2e test per domain | **New.** Every later spec 5 milestone adds a domain or a screen and needs this first. It also unblocks M29's walkthrough row. |
| 4 | M21a | Run monitor, results and the remote target in the app | Live key numbers (#116, decided #545); scenario count (#111); the three charts (#269); PDF fonts and charts (#270); remote host in Settings and target beside Run (F3) | **Split from M21.** One screen family, about six PRs, each with a spec 3 row. |
| 5 | - | Beta checkpoint, `v0.2.0-beta.1` | Agent walkthroughs (student, analyst) on process, optimization, system dynamics and agent models; `pytest -m perf` and `-m package`; a pre-release AppImage; the WSL 2 spike note (below) | **New.** A usable checkpoint about three milestones from now, not nine. Not a milestone: a stabilisation ticket and a tag. |
| 6 | M24 | Reliability, calculators, workforce | As now, plus the calculator form in the interface and `calculate` through MCP (#430: C1) | Unblocked by #430. Row gains its interface sentence. |
| 7 | M26 | Design studies and surrogates | As now, but over a process model and a system dynamics model; the study screen | **Moved before M25.** Studies are the feature a small business asks for (what-if, sensitivity), need no new engine install, and Phase 3's P3-1 waits on them. They no longer wait for the riskiest engine. |
| 8 | M21b | Editing: indexed models and the review | #118 at option A (#546); #506 to #508; #511, #512, #515 | **Split from M21.** Review-baseline code only; kept away from the canvas redesign's files until that has merged. |
| 9 | M25 | Physical models (OpenModelica, FMPy) | The `physical` adapter, its benchmarks, template and component diagram; a study over a physical model (the row M26 gave up) | **Narrowed.** One engine with an outside toolchain is a milestone by itself. |
| 10 | M25a | Multibody (MuJoCo) | The `multibody` adapter, benchmarks, template, plots | **Split from M25.** Independent of OpenModelica; can be dropped to Phase 3 without touching anything else. |
| 11 | M27 | Windows through WSL 2 | As now, plus #271 (the shell's capabilities, plugins and folder picker) | #271 moved here from M21: it is shell and packaging work. The half-day spike runs earlier, at the checkpoint. |
| 12 | M28 | MCP hardening | Streamable HTTP (#274); the import tool (#119); the different-assistant trial; the remaining `response_model`s (about 6 of 30 routes declare one today) | **Shrunk.** Parity tests land with each feature (C6 already says so); M28 only audits them. |
| 13 | M29 | Phase 2 release, v0.2.0 | As now, with F12's rewording | Unchanged in place. |

Dependencies and the critical path:

- #538 design, then M23a, then M24, M26 and M25 (each adds interface work), then M29's walkthrough row. This is the critical path, and nothing on it has started.
- #430, decided, unblocks M24 and M26. Its record must be written first (F10).
- M26, then P3-1 (rolling calculators with a pass-schedule optimisation; spec 6 Q10).
- M25, then M27's row "OpenModelica installs there with the documented steps".
- #545 unblocks #116; #546 unblocks #118. Both defaults apply on 2026-12-19.

WSL 2 spike (half a day, at the checkpoint): install the current AppImage under WSL 2, reach Home in the Tauri window through WSLg, run one template, and try a WebGL page in the same window. The last step tells Phase 3 early whether spec 6's viewer (P3-4, "WebGL renders the viewer in the Tauri shell... under WSL 2") is possible on the platform plan. Most of spec 0's first two user groups are on Windows.

Phases 3 and 4:

- P3-1 (rolling calculators and a Sketch template) has no physics engine in it. It can be the first Phase 3 milestone exactly as #315 says; no change.
- P3-2 to P3-4 put geometry, meshing, one engine and the viewer in sequence before a student sees a 3D result. Consider one thin slice first: a fixed STEP part, Gmsh, CalculiX, a VTU file, vtk.js, with nothing configurable (#322 item 2 is this). It tests the whole chain and the WebKitGTK question before the three milestones are built in depth.
- "Each annex passes its benchmarks before the next annex's work starts" is right and should stay.
- Phase 3a (performance on low and mid tiers) comes after about nine annexes. The low-tier numbers have never been measured on a real low-tier machine. Move the owner's measurement (#102, #127) to the beta checkpoint; it costs an hour and may change annex scope.
- Phase 4 holds "no outside pull requests until Phase 4 is complete" (C9). With one maintainer and agent sessions, consider opening bug reports (not pull requests) at v0.2.0. This needs the trademark search (C8) and the lawyer's licence review (F4), which have lead time and are owner actions: start both now.

## Spec fixes (text changes)

Build guide:

1. Line 8, rule 2. Replace by: "**One milestone at a time, in order.** A session builds one milestone. The next starts only when the current one's stabilisation ticket is closed. M18 to M20 and M21 to M23 ran in parallel by owner instruction (records of 2026-12-04 and 2026-12-06); a later exception needs a new record."
2. Line 12, rule 5, after "file it as an owner-decision issue": add "The owner's delegated judge answers it (`docs/decisions/2026-12-03-judge-delegation.md`); the verdict is a record under `docs/decisions/`, the spec is changed in the same PR, and the issue is closed."
3. Line 14, rule 6. Replace "the version number is bumped when a review or a milestone closes with changes to that spec" by the practice chosen in owner decision 5 (recommended: "the version is bumped once, in the milestone's closing PR; a PR adds its dated line under 'Unreleased'").
4. Line 23, rule 10. Replace "the owner closes each with a dated DECISIONS entry" by "the owner closes each with a record under `docs/decisions/`". Add: "A milestone with no tagged row may not start; its session adds the rows first."
5. Line 27. Replace "logs the outcome in `docs/DECISIONS.md`" by "records the outcome under `docs/decisions/`". The same in line 107 ("the issue, a decision record and the session summary") and line 184.
6. Line 150. After "the benchmarks and the scheduled fuzzing" add ", `pytest -m perf`, `pytest -m package` and the interface checks". Add: "The closing PR tags a pre-release from that head's AppImage."
7. Line 170. Delete "A milestone closes when its last PR merges (retrospective P10)."
8. Lines 70-88. Add `engines/nonlinear/`, `engines/system_dynamics/`, `engines/agent/`, `templates/`, `launcher/` and "the remote target" on the `runs/` line.
9. The milestone table: the rows above. Line 144: F12's wording.
10. Add a version line under the title, and "Treat as P1" in `AGENTS.md`: "An input that ends the process or takes memory without a bound (a native decoder's abort, a file that decodes to far more than its size)."

Spec 0: tick lines 178 and 179 with "(#315, #121)". Lines 122 and 169: "a decision record". Add the pre-release rule under "Releases".

Spec 1: line 113, keep only "`local` and `remote` run; `cluster` is refused with E172 until Phase 4." Lines 105-111: the `remote` cell becomes "the run folder is sent as an archive over SSH to `python -m ithax.runs.remote_host run`, which runs the worker there and returns the folder (see 'How the `remote` target runs a run')". Line 460: "a `run.target` of `cluster`, or of `remote` with no host set or a host that fails its check, is E172".

Spec 3: line 284, "Run targets lists `local` as available, `remote` with its host or 'no host set', and `cluster` as not available in this version." Line 48: "live key numbers from finished replications (#545)". A new section "Domains the interface opens": a table of domain, how it is drawn, how it is edited, state (built, read-only, hidden with its issue). New acceptance rows for M21a, M21b and M23a.

Spec 4: line 7, "All twelve templates are written; Home lists the ten the interface can open (#538)".

Spec 5: line 7, "Version 0.12 is detailed from...". Lines 9, 181, 230, 241, 353: replace "Proposed, decided when M2x starts (#234, item 6)" by "Specified (#430, `docs/decisions/<date>-studies-surrogates-calculators.md`): studies as an experiment's `study` object and one run (S1); surrogates as `surrogates/<id>.json` with their routes (G1); calculators stateless at `POST /v1/calculators/{kind}` (C1)". Fill the Evidence cells for M19 and M23. Re-tag the M26 row per the table above.

All of specs 1 to 4: reflow to one sentence per line, in one PR per spec with no wording change (check: the rendered text is byte-equal after joining lines). Then one contradiction pass per spec, searching for "At M", "until", "not available", "Phase 2", "proposed" and "owner to confirm".

`docs/STATUS.md` line 37 ("Next, before M21: the owner follows...") is stale; replace by an "In progress" table with M21 and M23, so the file answers "what is open" as well as "what is closed".

## Process improvements

1. **A gate for decoders of outside files.** The research note for any new file format answers four questions before code: which process decodes it; what bounds decoded memory, measured as peak RSS on a hostile file; what a native error does to that process; which fuzz corpus covers it (valid files and files with flipped bytes). `pre-push` gets the line. The property test for data reading gains byte-mutated Parquet and XLSX files. This would have caught all three #539 rounds before the first review.
2. **Tagged rows before a milestone starts.** "Questions before a milestone" gains a second output: the milestone's acceptance rows, each with a test name. `close-milestone` fails on an empty Evidence cell.
3. **Specs that merge.** One sentence per line. Change-log lines go under an "Unreleased" heading and take their version at the milestone's close. That removes the renumbering step from every merge of `main` ("Merging main", step 2) and the reviewer's version check.
4. **Replace, do not append.** A spec PR that changes a statement deletes the old one in the same diff. Add to `tests/test_docs.py`: no spec line holds both "is built at" and "is refused" for one target; no "Proposed (#n)" where issue n has a decision record.
5. **Perf and package nightly.** A scheduled workflow, like `fuzz.yml`, that records the numbers and fails on a stated regression.
6. **Smaller gate.** Shard `checks`; move benchmarks and templates to their own job. Target under 15 minutes.
7. **Lighter review for documents.** F13.
8. **An interface line in every feature issue.** The feature template gains "In the interface: <screen and control>, or 'MCP and API only until #n'". #538 and F3 would have been filed on day one of M22 and M23.
9. **Pre-release at each close**, and one agent walkthrough of the new feature in that build. #412 found 15 defects in a day that 6,000 tests did not.
10. **What to keep:** class fixes with a check, the stabilisation ticket, decision records, numbers copied from command output, and benchmarks as gates. These are why the engine side is sound.

What slows delivery without adding safety: per-PR spec version numbers; a fresh review for every merge head of a PR whose own diff did not change in the conflicted files; nine review rounds on a document; the 99% coverage gate as a single global number; the guide and `phase-2-milestones.md` kept equal by a test, so that a plan change is three edits.

## Risks

| Risk | Evidence | Response |
| --- | --- | --- |
| Review depends on a quota and on one model family | Six green PRs waited from 2026-12-06 to 2026-12-13 on Codex's limit (`2026-12-13-claude-review-when-codex-is-limited.md`); there are no commits on `main` between those dates. Author, stand-in reviewer and judge are all Claude | Keep Codex as the default reviewer for product code. Have the owner sample one judge verdict in five. Count findings per reviewer at each close to see whether the stand-in finds less |
| The owner is out of the loop on the format | The judge decided the M19 shapes, #430 and #545; the format moved 15 minor versions with no release | The alpha tags and one hands-on session per milestone. The digest of rule "Owner digest" is the place; it needs to be sent |
| OpenModelica | Installed on request, outside the package; it builds the FMUs; its OSMC-PL licence is recorded as a `LicenseRef` (spec 5 "New engine adapters") | M25 alone and late; M25a separable; a refusal path if it is absent |
| Pinned, fragile engines | `pysd==3.14.3` (the adapter filters two warnings of that version), `pymoo==0.6.2`, `mesa<4` | A monthly dependency PR, alone, with benchmarks; already a guide rule in `CLAUDE.md`, not yet scheduled |
| Licences | AGPL-3.0-only with GPL-2.0-only engines as separate processes in Phase 3; the lawyer's review is deferred (F4); no build-time scan of bundled libraries exists yet (#322 item 10) | The build-time scan (#322 item 10) before the beta; start the lawyer and trademark work now |
| WSL 2 | AppImage needs FUSE or extract-and-run; Tauri needs WSLg; WebGL in WebKitGTK is untested; no CI runner confirmed | The spike at the checkpoint; decide then whether a browser fallback (the service already serves the page) is the Windows route |
| Low-tier performance | All numbers come from a 4-core cap on a strong machine; never measured on real hardware | The owner's one-hour run at the checkpoint |
| Context for sessions | Specs 1 to 3 are about 150 KB each; `DECISIONS.md` is 874 KB | The reflow, a contents list per spec, and per-screen files for spec 3 when the canvas redesign rewrites its section |

## Owner decisions needed

1. **Cut and close M21 now?** A: yes, with M21a and M21b as above (recommended). B: keep M21 open until every listed item is done. C: close M21 and drop #269, #270 and #111 to Phase 3. Default: A.
2. **v0.1.0.** A: do not tag it; fold #102's checks into the beta checkpoint and close #103 (recommended: `release/0.1` is a month and 15 format versions behind). B: tag `release/0.1` as it is, unannounced. C: keep waiting. Default: A.
3. **Pre-release tags at each milestone close and a beta checkpoint after M21a.** A: both (recommended). B: the checkpoint only. C: neither, release at M29. Default: A.
4. **Where #538 goes.** A: M23a, straight after M23, before any other feature milestone (recommended). B: after M24. C: read-only diagrams now, editing in Phase 3. Default: A; C is the fallback if the redesign is larger than one milestone.
5. **Spec versions.** A: one bump per milestone close, lines under "Unreleased" (recommended). B: keep a bump per PR. Default: A.
6. **M26 before M25, and M25 split.** A: as in the table (recommended). B: keep the order, split M25 only. C: no change. Default: A.
7. **Rule 2 becomes one milestone at a time** in the guide (D18 requires the owner). A: yes (recommended). B: keep "two or three" and treat the current practice as temporary. Default: A.
8. **Decoder isolation (F5) before #539 merges?** A: yes, #117 lands through the child-process helper (recommended). B: merge #539 with its in-process budget once the P1 is fixed, helper as a follow-up. Default: A.
9. **Docs-only review rule (F13).** A: CI and one review, two rounds at most (recommended). B: no change. Default: A.
10. **Bug reports from outside at v0.2.0** (not pull requests), which needs the trademark and lawyer work started now. A: yes. B: stay closed until Phase 4 as C9 says (the current rule). Default: B unless the owner wants users at v0.2.0; either way start the trademark search.
11. **Sample the judge.** A: the owner reads one verdict in five at each digest (recommended). B: no sampling. Default: A.
