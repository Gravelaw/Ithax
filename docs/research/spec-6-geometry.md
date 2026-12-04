# Spec 6 research: the geometry layer

## Question

Spec 6's geometry service imports STEP files, builds simple shapes from parameters, and makes 2D sketches for flat and axisymmetric models, on "OpenCASCADE through a Python layer". Which Python layer: the OCP bindings (`cadquery-ocp`), CadQuery, build123d, pythonocc-core, FreeCAD used as a library, or Gmsh's own OpenCASCADE kernel (`gmsh.model.occ`)? What does each install, what does its wheel bundle, and under which licences? How do named regions ("clamped end", "hole") survive a change of parameters and a STEP round trip, given the topological naming problem?

Meshing itself, Gmsh's licence and region names across a remesh are in the meshing note (`spec-6-trials/gmsh/`); this note does not repeat them.

## Finding

Read and tried on 2026-12-03 in the research container (Ubuntu 24.04, Python 3.12, 4 cores shared with other sessions).

### Candidates

| Layer | Version (date) | Install | Size | Import (warm) | Licence, as read |
| --- | --- | --- | --- | --- | --- |
| `cadquery-ocp-novtk` (OCP bindings, OCCT 8.0.1 inside) | 8.0.1.1.0 (2026-10-05) | PyPI wheel, 66.8 MB | venv 380 MB | 0.53–0.58 s (`import OCP.BRepPrimAPI`) | Wheel `METADATA`: `Apache-2.0` (the bindings). No licence file in the wheel. Bundled OCCT is LGPL-2.1 with the Open CASCADE exception (`LICENSE_LGPL_21.txt` and `OCCT_LGPL_EXCEPTION.txt` in the OCCT repository; conda-forge `occt` 8.0.2 declares `LGPL-2.1-only`) |
| `cadquery-ocp` (OCCT 7.9.3) | 7.9.3.1.1 (2026-05-28) | PyPI wheel, 67.8 MB; requires `vtk==9.6.2` | (in the CadQuery venv) | | As above |
| build123d | 0.13.0 (2026-09-21) | PyPI, pure Python 0.4 MB; pulls `cadquery-ocp-novtk` 8.0.1 and 58 other packages (scipy, sympy, scikit-learn, IPython, ezdxf, lib3mf …) | venv 836 MB (978 MB once Gmsh was added for `trial_two_occt.py`) | 1.97–2.16 s | `Apache-2.0` (`METADATA`; `LICENSE` in the GitHub repository) |
| CadQuery | 2.8.0 (2026-06-21) | PyPI, pure Python 0.2 MB; pulls `cadquery-ocp` 7.9.3, VTK 9.6.2, trame, casadi, nlopt, numba (45 packages) | venv 1.7 GB | 1.71–2.59 s | `Apache Public License 2.0` (`METADATA`); casadi 3.8.2 is `LGPL-3.0-or-later` (classifier) |
| pythonocc-core | 8.0.1.2 (2026-11-23) | conda-forge only, 50.3 MB package | not installed | | `LGPL-3.0-or-later` (conda-forge); `LICENSE` in the repository is LGPL-3.0 |
| FreeCAD as a library | conda-forge build 2026.09.16 | conda-forge only, 121.8 MB package plus Qt and the rest | not installed | | `LGPL-2.1-or-later` (conda-forge); `LICENSE` in the repository is LGPL-2.1 |
| Gmsh's OCC kernel | Gmsh 4.15.2 (2026-03-24), OCC 7.8.1 inside (`gmsh -info`: "OCC version : 7.8.1") | PyPI wheel, 40.0 MB; needed for meshing anyway | (gmsh alone is small; the venv measured also held VTK) | 0.10–0.13 s | GPL-2.0-or-later with a linking exception; see the meshing note |

Sizes and dates are from PyPI and the anaconda.org API (`output_wheel_sizes.txt`, `output_conda_facts.txt`); import times from `time_imports.py` (`output_imports.txt`, three fresh interpreters each; the first build123d import in the trial took 7.23 s with a cold file cache).

### What the OCP wheels bundle

`inspect_ocp_wheels.py` (`output_ocp_wheels.txt`) read the installed files:

