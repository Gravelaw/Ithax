# pymoo 0.6.2 is a dependency, without matplotlib, with moocore's LGPL loaded in-process

## Status

Accepted, 2026-12-05, M20 (#401, the review of #399). Applies owner decision #233 (spec 5
"Owner decisions", Q3: "pymoo for NSGA-II, here and in M20") and the licence findings of
`docs/research/spec-5-transitive-licences.md`. Loading moocore's LGPL code in the service
process is a reading (guide rule 5); reversible, and the orchestrating session or the owner
may overrule it.

## Context

Codex's review of #399 (#401) found that M20's Pareto search uses Optuna's
`NSGAIISampler`, while spec 5 and owner decision #233 name pymoo's NSGA-II, with a ZDT1
benchmark (population 100, 20,000 evaluations, IGD below 0.01). This change adds the
dependency only; the sampler change that uses it follows in its own PR.

pymoo 0.6.2 declares eight requirements. matplotlib is one; the research note found that
NSGA-II does not need it and that bundling it would add about 70 MB and matplotlib's font
licences. moocore 0.3.2 is another, and pymoo's NSGA-II cannot run without it:
`pymoo/util/nds/non_dominated_sorting.py` imports `moocore` at module level, so importing
`pymoo.algorithms.moo.nsga2` loads moocore's compiled library `_libmoocore.abi3.so`.

Spec 1's "Engine licence rule" lets the service process import an engine whose licence is
recorded as compatible with AGPL-3.0 for a combined work. `packaging/linux/licences.json`
already lists `LGPL-2.1-or-later` among those terms, and the service process already loads
LGPL-2.1-or-later code: libquadmath, bundled in the numpy and scipy wheels
(`2026-12-04-pyscipopt-dependency.md`). LGPL-2.1 section 3 lets the library be taken under
the GPL, version 2 or later, and GPL-3.0 section 13 allows combination with AGPL-3.0.

## Decision

- `pymoo==0.6.2` joins `pyproject.toml`'s dependencies. `[tool.uv]
  override-dependencies` gives matplotlib the marker `sys_platform == 'never'`, so `uv.lock`
  records matplotlib and its dependencies but no platform installs them.
- The nine distributions that pymoo adds to an install join `packaging/linux/requirements.lock`
  (each the CPython 3.13 manylinux x86_64 wheel, or the pure-Python wheel, with the SHA-256
  from `uv.lock`) and `licences.json`, each licence read from the wheel's licence file:

  | Distribution | Version | Licence | Licence file read |
  | --- | --- | --- | --- |
  | pymoo | 0.6.2 | Apache-2.0 | `LICENSE` |
  | moocore | 0.3.2 | LGPL-2.1-or-later AND MPL-2.0 AND BSD-3-Clause AND MIT | `COPYRIGHTS`, and the headers of `libmoocore/avl.c` |
  | autograd | 1.9.1 | MIT | `license.txt` |
  | cma | 4.6.0 | BSD-3-Clause | `LICENSE` |
  | deprecated | 3.0.1 | MIT | `LICENSE.md` |
  | wrapt | 2.5.2 | BSD-2-Clause | `LICENSE` |
  | alive-progress | 3.3.0 | MIT | `LICENSE` |
  | about-time | 4.2.1 | MIT | `LICENSE` |
  | graphemeu | 0.7.2 | MIT | `LICENSE` |

  The other requirements, numpy, scipy, cffi and platformdirs, are already in the package.
- moocore's `COPYRIGHTS` says: "Most *.c and *.h files (but not all) [...] are licensed under the MPL v2.0. However, due to the license of the AVL-tree library, the combined work is licensed under the LGPL v2.1 or later." It also lists NumPy's random code (BSD-3-Clause), code derived from Julia (MIT) and the Mersenne Twister (BSD-3-Clause). The wheel carries the C sources of `libmoocore` beside the compiled library, but neither the LGPL-2.1 text nor the MPL-2.0 text. The package therefore adds `packaging/linux/engine-licences/moocore/`, holding both texts and a `SOURCES.txt` that points to the sources in the wheel and to moocore's sdist. The `licences.json` entry for moocore names that folder in `notices`.
- `THIRD-PARTY-LICENSES.txt` says "runs only in its own process" only for a distribution
  recorded with `"invocation": "process"`. moocore is loaded in-process, so its entry just
  names its folder.

## Consequences

- Package size, from `python scripts/package_linux.py` on 2026-12-05 (byte counts from `ls -l`):
  the archive grows from 222,044,841 bytes on `main` at 2997188 to 230,312,844 bytes
  (+8,268,003), and the AppImage from 202,467,832 to 210,016,760 bytes (+7,548,928). With
  matplotlib, the research note measured about 70 MB more on disk. `pytest -m package`
  passes on the new archive (14 tests).
- The sampler PR that follows imports pymoo in `ithax.runs`. Until then, nothing in `ithax`
  imports pymoo.
- moocore (LGPL-2.1-or-later, MPL-2.0) joins F4's list for the deferred legal review. A lawyer confirms the rule before the first public release (spec 1).
- If the owner rules that LGPL code may not be loaded in the service process, the NSGA-II
  driver moves into a driver of its own, in the form spec 1 gives for SCIP.

## Dependencies added

pymoo 0.6.2 (Apache-2.0) and the eight distributions in the table above.
