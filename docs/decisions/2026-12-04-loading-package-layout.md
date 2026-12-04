# The model loader is a package: reading, building and the entry points

## Status

Accepted, 2026-12-04, M17. Reading (reversible), for #245 (retrospective P16 item 1).

## Context

P16 asks to split `model/loading.py` (1,709 lines at the split) "into reading (`load_text`),
building (`_Builder`) and the public entry points", keeping the public names where callers
import them.

## Decision

`ithax.model.loading` becomes a package, by the file's own section headers:

- `reading.py`: turning the file's text into JSON, with constants, overlong whole numbers,
  duplicate keys and nesting reported as E100 at their place;
- `building.py`: `_Builder` and its helpers, which convert every value of a document that
  passed the schema pass;
- `_common.py`: what both use, and the entry points too: `LoadResult`, the model's defaults,
  the type aliases;
- `__init__.py`: the docstring and the entry points `load_model`, `load_text`,
  `load_document` and `build_document`, with every public name. `load_text` stays an entry
  point: it calls the reading module, then `load_document`.

The move is mechanical, as for `2026-12-04-validation-package-layout.md`: every top-level
statement keeps its text (49 statements, each found verbatim in exactly one module), and
`reading` and `building` import only `_common`. `SeedSource` joins `__all__`, since
`ithax.runs.targets` imports it.

## Consequences

`_Builder` stays one class of about 1,180 lines; splitting a class is a change of design, not
a move, and is left until a milestone needs it. `tests/test_function_length.py` names the
allowed methods by their new module.

## Dependencies added

None.
