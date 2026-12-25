# LAN: how several domains can be built at once (architecture and delivery seat, 2026-12-25)
Read at `520dd67`, with a full clone (1,142 commits), the heads of all 418 pull requests and 1,684 CI runs, with scripts and data in `/tmp/council2/work-lanes/` (the clone is deleted). Marks: **Ran** (measured today), **Read** (source named), **Judgement**. Sizes: **M = about one M23** (22 pull requests; most milestones from M17 on had 7 to 23).

## Answer
1. **Four lanes are possible, but not on today's code.** A new domain now changes 26 shared source files. One seam milestone brings that to none, or one or two when the domain adds a new kind of result or unit.
2. **Move the seam out of M31 and build it now, beside M23a.** M23a owns the interface and the seam owns the Python, so they share few files. What 1.0 holds does not change.
3. **About half of the conflicts are in documents, not code.** 105 of 215 conflicted merges since 4 December conflicted only in a spec's version line, its change list or `docs/TREE.md`. This is a two-pull-request fix and should merge first.
4. **Going from 2 to 4 milestones shortens 1.0 by about a third and everything planned by a fifth, or about 40% if one post-1.0 lane starts early. A fifth or sixth lane gains nothing in this plan.** The dependencies set that limit, not typing.
5. **CI, checked answers, the owner's decisions and outside testers do not multiply with lanes.** CI already queues with three milestones open.

## 1. What it cost before, and what a domain costs today
### LAN-1. Conflicts (Ran: every merge of `main` into a branch was replayed with `git merge-tree`)
| Period | Merges of `main` | Conflicted | Against another milestone | Only version line, change list or TREE | With product code |
|---|---|---|---|---|---|
| M18, M19, M20 together (4 to 5 Dec) | 110 | 55 (50%) | 39 | 12 | 25 |
| M21, M22, M23 together (6 to 17 Dec) | 146 | 90 (62%) | 53 | 55 | 20 |
| One at a time, mostly M23h (17 to 24 Dec) | 89 | 46 (52%) | 11 | 18 | 8 |
| M23i, M24, M23f (from 24 Dec, 22:00 UTC) | 48 | 24 (50%) | 22 | 20 | 3 |

- **"One at a time" did not stop conflicts.** It stopped those between milestones, but half of the merges still conflicted, because each pull request adds a line at the same place in the same spec.
- Files in conflict between milestones: spec 1 (61 merges), spec 3 (39), spec 2 (28), then the tests that repeat the format version (12 to 13 each), `model/migration.py` (11) and `model/schema.py` (9).
- Rule 6 has since stopped version numbers from colliding. The change list remains: 28 of the 30 places where specs conflicted in the last period lie in it.
- **Every format addition takes the next global number.** M24's two settings (0.19, 0.20) had to edit `migration.py`, `schema.py` and three tests that name the number (Ran: `1698b84`). Two lanes that add a setting collide by design.

### LAN-2. Hot files (Ran: 255 pull requests merged to `main` since 3 December)
Spec 3 was in 83, spec 1 in 64, `AGENTS.md` in 44, spec 4 in 38, `tests/test_conventions.py` in 35, `pyproject.toml` in 33, spec 2 in 31, `ui/src/api/types.ts` in 24, `CanvasScreen.tsx` in 18, `mcp/tools.py` in 19, `building.py` in 19, `runs/targets.py` in 19, `STATUS.md` in 16, `TREE.md` in 14.

### LAN-3. The true cost of a domain: M23's two, chaining left out (Ran: `git show --numstat`, 14 commits)
| Where | Files | Lines added |
|---|---|---|
| Their own files (adapters, checks, expressions, templates, tests) | 43 | 5,503 |
| **Shared Python source** | **26** | **1,409** |
| Shared interface files (mostly a generated fixture, 168 lines) | 6 | 206 |
| Specs, `AGENTS.md` and one README | 6 | 134 |
| Packaging, lock file and licence texts | 9 | 2,098 |
| Shared tests | 52 | 1,934 |

