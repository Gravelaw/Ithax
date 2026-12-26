# A broken engine extension is refused when it is found

## Status

Accepted, 2026-12-26, M35 (#816), from the expert council of 2026-12-25 (ARC-1, ARC-2), whose findings the owner
asked to have built. The new code, the route and the reserved names are readings (reversible).

## Context

An installed package with an engine of a new domain was offered by `GET /v1/engines`, and a model of that domain
then raised in the loader. A second engine for a domain made every model that names no engine E102, the shipped
templates included. An extension named `simpy` left both engines of that name out.

## Decision

- **Refused at discovery, with E103**: an unknown domain or component type, a type described otherwise than the
  catalogue does, and what was only logged before. The message names the package and its version.
- **The product's engine names are reserved.** An extension that takes one is not imported.
- **Every domain has a default engine**: `simpy`, `highs`, `pysd` and `mesa`. Another engine runs only the models
  that name it, so installing one changes no answer.
- **`GET /v1/engines/problems` lists the issues**, a route of its own, because `GET /v1/engines` answers an array
  whose rows keep their fields. Settings > Engines shows them.

## Consequences

- #604 lets a package bring a domain; its types are then known, and the same check applies to them.
- Two extensions of different domains can no longer share a type's name, so the check of #580 between adapters is
  replaced by the check against the catalogue.

## Dependencies added

None.
