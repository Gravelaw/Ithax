# Archive

Documents that a later plan or decision replaced. They are kept as they were on the day they
were archived and are not updated. Nothing here is a rule or a plan; the build guide, the
specs and `docs/decisions/` are.

## How a document is archived

- Move it here with `git mv`, add a dated note under its title that says what replaced it,
  and add a row below.
- First search for its path (tests, `CLAUDE.md`, `AGENTS.md`, the skills, the specs) and
  update every reference that can change. `docs/DECISIONS.md` and the records in
  `docs/decisions/` cannot change: where they name the old path, leave a short note at that
  path that points here.
- Never archive a spec, a decision record or a session summary. A file a test reads is
  archived only together with the change to that test.

## What is here

| File | What it was | Archived | Replaced by |
| --- | --- | --- | --- |
| `phase-2-milestones.md` | The proposed Phase 2 milestone table of 2026-11-15, with what Phase 2 holds and the readings behind the order. The owner approved it as the guide's M17 to M29 rows (2026-11-16, and #240's default of 2026-11-18), and `tests/test_phase_2_milestones.py` kept its table equal to the guide's, so a change of plan was made twice | 2026-12-17 | The guide's "Milestones" table, in build order since the replan of 2026-12-17, and the records `docs/decisions/2026-12-17-replan-*.md`. The test now checks the guide's rows against the archived "What Phase 2 holds" and the Phase 1 review |

## Looked at on 2026-12-17 and left in place

| File | Why it stays |
| --- | --- |
| `docs/release/v0.1.0.md`, `docs/release/v0.1.0-owner-checks.md` | v0.1.0 is to be tagged at `release/0.1` a9944f7 (#103; the orchestrating session prepares it and the owner publishes it, `docs/decisions/2026-12-17-replan-releases.md`), and #102's checks are still open. The files stay until the release is published |
| `docs/release/phase-2-walkthrough.md` | The owner's guide to M18 to M20. The guide's Beta and M29 rows name it as the walkthrough script, and #601 rewrites it |
| `docs/research/spec-5-chrono.md` and its trial | MuJoCo replaced Project Chrono (#231), but the note is the evidence that decision cites, and `.github/workflows/spec5-trials.yml` still runs its trial |
| `docs/research/phase-1-review.md` | Read by `tests/test_phase_1_review.py` and `tests/test_phase_2_milestones.py` |
| `docs/research/ci-checks-job-time.md` | M23h's faster gate builds on its options (#573) |
| `docs/retrospective/proposed-agent-setup.md` | Applied at M12 and M17, but the guide and the code cite its items (P1 to P25) as the source of their rules |
| The other notes under `docs/research/` | Each is cited by a spec or a decision as its evidence |
