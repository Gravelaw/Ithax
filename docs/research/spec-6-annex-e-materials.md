# Spec 6 annex E research: pycalphad, DAMASK, Code_Aster metallurgy and an openly licensed Fe–C database

## Question

Spec 6 annex E names pycalphad and Code\_Aster metallurgy as first engines and DAMASK after them, and sets an iron–carbon phase diagram benchmark "using an openly licensed Fe–C database identified in the annex E research note". Spec 7 adds: "if no redistributable Fe–C database exists, the benchmark moves to a binary system that has one". This note answers:

1. What pycalphad is today (version, licence, bundled code, dependencies), and whether it may be imported in-process under spec 1's engine licence rule.
2. Whether a redistributable Fe–C thermodynamic database exists, and whether pycalphad with it reproduces published Fe–C invariants.
3. DAMASK's version, licence and install route, and how an adapter would run it.
4. Where Code\_Aster's metallurgy is documented (another note covers installing Code\_Aster).

## Finding

Read and run on 2026-12-03 in the research container (Ubuntu 24.04, Python 3.12, 4 cores).

### pycalphad

- **Version.** 0.12.0, uploaded to PyPI on 2026-11-10 (PyPI JSON); 49 releases. `Requires-Python >=3.11`, matching Ithax.
- **Licence.** MIT. Read from `pycalphad-0.12.0.dist-info/licenses/LICENSE.txt` as installed: "The MIT License (MIT)", copyright Richard Otis and Zi-Kui Liu, Brandon Bocklund, California Institute of Technology, Materials Genome Foundation, David Walz. `METADATA`: `License: MIT`.
- **Dependencies** (`Requires-Dist`): matplotlib, numpy, pint, pyparsing, pytest-cov, pytest, runtype, scipy, setuptools\_scm, symengine (not 0.14), tinydb, typing\_extensions, xarray. pytest and pytest-cov are runtime dependencies, so the test tools come into any environment that has pycalphad. A pycalphad-only scratch environment has 32 packages and takes 497 MB (symengine alone 120 MB: 43 MB module, 77 MB bundled libraries).
- **Dependency licences** (each `METADATA` read): tinydb MIT, pyparsing MIT, runtype MIT, symengine MIT, pint BSD-3-Clause, scipy BSD, numpy `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`, xarray Apache-2.0, matplotlib PSF-based, typing\_extensions PSF-2.0, setuptools\_scm MIT.
- **Bundled code (symengine).** The symengine 0.15.0 wheel bundles shared libraries in `symengine.libs/`: `libgmp` (LGPL-3.0-or-later or GPL-2.0-or-later), `libmpfr` (LGPL-3.0-or-later), `libmpc` (LGPL-3.0-or-later; the wheel's licence file has only a short permissive note for it), `libflint` (LGPL-3.0-or-later) and `libzstd` (not named in the licence file; zstd is BSD-3-Clause or GPL-2.0). `readelf -d` on `symengine_wrapper.abi3.so` lists them as `NEEDED`, so they are dynamically linked. The wrapper itself is 44 MB and contains LLVM symbols (13,546 matching strings), consistent with the licence file's statement that LLVM (Apache-2.0 with LLVM exception) is included. The wheel's `LICENSE` lists GMP, MPFR, MPC, FLINT2, LLVM, SymEngine and Teuchos (BSD). All are compatible with AGPL-3.0 for a combined work in this reading; LGPL-3.0 libraries are dynamically linked and replaceable. A lawyer confirms (spec 1 rule).
- **Other wheels in the environment** bundle `libscipy_openblas` (BSD), `libgfortran` and `libquadmath` (GPL-3.0 with the GCC runtime library exception) in `scipy.libs/`, as for spec 5's engines.
- **Databases in the wheel.** The wheel ships 55 `.tdb` and 7 `.dat` files under `pycalphad/tests/databases/`. Their own headers carry other notices: `alzn_mey.tdb`, `pbsn.tdb`, `alfe.tdb` and `Al-Mg_Zhong.tdb` say "Copyright (C) NIMS" (2007 to 2011); `mc_fecocrnbti.tdb` says "Based on Matcalc steel database 2.060; used under ODBL"; `COST507.tdb` says "It may be used freely but on your own risk"; `cfe_broshe.tdb` (Fe–C) has no licence or copyright line. The MIT licence of the package does not clearly cover files whose headers name another owner, so these test files are not a licence source for Ithax's own database files.
- **Input format.** TDB text, read with `Database(path or string)`. pycalphad reads a path as UTF-8; a Latin-1 file must be read by the adapter and passed as a string. Errors are Python exceptions: `UnicodeDecodeError` for the encoding and `pyparsing.ParseException: Invalid TDB syntax.` with the line and column for syntax.
- **Driving it.** `equilibrium(db, components, phases, {v.X('C'): x, v.T: temps, v.P: 101325, v.N: 1})` returns an xarray `Dataset` with `Phase`, `NP` (phase amounts) and `X` (phase compositions) over the condition grid. A vector of temperatures is one call.
- **Speed.** Four Fe–C invariants per database (each about 280 to 300 temperature points in three `equilibrium()` calls) took 1.5 to 3.8 s per database on a quiet machine and 2.6 to 6.4 s in the final run recorded in `output.txt`, while other work shared the 4 cores.

### A redistributable Fe–C database

| Candidate | Fe–C content | Licence or terms, as read | Redistributable by Ithax |
| --- | --- | --- | --- |
| MatCalc open steel database `mc_fe_v2062.tdb` (TU Wien, release 2.062, 2024-11-08) | Fe–C among 25 elements; reference list cites Gustafson's Fe–C evaluation | In the file: "made available under the Open Database License: http://opendatacommons.org/licenses/odbl/1.0/. Any rights in individual contents of the database are licensed under the Database Contents License" (DbCL 1.0). Same statement on matcalc.at/index.php/databases/open-databases | Yes, under ODbL 1.0: attribution, share-alike for a derived database (Ithax's Fe–C subset would be one), keep it open. Produced works (computed diagrams) need a notice only |
| Naraghi, Selleby, Ågren 2014 supplementary TDB (`mmc1.zip` → `Fe-C.TDB`, 13,454 bytes) | Fe–C, third-generation unaries, with metastable carbides and martensite models | ScienceDirect "Research data for this article: Open Data … This is open data under the CC BY license (http://creativecommons.org/licenses/by/4.0/)", as returned by a crawl of the article page; the page itself answered HTTP 403 here, so the owner should confirm it in a browser. No licence line in the file | Yes, under CC BY 4.0, if the page statement is confirmed |
| `cfe_broshe.tdb` in the pycalphad wheel | Fe–C (Hallstedt 2010 with Brosh 2007 equation of state) | No licence line; shipped inside an MIT package | Not established |
| Hallstedt's collection of Fe–C TDBs (gotrawama.eu/bengt/fectdb/, nine assessments 1985 to 2024) | Fe–C | No licence statement in the files read (`FeC-85Gus-LB.txt`, `FeC-10Hal.txt`, `FeC-14Nar-3g.txt`, `FeC-23Jac.txt`) | No, without permission. Useful as published reference values: the `FeC-10Hal` header gives the invariants (below) |
| COST 507 light-alloy database (copy in the pycalphad wheel) | No Fe–C assessment (Fe–C is not in its list of assessed binaries) | "It may be used freely but on your own risk" | Unclear wording; and not Fe–C |
| NIMS CPDDB files | Various binaries | "Copyright (C) NIMS" in headers | No, without permission |
| OpenCalphad databases page | Not read | opencalphad.com was not reachable from the research container | Not established |

