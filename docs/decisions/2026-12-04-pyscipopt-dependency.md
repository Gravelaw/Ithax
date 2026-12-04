# PySCIPOpt 6.3.0 is a dependency, bundled in the Linux package and never imported by Ithax

## Status

Accepted, 2026-12-04, M20 (#348). Applies the judge decision recorded in
`2026-12-03-nonlinear-engine.md` (conditions 1, 2 and 4) and owner decision #307
(`2026-12-04-physics-library-imports.md`). How the package records it is a reading (guide
rule 5); reversible.

## Context

M20 runs nonlinear and mixed-integer nonlinear models on SCIP from the PySCIPOpt wheel. The
M17 trial left four licence checks for M20: MUMPS's and the 2018 CppAD's own files, zlib and
the GCC run-time libraries. The Linux package's build refuses any licence term not listed in
`packaging/linux/licences.json` "compatible" (the terms judged compatible with distributing
the whole under AGPL-3.0); Ipopt's EPL-2.0 and MUMPS's CeCILL-C are not such terms. The
judge's condition 4 adds the wheel's components to the package's licence list "with notices
and source pointers", and #307's principle is that the package distributes only what has a
licence text that was read and recorded as redistributable.

## Decision

- `pyscipopt>=6.3.0` joins `pyproject.toml`'s dependencies and `uv.lock`, and
  `pyscipopt==6.3.0` (the `cp313` manylinux x86_64 wheel, SHA-256 `0761e4cd…ef3b`, equal to
  PyPI's digest) joins `packaging/linux/requirements.lock`. Its one dependency, numpy, is
  already there.
- Ithax never imports it: an import-linter contract forbids `pyscipopt` in every `ithax`
  module (`pyproject.toml`; checked to break when an import is added). The SCIP driver that
  M20 adds next runs it in its own process, in the form spec 1's rule gives.
- `licences.json` gains `separate_process`: terms not judged compatible for a combined work
  but distributable in code that runs only in its own process (`CeCILL-C`, `EPL-1.0`,
  `EPL-2.0`). `scripts/package_linux.py` allows them only for a distribution recorded with
  `"invocation": "process"`; anywhere else they are refused as before.
- The `pyscipopt` entry lists each compiled-in component with its licence, and `notices`
  names `packaging/linux/engine-licences/pyscipopt/`: each licence text, read for this
  record, and `SOURCES.txt` with where each part's source is (EPL-2.0 section 3 asks a binary
  distribution to say how to obtain the source). The build copies the folder to
  `python/share/ithax/engine-licences/`, and `THIRD-PARTY-LICENSES.txt` points to it.
- Findings of the checks the trial left open, from the wheel's `libscip` (version strings and
  build paths) and the upstream files:
  - MUMPS is 5.8.2 (the string beside `MUMPS/src` in `libscip`). Its `LICENSE` (from
    `MUMPS_5.8.2.tar.gz`) says CeCILL-C, except variants of AMD ordering and the truncated
    RRQR derived from LAPACK under BSD-3-Clause, and the optional PORD ordering; `libscip`
    prints "PORD not available", so PORD is not built in.
  - CppAD is the copy in SCIP's own `src/cppad` (the build paths), "CppAD 20180000.0". Its
    headers and `COPYING` at SCIP's tag `v10.0.2` say "This distribution is under the terms
    of the Eclipse Public License Version 1.0", not the EPL-2.0 or GPL-2.0-or-later of
    CppAD's current readme.
  - METIS is 5.1.1-DistDGL-v0.5 (the build path), Apache-2.0 by its `LICENSE` at that tag.
  - zlib 1.2.11: the notice in its `README` at tag `v1.2.11` is the zlib licence.
  - libgfortran and libquadmath: GCC's `COPYING3` with `COPYING.RUNTIME`
    (GPL-3.0-or-later WITH GCC-exception-3.1) and `COPYING.LIB` (LGPL-2.1-or-later), both
    already compatible terms (SciPy's wheel bundles libgfortran too).
  - nauty 2.8.8: `COPYRIGHT` in `nauty2_8_8.tar.gz`, Apache-2.0.
- Ipopt (EPL-2.0), CppAD (EPL-1.0) and MUMPS (CeCILL-C) join F4's list for the deferred legal
  review; a lawyer confirms the rule before the first public release (spec 1).

## Consequences

- `pytest -m package` and the package build include SCIP from this change; the NLP and MINLP
  package test lands with the adapter (#348).
- Spec 1 and spec 2 are unchanged here; the adapter's PR writes spec 2's SCIP section and
  the driver-form check of spec 1 "Engine licence rule".

## Dependencies added

| Name | Version | Licence | How checked |
| --- | --- | --- | --- |
| PySCIPOpt | 6.3.0 | MIT | the wheel's `LICENSE`; `scipopt/PySCIPOpt` `v6.3.0` `LICENSE`; PyPI JSON |
| SCIP (in the wheel) | 10.0.2 | Apache-2.0 | `LICENSE` at `scipopt/scip` `v10.0.2` |
| SoPlex (in the wheel) | 8.0.2 | Apache-2.0 | `LICENSE` on `scipopt/soplex` master |
| Ipopt (in the wheel) | 3.14.19 | EPL-2.0, no secondary licence | `LICENSE` at `coin-or/Ipopt` `releases/3.14.19` |
| MUMPS (in the wheel) | 5.8.2 | CeCILL-C AND BSD-3-Clause | `LICENSE` and `doc/CeCILL-C_V1-en.txt` in `MUMPS_5.8.2.tar.gz` |
| METIS (in the wheel) | 5.1.1-DistDGL-v0.5 | Apache-2.0 | `LICENSE` at `KarypisLab/METIS` `v5.1.1-DistDGL-v0.5` |
| CppAD (in SCIP's source) | 20180000.0 | EPL-1.0 | `src/cppad/COPYING` and headers at `scipopt/scip` `v10.0.2` |
| nauty (in the wheel) | 2.8.8 | Apache-2.0 | `COPYRIGHT` in `nauty2_8_8.tar.gz` |
| sassy (in the wheel) | 2.1 | MIT | `LICENSE` on `markusa4/sassy` main |
| zlib (in the wheel) | 1.2.11 | Zlib | `README` at `madler/zlib` `v1.2.11` |
| libgfortran, libquadmath | GCC's | GPL-3.0-or-later WITH GCC-exception-3.1; LGPL-2.1-or-later | `COPYING3`, `COPYING.RUNTIME`, `COPYING.LIB` on `gcc-mirror/gcc` master |
