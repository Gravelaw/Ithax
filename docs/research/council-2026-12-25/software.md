# Software and application security

## Verdict
The core code is healthy, and its handling of hostile input is unusually strong: I found no way for a model file to run code, escape a path or bypass the token in the browser. The weak side is ordinary operation. A full disk, an edited file, an upgrade or an unreachable folder each leave the app wrong, stuck or silently out of date, and a user cannot send a useful bug report. **Fix first:** SWE-1 and SWE-2, then SWE-3 and SWE-4 before any beta tester gets a build. I found no P0. SWE-1 loses data, but only when the file is edited outside the app, which spec 3 treats as unsupported; the owner may reasonably grade it P0.

## Keep
1. The save path: temporary files, a commit record, redo only (`service/commit.py`). In my small mutation sample no change to it survived.
2. Generated PySD code is safe by construction. Expressions go through Ithax's own parser and are rendered again from the tree, and every id is prefixed `c_` (`engines/system_dynamics/xmile.py`). Names are limited to `[a-z][a-z0-9_]{0,63}`.
3. The local web boundary: exact `Host` check, token on every data route, WebSocket origin check, a strict CSP, no CORS, and a Tauri shell with no commands or capabilities.
4. Outside files are decoded in a bounded child process, and SSH arguments are allow-listed, quoted and placed after `--`, with strict host keys.
5. The full gate on every PR, and property tests that every new document loader must join.

## Findings
Scripts are in `/tmp/council/software/`. They ran against a private service with its own folders.

