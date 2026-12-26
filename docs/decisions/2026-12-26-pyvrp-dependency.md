# PyVRP 0.14.1 is a dependency, for delivery routes

## Status

Accepted, 2026-12-26, M33 (#627). It applies three decisions of the owner:

- `2026-12-17-planning-workbench.md`, which names PyVRP for routing;
- `2026-12-25-new-domains-start-now.md`;
- `2026-12-25-base-packages-and-add-ons.md`, which puts it in the base package.

## Context

Guide rule 7 allows no solver of our own. PyVRP searches for good routes with
capacities, time windows, several depots and several kinds of vehicle.

## Decision

- **`pyvrp==0.14.1`, pinned**, because it is still 0.x. An upgrade is its own pull request, judged by
  the benchmarks in `docs/specs/domains/routing.md`.
- **It runs in the process that asks**, which will be a run's worker. Only
  `ithax.engines.routing.solver` imports it.
- **matplotlib is not installed.** PyVRP declares it for its plots and imports without it.
- **vrplib is installed**, because `import pyvrp` imports it. Ithax reads no file with it.
- **Reading (reversible):** the core lands before M35, with no entry point, so no menu, route or tool shows it. The domain in the
  model format, its API and MCP tool, the route plot and the template wait for M35's `Domain` object (#604).

## Consequences

- The Linux package gains two distributions. The wheels are 1.2 MB (Linux) and 1.8 MB (Windows).
- The package carries the licence texts of pybind11 and spdlog, which the wheel leaves out
  (`packaging/linux/engine-licences/pyvrp/`).
- PyVRP proves nothing, so a routing answer never says "optimal" or "impossible".

## Dependencies added

| Name | Version | Licence | How checked |
| --- | --- | --- | --- |
| PyVRP | 0.14.1 | MIT | `LICENSE.md` in the wheel; PyPI metadata |
| pybind11 (compiled in) | 3.0.0 | BSD-3-Clause | the version in the source's `subprojects/pybind11.wrap`; `LICENSE` at that tag |
| spdlog (compiled in) | 1.17.0 | MIT | the version in the source's `subprojects/spdlog.wrap`; `LICENSE` at that tag |
| vrplib | 2.2.0 | MIT | `LICENSE.md` in the wheel; PyPI metadata |

Data: `benchmarks/routing/x_n101_k25` holds CVRPLIB's X-n101-k25 as `PyVRP/Instances` (MIT) publishes it, and
`benchmarks/routing/rc208` holds Solomon's RC208 as PyVRP's source (MIT) does. Neither ships in the app.