So a redistributable Fe–C database exists, and the Fe–C benchmark can stay. Two caveats, both found by the trial:

- **MatCalc files are a dialect.** pycalphad 0.12.0 rejects `mc_fe_v2062.tdb` as published: first `UnicodeDecodeError` (Latin-1 file), then `ParseException: Invalid TDB syntax` at `REFERENCE_ELEMENT FE`. The files also use `ADD_COMPOSITION_SET`, `ATTACH_CONTRIBUTION`, free text after `>` in `PHASE`, `REF:xxx` after parameters, a parameter type pycalphad does not know (`HMVA`) and, in 2.062, parameters with typing errors (`G(G_PHASE;FE:CU:SI;0)`; `GHSERSI` without `#`). The trial's `matcalc_dialect.py` keeps only standard commands for the named phases and elements and changes no number; the result parses. Ithax would ship such a converted subset (a derived database under ODbL), not the MatCalc file.
- **Third-generation databases need the matching magnetic model.** Naraghi's file declares `BCC_A2 MAGNETIC -1.0 0.37`. pycalphad uses its Xiong magnetic model only when the anti-ferromagnetic factor is 0, so as published it applies the Inden–Hillert–Jarl model with p = 0.37, and the eutectoid comes out 42 K too high. With that one declaration read as `0 0.37` (the trial does this in memory), the result matches the paper. An adapter must either reject third-generation descriptions or translate them deliberately.

