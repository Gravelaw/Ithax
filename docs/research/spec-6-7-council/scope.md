# Specs 6 and 7 v0.3 council: scope against spec 0 and the plan

Reviewer lens: scope. Does the draft move scope without an owner decision, leave items without a phase, or ask the owner the wrong questions? Commit reviewed: `0c7ced9` on `specs/spec-6-7-v0.3` (`docs/specs/6-physics-platform.md`, `7-physics-catalogue.md`, and its edits to `overview.md` and `build-guide.md`). Read on 2026-12-04.

How I checked:

- Sources: spec 0 v0.5 (phase table, users, success measures); `docs/specs/overview.md` and the build guide (rules 5, 6, 7, 10; "Known gaps"; "Session procedure"); `docs/research/phase-2-milestones.md`; `docs/STATUS.md`.
- Owner decisions in `docs/DECISIONS.md`: 2026-11-09 B4, B7, B9; 2026-11-13 B3, C3, C4, C10, D6, D18, F3, F4, F8, F18; 2026-11-16 #206 and #207; the 2026-11-18 defaults #231 to #240.
- Spec 5 v0.3 and the spec 5 scope council report.
- All `docs/research/spec-6-*.md` and `spec-7-*.md` notes. The annex C, annex D, rolling-mill and forming-friction notes are untracked, so I read them in the working tree.
- Issues #66, #121 to #126 and #191, read through the GitHub REST API.
- The draft's diffs: `git diff 0c7ced9~1 0c7ced9` for the overview and guide, and `git show main:` for specs 6 and 7 v0.2.

Line numbers refer to the files at `0c7ced9`. No other repository file was changed.

Severity: **blocking** means the spec cannot go to the owner as written. **Should-fix** means fix it in this PR. **Note** means record it, or fix it if cheap.

---

## What checks out

- **Phase placement.** Specs 6 and 7 stay Phase 3, built after Phase 2 (overview table). Nothing in the draft pulls Phase 3 work into Phase 2. The multibody 3D preview that v0.2 started "in Phase 2" is gone from spec 6, which matches #231's default (preview in Phase 3).
- **Researching the new domains was asked for, not invented.** Injection moulding, acoustics, lubrication and precipitation were a guide "Known gaps" row ("Research pass, then add to spec 7") and a spec 7 v0.2 research item. Adding catalogue rows is what spec 7 rule 5 asks for.
- **MuJoCo in place of Chrono in spec 7 is backed by a decision.** It rests on the default applied to #231 (DECISIONS 2026-11-18). It is not silent (but see F1 for what was lost).
- **F4 and F18 are respected.** CalculiX (GPL-2.0-only) and LAMMPS (GPL-2.0-only) run as separate processes. code\_aster is the cross-check engine, as F18 proposed. No Ithax code integrates a field (rule 7). Sketch is calculators and lumped models, which matches B7 item 1 and the calculator rule.
- **Linux first (B4) is respected in the research.** Every trial ran on Ubuntu 24.04. No engine binary is bundled ("Engine installation", line 156), which follows #236's precedent for OpenModelica.
- **A1 is respected.** "Detailed" now runs on "High or a remote target" (line 131) instead of v0.2's "cluster", so Phase 3 does not lean on Phase 4's Slurm target.
- **The number of questions is at the limit.** Exactly ten owner questions, at the guide's limit of ten (guide line 158). Each default applies two days after filing, which matches F8's cadence and spec 5's precedent (filed 2026-11-16, applied 2026-11-18).
- **The guide edits stay in the "How" column.** They touch only the "How" column of five "Known gaps" rows, which D18 lets a session change (guide line 163).
- **Spec 0 is not edited.** That is right: spec 0 keeps draft-and-approve (B2, C10).
- **The overview's change line is dated and names #121.**

---

## Findings

### F1. Phase 3 items that spec 5's decisions put "next to spec 6" have no home in spec 6 or 7

