# What the expert council of 2026-12-25 changes in the plan

## Status

Accepted, 2026-12-25, as a record of work the owner asked for: "Ensure that the council updates all
docs , gaps , fixes and finding both in docs/specs/designs as well as the GitHub issues / projects as
well. We will proceed on developement accordingly". The order of the milestones after the beta, and
what release 1.0 must hold, were left to the owner, who decided them later that day
(`2026-12-25-what-release-1-0-holds.md`).

## Context

The owner asked for a council of experts to review the whole application. Twelve seats and a critic
worked at `main` e61ea2a. The outcome and each report are in `docs/research/council-2026-12-25/`.

## Decision

- **Wrong answers come first.** M23f, "Answers you can trust", holds the reproduced faults that #786 and
  #787 do not. It is a fix sub-milestone worked as part
  of M23i, so M23i and M24 stay the two that run at once (`2026-12-25-m24-beside-m23i.md`).
  #781 and #782 wait for #786, because they change the same capacity code.
- **New rows in the guide's table:** M23f, M24a, M26a, M23b, M26b and M26c. The rows that were there kept
  their order in this step. M23b stands before M26b, because the modules use its sub-models.
- **After the beta, one parent issue for each new milestone.** Child issues are filed when the work starts,
  so that the list stays short enough to steer by.
- **Two rules on numbers that change** (#847 puts them in the guide): a bug fix may change a stored answer
  and is announced; a new rule is a new setting, and an existing file gives the same numbers.
- **Reading (reversible):** spec 0 names what Ithax does not try to be the best at, from the product seat's
  report. No domain leaves the scope.
- **Physics findings go to spec 6 and to #322,** not to new issues, until the owner orders Phase 3.
- **The journey map grows** from 17 to 52 journeys, each with the stage at which it can first be walked.

## Consequences

- 57 issues (#803 to #859) and six GitHub milestones were added, and 32 existing issues carry a note.
- The GitHub project board was not changed: the session's access does not reach it.
- Three questions wait for the owner as issues: #809, #848, and who may test and report (#126, #131).
- The council's agents simulated their roles. A finding about how people behave is a guess until #828.

## Dependencies added

None.

- 2026-12-25, M23i closed (#871): M23f, still open, takes M23i's place beside M24, so two milestones run
  at once as before. Reading (reversible); nothing else of its scope or order changes.