- `cadquery-ocp-novtk` 8.0.1.1.0 holds 76 shared libraries: 51 OCCT toolkits (`libTK*`) and 25 others copied by auditwheel from AlmaLinux 8 packages (its SBOM): FreeImage 3.17.0, LibRaw 0.19.5, OpenEXR/IlmBase 2.2.0, JasPer 2.0.14, jxrlib, libjpeg-turbo, libpng, libtiff, libwebp, OpenJPEG, Little CMS, FreeType 2.9.1, fontconfig, fmt 6.2.1, bzip2, xz, libuuid and GCC's `libgomp`. No VTK, no TBB.
- `cadquery-ocp` 7.9.3.1.1 holds 69: 47 OCCT toolkits and 22 others from Ubuntu 20.04 packages, the same image libraries plus `libjbig` and `libzstd`.
- Neither wheel ships a licence file: not OCCT's LGPL text, not its exception, not those of the libraries above. A product that redistributes the wheel must add them itself.
- Licences of the bundled libraries, as their projects state them (not re-read from source for this note): FreeImage is GPL-2.0 or GPL-3.0 or the FreeImage Public Licence; LibRaw is LGPL-2.1 or CDDL-1.0; JBIG-KIT (`libjbig`, 7.9.3 only) is GPL-2.0-or-later; `libgomp` is GPL-3.0 with the GCC Runtime Library Exception; FreeType is FTL or GPL-2.0; the rest are permissive (BSD, MIT, libpng, libtiff, IJG, public domain). Each copyleft one has an option that may be combined with AGPL-3.0 (GPL-3.0 for FreeImage and JBIG-KIT, LGPL for LibRaw and OCCT).
- The image libraries are old (FreeImage 3.17 is from 2015 and FreeImage is unmaintained; libtiff and LibRaw have had many security fixes since). OCCT loads them for textures and image export, not for B-rep work; Ithax should never hand user images to OCCT.

### Trials

**build123d** (`trial_build123d.py`, `output_build123d.txt`). A plate with a central through hole, built at (L, W, t, r) = (100, 40, 5, 5) and (120, 40, 5, 8) mm. Volumes equal the closed form to the printed six decimals (19607.300918 and 22994.690351 mm³). Each was written to STEP (19,045 bytes), read back, and its faces named by geometric predicate: "planar, normal −x, at x = 0" is `clamped_end`, "planar, normal +x, at x = L" is `loaded_end`, "cylindrical" is `hole`. The same faces got the same names before and after the STEP round trip and at both parameter sets. Face order happened to stay the same here; nothing in OCCT promises it. The centre build123d reports for the full cylindrical hole face was (45, 0, 2.5), not the axis (50, 0, 2.5), so predicates must test the surface's axis and radius, not the face centre.

**Names inside STEP** (`trial_ocp_xcaf_names.py`, `output_ocp_xcaf_names.txt`). build123d writes only the top label: the part's name `plate` reached the STEP text, face labels did not, and the re-imported faces had empty labels. Writing face names as XCAF sub-shape labels with plain OCP gave the same result under OCP 8.0.1 and 7.9.3: `plate` written, `clamped_end`, `loaded_end` and `hole` not, and no named sub-shapes on reading back. OCCT's switch for this (`write.stepcaf.subshapes.name`) was not accepted by `Interface_Static.SetIVal` in either build (it returned `False`). Gmsh's `Geometry.OCCImportLabels` on that file found only the volume name `Shapes/plate`. Face names in STEP are therefore not a dependable carrier, from Ithax's own files or from other CAD tools.

**Gmsh's OCC kernel** (`trial_gmsh_occ.py`, `output_gmsh_occ.txt`). A roll, a cylinder with 45° chamfers on both end edges, at (R, L, c) = (0.10, 1.0, 0.01) and (0.15, 1.6, 0.02) m. Volumes equal the Pappus closed form, 0.031355189 and 0.112737100 m³. Faces: one `Cylinder` (barrel), two `Cone` (chamfers), two `Plane` (ends). Named by predicate (type plus bounding box), the names were identical after a STEP round trip (10,855 bytes) and at both parameter sets. Gmsh's `getType` reported four of the NIST part's faces as `Unknown` where build123d reported cylinders and tori, so predicates over Gmsh entities may need the bounding box and adjacency rather than the surface type alone.