### pycalphad results against published Fe–C values

From `spec-6-trials/pycalphad/output.txt` (overall 0.40 wt% C for the eutectoids, 3.50 wt% C for the eutectics; compositions are those 0.01 K above the invariant):

| Quantity | Known answer | mc\_fe 2.062 (ODbL) | Naraghi 2014 as published | Naraghi 2014, BCC read as Xiong model | `cfe_broshe` |
| --- | --- | --- | --- | --- | --- |
| Metastable eutectoid (γ → α + Fe₃C) | 1000.8 ± 0.4 K measured (Smith and Darken, cited by Naraghi et al.); 999.78 K Gustafson 1985 and 999.68 K Hallstedt 2010 (`FeC-10Hal` header); 1001 K Naraghi 2014 | 999.69 K (726.54 °C) | 1042.86 K | 1001.42 K | 999.69 K |
| Austenite at the eutectoid | 0.76 to 0.80 wt% C (textbook range; 0.80 in the Fe–C toolkit table) | 0.762 wt% C | 0.856 | 0.747 | 0.762 |
| Ferrite at the eutectoid | 0.022 wt% C (Fe–C toolkit table 7.2) | 0.019 | 0.031 | 0.019 | 0.019 |
| Metastable eutectic (L → γ + Fe₃C) | 1421.51 K Gustafson, 1421.31 K Hallstedt (`FeC-10Hal` header); 1147 °C, 4.30 wt% C textbook | 1421.31 K, liquid 4.384 wt% C | 1421.20 K | 1421.20 K | 1421.32 K |
| Stable eutectoid (γ → α + graphite) | 1011 K, "unchanged" from Gustafson (Naraghi 2014) | 1011.18 K | 1054.41 K | 1011.03 K | 1011.18 K |
| Stable eutectic (L → γ + graphite) | 1153 to 1154 °C (textbook) | 1426.59 K (1153.44 °C) | 1427.08 K | 1427.08 K | 1426.59 K |

The mc\_fe result agrees with Hallstedt's published invariants to 0.01 K (eutectoid) and 0.00 K (eutectic), which suggests mc\_fe carries Hallstedt's 2010 cementite. It lies 1.1 K below the measured eutectoid.

### DAMASK

