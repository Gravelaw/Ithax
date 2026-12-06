# Mesa 3.5 is a dependency, below 4.0

## Status

Accepted, 2026-12-06, M23 (#436, under #285). Applies owner decision #236 (spec 5
"Owner decisions", Q6) and owner decision #232 (Python 3.12 is the floor, which Mesa
needs). Pinning below 4.0 follows `docs/research/spec-5-mesa.md`.

## Context

Spec 5 "Agent-based models" runs the `agent` domain on Mesa 3.5, well mixed. This change
adds the dependency only; the adapter follows in its own PR (#441). Mesa 4.0 is in
pre-release with API changes (4.0.0a0, 2026-03-14), so the research note proposed pinning
below 4.0 until 4.0 is released and tried.

## Decision

- `mesa>=3.5.4,<4` joins `pyproject.toml`'s dependencies. 3.5.4 is the release the
  resolver chose on 2026-12-06.
- Mesa requires numpy, pandas, scipy and tqdm. numpy, scipy and tqdm are already in the
  package. pandas, with python_dateutil and tzdata, is added with PySD
  (`2026-12-06-pysd-dependency.md`), so Mesa adds only itself:

  | Distribution | Version | Licence | Read from |
  | --- | --- | --- | --- |
  | mesa | 3.5.4 | Apache-2.0 | `License: Apache 2.0` and the Apache classifier; `LICENSE` and `NOTICE` in `.dist-info` |

  Its `NOTICE` reads "Copyright 2014-2024 Core Mesa Team and contributors" and ships in the
  wheel, so it is installed with it.
- Mesa's optional extras (`viz`, `rec`: solara, altair, matplotlib) are not installed.

## Consequences

- The adapter PR (#441) imports Mesa in `ithax.engines`. Mesa imports cleanly with warnings
  as errors, and keeps the `numpy.random.Generator` it is given as `model.rng`, so the
  adapter can give it a generator from spec 1's stream scheme
  (`tests/engines/test_spec_5_dependencies.py`).
- A Mesa 4.0 upgrade is its own PR, after a trial of the agent benchmark (guide: upgrade
  dependencies in their own PR).

## Dependencies added

Mesa 3.5.4 (Apache-2.0).
