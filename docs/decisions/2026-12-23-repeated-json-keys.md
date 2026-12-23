# A key written twice: one rule in `strict_json`, which every reader of a model file uses

## Status

Accepted, 2026-12-23, M23h. Reading (reversible), for #570.

## Context

Three readers had three rules. `read_json` keeps the last value of a repeated key. The model
loader refused one with E100 at each place, by its own hook. `ModelStore._parse` kept the last
value, so for a `model.json` changed outside the service `POST .../validate` said E100, while
`GET .../model` showed the last value and an edit saved the model without the others.

## Decision

- `strict_json.parse_json(unique_keys=True)` holds the rule. The loader and the store read a
  model file through it; `read_json` takes the same option, which the reader of a run folder's
  `model.json` gives (404 with E185) and a chain's and a template's do too. A conventions test
  makes a module that names the model file say at each read whether it takes such a key.
- The issues name the first 100 repeated keys, while their places and names come to at most
  65,536 characters, and one more counts the rest. A place holds every key above it, so naming
  all of them cost the square of the file: 237 KB gave 381 MiB (review of PR #688). Cutting a
  long path short was not taken: it would name a place the file does not have.
- `read_json` keeps the last value by default. Its other callers read files the product wrote,
  which hold no repeated key, or a request, whose readers never refused one. Refusing it there
  would change `/v1`, which #570 does not ask for.
- A stored `model.json` with a repeated key is E186 with those E100 issues, as one that is not
  JSON is. A whole model written with `PUT` replaces it.

## Consequences

- A project whose `model.json` was given a repeated key by hand opened before, with the last
  value, and is refused now until the key is removed from the file or the model is replaced. The
  file never loaded, so it could not be run.
- Two costs of the old hook are gone. It compared each repeated key with all those before it: a
  body of 0.8 MiB with 40,000 of them took 7.9 s, four times as long for twice as many. Its walk
  kept the path of every value still to visit, so memory grew by the depth times the width.
- A key repeated only deeper than 72 levels is reported as a file nested too deeply.

## Dependencies added

None.