- **Version.** 3.1.0. Python library on PyPI uploaded 2026-07-10 (19 releases); source `damask-3.1.0.tar.xz` (24,282,460 bytes), SHA-256 `d1ba65a167aab221c13f003507aba17f663c53af94fc1cd4a47408008329def1` from damask-multiphysics.org/download/damask-3.1.0.tar.xz.sha256.
- **Licence.** AGPL-3.0-or-later. Read from `damask-3.1.0/damask/LICENSE` in the PyPI sdist: "either version 3 of the License, or (at your option) any later version", copyright Max-Planck-Institut für Eisenforschung GmbH 2011–2024 and Max-Planck-Institut für Nachhaltige Materialien GmbH 2024–2025. PyPI classifier: AGPLv3+. Spec 6 records "AGPL-3.0"; the "-or-later" part is new. AGPL-3.0-or-later code may be combined with AGPL-3.0-only Ithax.
- **Parts.** `damask_grid` (spectral solver, FFT) and `damask_mesh` (finite elements) are Fortran 2018 executables built on PETSc with MPI, HDF5 (with MPI and Fortran), FFTW with MPI (grid only), BLAS/LAPACK, Boost and zlib; libfyaml for YAML 1.2. The `damask` PyPI package is only the pre- and post-processing library (depends on pandas, numpy, scipy, h5py, vtk, matplotlib, pyyaml).
- **Install routes** (installation pages read): Ubuntu packages from the PPA `ppa:damask-multiphysics/ppa` for 26.04 LTS and 25.10 only (not 24.04, the research container); Debian (unstable, testing, 13), Fedora (Rawhide, 44, 43) and openSUSE from the openSUSE Build Service (`home:MarDieh`); Arch (AUR); conda; Docker images `damaskmultiphysics/damask-grid`, `damask-mesh`, `python-damask`; source build "for expert users only". The PPA host answered HTTP 503 through the research proxy, so nothing was installed.
- **Invocation.** A separate process: `damask_grid --load load.yaml --geom geom.vti --material material.yaml` (the container page's command), results in an HDF5 file read with `damask.Result`. The grid solver links FFTW, which is GPL-2.0-or-later; a combined DAMASK binary is then under AGPL-3.0 terms, which is again no obstacle to running it as a separate process. The Python library could be imported in-process (AGPL-3.0-or-later), but reading the HDF5 output with h5py alone would avoid pulling vtk into the service.
- **Platform.** Windows only through WSL or a container (source page). Under owner decision B4 (Linux first) this is acceptable, but the Ubuntu 24.04 gap means the environment manager would use the Docker image, conda, or a source build on 24.04.

### Code\_Aster metallurgy (documentation only)

Read from the code\_aster documentation mirror (docaster, English machine translation) on 2026-12-03:

- **R4.04.01 "Models of metallurgical behaviour of steels".** Cooling: phases ferrite, pearlite, bainite and martensite (Z₁ to Z₄) with austenite as the remainder; the model is identified from continuous-cooling (TRC, French for CCT) diagrams entered with `DEFI_TRC`, and martensite follows the Koistinen–Marburger equation (bibliography entry: Acta Metallurgica 7, 59–60, 1959). It is Waeckel's model (bibliography: Waeckel's EDF note and thesis). Heating: austenitisation with austenite grain size; a tempering model. Leblond and Devaux 1984 is in its bibliography.
- **Hardness.** "a law of linear mixing of the microhardnesses of the components": H_V = Σ Z_k H_Vk, with each phase hardness given under `DEFI_MATERIAU` keyword `DURT_META`, computed by `CALC_META` with option `DURT_ELNO`.
- **U4.85.01 `CALC_META`.** For steel, "le modèle de Waeckel (voir R4.04.01)".
- **Zirconium alloys** are a separate model (R4.04.04); the behaviour keyword `META_LEMA_ANI` is documented in R4.04.05, not in the steel model.

These operators run inside Code\_Aster, so annex E's heat-treatment entries inherit Code\_Aster's adapter (separate process). The end-quench benchmark needs a CCT diagram for a steel whose diagram may be reproduced; see `spec-7-open-material-data.md`.

## Sources

