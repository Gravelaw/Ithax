# A last-edited time on Home

## Status

Reading (reversible), 2026-12-15, M21, #265.

## Context

#265 asks Home to show each project's last-edited time, served by the API, with an
end-to-end test of the order and the label (M9-14). Home already lists projects by when they
were last opened (#97). Neither the issue nor spec 3 says what "edited" covers, where the
time comes from, or whether the order changes.

## Decision

- `edited` is when the project's model was last saved: the modification time of its
  `model.json`, in the form of `opened` (ISO 8601 UTC to the millisecond, ending in `Z`).
  Every model write, from the interface, the assistant or a script, saves that file through
  `atomic_write`, so the time covers them all with nothing new stored. A rename, an opened
  time, a lesson step and a data import do not change the model, so they are not edits.
  Making the project writes `model.json` too, which is not an edit: `edited` is `null`
  while `model_revision` is 0, the model as it was made (review of #520). It is also
  `null` when the file cannot be read or the project is not available.
- Recent projects are ordered by the later of `opened` and `edited`, so a project the
  assistant changed comes up even if it was not opened since. Before, the order was by
  `opened` only.
- Each row says both: "Edited 13 Nov 2026, 09:30 · last opened 10 Nov 2026, 10:00", one part
  when only one is known, and "Created …" as before when neither is.

## Consequences

- `GET /v1/projects` (and every response that lists a project) gains `edited`; additive
  (F7), recorded in `tests/compat`.
- A file copied without its times, or a folder restored from a backup, shows the copy's time.
- If the owner wants "edited" to cover data imports or renames, or the order by opened only,
  the change is the time's source or `recentOrder` in `ui/src/screens/RecentProjects.tsx`.

## Dependencies added

None.
