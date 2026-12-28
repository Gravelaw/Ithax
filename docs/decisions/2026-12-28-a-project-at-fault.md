# A fault in one project is that project's own

## Status

Accepted, 2026-12-28, the beta checkpoint (#556). Readings (reversible) made while building #844
and #1028.

## Context

Ithax could not start when one listed project was in a folder that cannot be written, and answered
nobody after about 40 looks at a folder that does not answer. A list that could not be read once
was taken as empty and then saved so. The councils of 2026-12-25 and 2026-12-26 reproduced each.

## Decision

- **A look at a project's folder is made in a thread of its own, with a time limit**: 2 s for the
  list, whose folders are looked at together, and 10 s for one project's use, which may have to
  wait for a save there. A read that hangs cannot be stopped, so a folder that is waited for
  longer than its limit gets no further look until the first one returns.
- **The list says which fault it is** (`problem`): `silent`, `missing`, `damaged`, `read_only`.
- **Three answers for a file of the service's own**: it cannot be read now (left as it is), it is
  damaged (kept aside, or refused), it is from a newer version (refused for a change). None of
  them lets the service write over it.
- **A damaged `projects.json` is made again** from the projects under the user data folder.
  Projects elsewhere are opened again by hand; the damaged file is kept.
- **A damaged `data/index.json` is no longer replaced by the next import.** This departs from
  spec 3 as it stood ("taken as empty", owner to confirm). The units a user declared are in that
  file alone.

## Consequences

- A folder that stops answering in the middle of a request keeps that request's thread until the
  system gives up. The next requests for that project are refused before they wait for it.
- A project prepared after the start may answer its first request a moment later than before.

## Dependencies added

None.
