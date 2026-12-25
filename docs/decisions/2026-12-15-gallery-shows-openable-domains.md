# Home's gallery lists only the templates the interface can open

## Status

Accepted, 2026-12-15, M23 (#442, review of PR #537). This is a reversible reading (guide rule 5),
made by the orchestrating session. Follow-up: #538, "The interface cannot draw system
dynamics or agent models", unscheduled.

## Context

PR #537 adds two templates in spec 5's domains: Drug infusion (`system_dynamics`) and
Epidemic among people (`agent`). Spec 3 and spec 4 said Home's gallery lists every template
of `GET /v1/templates`, and "Start the lesson" opens the new project on the Canvas. The
interface's `Domain` is `process | optimization`, and the Canvas sends every domain but
`optimization` to the process Canvas. A system dynamics or agent model is linked through
its components' settings (`from`, `to`, `population`), not through `connections`. Opened
there, its stocks, flows, population and transitions would be drawn as unconnected process
blocks, with no stock-and-flow arrows, under a lesson about that structure. `GET
/v1/templates` gave `template.json` as written, which names no domain, so the interface
could not tell these templates apart.

## Decision

1. `GET /v1/templates` and `GET /v1/templates/{tid}` add one key to each `template.json`
   object: `domain`, the domain of the template's model. This is an added field, which the
   `/v1` compatibility rule allows, and its shape is recorded in `tests/compat/api/v1/`.
   `list_templates` passes it on, and its description names it.
2. The interface lists in Home's gallery only the templates whose `domain` is one of
   `OPENABLE_DOMAINS` (`ui/src/api/types.ts`, beside `Domain`): `process` and
   `optimization`. A template without a `domain` counts as `process`, as a model without
   one does. #538 widens that constant when the Canvas can draw another domain.
3. The two spec 5 templates stay in `templates/`. The service and `list_templates` serve
   them, and `create_model` starts a project from them, so an assistant can still use them.
   Only the gallery leaves them out.
4. The end-to-end tests count and name the gallery's cards from `GET /v1/templates`,
   filtered by the same rule (`ui/e2e/gallery.ts`), not from a number of their own.

## Consequences

A student does not see the two spec 5 templates in the interface until #538. The gallery
stays at Phase 1's ten. Spec 3 1.31 and spec 4 1.15 say so.

Not chosen: listing them with a spec 4 line saying the Canvas cannot draw them yet, since a
lesson that opens on a misleading diagram teaches the wrong structure and the owner is
about to use the app; and a `domain` key in `template.json`, which would repeat what the
model says and need a loader check that the two agree.

## Dependencies added

None.

## Later

- 2026-12-25 (#587, M23a, for #538): the Canvas draws `system_dynamics` and `agent` models, so Home
  lists the two spec 5 templates and all twelve are shown. What can be opened is read from the
  registry of notations (`isDrawn`), not from `OPENABLE_DOMAINS`, which is gone. The rule stands for
  a template of a domain that no canvas draws.
