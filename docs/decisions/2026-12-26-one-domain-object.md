# One Domain object for each domain

## Status

Accepted, 2026-12-26, M35 (#604). Readings (reversible), within the issue's own design.

## Context

A domain's name was compared in about thirty places: the schema, the checks, the edits, new projects, the run
summary and the interface. Each new domain (routing, scheduling, statistics on data) would have changed them all,
and the model layer imported the engines to learn which are installed, against the import layers.

## Decision

- Each domain is one `Domain` (`ithax.model.domain`), found by entry point in group `ithax.domains`, as engines are.
  Discovery is shared (`ithax.model.extensions`) and is in the model layer, since the loader needs the domains.
- A domain and the engine that runs it are separate entry points: a domain may have several engines (HiGHS and SCIP).
- The caller passes the installed engines to the loader. `engines=None` means that they are not looked at: only a
  domain that is not installed is E102. Every caller outside the model layer passes them, which a test checks.
- The names of component types stay unique over all domains, since `GET /v1/schema/components/{type}` finds a type by
  its name alone. A domain that takes another's type is left out.
- An extension's check that raises is E104 at `/domain` and stops the load: a model that was not checked is not run.
- `experiments=None` means that a model is solved once, as a plan is: a run names no experiment, and the answer is the
  engine's `Results.solution`.
- An extension's `Domain` is checked field by field when it is found, so that a mistake in it is one E103 and not an
  error in every answer that describes the domains. It cannot have `connections` or a program: how they load, and what
  checks them, is written for the blocks and variables of Ithax's own domains.
- `chain` stays outside: it is a file of models of other domains, not a kind of model.
- The interface keeps its own notations for the domains it draws, and reads `x-domains` for the others.

## Consequences

- The schema's part for each domain is generated from the object; for the four domains it equals the part it replaces.
- No model file, `/v1` field or benchmark number changes. `GET /v1/schema` gains `x-domains`.
- An extension's code runs in the service, so it is trusted as any installed Python package is.
- Vehicle routing (M33) can now add its model file (`docs/specs/domains/routing.md`).

## Dependencies added

None.
