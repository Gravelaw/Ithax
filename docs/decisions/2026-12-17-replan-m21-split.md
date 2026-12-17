# M21 is cut and split into M21, M21a and M21b

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session ("go with the
recommendations made by the agents", with the list of what M21 still finishes). Supersedes
reading 3 of `docs/research/phase-2-milestones.md` ("the interface follow-ups are one
milestone").

## Context

The plan review of 2026-12-17 (`docs/research/reassessment-2026-12-17/plan-and-specs.md`,
F2) found that M21 is not a milestone: about 30 unrelated items, no acceptance row tagged
M21 in any spec, 39 merged PRs titled `M21:` between 2026-12-06 and 2026-12-15 (`gh api -X GET search/issues -f q='repo:Gravelaw/Ithax is:pr is:merged in:title "M21:"'`, titles that start with `M21:`, read 2026-12-17), and seven
features, five bugs and three follow-ups still open. Its PRs share `docs/specs/3-desktop-app.md`,
so each merge sent the others back through merge and review
(`docs/decisions/2026-12-13-coding-session-practice.md`).

## Decision

- **M21 finishes** #117 (PRs #539 and #543), #111, #511, #512 and #515, then its
  stabilisation ticket and its close-out. What is merged stays M21's: #260 to #268, #272 and
  the walkthrough's #413 to #427. #516 (a flaky e2e test) goes to M21's stabilisation
  ticket; #524 is M23's (#547).
- **M21a, Run monitor, results and the remote target in the app:** #116 (decided by #545),
  #269 (decided by #548 on 2026-12-17: option A, a `convergence` table the service computes; its record lands in M21a's first PR, as #545's does), #270, and the remote host in Settings with the target beside Run
  (plan review F3; M22's summary left it to "M21's screen" and no issue tracked it).
- **M21b, editing indexed models and the review follow-ups:** #118 at option A of #546 (a
  set's members, a table's cells, an indexed decision's bounds and type), and #506, #507 and
  #508. The term editor and Diagram editing (#546's options B and C) are a follow-up issue
  that does not gate Phase 2.
- **#271** (the shell's capabilities, plugins and folder picker) is M27's.
- M21a and M21b each get tagged acceptance rows in spec 3 before they start.

The owner's list differs from the plan review's table in two places, and the owner's list
decides: #111 stays in M21 (the review had it in M21a), and #511, #512 and #515 stay in M21
(the review had them in M21b).

## Consequences

- The guide's M21 row is rewritten and the rows M21a and M21b are added; every code the old
  row named is still named in a row (`tests/test_phase_2_milestones.py`).
- M21a is built after M23a and M21b after M21a
  (`docs/decisions/2026-12-17-replan-milestone-order.md`).
- `docs/STATUS.md` gets M21's row at its close, and M22's row says that the remote target is
  not yet in the interface.

## Dependencies added

None.
