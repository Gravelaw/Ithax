# A service-protocol module for the clients of the service

## Status

Accepted, 2026-12-04, M17. Reading (reversible), for #245 (retrospective P16 item 2).

## Context

P16 item 2 asks for a module holding `LOCAL_ADDRESS`, `STARTUP_WAIT_S`, the service-file
format and `canonical()`, so that `mcp/client.py` and the launcher stop importing
`service.main`, which brought in most of the product (W7: 72 of 97 modules). At the change,
importing the MCP client, the MCP server and the launcher loaded 82 `ithax` modules,
including the service, the run manager and the engines.

## Decision

`ithax.service_protocol` (top level, beside `ithax.service`, as P16 named it) holds, moved
verbatim: `LOCAL_ADDRESS` and `STARTUP_WAIT_S` (from `service/main.py`), the discovery file
and its probe (all of `service/discovery.py`), the paths (all of `service/paths.py`), and the
per-user folders `default_config_dir` and `default_data_dir` with `APP_FOLDER` and
`LEGACY_APP_FOLDER` (from `service/config.py`), since the MCP server and the launcher need
them too. The service's modules import the names back and re-export them, so no caller in
the service changes. The MCP client, the MCP server and the launcher import only the new
module: the three now load 18 `ithax` modules and none of `ithax.service.*`, `ithax.runs` or
`ithax.engines`, which `tests/test_service_protocol.py` checks in a fresh interpreter.

## Consequences

- P16's other half of item 2, passing the installed engines into the model loader so that
  `model.loading` no longer imports `ithax.engines.registry` lazily, is not done here: making
  the engines a required argument changes every call of `load_document`, about fifty, and
  dropping the default would skip E102. The import-linter contract (item 3) keeps P16's
  ignore line for that one import until it is done.
- `tests/service/test_projects.py` patches `ithax.service_protocol.PATH_FLAVOUR`, where the
  value now lives.

## Dependencies added

None.
