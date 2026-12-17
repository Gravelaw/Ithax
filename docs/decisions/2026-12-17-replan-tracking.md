# Tracking uses GitHub milestones, labels and parent issues

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session.

## Context

The mapping of issues to milestones lived only in issue titles and the guide's rows; no
GitHub milestone was used on any issue (plan review F11). Several pieces of work had no row
and no issue: the remote target in the app, the interface for spec 5's domains, the
follow-ups of M19 and M22. GitHub's GraphQL API is refused in the sessions' environment, so
GitHub Projects cannot be read or written; REST can.

## Decision

- Each row of the guide's table from M21 on, and the beta checkpoint, is a GitHub milestone
  named `M<n> <title>` (the checkpoint: `Beta checkpoint v0.2.0-beta.1`), with a one-line
  description that points at the guide's row.
- Every open issue of Phase 2 is assigned to one. Phase 3 and Phase 4 issues keep their
  `phase:*` label and no milestone until those tables are set.
- Labels stay `phase:*` and `type:*`. A parent issue per milestone lists its sub-issues, as
  a task list and through the REST sub-issue API.
- A new issue names what happens or why, "Done when", its source, its labels and its
  milestone.
- An owner-decision issue takes the milestone of the work it blocks, and is closed with the
  path of its record.
- GitHub Projects is not used.
- A milestone is closed on GitHub when its closing PR has merged and its pre-release is
  tagged.

## Consequences

- The guide's Tracking convention says so; the skills `owner-question` and `close-milestone`
  each gain a line.
- The orchestrating session creates the milestones and assigns the issues over REST after
  this record's PR is open.

## Dependencies added

None.