- pycalphad 0.12.0 as installed: `dist-info/licenses/LICENSE.txt`, `METADATA`; `pycalphad/tests/databases/*.tdb` headers. PyPI JSON <https://pypi.org/pypi/pycalphad/json>, read 2026-12-03. Otis and Liu, "pycalphad: CALPHAD-based Computational Thermodynamics in Python", J. Open Res. Softw. 5 (2017) 1, doi:10.5334/jors.140.
- symengine 0.15.0 as installed: `dist-info/licenses/LICENSE`, `symengine.libs/`, `readelf -d symengine/lib/symengine_wrapper.abi3.so`.
- MatCalc open databases page <https://www.matcalc.at/index.php/databases/open-databases>, read 2026-12-03; `mc_fe_v2062.tdb` (489,296 bytes, SHA-256 `aa02077eac3f602dd7479cbeafb09b450e282716752b3ae2b1fc3a57d9c64865`) and `mc_al_v2037.tdb` (308,711 bytes, SHA-256 `87ec595f2caae189227ed11d5598c899b436b866ccfefea91304ca57188817c4`), downloaded from `https://www.matcalc.at/images/stories/Download/Database/`. ODbL 1.0 <https://opendatacommons.org/licenses/odbl/1-0/>, DbCL 1.0 <https://opendatacommons.org/licenses/dbcl/1-0/>.
- R. Naraghi, M. Selleby, J. Ågren, "Thermodynamics of stable and metastable structures in Fe–C system", Calphad 46 (2014) 148–158, doi:10.1016/j.calphad.2014.03.004; supplementary `https://ars.els-cdn.com/content/image/1-s2.0-S0364591614000285-mmc1.zip` (2,991 bytes, SHA-256 `e757837506a92626cc7ce918b8b8374392d2ac157fef31baf5de3004dcdfaeee`; `Fe-C.TDB` SHA-256 `35397f2ee8c0e9e1f29264721a5edad1bcc07da7d3a58e162a48bdf169c76ef2`). Eutectoid values (1001 K, Gustafson 1000 K, Smith and Darken 1000.8 ± 0.4 K, stable eutectoid 1011 K) from the article text as returned by search on 2026-12-03 (academia.edu copy).
- B. Hallstedt et al., "Thermodynamic properties of cementite (Fe₃C)", Calphad 34 (2010) 129–133, doi:10.1016/j.calphad.2010.01.004; dataset header `FeC-10Hal.txt`, <https://www.gotrawama.eu/bengt/fectdb/>, read 2026-12-03 (SHA-256 `7b87dfe21503206d42c190e952906e301bfc41b5353d43fa7c397cf4e451c476`).
- P. Gustafson, "A thermodynamic evaluation of the Fe–C system", Scand. J. Metall. 14 (1985) 259–267. H. Okamoto, "The C-Fe (carbon-iron) system", J. Phase Equilib. 13 (1992) 543–565, doi:10.1007/BF02665767 (paywalled, not read).
- F. Miani, "The Fe–C Materials Science Toolkit" (2026), tables 6.2 and 7.2, <https://www.gotrawama.eu/fecmaterialstoolkit/files/pdf/fe_c_toolkit_complete.pdf>, as returned by search on 2026-12-03 (secondary source for the textbook values).
- DAMASK: PyPI JSON and sdist `damask-3.1.0.tar.gz` (SHA-256 `1099af766f2fec5172633d6a847fe1de3077674d917b4690253e0cfd5633f781`) `damask/LICENSE`; <https://damask-multiphysics.org/installation/> and its `package_manager.html`, `container.html`, `source_code.html`, read 2026-12-03. Roters et al., Comput. Mater. Sci. 158 (2019) 420–478, doi:10.1016/j.commatsci.2018.04.030.
- code\_aster documentation: R4.04.01 (Introduction, cooling model, hardness model, bibliography) at <https://docaster-en-codeaster-doc-4113bb35b8213385c636b94f1536856d7f617.gitlab.io/manuals/man_r/r4/r4.04.01/>; U4.85.01 `CALC_META` (French, <https://ericca.uqtr.ca/fr14.4/man_u/u4/u4.85.01.pdf>, as returned by search); R4.04.04 for `META_LEMA_ANI`. Read 2026-12-03.

