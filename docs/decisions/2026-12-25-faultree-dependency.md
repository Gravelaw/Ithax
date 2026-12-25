# faultree 0.4 is a dependency, run in the calculators' child process, with astutils built from source

## Status

Accepted, 2026-12-25, M24 (#780, under #286). Applies owner decision #236 (the package bundles
the pure-Python engines with their notices) and the engine choice of
`docs/research/spec-5-reliability.md`. Reversible: only `ithax.calculators.fault_trees` imports it.

## Context

Spec 5 "Reliability and maintenance" gives fault trees to faultree 0.4: the exact probability of
the top event by a binary decision diagram, and the minimal cut sets. The research note compared
it with RePyability, pfta and others. faultree needs numpy, which Ithax has, and dd, which holds
the diagrams. dd needs astutils, ply and networkx.

Three things in those requirements do not fit as declared:

- dd declares setuptools, which only its own build uses.
- dd and astutils ask for ply 3.10 or earlier, which has no wheel. ply 3.11 has one; its parse
  tables have the same version, 3.10, so it reads the tables dd ships.
- astutils has only a source archive on PyPI, while the Linux package installs wheels only.

The work also has no bound from the size of its input: 200 events can make a diagram of any size,
and trying combinations for cut sets grows as fast. A calculator answers a request, so it may
neither hold the service nor take its memory.

## Decision

- `faultree>=0.4.0` joins `pyproject.toml`'s dependencies. `[tool.uv] override-dependencies` adds
  `ply>=3.11`, and `setuptools` on macOS only, where Mesa's pythran needs it.
- faultree is imported only where it runs: in `python -m ithax.calculators.child`, started by
  `bounded_child.run_child` with 20 seconds and 1 GiB, spec 5's bounds. The life-data fit runs in
  the same child, since its optimiser has no bound of its own. Any end but an answer is E413.
- `scripts/package_linux.py` builds the distributions in `SOURCE_ONLY` (astutils alone) from the
  source archive whose SHA-256 the lock holds, with setuptools at the version in
  `build-constraints.txt`. Every other distribution stays a wheel.
- The five distributions join `requirements.lock` and `licences.json`. Each licence was read from
  the installed distribution on 2026-12-25; all are BSD-3-Clause, already a compatible term:

  | Distribution | Version | Licence | Read from |
  | --- | --- | --- | --- |
  | faultree | 0.4.0 | BSD-3-Clause | `License`; `LICENSE` |
  | dd | 0.6.0 | BSD-3-Clause; bundles CUDD (BSD-3-Clause) | the BSD classifier; `LICENSE`, `CUDD_LICENSE` |
  | astutils | 0.0.6 | BSD-3-Clause | the BSD classifier; `LICENSE` |
  | ply | 3.11 | BSD-3-Clause | `License`; the text at the head of `ply/lex.py` and `ply/yacc.py` |
  | networkx | 3.7 | BSD-3-Clause | `License-Expression`; `LICENSE.txt` |

  dd's wheel links CUDD into two extension modules that Ithax never loads: faultree uses dd's
  pure-Python diagrams. The wheel also carries glibc's licence texts; `ldd` shows glibc is the
  system's, not a part of the wheel.

## Consequences

- A fault tree or a life-data fit takes about a second or two longer than the arithmetic: the
  child's start. It shares the turns of the children that read data files, so it can wait for one.
- The Linux package's build runs astutils's `setup.py`, from an archive pinned by its hash.
- An upgrade of ply, dd or astutils is checked by the fault tree tests, which run every operator.

## Dependencies added

faultree 0.4.0, dd 0.6.0, astutils 0.0.6, ply 3.11 and networkx 3.7, all BSD-3-Clause.