- The shared source, by lines added: `loading/building.py` 217, `catalogue.py` 184, `validation/experiments.py` 179, `references.py` 179, `validation/passes.py` 112, `schema.py` 97, `schema.json` 54, `validation/values.py` 52, `validation/_common.py` 41, `validation/structure.py` 36, `validation/warnings.py` 31, `units.py` 29, `edits.py` 29, `service/projects_store.py` 28, `runs/summary.py` 27, `model.py` 24, `validation/__init__.py` 16, `templates/package.py` 16, `loading/chain.py` 16, `streams.py` 12, `mcp/tools.py` 10, `service/templates.py` 10, then `migration.py`, `engines/adapter.py`, `service/engines.py` and `service/projects.py` with 2 or 3 each.
- About 20 of these are due to a missing seam. The rest (`units.py`, `streams.py`, stepped experiments) were real additions that a second stepped domain gets free. *Judgement.*
- **The count is still too low.** Neither domain can be drawn, so M23a's 20 open issues are part of their bill. Today a built-in domain's name is still written in about 27 Python files outside the engine folders and in 11 interface files (Ran: grep).

### LAN-4. M24 is the proof that a registry works (Ran)
| M24 work | Shared source files changed |
|---|---|
| Two settings on process blocks (#869, #870) | 8: `blocks.py`, `rules.py`, `catalogue.py`, `migration.py`, `schema.py` and three validation files |
| The first calculators, which built the registry (#867) | 3: `mcp/tools.py`, `service/app.py`, `strict_json.py` |
| **Reliability, then life data and fault trees (#880, #882)** | **0** |
| Inventory calculators with the first screen (#884) | 0 in Python, 7 in the interface, once |

After #867, a new calculator cost its own file, the package's list, one response fixture and one spec line. M24 as a whole added 7,128 lines in its own files and 309 in shared Python. That is the shape every domain should have.

## 2. The seam milestone
### LAN-5. Smallest set, in this order (sizes are Judgement)
| Step | What | Pull requests |
|---|---|---|
| a. Documents | One file per change in `docs/specs/changes/<spec>/<issue>.md`; the closing pull request folds them in. `TREE.md` and `STATUS.md` change only in a closing pull request. | 2 |
| b. Format number | One minor version per pre-release, not per setting. Tests read `FORMAT_VERSION`; a setting's `since` sits on its catalogue entry. | 1 |
| c. Guard (#816) | An unknown domain or a taken name is refused when found, and each built-in domain has a default engine. | 1 |
| d. `Domain` object (#604, wider) | Schema part, types, loading, checks, references, default model, experiment kind, summary shape and format range, found by entry point as engines are. All four domains move onto it. The proof is a package outside the repository that adds a domain and a block, and loads, checks, edits, runs and shows results with no core edit. | 4 to 6 |
| e. Results contract (first part of #606) | An adapter declares its tables and files by name and kind. Paging stays in M21a. | 1 to 2 |
| f. `SteppedAdapter` (#605) | Shared work folder, tables, progress, cancel and collect. | 1 to 2 |
| g. Spec text | `docs/specs/domains/<domain>.md` for each new domain, with its acceptance rows and issue codes. Specs 1 to 4 keep only the contract. | 1 |
| h. Interface (M23a's #580, #581) | The registry of notations and the read-only Outline; the same registry then answers for Results and Experiment, which M23a's rows do not say today. | 2 to 3, in M23a |

That is 11 to 15 pull requests outside M23a, so under one M. Steps a, b and c come first: they are small and help every milestone at once.

**Leave out of it:** paging, sub-models, expressions, links between domains (M26a holds them) and the engine installer. The installer (ARC-8) is a small milestone of its own, needed by M25 and physics only. **Layout.** `src/ithax/domains/<domain>/` holds the meaning, `src/ithax/engines/<engine>/` the adapter, `ui/src/canvas/notations/<domain>/` the drawing. The layers become model < domains < engines, and an import rule says that no domain imports another. A conventions test refuses a domain's name compared with a literal outside these folders.

### LAN-6. When: now, not in M31
- M24a and M26a both change `catalogue.py`, `building.py` and the validation files, and M26 needs one description of "parameters and measures" for every domain. All three come before M31, so with #604 in M31 they are written on the old code and then moved.
- Moving four domains costs least now. By M31 the model layer will have grown by three milestones.
- **The cost, plainly:** 11 to 15 pull requests before the beta, in the second slot. My schedule model gives no gain for 1.0 with two slots (8.0 against 7.5 steps, inside its error) and a small one with four (5.5 against 6.1). The reason to do it is everything after 1.0, and lanes that do not collide.
- **The risk is a changed answer in a working domain.** The gates are every benchmark's number unchanged, the model corpus still loading, and no behaviour change in a pull request that moves code.

### LAN-7. Shared files a domain touches afterwards (Judgement, checked against M24's registry)
| Kind | Today (M23, two domains) | After |
|---|---|---|
| Shared Python source | 26 | 0; 1 or 2 when it brings a new unit, statistic or result kind |
| Edited by hand | 4 specs, `AGENTS.md`, `pyproject.toml`, licence list | `pyproject.toml`, licence list, one line in `registry.ts`, one line in the spec index: **4** |
| Generated | `uv.lock`, package requirements, type fixture, typed API | `uv.lock`, package requirements, one fixture per domain: **2 shared** |
| Shared tests | 52 | About 3 inventories (licences, templates, documents that must never raise) |

So about 6 shared files that conflict by a line, plus 3 test lists, instead of the 99 of LAN-3. `uv.lock` will still conflict; it is made again with `uv lock`, never merged by hand.

## 3. Dependencies and lanes
### LAN-8. Graph of everything after M24 (Read: guide table, spec 6 Q10, the issues; "soft" is Judgement)
```text
SEAM ----+--> M21a (result tables) --+
M23a --> M21b -----------------------+--> BETA --> M24a (after #809) -----------+
M21c --------------------------------+         +-> M26a --> M30                 |
                                               +-> M23b --+                     |
                                               |   M26a --+--> M26b --+         |
                                               +-> M26 ---------------+--> M26c +--> M28 --> M29 = 1.0
                                               +-> M31 (needs SEAM) ------------+
                                               +-> M27 (after #848) ------------+
SEAM --> M33                      SEAM + M26a --> M34                 M26a --> M32
SEAM --> INSTALLER --+--> M25  (also M23a, M26; soft: M23b)
                     +--> P3-2 --> P3-3 --> P3-4 (also M21a) --> P3-5 (also P3-1)
SEAM + M21a + M23a --> M25a       M24 + M26 --> P3-1       P3-3 --> annexes B to I
```

- **Sequential by nature:** M23a, M23b, M26b, M26c (each stands on the last one's screen); P3-2, P3-3, P3-4, P3-5; BETA and M29; and any two milestones that change process blocks, or that change the plan format (M26a, M32).
- **Independent once the seam exists:** M31, M33, M25, M25a, P3-2, and the domains that the coverage seat found in no milestone (statistics, energy, pipes, control, choice). Its vertical slices D2 to D4 replace P3-2 to P3-4 inside the same lane and change nothing here.

### LAN-9. Lanes and what each owns
| Lane | Milestones in order | Owns (nobody else edits) |
|---|---|---|
| **1. Canvas** | M23a, M21b, M23b, M26b, M26c; then M25, M25a | `ui/src/canvas`, sub-model loading; the plan screens until M21b closes and again from M26b; later the physical and multibody folders |
| **2. Plans** | M26a, M30, M34, M32 | `engines/optimize`, `engines/nonlinear`, `domains/optimization`, `runs/chain.py`, and the plan screens during M26a; M34's own folder |
| **3. New domains and studies** | SEAM, M26, M31, M33; then statistics, energy, pipes | The model core during SEAM, then `domains/<new>`, `engines/<new>` and the `runs` files of studies |
| **4. Engines, then shapes** | INSTALLER, M24a, P3-1 to P3-5, annexes | `engines/process`, `domains/process`, `packaging/`, the environment manager, geometry and the 3D viewer |
| **Release** (a role, not a lane) | M21a, M21c, BETA, M27, M28, M29 | `ui/src/results`, `ui/src/monitor`, `mcp/`, `CHANGELOG`, `STATUS`, `TREE`, closing pull requests |

Release milestones count towards the number open at once. The **core** (`model/` except domains, `runs/targets.py`, `service/app.py`, `strict_json.py`, `tests/test_conventions.py`) has no lane. A change to it is its own small pull request, merged first, one at a time.

### LAN-10. Schedules
Ran: `work-lanes/sched.py`, a list schedule with Judgement sizes, one milestone at a time in each lane, exclusive files and the graph above. The total is 24 M. **A step is the time of one M. These are not dates.**

| Milestones at once | 1.0 closes at step | All closed at step |
|---|---|---|
| **2** (today's limit) | **8.0** | **13.0** |
| 3 | 6.3 | 11.3 |
| **4**, post-1.0 work after M29 | **5.5** | **10.5** |
| **4**, one post-1.0 milestone at a time started early | **5.5** | **7.5** |
| 6, same | 5.5 | 7.5 |

**Two at once.** (1) SEAM with M23a. (2) M21a with M21b, then M21c. (3) BETA. (4) M23b with M26a, then M24a. (5) M26 with M26b, M31, M30, M27. (6) M28, M26c, M29. (7) After 1.0: the installer with M33, then physics (P3-2 onward) in one slot, and M25, M34, M25a, M32 in the other.

**Four at once** (one row is a stretch of the schedule):

| Steps | Lane 1 | Lane 2 | Lane 3 | Lane 4 |
|---|---|---|---|---|
| 0 to 1.75 | M23a, M21b | Its slot does M21c | SEAM; its slot then does M21a | INSTALLER when a slot is free |
| 1.75 to 2 | BETA takes three slots, for fixes only | | | P3-2 as a preview |
| 2 to 3.75 | M23b | M26a, M30 | M26, then M31 | M24a, as soon as a slot is free |
| 3.75 to 5.5 | M26b, M26c | M27, M28 | M31, then M29 | P3-3 and on, as a preview |
| After 1.0 | M25, M25a | M34, M32 | M33, statistics, energy, pipes | P3-1, P3-4, P3-5, annexes |

### LAN-11. What the limit really is
| Limit | Evidence | What it means |
|---|---|---|
| **Dependencies** | At 4 slots the longest chain is reached: 5.5 steps to 1.0 | More lanes add nothing to 1.0 |
| **CI** | One full run is about 65 job-minutes in 13 to 14 jobs (Ran, run 51771938721). GitHub's free plan runs [20 jobs at once](https://docs.github.com/en/actions/reference/limits). A pull request takes 2.7 runs, plus one on `main`. | At most about 5 code pull requests an hour. The median pull request run was 15.0 minutes on the 24th (8 runs at once at most) and 25.8 on the 25th (up to 21): **it queues now** |
| **Review and merging** | 413 merges on 24 active days: 17 a day, best 43. Best days: 43 with M18 to M20 open, 41 with M23h alone. 92 pull requests since the 21st carry 2.0 review comments each, at most 6. | **History does not show that parallel milestones merged more.** The gain comes only if conflicts, reruns and queues fall |
| **The owner** | 46 owner-decision issues; closed after 4 hours at the median, 36 at the ninetieth percentile; 9 open today, five of them since the 17th, though `STATUS.md` cites three of those as decided (Ran) | Each new domain needs a planning note and several decisions. Decide them for a whole lane, one milestone ahead |
| **Outside people** | Nobody outside the project has used Ithax yet (Read: 1.0 decision) | Agents cannot supply this. If one person of the trade closes each domain, this becomes the slowest item |
| **Checked answers** | Rule 7 and #846 | A domain with no published answer does not start, however free the lane is |

### LAN-12. Past pace (Ran: first pull request opened to last one merged; elapsed time, idle days included)
- Alone: M17, 20 pull requests in 0.7 days; M23h, 57 in 3.2 days.
- Three at once: M18, M19 and M20, 7, 13 and 18 in 1.0, 1.3 and 1.4 days; M21, M22 and M23, 48, 12 and 22 in 15.5, 8.8 and 11.0 days, with almost no merges from the 7th to the 12th.
- Together now: M23i 23, M24 9 and M23f 4 so far, all inside half a day.
- 24 M of work at 13 to 22 pull requests each is roughly **320 to 530 pull requests**, against 413 merged so far. At the past 17 a day that is 19 to 31 active days of merging, whatever the number of lanes. This is a pace, not a promise: it leaves out outside testers, the owner's waiting time and engines that turn out not to work.

## 4. What can start before 1.0
### LAN-13. Safe early work
| Start | Work | Why it cannot delay 1.0 |
|---|---|---|
| Now | Research notes, engine trials, benchmark data for M33, M34, M25, P3-2; the #602 viewer spike | New files under `docs/research/`, light CI job only |
| Now | Planning spec (#629) and its owner decisions | M31 needs it anyway |
| After SEAM | One engine adapter with its benchmarks as a **preview**: M33 first (small, one wheel, own folder). The table above shows P3-2 instead, which gives the 7.5; M33 is the safer first try. | Own folder, own test shard, not in the package |
| After M24 | P3-1's calculators, if the owner lifts #315's wait for M29 | They use M24's registry: no shared source |

**Preview means:** the `Domain` object says `maturity: "preview"`; the app and MCP hide it unless a setting is on; the release package leaves out its engine; its format is not covered by the compatibility promise; the front page does not name it. Without such a flag, do not start one.

### LAN-14. Risks
| Risk | Evidence | Guard |
|---|---|---|
| Half-built domains in a release. This has happened. | M23's two domains shipped in two alphas and still cannot be drawn; M22 was "done" with no way to reach it (drawbacks, row 3) | The flag above; at most two previews open; a preview that misses two pre-releases is finished or removed |
| Maintenance of each engine | Two grouped dependency updates (#682, #720) are open; M24's six inventory calculators added 652 lines to the lock file | An engine is an optional install; a yearly check: used, maintained, licence unchanged, or dropped |
| Test time grows with domains | Runs rose from about 10 minutes (3 December) to 25.8 today; after M24's first merges the nightly fuzz run no longer fitted its 20 minutes (#891, #894) | A pull request in one domain's folders runs that domain's shard, the contract tests and lint. `main` and the closing pull request run everything. A domain's shard has 5 minutes |
| Early work takes reviewers and the owner from 1.0 | LAN-11 | Merge order: fixes for a red `main`, then 1.0, then previews |
| Four orchestrators | At 3 agents each that is 12 agents, and one pull request reviewed about twice | Start with three lanes. Open the fourth only when LAN-15's numbers hold |

### LAN-15. Go or stop, checked at each close
Open another lane only if, since the last close: under 20% of merges of `main` conflicted; the median CI run is under 20 minutes; no owner question is past its default date; no pull request waited more than a day for review. If two fail, close a lane before starting its next milestone.

## 5. Text for the build guide
Each line is the text to paste; the words in italics say where it goes.
- *Rule 2, replacing today's:* **Lanes.** Milestones are grouped in lanes ("Lanes" below), each with the folders it owns. One milestone is open in a lane at a time, in the lane's order. Two lanes may be open until the seam milestone closes, then three, then four when the opening test passes. A milestone that release 1.0 needs is always served first: for review, for CI and for the owner's time. A milestone starts when those it needs, named in its row, have closed.
- *New rule, ownership:* **One owner for each folder.** A pull request changes files of its own lane only. A change to the core (`src/ithax/model/` outside a domain, `src/ithax/runs/targets.py`, `src/ithax/service/app.py`, `src/ithax/strict_json.py`, `tests/test_conventions.py`) is a pull request of its own, with no feature in it, merged before the work that needs it. One such pull request is open at a time.
- *New rule, a domain is a folder:* **A new domain adds folders, not branches.** It adds `src/ithax/domains/<domain>/`, `src/ithax/engines/<engine>/`, `ui/src/canvas/notations/<domain>/`, `docs/specs/domains/<domain>.md`, its benchmarks, tests and template. Outside them it may change only `pyproject.toml`, the lock and package files, the licence list, the notation registry and the spec index. If it needs more, the seam is wrong: file that as a core change first. No code outside a domain's folders compares a domain's name with a literal.
- *Rule 6, replacing the sentence on the "Unreleased" list:* A pull request that changes a spec writes its dated line in a new file, `docs/specs/changes/<spec number>/<issue number>.md`, and never edits the spec's change list or version. The closing pull request moves the files' lines into the list, deletes the files and raises the version. The format's minor version rises once per pre-release: the first addition after a tag takes the next number and later ones share it.
- *Session procedure, added:* `docs/STATUS.md` and `docs/TREE.md` change only in a closing pull request. `uv.lock` is never merged by hand: take `main`'s file and run `uv lock`.
- *New rule, preview domains:* **Preview.** Work on a milestone after the next release may start early only as research, benchmarks, or a domain marked `maturity: "preview"`. A preview is hidden unless a setting shows it, is not in the package, is outside the compatibility promise, and is named on no public page. At most two are open. A domain leaves preview only when a user can build, run and read a model of it in the app.
- *"Milestones", added:* **Opening a lane.** Since the last close, under 20% of merges of `main` conflicted, the median CI run took under 20 minutes, no owner question is past its default date, and no pull request waited more than a day for review. The closing pull request states the four numbers.
- *Also:* `docs/agents/drawbacks.md` row 1 and `AGENTS.md` "Milestones" follow these. A conventions test and the import rule enforce the domain rule; the rest is checked in review.

## 6. Questions for the owner
1. **Seam before the beta, beside M23a?** Default: yes. It moves #604 out of M31, amends today's 1.0 record, and does not change what 1.0 holds.
2. **More than two milestones at once?** Default: three once the seam closes, four when the opening test passes. It needs a new instruction from the owner.
3. **One preview lane before 1.0?** Default: yes. It lifts #315's wait for M29 for that lane, and changes "one at a time" after 1.0.
4. **More CI at once?** GitHub's Pro plan runs 40 jobs instead of 20. Default: sort tests by domain first, and pay only if the queue stays.
5. **On 1.0 itself:** no question. I have no better content to propose. 1.0 is 14 of the 24 M, so its size is what keeps every other domain waiting; that is why a preview lane is worth having.

## Not checked
- The seam was not built. Its size and LAN-7's "after" column are estimates. I did not repeat ARC-1's failure; I read that `building.py` still looks up `COMPONENT_TYPES[domain]` directly.
- Replayed merges do not show how each conflict was resolved or how long it took, and a long-lived branch counts once for each merge. Milestones were matched to pull requests by title or branch name, so documents without a number count as another milestone. This raises the "one at a time" row.
- The schedule treats lanes as equally fast, sizes as known and outside waiting as zero. Its error is at least half a step, and it leaves out the new domains and the annex backlog.
- The brief says that M24 has closed; at 11:00 UTC #286, #784 and pull request #894 were open. Review time was not measured, only comments that carry a review.
