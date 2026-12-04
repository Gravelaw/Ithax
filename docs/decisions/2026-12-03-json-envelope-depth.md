# JSON that wraps a model may nest 8 levels more than the model

## Status

Accepted, 2026-12-03, M17. Reading (reversible), made while building
`2026-12-03-json-nesting-limit.md` (#290) in PR #302.

## Context

The judge's verdict on #290 limits JSON nesting to 64 levels, reported as E100, and asks
`encode_json` to enforce the same limit. Codex's review of PR #302 found that a model nested
exactly 64 levels, which the loader accepts, becomes 65 levels in the `{model, revision}`
answer of `GET .../model`. The MCP client reads every answer with `read_json`, so `get_model`
would fail with E193. Engine inputs, manifests and other answers also embed a model a few
levels down.

## Decision

Two limits in `ithax.strict_json`. `MAX_DEPTH = 64` holds a model document wherever it
arrives: the loader (`load_document`, so files and `PUT` bodies), a stored `model.json`, and
the body of `POST .../model/edits`. `MAX_JSON_DEPTH = MAX_DEPTH + WRAPPING_DEPTH` (8), 72,
bounds every other read with `read_json` and write with `encode_json`, so a message can wrap a
64-level model. Both are counted without recursion, and every recursive walker still has a
fixed bound, which is #290's purpose; only the envelope's bound is 8 levels looser.

## Consequences

- Spec 1 "Changes in this version" (the #290 line) says which limit applies where.
- `tests/test_strict_json.py` checks 64 against 65 for models and 72 against 73 for messages;
  `tests/service/test_models.py` serves a 64-level model and reads its answer back with
  `read_json`.
- If the owner wants one limit for everything, the model limit would have to drop to 56 so that
  every envelope fits, which an owner question would settle.

## Dependencies added

None.
