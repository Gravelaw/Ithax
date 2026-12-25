# The Windows preview is a wheel with the interface in it, installed by uv

## Status

Accepted, 2026-12-25. A reading of the owner's decision on #848
(`2026-12-25-native-windows.md`), which asks for a wheel that carries the interface; how it is
built and installed is reversible.

## Context

The wheel held the service and the engines' adapters only: the interface, the templates and the
licence list came from the checkout or from the Linux package's `share` folder, and the wheel
had no command to start. Dependencies resolved afresh at install would not be the versions CI
tests, and pull in the documentation and plotting tools that `uv.lock` leaves out.

## Decision

- **The parts are in the package**, `ithax/_share`, put there by a build hook
  (`hatch_build.py`) only when `scripts/package_wheel.py` asks. `uv sync` and the Linux package
  build as before, without Node. The service looks there last.
- **Two commands:** `ithax`, the launcher in the browser, and `ithax-mcp`.
- **uv installs it**, with its own Python, so that the user needs no Python first. A pins file
  exported from `uv.lock` holds the tested versions; it is passed as overrides because uv then
  also leaves out what the lock leaves out.
- **CI installs it on Windows as a user does** and brings a template to its first result.

## Consequences

- Installing needs a network; M27's installer brings everything with it.
- The wheel works on Linux and macOS too, but only Windows is what it is for and tested on.
- It is unsigned, as the Linux package is, and is an artifact of a CI run until the owner
  publishes a release that has it.

## Dependencies added

None. hatchling, the build tool already used, runs the hook.