- **Severity:** blocking.
- **Location:** spec 6 "Scope" (lines 14–17), "Shared services" (line 28) and "Annexes"; spec 7 "Loads and forces" (lines 25–26) and "Changes" (line 234).
- **Problem:**
  - Spec 5 v0.3 (line 19) moves these items to Phase 3:
    - stepping engines together (libcosim);
    - pedestrians (JuPedSim, "next to spec 6's geometry", 2D polygons);
    - biomechanics (OpenSim);
    - fatigue and skill matching;
    - the multibody 3D preview "with spec 6's viewer";
    - contacts, conveyors and vehicles, with Project Chrono "considered then";
    - agent spaces and movement (spec 5 line 115).
  - The defaults applied to #231 and #237 (DECISIONS 2026-11-18) say the same.
  - Specs 6 and 7 v0.3 mention none of them. `grep -i` over both files finds no "pedestrian", "JuPedSim", "OpenSim", "preview", "spaces" or "libcosim". "Chrono" appears only in spec 7's change line, where it is removed.
  - v0.2's viewer row ("Started in Phase 2 for the multibody preview") was dropped with no line under "Changes in this version".
  - So items the owner's defaults placed in Phase 3 now sit in no Phase 3 spec. That is the drop F3 forbids ("New items go to Phase 3, Phase 3a or Phase 4").
