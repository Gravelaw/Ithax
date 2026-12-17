# Pre-release tags at each milestone close, and a beta checkpoint

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session ("go with the
recommendations made by the agents": a beta checkpoint, and pre-release tags at milestone
closes). The parts marked "default applied" are for the owner to overturn.

## Context

The repository has no tag and no release (plan review F4). v0.1.0 has waited on the owner
since 2026-11-13 (#102, #103); `release/0.1` is a month and 15 format versions behind `main`.
The next planned release was M29. The one hands-on walkthrough of Phase 2 (#412) produced 15
defects in a day that the tests had not found.

## Decision

- **A pre-release at every close.** When a milestone's closing PR has merged, the
  orchestrating session tags that merge commit `v0.2.0-alpha.<n>` and publishes the AppImage of that commit's CI run as a GitHub pre-release. It is
  not announced. The compatibility promise binds released versions only, and an alpha or a
  beta is not one. The count starts at 1 with the first milestone close that merges after
  #550 (the PR that carries this record), whichever milestone that is. If M23's close
  (#549) merges before #550, it is outside the count and is tagged `v0.2.0-alpha.M23`.
- **One walkthrough per alpha.** An agent walks the milestone's new feature in that build
  and files what it finds.
- **The beta checkpoint, `v0.2.0-beta.1`,** comes after M21c: the stepped domains are drawn,
  the remote target is in the app, and the product review's High findings are fixed. It is a
  stabilisation ticket and a tag, not a milestone. Its checks are the guide's "Beta" row:
  agent walkthroughs in the student and business-analyst roles on the four domains, the
  performance and package checks, and a half-day WSL 2 spike (install, reach Home, run a
  template, render a WebGL page) that tells M27 and Phase 3 early what the platform allows.
- **The owner's part at the beta**, asked for and not gating: the hands-on checks of #102
  and a one-hour low-tier measurement (#127). All performance figures so far come from the
  agent container.
- **v0.1.0 (default applied).** It is not tagged; #102's checks are asked for at the beta.
  #102 and #103 are the owner's and stay open, each with a comment that says this.
- **Outside bug reports at v0.2.0 (default applied).** Not opened: C9 stands until Phase 4.
  The trademark search (C8) and the lawyer's licence review (F4 of the owner decisions) have
  lead time and are asked of the owner now, on #102.
- v0.2.0 itself is M29's, tagged by the owner, as before.

## Consequences

- The guide's "Milestones" gains "Pre-release tags" and "The beta checkpoint", and the
  `close-milestone` skill gains the tag step.
- A tag needs a push right the coding sessions do not use: the orchestrating session makes
  it, or the owner where it cannot.
- A build-time scan of bundled licences (#322, item 10) is wanted before the beta is given
  to anyone outside; it is tracked as an issue in the beta's milestone.

## Dependencies added

None.
