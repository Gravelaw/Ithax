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

- **A pre-release at every close.** When a milestone's closing PR has merged, that merge
  commit becomes the pre-release `v0.2.0-alpha.<n>`, with the AppImage of its CI run. It is
  not announced. The compatibility promise binds released versions only, and an alpha or a
  beta is not one. `v0.2.0-alpha.1` is M23's close (#549, merge commit 79bf9af), with the
  AppImage of that commit's CI run, 49986834136. The count goes on from there, one for each close in the
  order the closes merge.
- **Who cuts them.** The owner approved the orchestrating session doing the releases on
  2026-12-17: "Can you do the releases? I approve of you doing it." The platform blocks it:
  the API answered 403 ("Creating, editing, or deleting releases is not permitted for this
  session type") and a tag push was refused. So the work is in two parts. The orchestrating
  session prepares each release: it checks the closing commit's CI run, downloads the
  artifact and verifies its SHA-256, and writes the release notes. The owner creates the
  tag and the GitHub pre-release from those files, in GitHub's interface or with their own
  credentials.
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
- **v0.1.0 (owner approval, 2026-12-17; it replaces the default first applied here, "not
  tagged").** `v0.1.0` is tagged at `release/0.1` a9944f7 (#103): the orchestrating session prepares
  it and the owner publishes it, as above. The
  CI artifacts of that commit have expired and GitHub refuses to re-run a run more than a
  month old, so the AppImage is attached to the release only if it can be rebuilt from that
  commit; the release says which. #102's hands-on checks are still asked of the owner at
  the beta, and the owner has said they will test once the release is made.
- **Outside bug reports at v0.2.0 (default applied).** Not opened: C9 stands until Phase 4.
  The trademark search (C8) and the lawyer's licence review (F4 of the owner decisions) have
  lead time and are asked of the owner now, on #102.
- v0.2.0 itself is M29's, after the owner's checks, as before.

## Consequences

- The guide's "Milestones" gains "Pre-release tags" and "The beta checkpoint", and the
  `close-milestone` skill gains the tag step.
- No session tags or publishes: the platform refuses both. If that changes, the owner's
  approval of 2026-12-17 already covers the orchestrating session doing them.
- A build-time scan of bundled licences (#322, item 10) is wanted before the beta is given
  to anyone outside; it is tracked as an issue in the beta's milestone.

## Dependencies added

None.