**Public STEP file** (both trials). NIST MBE PMI test case FTC-11, AP203 geometry only (`nist_ftc_11_asme1_rb.stp`, 7,634 bytes, kept beside the trials; NIST's download page says the files "can be used without any restrictions" and asks for acknowledgement). Both build123d and Gmsh read one solid of six faces and volume 5129.386 mm³, in 0.007 s and 0.005 s. The larger CTC-01 (235,171 bytes) is in the same NIST archive (`nist-pmi-step-files.zip`, 13,976,599 bytes, SHA-256 `8fa78429e6d8d9b0d7681d223b6aa9ec98c3772185c55b1a0e3679b21c181911`).

**Two OCCT builds in one process** (`trial_two_occt.py`, `output_two_occt.txt`). build123d (OCCT 8.0.1) and Gmsh (OCCT 7.8.1) were imported together in both orders; a box made by build123d was read by Gmsh through STEP and meshed (volume 6000, 286 nodes), exit status 0 both times. The first version of the trial imported build123d first in both branches (review of #303); the rerun on 2026-12-03 imports Gmsh first in the `gmsh-first` branch, and Python's `-X importtime` log confirmed the order in each run. This one case shows no symbol clash; it does not prove there is none.

### Named regions and the topological naming problem

OCCT numbers faces by traversal order, and an edit that splits, merges or reorders faces changes the numbers: the "topological naming problem" FreeCAD spent years on. Three ways to keep a region name through a change:

1. **Geometric predicates** (tried above): a region is a rule over geometry, such as "planar face with outward normal +x at x = L" or "cylindrical face with axis z through (L/2, 0) and radius r". The rule is evaluated after every rebuild. It survives parameter changes and STEP round trips, and it needs no CAD history. It can match zero faces (the feature was removed) or several (a face was split), which must be reported, never guessed.
2. **Picked-face fingerprints**: for an imported STEP with no parameters, the user clicks faces; Ithax stores each picked face's surface type, centroid, area, normal and bounding box. When the file is replaced by a revised one, each name goes to the one face within tolerance of its fingerprint, or is reported as lost.
3. **History-based naming** (OCCT's `TNaming`, FreeCAD 1.0's algorithm): tracks faces through each modelling operation. It needs the modelling history inside the product, which an imported STEP file does not have.

Loads and constraints in the model file are already bound to region names, never to mesh numbers (spec 6). This note adds: never to OCCT face numbers either.

## Sources

- PyPI JSON for each pinned package, <https://pypi.org/pypi/{name}/{version}/json>, read 2026-12-03 (`spec-6-trials/geometry/output_wheel_sizes.txt`).
- anaconda.org API, <https://api.anaconda.org/package/conda-forge/{pythonocc-core,freecad,occt}>, read 2026-12-03 (`output_conda_facts.txt`).
- Installed wheels: `cadquery_ocp_novtk-8.0.1.1.0.dist-info/{METADATA,sboms/auditwheel.cdx.json}`, `cadquery_ocp-7.9.3.1.1.dist-info/…`, `build123d-0.13.0.dist-info/METADATA`, `cadquery-2.8.0.dist-info/METADATA`, `casadi-3.8.2.dist-info/METADATA`.
- Licence files read on GitHub on 2026-12-03: OCCT `LICENSE_LGPL_21.txt` and `OCCT_LGPL_EXCEPTION.txt` (<https://github.com/Open-Cascade-SAS/OCCT>); OCP `LICENSE` (Apache-2.0, <https://github.com/CadQuery/OCP>); build123d `LICENSE` (Apache-2.0); pythonocc-core `LICENSE` (LGPL-3.0); FreeCAD `LICENSE` (LGPL-2.1).
- NIST, "Download Free CAD Models, STEP Files, and Test Results", <https://www.nist.gov/el/systems-integration-division-73400/mbe-pmi-validation-and-conformance-testing/download-free-cad>, read 2026-12-03; archive <https://www.nist.gov/document/nist-pmi-step-files>.
- `gmsh -info` of the 4.15.2 wheel (OCC version 7.8.1, build date 20260324).

## Decision

Proposed (owner to confirm with the spec 6 detailed section):

- **Geometry layer: Gmsh's OCC kernel first.** `gmsh.model.occ` covers what spec 6 asks for at the start: STEP import, primitives, booleans, chamfers and fillets, extrusion and revolution of 2D sketches. Gmsh is needed for meshing anyway, so the layer adds no package, no second OCCT and no image libraries. Its invocation (in-process or process) follows the meshing note's licence reading.
- **build123d as the fallback** when a template needs modelling Gmsh lacks (shells, lofts, sweeps along paths, text). If adopted: `cadquery-ocp-novtk` installed without build123d's optional weight where possible, licence files for OCCT, FreeImage, LibRaw and the rest added to the licences page by hand, since the wheel has none. CadQuery is not proposed (VTK 9.6.2 pinned beside the VTK the viewer needs, plus casadi, numba and trame); pythonocc-core and FreeCAD are not proposed (conda only, and FreeCAD is an application, not a library).
- **Region rule.** A named region is stored in the model file as a geometric predicate for parametric shapes, or as a picked-face fingerprint for imported STEP, and is re-evaluated after every geometry rebuild. Zero or several matches is an issue with a code, not a guess. OCCT face numbers and face names inside STEP files are never stored.
- **Benchmark.** The plate with a hole and the roll keep their region names across the two parameter sets and a STEP round trip; NIST FTC-11 imports as one solid of six faces with volume 5129.386 mm³ (within 1e-6 relative).

Open questions:

- **Blocking (licence acceptance):** if build123d is adopted, accept bundled FreeImage (under its GPL-3.0 option), LibRaw (LGPL-2.1), JBIG-KIT (GPL-2.0-or-later, `cadquery-ocp` 7.9.3 only) and OCCT (LGPL-2.1 with exception) in-process. Options: A, accept with the licence texts added to the licences page; B, run build123d in a helper process that writes STEP; C, do not adopt build123d. Recommended default: C until a template needs it, then A. A lawyer confirms before the first public release (spec 1 rule).
- **Blocking (model format):** the form of a region in the model file (predicate kinds and fingerprint fields), which spec 1 must define. Recommended default: predicates of type `plane` (normal, offset), `cylinder` (axis, radius), `box` (contains the face's bounding box) and `pick` (fingerprint), each with a tolerance in model units.
- **Reversible:** whether Gmsh's `Unknown` surface type for tori and B-spline faces needs a fallback through OCP; decided when the first imported template needs it.

## Tested

Scripts and outputs in `docs/research/spec-6-trials/geometry/`; each script's docstring gives its install and run lines. Scratch virtual environments under the session scratchpad, Python 3.12.

- `trial_build123d.py` → `output_build123d.txt`: plate with hole at two parameter sets, STEP round trip, predicate names, face labels through STEP, NIST FTC-11.
- `trial_ocp_xcaf_names.py` → `output_ocp_xcaf_names.txt`, writes `plate_named.step`: face names as XCAF sub-shape labels, under OCP 8.0.1 and 7.9.3; not carried.
- `trial_gmsh_occ.py` → `output_gmsh_occ.txt`: chamfered roll at two parameter sets, STEP round trip, NIST FTC-11, `OCCImportLabels` on `plate_named.step`.
- `trial_two_occt.py` → `output_two_occt.txt`: build123d and Gmsh in one process.
- `time_imports.py` → `output_imports.txt`; `wheel_sizes.py` → `output_wheel_sizes.txt`; `conda_facts.py` → `output_conda_facts.txt`; `inspect_ocp_wheels.py` → `output_ocp_wheels.txt`.
- Not tried: 2D sketches and axisymmetric sections; fillets; a STEP assembly of several parts; STEP files from commercial CAD with face names; pythonocc-core and FreeCAD (conda only); Windows.

Rewritten in Python under `docs/research/trial_children.py` on 2026-12-04, as `time_imports.py`, `conda_facts.py` and `inspect_ocp_wheels.py` (review of #303, fifth finding: a shell driver passed no stop on to what it started), and rerun: `conda_facts.py` and `inspect_ocp_wheels.py` gave the same output as before. `time_imports.py` gave the same warm import times within 0.6 s; its first, cold-cache times were 11 to 36 s on a busy machine, and the `gm` venv had grown to 905M from extra packages, so the table keeps the earlier run.
