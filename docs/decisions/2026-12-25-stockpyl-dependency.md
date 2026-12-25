# stockpyl 1.0.2 is a dependency, without its documentation tools, for three inventory calculators

## Status

Accepted, 2026-12-25, M24 (#630, under #286). Applies the owner decision of
`docs/decisions/2026-12-17-planning-workbench.md` (inventory calculators wrapped from stockpyl)
and `docs/research/m24-calculators.md`. Reversible: only `ithax.calculators.supply` imports it.

## Context

Spec 5 "Inventory" names six calculators. The research note found that stockpyl declares some 50
packages that only build its documentation, one of which runs at every start of Python; that its
modules warn of invalid escapes in their docstrings; and that its (r, Q) loop has no bound.

## Decision

- **stockpyl answers three**: the reorder point and quantity (an iteration), lot sizing and
  guaranteed service (dynamic programmes). They run in the calculators' child process, limited to
  20 seconds and 1 GiB. The warnings are silenced around the import alone.
- **The other three are closed forms**, worked out in the service: the economic order quantity,
  the newsvendor, and the safety stock for a service level, for which stockpyl has no function.
  A child process would take seconds for one square root. The normal quantile is SciPy's.
- **It is installed without** build, jsonpickle, matplotlib, sphinx, sphinx-rtd-theme,
  sphinx-toolbox and tabulate, by `[tool.uv] override-dependencies` with a marker that no platform
  has, as matplotlib already was. `uv.lock` still lists what they need, since it resolves for every
  marker; none of it is installed, here or in the Linux package.
- **Safety stock across a tree** shows, beside stockpyl's service times, the stock each stage holds
  and its cost, from the book's formula; the tests hold their sum against every other choice of
  service times.

## Consequences

- The Linux package gains one distribution, stockpyl; numpy, scipy, networkx and tqdm are in it.
- A new stockpyl version is checked by tests that do not use it: plans enumerated, the (r, Q)
  equations put back, and the book's examples.

## Dependencies added

stockpyl 1.0.2 (MIT; read from `LICENSE` in the installed distribution on 2026-12-25).
