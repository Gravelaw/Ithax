# Blocking questions go to a judge; M16 closed with #102 and #103 waived

## Status

Accepted, 2026-12-03, M17. Owner decision, relayed by the orchestrating session
(session_018jPUe78XZp6pL9gSeVhYpG). The owner may overrule any verdict given under it.

## Context

Guide rule 5 sends each blocking question to the owner as an "Owner decision" issue with a
recommended default that applies two days later (owner decision F8). The owner's
instructions for M17, of 2026-12-03, change who answers them, and close M16.

## Decision

- **A judge answers blocking questions.** The owner delegates rule 5's blocking questions to a
  judge, Claude Fable 5.2 at medium effort, run by the orchestrating session. A session files
  each question as before (options, a recommended default, what it blocks, a default date two
  days out) and sends the issue number to the orchestrator, which returns the verdict. Each
  verdict is recorded here as "Judge decision (owner-delegated, <date>)" with the judge's
  reasoning, and the issue is closed with a comment that cites its record. The owner may
  overrule any verdict; an overruling is a new record that supersedes it.
- **M16 closed by the owner with #102 and #103 waived (2026-12-03).** The owner skipped the
  #102 owner checks and the v0.1.0 tag (#103) to close M16, and told the orchestrator to start
  M17, which overrides rule 2's timing for it. #102, #103 and the `release/0.1` branch are
  left to the owner.
- **Priorities.** After M17's decision records (#244), the Python floor (#281), the research
  notes for M18 to M20 and their blocking questions, M18, M19 and M20 run as parallel
  sessions; the rest of M17 (#245 to #250, #252) runs alongside them.

## Consequences

- Readings (rule 5's reversible choices) are unchanged: a session takes the simplest reading,
  records it, and lists it in its summary.
- The first verdicts under this record: `2026-12-03-decision-record-layout.md` (#289),
  `2026-12-03-json-nesting-limit.md` (#290), and the nonlinear engine (#291), recorded with
  its trial note.
- The guide's rule 5 text is unchanged; the judge is how the owner answers for now.

## Dependencies added

None.