## Decision

Proposed (owner to confirm when the annex E spec is written):

- **The Fe–C benchmark stays on Fe–C.** Database: a Fe–C subset converted from MatCalc `mc_fe` 2.062 (ODbL 1.0 / DbCL 1.0), stored in the repository with its licence notice, source URL, SHA-256 of the original file and the conversion script. Cross-check: Naraghi et al. 2014 (CC BY 4.0, once the licence statement is confirmed).
- **Benchmark answers and tolerances.** Metastable eutectoid within 0.5 K of 999.68 K (Hallstedt 2010, the assessment mc\_fe reproduces) and within 2 K of the measured 1000.8 K; eutectoid austenite 0.76 to 0.80 wt% C; metastable eutectic within 0.5 K of 1421.31 K. The trial met all of these with mc\_fe (999.69 K, 0.762 wt% C, 1421.31 K).
- **pycalphad may be imported in-process** (MIT, dependencies permissive or LGPL-3.0 dynamically linked); `Capabilities.licence` `MIT`, `invocation` `in-process`, `distribution` `pycalphad`. Run it in a worker process all the same, because a large database takes seconds to compile and holds memory. Record symengine's bundled GMP, MPFR, MPC, FLINT and LLVM in `docs/DECISIONS.md` with the dependency.
- **The adapter owns database loading:** read as Latin-1 or UTF-8, convert known dialects (MatCalc) by a tested filter that changes no number, refuse third-generation magnetic descriptions unless translated, and report each skipped command as an issue with a code (spec 1: no loader raises).
- **DAMASK stays "then", as a separate process,** installed from distribution packages, conda or the Docker image; spec 6's licence column changes to AGPL-3.0-or-later (sdist LICENSE read 2026-12-03).
- **Code\_Aster metallurgy is documented in R4.04.01 and U4.85.01;** spec 7's "documentation reference added at annex E research" is these two documents.

Open questions:

- **Blocking (licence acceptance):** may Ithax ship ODbL-1.0 databases? Options: (a) yes, as separate files with notice and share-alike for derived subsets (recommended); (b) CC BY or CC0 only, so Naraghi 2014 alone for Fe–C; (c) no bundled databases, the user downloads them. Default (a), subject to the lawyer review that spec 1 already requires before the first public release.
- **Blocking (licence acceptance):** accept pycalphad in-process with symengine's bundled LGPL-3.0 libraries. Default yes, recorded in `docs/DECISIONS.md`.
- **Reversible:** whether to keep the trial's MatCalc filter or ask the MatCalc authors for a pycalphad-compatible export (the pycalphad test file `mc_fecocrnbti.tdb` was produced by a pycalphad round trip).
- **Reversible:** DAMASK on Ubuntu 24.04 through Docker or conda rather than the PPA.

## Tested

`docs/research/spec-6-trials/pycalphad/trial_fe_c.py` with `matcalc_dialect.py`; output in `output.txt`. pycalphad 0.12.0, numpy 2.5.5, Python 3.12, scratch virtual environment.

- **Method.** For each database, `equilibrium()` over a temperature vector at an overall composition inside the three-phase tie line (0.40 wt% C below the eutectoid, 3.50 wt% C below the eutectic); the invariant is where the high-temperature phase (austenite or liquid) first appears, bracketed at 2 K and then at 0.01 K. Results are in the table above.
- **Errors captured.** mc\_fe 2.062 as published: `UnicodeDecodeError` given as a path, `ParseException: Invalid TDB syntax.` given as Latin-1 text.
- **Time.** 2.6 to 6.4 s per database for four invariants in the recorded run (1.5 to 3.8 s in an earlier run on a quieter machine).
- **Not tried:** a full binary map (`pycalphad.mapping`), Al–Mg with `mc_al` 2.037 for AA5052 (downloaded, not calculated), DAMASK and Code\_Aster runs.
