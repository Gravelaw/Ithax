# PySD 3.14.3 is a dependency, without pandas's Excel readers, with portion and regex in the package

## Status

Accepted, 2026-12-06, M23 (#436, under #285). Applies owner decision #236 (spec 5
"Owner decisions", Q6: "The package bundles the pure-Python engines (PySD, Mesa, MuJoCo,
FMPy and the study libraries) with their notices") and the licence findings of
`docs/research/spec-5-pysd.md` and `docs/research/spec-5-transitive-licences.md`. Adding
the terms `LGPL-3.0-or-later` and `CNRI-Python` to the package's compatible terms is a
reading (guide rule 5); reversible, and the orchestrating session or the owner may overrule
it.

## Context

Spec 5 "System dynamics" runs the `system_dynamics` domain on PySD 3.14, which reads the
XMILE file the adapter writes. This change adds the dependency only; the adapter follows in
its own PR (#440).

PySD 3.14.3 declares `pandas[excel]`. The extra installs five Excel readers (odfpy,
python-calamine, pyxlsb, xlrd, xlsxwriter) that PySD uses only for Vensim's
`GET XLS DATA` functions. XMILE models without lookup tables, which are all that spec 5
specifies for Phase 2, never call them. Two of the five carry licences the package does
not list: pyxlsb is LGPL-3.0-or-later, and odfpy declares Apache, GPL and LGPL
classifiers without a licence file.

The research note on transitive licences found two terms in PySD's own requirements that
`packaging/linux/licences.json` does not list as compatible: portion 2.6.3 is
LGPL-3.0-or-later, and regex is `Apache-2.0 AND CNRI-Python`. Both are imported by PySD
when a model runs (`py_backend/allocation.py` imports portion, `py_backend/output.py`
imports regex). The note left adding them as a decision for when PySD is bundled.

## Decision

- `pysd==3.14.3` joins `pyproject.toml`'s dependencies, pinned, because the adapter filters
  exactly the two warnings this version raises (spec 5 "System dynamics"). `chardet>=7.7.0`
  joins them too, so the resolver never picks the LGPL-2.1 releases before 7.
- `[tool.uv] override-dependencies` adds `pandas>=3.1.2`, which replaces PySD's
  `pandas[excel]`, so the five Excel readers are not installed. A test checks that they are
  absent.
- The distributions that PySD adds to the package join `packaging/linux/requirements.lock`
  (each the CPython 3.13 manylinux x86_64 wheel or the pure-Python wheel, with the SHA-256
  from `uv.lock`) and `licences.json`. Each licence was read from the installed wheel's
  metadata and licence files on 2026-12-06:

  | Distribution | Version | Licence | Read from |
  | --- | --- | --- | --- |
  | pysd | 3.14.3 | MIT | the MIT classifier; `LICENSE` |
  | black | 26.12.0 | MIT; its `blib2to3` PSF-2.0 | `License-Expression`; `LICENSE`, `blib2to3/LICENSE` |
  | chardet | 7.7.0 | 0BSD | `License-Expression`; `LICENSE` |
  | lxml | 6.2.1 | BSD-3-Clause; bundles zlib (Zlib), libiconv (LGPL-2.1-or-later), libxml2, libxslt, libexslt (MIT), and Python-licensed code | `License`; `LICENSE.txt`, `LICENSES.txt` |
  | mypy_extensions | 1.2.0 | MIT | `License-Expression`; `LICENSE` |
  | pandas | 3.1.2 | BSD-3-Clause; bundles code under BSD-2-Clause, BSD-3-Clause, MIT, Apache-2.0, PSF-2.0 and TCL | `License-Expression`; `LICENSE`, `LICENSES/` |
  | parsimonious | 0.11.0 | MIT | `License`; `LICENSE` |
  | pathspec | 1.1.1 | MPL-2.0 | the MPL 2.0 classifier; `LICENSE` |
  | portion | 2.6.3 | LGPL-3.0-or-later | `License-Expression`; `LICENSE.txt` (the LGPL-3.0 text) |
  | progressbar2 | 4.7.1 | BSD-3-Clause | `License`; `LICENSE` |
  | python_dateutil | 4.0.0 | BSD-3-Clause | `License-Expression`; `LICENSE` |
  | python_utils | 4.2.2 | BSD-3-Clause | `License-Expression`; `LICENSE` |
  | pytokens | 0.4.1 | MIT | the MIT classifier; `LICENSE` |
  | regex | 2026.12.2 | Apache-2.0 AND CNRI-Python | `License-Expression`; `LICENSE.txt` |
  | sortedcontainers | 2.4.0 | Apache-2.0 | `License`; `LICENSE` |
  | tzdata | 2026.6 | Apache-2.0 | `License`; `LICENSE` |
  | xarray | 2026.12.0 | Apache-2.0 | `License-Expression`; `LICENSE` |

  Why the two tools among them ship. black is required by PySD itself: the module that
  writes the translated model, `pysd/builders/python/python_model_builder.py`, imports
  black at module level and formats the generated Python with
  `black.format_file_contents` on every translation, so a model cannot be translated
  without it. mypy_extensions, pathspec and pytokens are black's own requirements.
  `uv.lock` also records pythran, with beniget, gast, ply and setuptools, which pythran
  requires. These come from Mesa's requirement `pythran; sys_platform == 'darwin'` and are
  installed only on macOS: not in the development environment, CI or the Linux package.
  Nothing needs overriding for them while Ithax builds for Linux (owner decision B4). A
  macOS package, if one is made, decides whether to keep them.

  The other requirements (numpy, scipy, openpyxl, click, packaging, platformdirs) are
  already in the package. Mesa's own addition, and pandas's and tzdata's place in both
  trees, are in `2026-12-06-mesa-dependency.md`.
- **Two terms join `compatible`.**
  - `LGPL-3.0-or-later` (portion). The LGPL-3.0 is the GPL-3.0 with additional
    permissions, and GPL-3.0 section 13 allows combination with AGPL-3.0. portion is pure
    Python, so its source is the installed module. Its wheel carries the LGPL-3.0 text but
    not the GPL-3.0 text that the LGPL-3.0 adds to, so the package adds
    `engine-licences/portion/` with both texts and a `SOURCES.txt`.
  - `CNRI-Python` (regex). regex's `LICENSE.txt` says the module is derived from CPython's
    `re` module, Secret Labs AB's code "licensed under CNRI's Python 1.6 license", and that
    its additions are Apache-2.0. The package already bundles CPython, whose licence stack
    includes the CNRI licence for the same Secret Labs code (the `licences.json` Python
    entry: "PYTHON.json lists Python-2.0 and CNRI-Python"). So this adds no licence the
    package does not already carry.
- **lxml's libiconv.** The binary wheel links GNU libiconv (LGPL-2.1-or-later) into its
  extension modules, and carries no LGPL text. `LGPL-2.1-or-later` is already a compatible
  term (moocore, numpy's libquadmath). The package adds `engine-licences/lxml/`, holding the
  LGPL-2.1 text and a `SOURCES.txt` that points to lxml's source distribution, whose
  `buildlibxml.py` names the library releases it links, as moocore's folder does.

## Consequences

- Package size with PySD and Mesa together, from `python scripts/package_linux.py` on
  2026-12-06 (byte counts from `ls -l`): the archive grows from 230,347,052 bytes on `main`
  at abebe56 to 269,863,333 bytes (+39,516,281), and the AppImage from 210,053,624 to
  246,368,760 bytes (+36,315,136). `pytest -m package` passes on the new archive (14
  tests).
- The adapter PR (#440) imports PySD in `ithax.engines`; until then nothing in `ithax`
  imports it. Importing PySD raises chardet's `DeprecationWarning`, and each run raises
  pandas's `set_index(inplace=...)` deprecation; `tests/engines/test_spec_5_dependencies.py`
  shows that these two, and nothing else, are raised.
- portion (LGPL-3.0-or-later), regex's CNRI-Python part and lxml's libiconv
  (LGPL-2.1-or-later) join F4's list for the deferred legal review. A lawyer confirms the
  rule before the first public release (spec 1).
- If the owner rules otherwise, PySD runs in a driver process of its own, in the form spec 1
  gives for SCIP, and its terms move to `separate_process`.

## Dependencies added

PySD 3.14.3 (MIT), chardet 7.7.0 (0BSD), and the distributions in the table above.