- **Evidence:**
  - `docs/specs/5-systems-and-design.md:19, 28, 115, 147, 155, 166, 167, 193`.
  - DECISIONS "Default applied: MuJoCo replaces Project Chrono" (#231) and "workforce settings in Phase 2; pedestrians and biomechanics in Phase 3" (#237).
  - The v0.2 spec 6 line 22 (`git show main:docs/specs/6-physics-platform.md`).
- **Fix:**
  - Add a "Carried from spec 5 (Phase 3)" list under spec 6 "Scope". For each item, name the spec that holds it and the service it needs:
    - viewer: the multibody preview;
    - geometry: 2D polygons for pedestrians;
    - coupling: co-simulation beside preCICE;
    - for contacts and vehicles: Chrono or a CalculiX/OpenCourant contact model.
  - Keep a spec 7 row: "Contact-rich mechanisms and vehicles | Multibody with contact | Project Chrono (Phase 3, #231 option C, to try) | — | None".
  - Add a change line for the dropped viewer sentence.

### F2. Phase 3 has no milestones, and the sequential gate can stall every annex after C

- **Severity:** blocking (milestones are the owner's, D18).
- **Location:**
  - spec 6 "Acceptance tests" (lines 267–277), including "Each annex passes its benchmarks before the next annex's work starts" (line 276);
  - Q4's default (line 259);
  - the annex E end-quench benchmark, "Open: no openly licensed curve found yet" (line 228).
- **Problem:**
  - Guide rule 10 gates a milestone on acceptance rows tagged with it. No spec 6 or 7 row has a milestone tag, and the guide has no Phase 3 milestone table, so nothing here can gate any work.
  - Q4's default starts annex C only "after OpenCourant's first formal release", a date nobody controls. Line 276 then holds back annexes D to I. Annex D's orchestration also builds on annex C engines.
  - Annex E's gate contains a benchmark with no known answer yet, so annexes F to I would also wait on a data search.
  - The rolling template's Standard level needs annex C or D (line 204), so it waits too.
- **Evidence:** guide lines 18 and 103–140 (M0 to M29, nothing after); spec 0 line 43 ("The annex order is spec 6's letter order, A to I").
- **Fix:**
  - Propose a Phase 3 milestone table to the owner as a separate document, as `docs/research/phase-2-milestones.md` was. Suggested order:
    1. shared services;
    2. annex A with its first template;
    3. the remaining annexes in order.
  - Tag every spec 6 and 7 acceptance row with a milestone.
  - Replace line 276 with a per-annex gate: "an annex's milestone closes when its benchmarks pass". State only the real dependencies: D needs A (and C for explicit), I needs B, and coupling needs two adapters.
  - Let an annex whose engine is waiting (C) be skipped and come back, instead of blocking the letters after it.
  - Either drop the end-quench row from annex E's gate until a curve is found, or move it to "Research before building".

### F3. Q10 bundles five decisions, and its annex J part changes spec 0

- **Severity:** should-fix.
- **Location:** spec 6 Q10 (line 265); spec 7 "Acoustics (proposed annex J, Q10)" (line 127); the overview rows at lines 47 and 56 of the draft.
- **Problem:**
  1. Q10 holds five questions, each blocking something different:
     - annex order;
     - the rolling template;
     - a new annex J;
     - precipitation timing;
     - the hot-forming friction law.
     The owner cannot accept one and refuse another without rewriting the row.
  2. Annex J changes spec 0's "A to I" (spec 0 line 43). Spec 0 keeps the draft-and-approve step (B2; C10, "except as F3 below says for specs 5 to 7"), so a date-driven default should not amend it.
  3. The overview already announces annex J ("and annex J for acoustics proposed"), but spec 6's annex table, "the single place" the order is kept (spec 0 line 43), has no J row.
- **Evidence:**
  - `spec-7-unresearched-domains.md:117`: annex J, with options (a) J, (b) fold into G, (c) defer.
  - `spec-7-microstructure.md:82`: precipitation.
  - `spec-7-forming-friction.md:88`: friction.
  - `spec-6-rolling-mill-case.md:258`: rolling template.
- **Fix:**
  - Split Q10 into three questions:
    - **Q10a:** Phase 3 order and first milestones (with F2's table).
    - **Q10b:** annex J, with the note's three options and a phase in each.
    - **Q10c:** the rolling template and its milestone.
  - Move precipitation timing to annex E's questions before its milestone.
  - Move hot-forming friction to annex D's questions before its milestone. It is user-visible, but nothing built before annex D depends on it.
  - Draft the spec 0 sentence for the owner only once Q10b is answered.
  - Until then, add a "J (proposed, Q10b)" row to spec 6's annex table, or drop "annex J" from the overview's choices table.

### F4. The owner-decision table is not yet in the form the guide requires, and the issues do not exist

- **Severity:** should-fix.
- **Location:** spec 6 "Owner decisions" (lines 250–265).
- **Problem:**
  - Line 252 says the ten questions were "filed as GitHub issues on 2026-12-04". The Issue column holds placeholders (`#Q1` to `#Q10`), and no such issue exists: the newest issue is #302 of 2026-12-03, and no "Owner decision" issue concerns specs 6 or 7.
  - The guide asks each question to carry options, a recommended default, what it blocks, and its default date (guide line 157). The table has only a question and a default.
  - Several questions bundle choices, so "options" cannot be read from them: Q2 (five libraries), Q3, Q6 (three annexes), Q7 and Q10.
- **Evidence:** `gh api "repos/Gravelaw/Ithax/issues?state=all&sort=created&direction=desc"` (newest #302, 2026-12-03).
- **Fix:**
  - File each question with the `owner-question` skill: options (a), (b), (c), the recommended one, "Blocks: <the spec section or milestone>", and its date.
  - Add a "Blocks" column to the table.
  - Fill in the real issue numbers before the PR leaves draft, or write "to be filed" until then.

### F5. Ten questions hide about 38 blocking items: some are not blocking now, some blocking ones were decided silently

- **Severity:** should-fix.
- **Location:** spec 6 Q1 to Q10; the research notes' "Open questions".
- **Problem:** the notes list 38 "Blocking" items (`grep -c '\*\*Blocking'` over the spec 6 and 7 notes, summed). Folding them into ten keeps the count at the limit, but two ways it goes wrong:
  - **Asked too early.** Q1 (OpenFOAM line), Q4 (OpenCourant) and Q6 (engines for F, G, H) block nothing until annexes B, C and F to H start, which is months away.
    - An engine choice inside an annex is not one of rule 5's blocking kinds (user-visible answer, model format, `/v1`, platform, guide rule, milestone, convention).
    - The facts they rest on can change: OpenCourant's release status, preCICE's OpenFOAM adapter, DWSIM's upkeep.
    - A default applied on 2026-12-06 would fix them on stale facts.
  - **Decided without a question.**
    - The estimator row applies from 10,000 equations (line 272). The note calls this "Blocking (milestone acceptance)" (`spec-6-estimation.md:87`).
    - Licence acceptances named "Blocking" in the notes appear in no question and no DECISIONS record:
      - ROSS, pyroomacoustics and openCFS (`spec-7-unresearched-domains.md:119`);
      - PyRolL (`spec-7-machine-elements.md:123`);
      - Kratos's BSD-4-Clause advertising clause (`spec-6-annex-d-remeshing.md:86`);
      - Elmer's mixed LGPL/GPL expression (`spec-6-annex-g-electromagnetics.md:62`);
      - DWSIM's bundled Artistic-2.0, EPL and unlicensed parts (`spec-6-annex-h-flowsheets.md:50`).
- **Fix:**
  - Ask now only what blocks the first Phase 3 work (shared services and annex A): Q2, Q3, Q5, Q7, Q8, Q9 and Q10a to Q10c (F3).
  - Move Q1, Q4 and Q6 to "Questions before annex B / C / F–H's milestone". Record their current recommendation in the annex table as Proposed.
  - List the estimator threshold under "Readings" in DECISIONS.
  - Write the deferred licence items as "recorded when the annex adopts the engine", which matches the guide edit's own wording.

### F6. Q2 departs from F4, and contradicts spec 6's own "separate process" rule

- **Severity:** should-fix.
- **Location:** spec 6 line 146 ("Every annex engine runs as a separate process … whatever its licence"); Q2 (line 257); spec 7 line 116 (kawin "an engine").
- **Problem:**
  - F4 says: "Engine code is never copied or linked into Ithax."
  - Q2 proposes importing Gmsh (GPL-2.0-or-later), pycalphad (with LGPL-3.0 symengine libraries) and kawin in-process.
  - pycalphad is annex E's first engine, and spec 7 calls kawin "an engine: it integrates a size distribution". Line 146 forbids exactly that.
  - Q2 is rightly the owner's question. As written, though, the spec says two opposite things, and Q2 does not say it departs from an owner decision.
- **Fix:**
  - State in Q2: "departs from F4's 'never linked'; options: (a) in-process as listed; (b) each in a worker process; (c) Gmsh in a worker, the rest in-process."
  - Reword line 146: "unless a licence record allows import (Q2: pycalphad, kawin)".

### F7. New engines and domains are slotted into existing annexes without a question or a phase

- **Severity:** should-fix.
- **Location:** spec 7 "Lubrication" (lines 56–64), "Rolling" (line 141), "Acoustics" (line 132) and "Injection moulding" (lines 152–157); spec 6 annex table (lines 172–182) and install table (line 162).
- **Problem:** each of these widens an annex's scope beyond what spec 6's annex table says it "Covers".
  - **Lubrication goes to annex A** (structural and thermal), on two new engines:
    - Elmer's ReynoldsSolver. Elmer is annex G's engine and a 878 s source build, so annex A would need annex G's install route.
    - ROSS 3.2. It is in no table of spec 6: not the annex table, not the install table, not Q2 or Q3.
  - **PyRolL goes to annex D.** Annex D is defined as remeshing orchestration (spec 6 line 196). PyRolL appears in spec 6's install table but not in its annex table.
  - **pyroomacoustics** has no stated invocation.
  - **Injection moulding goes to annex I.** Spec 6's annex I "Covers" still reads "Casting, welding and additive manufacturing".
- **Fix:**
  - Add each engine to spec 6's annex table, "Then" column, marked "candidate, confirmed in the annex spec".
  - Add each to the install table, with its invocation.
  - Widen annex I's "Covers".
  - Write "Elmer ReynoldsSolver (with annex G)" so the cross-annex dependency is visible.
  - Or mark these rows "Phase 3, annex to be chosen" and leave the engine as a research lead.

### F8. Items left without a phase

- **Severity:** should-fix.
- **Location:** spec 7 lines 165–170, 150 and 103; spec 6 lines 116–123 and 205; spec 6 as a whole (Phases 3a and 4).
- **Problem:** the items below have no phase. F3 says new items go to Phase 3, 3a or 4.
  - **Machine elements: "A or Phase 2".** No Phase 2 milestone holds them: M24 is reliability, NIOSH, SPAR-H and workforce (guide line 133), and the Phase 2 table is approved (D18).
  - **Coil winding: annex "—".**
  - **Particles carried by a fluid:** no engine, no phase.
  - **Coupling: Open.** Q1's default defers it "until preCICE's adapter supports it", which is no phase.
  - **The prototype's ideas** (observations beside a run, assessment axes): "not proposed here".
  - **3D and field imports (D6, #123).** Spec 0's Phase 3 row has them. Spec 6 covers STEP only. VTK and HDF5 field import are not mentioned.
  - **Phase 3a (C4, F6)** gets nothing. Thread scaling and estimator calibration on the tiers (lines 113, 247) are performance work.
  - **Phase 4 (cluster).** The ParMETIS exclusion (line 166) means code\_aster and SU2 have no MPI build. That limits the academic user's "cluster execution" (spec 0 line 23) and is not said.
- **Fix:**
  - Machine elements: "A (Phase 3)", unless the owner adds them to M24.
  - Coil winding and particles in fluid: "Phase 3, after an engine is found, or dropped".
  - Coupling: Phase 3, after the first two adapters it couples.
  - Prototype ideas: one Phase 4 idea issue, or an explicit "not planned".
  - Field imports: one line under "Results" pointing at #123.
  - Thread scaling and tier calibration: Phase 3a.
  - Add a sentence: "MPI builds of code\_aster and SU2 wait for a ParMETIS-free build (Phase 4, cluster target)".

### F9. WSL 2 is respected in principle but not tested or gated

- **Severity:** should-fix.
- **Location:** spec 6 "Engine installation" (lines 154–166); "Results and viewer" (line 105); "Acceptance tests".
- **Problem:**
  - Until after Phase 3, Windows users run the Linux package under WSL 2 (#207). Spec 6's install routes have not been tried there:
    - a vendor apt repository, which needs root;
    - micromamba;
    - source builds that need compilers (Elmer, AdditiveFOAM);
    - DWSIM, a .NET program the user installs.
  - The notes say so:
    - `spec-6-annex-b-openfoam.md:170`: "Not tried: … WSL 2 itself".
    - `spec-6-viewer.md:95`: WebGL "under WSL 2" not tried.
    - The viewer note calls the WebGL question "Blocking (platform)" (line 85). In spec 6 it is only a research bullet.
  - Spec 5 has the matching row ("installs there with the documented steps | M27"). Spec 6 has none.
  - The post-Phase-3 native Windows build (#207) needs to know which engines have no Windows build. Spec 6 does not record it.
- **Fix:**
  - Add an acceptance row: "Each engine the environment manager installs installs and runs a benchmark under WSL 2 with the documented steps, and a vtk.js view renders in the Tauri window under WSLg | <first Phase 3 milestone> | agent on a WSL runner, else owner".
  - Add a "Windows build" column (yes / WSL only) to the install table.

### F10. No API, MCP or interface section (C6, and "without writing code")

- **Severity:** should-fix.
- **Location:** spec 6 as a whole; Q9 (line 264).
- **Problem:**
  - C6 says each feature ships with a thin API and MCP tool and a parity test.
  - Only the viewer's routes are named (Q9). Geometry, region naming, meshing, the material library, the estimator's refusal and the calculators have no route, no MCP tool and no screen.
  - Region naming by picking a face in the viewer was not tried (`spec-6-viewer.md:95`). The `pick` rule (line 44) depends on it.
  - The spec 5 council raised the same gap as blocking (S6). Spec 5 then answered it with a "Service and MCP" section and #234 item 6.
- **Fix:**
  - Add "Service and MCP" with one line per shared service: route, MCP tool, and whether `/v1` gains it (blocking at the milestone, as #234 item 6 did).
  - Add the acceptance row "each shared service has its `/v1` route and MCP tool with a parity test | <milestone>".
  - Add a research item: "face picking in vtk.js for `pick` regions".

### F11. The reference case fits engineers, not students or the C3 testers, and its adoption is not recorded

- **Severity:** should-fix.
- **Location:** spec 6 "Reference case: the rolling mill" (lines 198–205); Q10.
- **Problem:**
  - The only physics template named in specs 6 and 7 is "a single-stand cold rolling pass" on a four-high mill.
  - It suits spec 0's small-business engineer and the academic group (spec 0 lines 21–23).
  - It does not suit:
    - the student or self-learner;
    - the business analyst role that every phase's agent walkthrough plays (C1; M29 row);
    - C3's outside testers timed to a first template run (#126).
  - Its own validation is screening only: force −8.8 % to +6.5 %, slip +28 % to +54 % against Shao et al. (line 202).
  - The draft calls it "the owner's prototype". No DECISIONS entry or issue records that the owner asked for it to shape specs 6 and 7. `grep -ri physicroll docs/DECISIONS.md docs/sessions` finds nothing.
  - It already adds adapter-contract fields (line 144), result types (profiles, spectra) and ten spec 7 rows ahead of Q10.
- **Fix:**
  - Name a first, student-facing Phase 3 template in annex A, for Learn mode and the C3 test: for example, a bracket or cantilever imported from STEP, which is the #122 pipeline.
  - Put the rolling template after it (Q10c).
  - Record in DECISIONS, from the orchestrating session, that the owner supplied the prototype as a reference case.
  - Mark the forming-contract fields "from the rolling case, pending Q10c".

### F12. Issue #122 is not closed by this research

- **Severity:** should-fix.
- **Location:** issue #122 ("STEP to Gmsh to solver to viewer, both engines as separate processes; code\_aster as cross-check"); spec 6 line 103.
- **What is done:**
  - CalculiX ran the cantilever from a STEP re-import through Gmsh as a separate process (`spec-6-annex-a-calculix.md:141`).
  - code\_aster ran as a separate process (`run_aster`) on a Gmsh MED mesh with named groups. On an identical mesh it matched CalculiX to six digits (`spec-6-annex-a-code-aster.md:41-42, 90`).
  - The cross-check tolerance of 0.5 % is proposed (line 68).
- **What remains:**
  1. code\_aster never took the STEP path (its mesh was parametric).
  2. No result reached a viewer:
     - the vtk.js and three.js trials drew a made-up field (`trial_offscreen.py` line 3: "a made-up scalar field"), in headless Chromium and WebKit, not in the Tauri window;
     - the CalculiX `.vtu` came from ccx2paraview, which crashed on stresses (`spec-6-mesh-result-formats.md:45`).
  3. The Ithax `.frd` reader is proposed, not written (`spec-6-mesh-result-formats.md:71, 77`). Yet spec 6 line 103 reads as if it was checked ("an Ithax `.frd` reader checked against `.dat` values to six significant digits").
  4. code\_aster's frequency check used the cantilever, not the simply supported beam of the benchmark table. Spec 7 line 39's "within 0.26 % (code\_aster)" is that cantilever value.
- **Fix:**
  - Reword line 103 to "proposed: an Ithax `.frd` reader, to be checked against `.dat`".
  - Leave #122 open with the remaining steps, or close it and file a follow-up (below): one script from a STEP part through Gmsh, CalculiX and code\_aster (separate processes, same mesh), an `.frd` and MED reader, VTU, and vtk.js in the Tauri shell.

### F13. Annex C's benchmark lost its published answer

- **Severity:** note.
- **Location:** spec 6 benchmarks, line 224; v0.2 line 80 ("Cylinder impact on a rigid wall | Published final length").
- **Problem:**
  - Spec 0 principle 5 and success measure 2 ask for known answers from published benchmarks.
  - v0.3's annex C gate uses a code-to-code reference (13.11 mm) for the copper rod, plus a closed-form elastic bar. The Taylor test with a measured final length is only a research item (line 241).
- **Fix:** make the measured Taylor length the annex C gate. Keep the code-to-code value as a supplementary check.

### F14. The overview and guide edits: mostly consistent, three claims to correct

- **Severity:** should-fix.
- **Location:** `overview.md` lines 46, 47 and 52 at `0c7ced9`; `build-guide.md` line 41 at `0c7ced9`.
- **Problems:**
  1. **Overview line 52 overstates the trials.** It says "every annex engine but AdditiveFOAM was installed and run on a case with a known answer". By spec 6's own table and spec 7:
     - openEMS was not built;
     - IDAES was not tried;
     - DAMASK is Docs only;
     - code\_aster's `CALC_META` was not tried;
     - SU2's compressible and adjoint runs were not tried;
     - annex D ran field transfer only, not a forming loop.
  2. **Overview line 47** announces annex J, but spec 6 has no J row (F3).
  3. **Overview line 46** credits code\_aster as cross-check to #121. The source is F18 and #122.
  4. **Guide line 41** says specs 6 and 7 have "each section Specified, Proposed or Open". Spec 6 has no Specified section, and spec 7 marks rows by Evidence (Test, Ran, Docs, None), not by state.
- **What is fine:** the edits touch only the "How" column, which D18 allows. "The records are written when each annex adopts its engine" matches spec 5's practice (DECISIONS 2026-11-16, "added by the milestone that builds its feature").
- **Fix:**
  - "every annex's first engine but AdditiveFOAM; annex D's transfer only".
  - The J row (F3).
  - "(F18, #122)".
  - "spec 6's sections Proposed or Open, spec 7's rows by evidence".

### F15. Q5 changes a guide rule, but the draft already writes its default as fact

- **Severity:** note.
- **Location:** spec 6 "Scope" Out (line 17); spec 7 rule 6 (line 205); Q5 (line 260).
- **Problem:**
  - Q5 is rightly an owner question. It interprets guide rule 7, and D18 reserves rule changes to the owner.
  - Spec 6 line 17 already says "no Ithax code … transfers a field between meshes" as settled.
  - If Q5's default (scalar root finding through SciPy) applies, the guide's rule 7 text must change. A session may not change it (D18), and the draft does not propose the text.
- **Fix:**
  - Add "(Q5)" to line 17.
  - Draft the rule 7 sentence for the owner inside Q5's issue, so the default applies to a known text, as #251 did for P25.

### F16. The estimator constants do not yet feed the hardware table (B3)

- **Severity:** note.
- **Location:** spec 6 "Resource estimator" (lines 109–114); issue #125.
- **Problem:**
  - B3 (2026-11-13) settles the hardware table "after the Phase 3 engine work". #125 is open.
  - The CalculiX constants were fitted on the 4-core research container, not on tier-capped hardware.
- **Fix:** add a research item: "calibrate on the low and mid tiers (WSL-capped), feeding #125."

---

## Questions Q1 to Q10: verdict

| Q | Genuinely blocking now (rule 5)? | Form | Recommendation |
| --- | --- | --- | --- |
| Q1 OpenFOAM line | Not yet: it blocks annexes B and I only | Options implicit | Defer to before annex B (F5) |
| Q2 In-process libraries | Yes: it departs from F4 | Bundles five libraries | Keep; state the F4 departure; options per library (F6) |
| Q3 Installation | Yes: platform and packaging (WSL 2) | Bundles routes and ParMETIS | Keep; add a WSL 2 option and row (F9) |
| Q4 Annex C | Not yet: a milestone question for annex C | Fine | Defer; do not let it hold back D to I (F2) |
| Q5 Rule 7 | Yes: a guide rule, owner-only (D18) | Three sub-questions | Keep; attach the guide text (F15) |
| Q6 Annexes F, G, H | No: an engine choice inside later annexes | Bundles three annexes | Defer to each annex (F5) |
| Q7 Data and standards licences | Yes: what the library ships is user-visible | Fine | Keep |
| Q8 Model format | Yes | Fine | Keep; include `run.fidelity` values and E450 to W460 by name |
| Q9 Viewer `/v1` | Yes | Viewer routes only | Keep; widen to the shared services' routes, or say they come at milestone start (F10) |
| Q10 Phase 3 scope and order | Yes: milestones; and spec 0 for annex J | Five questions in one | Split into Q10a to Q10c; move two parts to annexes D and E (F3) |

No question asks a session to decide what the guide reserves to the owner. The issue is the reverse: Q5 and Q10 need owner-approved text in the guide and spec 0 that the draft does not supply.

## Follow-up issues Phase 3 needs (titles; `phase:3`)

1. Owner decision issues for Q2, Q3, Q5, Q7, Q8 and Q9, and Q10a "Phase 3 order and first milestones", Q10b "Annex J for acoustics: new annex, fold into G, or defer", Q10c "Rolling-mill template: whether and when".
2. "Phase 3 milestone table, proposed for the owner (D18)", with spec 6 and 7 acceptance rows tagged.
3. "Structures pipeline end to end: STEP to Gmsh to CalculiX and code\_aster to VTU to vtk.js in the Tauri shell" (the rest of #122).
4. "WebGL and vtk.js in Tauri's WebKitGTK window and under WSL 2" (the viewer note's platform blocker).
5. "Engines install and run under WSL 2: conda-forge, OpenFOAM apt, Elmer source build; Windows-build availability per engine (#207)".
6. "Spec 6 service and MCP: routes and tools for geometry, regions, meshing, materials, estimator and viewer (C6)".
7. "Face picking in the viewer for `pick` regions".
8. "Phase 3 items carried from spec 5: multibody 3D preview, contacts and vehicles (Chrono), pedestrians (JuPedSim, 2D geometry), OpenSim, co-simulation (libcosim), agent spaces" (one issue each, or one parent).
9. "A first student-facing physics template (annex A, from STEP) for Learn mode and the C3 testers (#126)".
10. "Licence records for Phase 3 libraries and engines when adopted: Gmsh, VTK, PyVista, vtk.js, pycalphad, kawin, Kratos (BSD-4), ROSS, PyRolL, pyroomacoustics, Elmer modules, DWSIM bundles".
11. "Annex C: Taylor impact with a measured final length as the gate benchmark".
12. "Annex E data: an end-quench curve, roll materials and a CC BY C–Mn hot flow-stress set".
13. "Annex I: AdditiveFOAM and ExaCA in the trials workflow".
14. "Annex G: openEMS waveguide cut-off; Annex H: IDAES flash or heater".
15. "Estimator calibration and thread scaling on tier-capped machines (feeds #125, B3; Phase 3a)".
16. "Rolling and lubrication calculators: read worked examples (Sims or Bland–Ford–Hill, Hitchcock, Wilson–Walowit, runner pressure drop)".
17. "Shigley worked examples re-read from a purchased copy" (owner action).
18. "Guide rule 7 text after Q5 (owner, D18)", and "Spec 0 annex sentence after Q10b (owner, B2)".
19. "Field import formats VTK and HDF5 in spec 6" (attach to #123).
20. "Prototype ideas: observations beside a run and separate assessment axes (`/v1`), placed in a phase or declined".
