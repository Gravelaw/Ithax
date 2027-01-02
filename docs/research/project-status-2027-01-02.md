# Project status by phase and milestone, 2027-01-02

A snapshot that the owner asked for on 2027-01-02; it is not updated. The current state is in
`docs/STATUS.md`, every issue in `docs/TREE.md`, and the plan in `docs/specs/build-guide.md`.

- **Counted from:** the issues, pull requests and milestones of the GitHub API on 2027-01-02, with `main` at
  c9acd1f, and the rows of the build guide's "Milestones" table. Pull requests are not counted as tasks.
- **Work is paused** since 2026-12-28, at the owner's word.

36 of the 66 planned milestones are done. The beta checkpoint and 12 milestones remain before release 1.0. Another 18
are not part of it: M38 is next of these and may run beside 1.0's milestones, and the other 17 follow the release.

## Overall

| Part | Milestones done | Milestones left | Open tasks |
| --- | --- | --- | --- |
| Phase 1: core app (M0 to M11) | 12 | 0 | 0 |
| Phase 1a: fixes and first release (M12 to M16) | 5 | 0 | 2, in the beta |
| Phase 2 and new domains, built so far | 19 | 0 | 3 left over (#558, #766, #767) |
| Beta checkpoint | not a milestone | the checkpoint | 16 (15 done) |
| Release 1.0 | 0 | 12 | 61 |
| Not part of release 1.0 | 0 | 18 | 25 |
| The GitHub milestone "Later: not placed yet" | none | none | 19 |
| No GitHub milestone, Phases 3, 3a and 4 included | none | none | 28 |
| **Total** | **36** | **30** | **152 open, 453 closed** |

The two tasks of Phase 1a are counted once, in the beta's 16. The work left is larger than 152 tasks: many later
milestones hold only a parent issue until they are planned in detail.

## Done

Effort is the number of merged pull requests whose title starts with the milestone's number (`AKS` for Phase 1).

| Phase | Milestone | What was built | Pull requests |
| --- | --- | --- | --- |
| 1 | M0 to M11 | Model format, process simulation, optimization, service, assistant access, findings, interface, ten templates, Linux package | 64 |
| 1a | M12 | Setup, and the rename to Ithax | 20 |
| 1a | M13 | Correctness | 19 |
| 1a | M14 | Data safety, MCP and limits | 7 |
| 1a | M15 | Usability | 15 |
| 1a | M16 | Release work and the AppImage | 8 |
| 2 | M17 | Setup and research | 19 |
| 2 | M18 | Simulation statistics | 5 |
| 2 | M19 | Process constructs | 13 |
| 2 | M20 | Nonlinear and multi-goal optimization | 18 |
| 2 | M21 | Data import and the walkthrough fixes | 48 |
| 2 | M22 | Runs on another machine over SSH | 11 |
| 2 | M23 | System dynamics, agents and chained models | 22 |
| 2 | M23h | Limits on outside input, and a faster gate | 56 |
| 2 | M23i | Interface feel: panes, motion and charts | 23 |
| 2 | M23a | Canvas for every model domain | 18 |
| 2 | M23f | Fixes for wrong answers | 11 |
| 2 | M21a | Run monitor, results, PDF report, remote target in the app | 18 |
| 2 | M21b | Indexed plans edited on screen | 8 |
| 2 | M21c | First use | 33 |
| 2 | M24 | Reliability, inventory and workforce calculators | 11 |
| 2 | M35 | A new domain is a folder | 7 |
| 2 | M33 | Vehicle routing | 6 |
| 2 | M36 | Statistics, quality and money calculators | 9 |
| 3 | M37 | Machine parts and rolling calculators | 6 |

Another 68 merged pull requests are documents, specs and the Windows preview (#833), which makes 543 in all.

## Left before release 1.0, in build order

Effort in this table and the next is an estimate from each milestone's scope and the size of similar finished ones. It is
not measured. A star marks a milestone that is not broken into detailed tasks yet.

| Milestone | Open tasks | Effort | Hardest part |
| --- | --- | --- | --- |
| Beta checkpoint (#556) | 16 | Medium | A full disk (#812), upgrades (#815), the access token on a shared computer (#832), the second walkthrough |
| M24a Process models for real projects (#851) | 8 | **High** | Times by item, preemption, several resources for a task, costs |
| M24b Movement: travel, conveyors and tanks (#904) | 1* | **High** | Conveyors and tanks |
| M26a Plans you can vary (#852) | 6 | **High** | Typed formulas, parameters and scenarios |
| M30 Planning templates (#624) | 3 | Medium | The detailed planning spec (#629) |
| M23b Editing at scale (#850) | 4 | **High** | Sub-models and the replay of a run |
| M26b Blending modules and recipe sheet (#855) | 2* | **High** | Six modules and the recipe sheet |
| M26 Design studies and surrogates (#288) | 13 | **High** | One study interface for all models, calibration, surrogates |
| M26c Industry packs (#857) | 1* | Medium | One person of each trade who tries the pack |
| M31 Scheduling (#625) | 1* | **High** | A new engine, and a Gantt view usable at 2,000 operations |
| M27 Windows installer (#106) | 3 | Medium | Installer tests and signing |
| M28 MCP hardening (#275) | 8 | Medium | Every Phase 2 feature open to assistants, with a parity test |
| M29 Release (#276) | 11 | Medium | Help, accessibility and the final walkthroughs |

## Not part of release 1.0

Until release 1.0 is out, one milestone of these lanes may run beside its milestones, and M38 is next. The others
follow the release.

| Lane | Milestone | Open tasks | Effort |
| --- | --- | --- | --- |
| Calculators and data | M38 Alloys and gases (#907) | 1* | Low |
| Calculators and data | M34 Forecasting (#628) | 1* | Medium |
| Calculators and data | M40 Learn from a table (#909) | 1* | Medium |
| New domains | M41 Pipe networks (#910) | 1* | Medium |
| New domains | M39 Projects and staff rosters (#908) | 1* | Medium |
| New domains | M32 Larger indexed models (#626) | 1* | **High** |
| New domains | M43 Energy systems (#912) | 1* | Medium |
| New domains | M25a Multibody models (#557) | 1* | Medium |
| New domains | M44 Spread through a network of contacts (#913) | 2* | Medium |
| Installed engines | M51 Add-ons (#920) | 1* | **High** |
| Installed engines | M25 Physical models (#287) | 6 | **High** |
| Installed engines | M42 Controllers and their settings (#911) | 2* | Medium |
| Installed engines, physics | M45 Will this part hold? Simple shapes (#914) | 1* | **High** |
| Installed engines, physics | M46 Your own part in 3D (#915) | 1* | **High** |
| Installed engines, physics | M47 Shake, buckle, overheat (#916) | 1* | Medium |
| Installed engines, physics | M48 Parts pressed together, and yielding (#917) | 1* | **High** |
| Installed engines, physics | M49 Flow and pressure loss (#918) | 1* | **High** |
| Installed engines, physics | M50 Cooling with a heat sink (#919) | 1* | **High** |

Phase 3a (performance, #67) and Phase 4 (cluster target, release and community, #68) have no milestones yet, and no
estimate. Their open tasks are in the 28 without a GitHub milestone, but for #127, which is in the beta.

## Waiting on the owner

| Item | When |
| --- | --- |
| The word to continue | It blocks all the work above |
| Two decisions, #766 and #767 | Their defaults apply on 2027-01-07; #767 looks out of date, because the outline it asks about is built (#581) |
| The name and trademark search, and the lawyer's licence review (#102) | Asked for now; both come before a build goes to outside people |
| The other hands-on checks (#102), the measurement on a low-tier computer (#127), and testers (#828) | During the beta |
| The tags: v0.1.0 (#103) and each pre-release (#558) | The owner's choice; they hold up no milestone |
| Whether the Windows installer is signed, and with whose certificate (#106) | Before M27 |
| Terms for open contributions (#131) | Phase 4 |

## Nightly run

The nightly run on c9acd1f failed on 2026-12-29 (run 52525772112, job `perf`) and on 2026-12-31 (run 52966329847, job
`package`), and passed on 2026-12-30 (run 52747398854) and 2027-01-01 (run 53142830866). The code was the same in all
four. The cause is not known; #1011 holds the reports.