| id | sev | finding | evidence | status | fix | size | where |
|---|---|---|---|---|---|---|---|
| SWE-1 | P1 | **Undo can silently erase a change made to `model.json` outside the app** (an editor, `git pull`, a sync folder). The conflict check compares only the revision number, which such a change does not raise. Undo, redo and Reject write a whole earlier model. | `service/model_store.py` `_check_revision`; `ui/src/canvas/session.ts` `answer`. `t1.py`: after a hand edit the revision is still 0, `PUT ?base_revision=0` gives 200, and "hand edit still there: False". Tested through the API; the interface path was read, not clicked. | NEW (#758 covers only broken files) | Record the SHA-256 of the saved model in `project.json`. When the file differs, take it in as a new revision by an unknown client. The existing 409 and review of outside changes then handle it. | M | Before beta |
| SWE-2 | P1 | **A disk that fills during a run leaves the run "running" for ever.** It cannot be cancelled ("has ended"), and freeing space does not help. A restart then blames "a service restart". Starting a run on a full disk is a bare 500 and leaves an orphan folder. | `runs/targets.py` `move` calls `ManifestWriter.update`, which changes memory first and then fails to write; `_view` later reads the old manifest. `t3.py` on a 3 MB tmpfs: `state running` before and after space was freed, cancel 409 E188, start 500 E187. | NEW | Keep a final state in memory until it can be written, and retry. Give a full disk its own issue code. Check free space at start, and remove the folder of a run that could not be created. | M | Before beta |
| SWE-3 | P1 | **After an upgrade the user can still be in the old version.** The service outlives the window, by default for 30 idle minutes. The launcher and MCP server accept any service that answers, and neither `service.json` nor `/v1/system` states a version. | `service_protocol.py` `probe`; `service/system.py` `SystemInfo`. `oldsvc.py` ran a service labelled `0.0.1-old`; today's launcher returned its address without a word. | NEW | Put `version` in both. On a mismatch, stop an idle service and start the new one; if runs are active, say so and offer to wait. | S | Before beta; every alpha tag needs it |
| SWE-4 | P1 | **A user cannot send a useful bug report.** Settings, About shows no Ithax version. No screen or document I searched names `service.log` or a run's `log.txt`, though E190's hint sends the user to the latter. The service log has no timestamps or request ids. The bug template asks for "Done when". | `ui/src/settings/SettingsScreen.tsx` About; `.github/ISSUE_TEMPLATE/bug.md`; no logging configuration in `service/main.py`. | NEW | Show the version. Add "Save a problem report": versions, system, settings without the SSH host, the last log, and one chosen run's manifest and log. Show the content before saving; send nothing. Rewrite the template for users. | M | Beta checkpoint (#601 needs it) |
| SWE-5 | P2 | **One unresponsive project folder stops the whole app.** Start-up, the project list and every run lookup visit all registered folders without a time limit. | `run_service.py` `start` and `find`; `projects_store.py` `entries`. A named pipe as `project.json` stood in for a dead network mount: the list, and a run of *another* project, gave no answer in 6 s, and after a restart `/v1/system` gave none in 5 s. | NEW | Look up a run through an in-memory map of run to project. Prepare projects on first use, not at start. Give each folder's check a deadline and mark it "not available". | M | M29, or sooner if beta testers use network drives |
| SWE-6 | P2 | **Another user of the same computer can read the token when Ithax opens in a browser.** The address, token included, is a command-line argument of the browser. | `launcher/launch.py` `main`. `steal.py`, run as `nobody`, found it in `/proc` and listed the owner's projects. The desktop window is not affected; the fallback browser route is. | NEW | Open a private 0600 HTML file that redirects, or pass a one-time code that the page exchanges for the token. | S | Before beta (teaching labs share machines) |
| SWE-7 | P2 | **An older Ithax damages a newer project folder.** `layout_version` is checked to be a number, never compared. The next save drops fields it does not know. The model format does this correctly (E101). | `projects_store.py` `read_project`. `t2.py`: with layout 99 and an extra field, a rename gives 200 and the field is gone. | NEW | Refuse a layout above `LAYOUT_VERSION` with "update Ithax". Keep unknown fields. This only helps if it ships before layout 2. | S | Before beta |
| SWE-8 | P2 | **A start that fails half-way leaves a ghost run.** It is registered before the index is written and queued. If that step fails, it stays "queued", the project cannot be removed, and the service never becomes idle. Chain members already have this guard. | `run_service.py` `_submit`, against `_member_created`. `t5.py` forced the index write to fail: 500, then "queued" for ever, and remove is 409. Cancelling it was not tried. | NEW | The same `try`/`except` as `_member_created`: cancel, forget, release the hold. | S | With SWE-2 |
| SWE-9 | P2 | **Nothing deletes runs, and nothing shows the space they use.** A small coffee shop run is 43 KB; 2,000 runs make a 976 KB list answer (0.13 s). Studies (M26) and multibody runs will be far larger. | No delete route for a run; no match in the open issues; `runs/limits.py` limits time and memory only. | NEW | Delete a run, "keep the last N", the size per project, and a disk limit per run. | M | Before M26 |
| SWE-10 | P2 | **Sharing works once.** Export makes a zip, but nothing imports one. A colleague's second copy of a project is refused because its id is already open. | `projects_store.py` `open`; `t4.py`: E186, "it is a copy; open it from one folder only". | NEW | "Open a zip or a copy": extract with size and path limits, then offer "as a new project" (new id) or "replace". | M | M29; the copy option before beta |
| SWE-11 | P2 | **The public repository is not ready for an outsider.** There is no `SECURITY.md` or `CONTRIBUTING.md`. `AGENTS.md` gives the owner's local Windows path and private tooling as *the* environment. `README.md` still says Phase 1. #131 puts contributions after Phase 4. | Files listed; `gh api` says the repository is public, and reports secret scanning and push protection as disabled. | TRACKED BUT WRONG (#131, too late) | Two one-page files now, private vulnerability reporting on, and the owner's environment moved to a local file. Leave governance in #131. | S | Now |
| SWE-12 | P2 | **The process now costs more than it protects.** See "Process" below. | Numbers below | NEW | See below | M | After M23i |
| SWE-13 | P2 | **Mutation testing covers only the model layer.** SWE-1, 2, 5, 7 and 8 are all outside it. | `pyproject.toml` `only_mutate`. See "Tests". | NEW | Add `runs/` and `service/` in rotation. More useful: a fault matrix (disk full, read-only, slow, changed underneath) over each save and run step. | M | M23a or later |
| SWE-14 | P3 | **A project from a stranger can direct results outside its folder** when `runs` is a symbolic link. Only new run folders are written there. | `t4.py`: "written outside the project". | NEW | Refuse `runs` or `data` that resolve outside the project, as the export already does. | S | With SWE-10 |

### Process
| Measure | Number |
|---|---|
| Rules a session must know (`CLAUDE.md`, `AGENTS.md`, `rules.md`, the guide) | 18,790 words |
| Specs 1 to 5 | 127,559 words, of which 30,550 are change logs |
| `src` Python | 29,819 code lines, 6,895 docstring lines, 1,262 comment-only lines |
| References to issues, PRs and reviews inside `src` | 1,314 |
| PRs since 21 December | 69, of which 56 are M23h hardening |
| Median time from opening a PR to merging it (last 299) | 1.5 hours; 90th percentile 8.3 hours |
| CI on `main`, last 100 runs | 91 passed, 7 failed, 2 cancelled; about 12 to 20 minutes each |

Merging is not slow. The cost is attention: a long hardening milestone passed while the items in this report, all ordinary user situations, went unseen. Reviews are driven by classes already found, so they find more of the same class. The rules also disagree with each other. `AGENTS.md` requires work on "the GitHub project roadmap", while the guide and the decision of 2026-12-17 say GitHub Projects is not used.

I recommend four changes. Give a contributor one page and keep `rules.md` for reviewers. Move spec change logs to separate files. Remove review history from docstrings, since Git holds it. Require one "ordinary failure" walk per milestone: full disk, upgrade, outside edit, second copy.

### Tests
The suite is effective where it looks. The latest weekly mutation run (51701245170, at e61ea2a) killed 16,325 of 19,447 changes (84%); 2,424 survived, 648 timed out and 50 had no test. About 1,039 survivors change only text. The most survivors are in `data_files` and `loading/building` (350 each). My own sample of statement deletions and negated conditions in five service and run files is in `mini_mut.log`: 24 of 24 were killed. So the gap is missing scenarios, not weak assertions.

Tests are 85,563 lines against 43,531 in `src`; `test_conventions.py` alone is 2,238. Duplication is low in `src` (126 repeated lines of 34,423) and moderate in the interface (565 of 19,424, mostly `PlanScreen.tsx` and `CanvasScreen.tsx`, which M23a already merges). The interface files to split next are `DataScreen.tsx` (1,468) and `CanvasScreen.tsx` (1,345).

## Future state
Add a short "ready for strangers" ticket to the beta checkpoint: SWE-1 to 4, 6, 7, 8 and 11. Most are small, and testers would otherwise report confusing symptoms that nobody can diagnose. Put run deletion before M26, because studies multiply runs. Do not start another broad hardening milestone; the input boundary is good enough for a beta. M28's HTTP transport for MCP and any remote access mode reopen the token design, so each needs a written threat model first. Remote access does not exist today, and Settings says so.

## Packages
| Package | Advice | Source |
|---|---|---|
| FastAPI 0.168.3, Starlette 1.10.0, uvicorn 0.58.0, Pydantic 2.14.4 | Keep. Versions are from `uv.lock`; I did not check for newer ones or re-check licences | `uv.lock` |
| pip-audit, npm audit, cargo audit | Keep the weekly job | `scripts/audit.sh` |
| mutmut 3.8.1 | Keep, and widen its scope (SWE-13) | `.github/workflows/mutation.yml` |
| GitHub secret scanning | GitHub says it runs free on public repositories, but the API reports it disabled here: the owner should check | [GitHub docs](https://docs.github.com/en/code-security/secret-scanning/introduction/about-secret-scanning), opened 2026-12-25 |
| GitHub private vulnerability reporting | Turn on with `SECURITY.md` | [GitHub docs](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/configuring-private-vulnerability-reporting-for-a-repository), opened 2026-12-25 |
| A crash-reporting service | Do not add; a saved report file fits the no-telemetry promise | |

## Journeys
| Persona | Task | Done when |
|---|---|---|
| Any | Install a new version while the old one is still running | The new version opens, or the app says what it is waiting for |
| Tester | Report a problem | One button saves a file they can read first, with version and logs |
| Researcher | Keep a project in Git and pull a colleague's change with the app open | The change appears for review, and undo does not remove it |
| Student | Run out of disk space during a run | The app says so, the run ends as failed, and space can be freed in the app |
| Consultant | Receive version 2 of a project they already have | Both can be opened, or one replaces the other knowingly |
| Contributor | Fix a small bug without knowing the owner's setup | One page takes them from clone to a green check |
| Security researcher | Report a hole privately | `SECURITY.md` names a private channel and a response time |

## Not checked
- The interface was not driven in a browser, and the desktop shell and AppImage were read, not run.
- A real hung network mount; a named pipe stood in for it.
- A real SSH host. The command construction was read only.
- Windows and macOS.
- The cause of the failed `main` run 51719776032 (f8d30eb, after the reviewed commit): `e2e/file-drop.spec.ts` fails there.
- Known vulnerabilities in dependencies: I did not run the audit.
- Hostile engine packages, which run as code by design (see ARC-8).
