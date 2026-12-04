# Spec 6 research: the 3D results viewer

## Question

Spec 6 names "VTK through PyVista" as the basis of the results viewer, which shows fields on the 3D model with slices, probes and animation, and which spec 5's multibody preview also uses in Phase 3. The interface is React with React Flow in a Tauri 2 window (spec 3), which on Linux is the system's WebKitGTK; the service is FastAPI. How should a 3D view be embedded in that interface: vtk.js, Trame, three.js with a VTU or glTF loader, itk-vtk-viewer or ParaView Glance? What do the `vtk`, `pyvista` and `trame` wheels bundle, and under which licences? Does off-screen rendering work headless, for images in reports? What should the service send to the interface, and how large may it be?

## Finding

Read and tried on 2026-12-03 in the research container (Ubuntu 24.04, no display, Mesa 25.2.8, no GPU, 4 cores shared with other sessions).

### Where the view is drawn

| Option | Version (date), licence | How it would fit | Finding |
| --- | --- | --- | --- |
| vtk.js (`@kitware/vtk.js`) | 38.1.1 (2026-11-30), `BSD-3-Clause`; its 13 dependencies are MIT, ISC, BSD-3-Clause or "WTFPL OR MIT"; peer dependency `wslink` | A React component owns a `<div>`; the service sends VTP (VTK XML polydata) files | Rendered the trial surface with its point field in headless Chromium and WebKit. Bundled with esbuild: 1,268,909 bytes minified, 343,215 gzipped (geometry profile and XML reader only). Bundling needs the `events` and `url` browser packages, which vtk.js's XML code imports from Node |
| three.js | 0.187.0 (2026-10-30), `MIT`, no dependencies | The service converts results to glTF (binary `.glb`) with the colour map baked in, or sends geometry plus arrays to a custom loader | Rendered the same surface from `.glb`. Bundle with `GLTFLoader`: 621,770 bytes minified, 156,326 gzipped. No VTK readers, colour maps, slicing or scalar bars: each is product code |
| Trame (`trame`, `trame-vtk`, `trame-server`, `trame-client`, `wslink`) | trame 4.0.0 (2026-09-09) `Apache License 2.0`; trame-vtk 2.11.17 BSD; trame-server 4.1.3 Apache-2.0; trame-client 4.1.4 MIT; wslink 2.6.0 BSD (PyPI metadata) | A second web server (aiohttp, through wslink) in the service process renders with VTK and streams images, or syncs geometry to vtk.js, over a websocket. Its client is Vue; `@kitware/trame-react` 1.2.1 was last published 2024-12-23, so React embedding is an `<iframe>` | Not run. It needs a second server and port beside FastAPI and a Vue page inside the React interface; spec 3 has one service with one API |
| itk-vtk-viewer | 14.51.0, last published 2024-06-21, `BSD-3-Clause`, 143.6 MB unpacked | A complete viewer application | Not run: no release in 2.5 years, image-oriented, and its size |
| ParaView Glance | BSD-3-Clause (`LICENSE`, Kitware/glance) | A standalone web application built on vtk.js | Not a component; not evaluated further |

The browser trial (`spec-6-trials/viewer/web/`, `output_web.txt`) served the bundles and payloads over local HTTP to Playwright:

| Browser | WebGL | vtk.js, `.vtp` | three.js, `.glb` |
| --- | --- | --- | --- |
| Chromium 158.0.8127.88 headless | WebGL2, SwiftShader (software) | 2,847 points, 5,694 triangles, field range 0.0928–1, first frame 371 ms; 51,911 coloured pixels | 5,694 triangles, 181 ms; 45,618 coloured pixels |
| WebKit 26.6 (Playwright build) headless | WebGL2 (renderer string masked as "Apple GPU") | same data, 523 ms; 52,178 coloured pixels | 269 ms; 45,628 coloured pixels |

Playwright's WebKit is not the WebKitGTK 4.1 that Tauri loads (2.54.2 in spec 3's framework check); WebGL in the real shell was not tried. Spec 3 says graphics hardware is never required; both browsers here rendered with software WebGL, which is what a low-tier machine without a usable GPU driver gets.

### The VTK wheel and its licences

`vtk_licences.py` (`output_vtk_licences.txt`):

- `vtk` 9.7.2 (2026-11-04): wheel 139.7 MB, `vtkmodules` 564 MB installed. `METADATA` says `License: BSD`; the only licence file is `licenses/LICENSE`, VTK's `Copyright.txt` (BSD-3-Clause, Ken Martin, Will Schroeder, Bill Lorensen). The third-party licences are not in the wheel.
- It bundles 36 third-party libraries: cgns, exodusII, expat, fmt, freetype, gl2ps, glad, h5hut, hdf5 (and hl), ioss, jpeg, jsoncpp, kissfft, libharu, libproj, libxml2, loguru, lz4, lzma, metaio, netcdf, ogg, png, pugixml, scn, sqlite, sys, theora, tiff, token, verdict, vpic, x11, xdmf2, zlib.
- VTK's own `ThirdParty/<name>/CMakeLists.txt` at tag v9.7.2 declares an SPDX identifier for each: all permissive (Zlib, BSD-2/3-Clause, MIT, FTL, IJG, Libpng, libtiff, BSL-1.0, Apache-2.0, blessing, public domain) except two with conditions. `gl2ps` is under the GL2PS licence, whose text requires modified versions to be distributed under the same terms; Ithax does not modify it. `xdmf2` is "LicenseRef-BSD-4-Clause-Modif", whose `Copyright.txt` is BSD-3-Clause plus "Modified source versions must be plainly marked as such", with no advertising clause. libharu is Zlib and exodusII BSD-3-Clause. Nothing copyleft in the sense of GPL or LGPL was found. `metaio` and `doubleconversion` carry no SPDX line (MetaIO is ITK's, Apache-2.0 as ITK states; not re-read).
- PyVista 0.49.3 (2026-11-24): `MIT` (`LICENSE` in the repository; `License-Expression: MIT` on PyPI). Its runtime dependencies in the trial venv (matplotlib, pooch, scooby, pillow, numpy, cyclopts, rich) are permissive.

### Off-screen rendering for reports

`run_offscreen.py` and `trial_offscreen.py` (`output_offscreen.txt`) render the plate with a hole, 22,211 points in 12,308 quadratic tetrahedra, with a made-up scalar field, to an 800 × 400 PNG:

| Render window | How chosen | Result |
| --- | --- | --- |
| `vtkEGLRenderWindow`, Mesa EGL 1.5 | VTK 9.7.2's default with no `DISPLAY` | Works, 1.52 s, exit 0 |
| `vtkXOpenGLRenderWindow` | under `xvfb-run` | Works, 1.18 s, exit 0 |
| `vtkEGLRenderWindow` | `VTK_DEFAULT_OPENGL_WINDOW=vtkEGLRenderWindow` | Works, 1.00 s, exit 0 |
| `vtkOSOpenGLRenderWindow` | `VTK_DEFAULT_OPENGL_WINDOW=vtkOSOpenGLRenderWindow` | Fails: "libOSMesa not found", then a segmentation fault (exit 139) |

All three working runs drew the same image (41,630 coloured pixels; `plate_offscreen_egl.png`). Times are wall times on a shared machine. The EGL path needs the system's Mesa EGL and DRI libraries (`libegl-mesa0`, `libgl1-mesa-dri` here), which the Linux package must depend on; a missing OSMesa crashes the process rather than raising, so report rendering must run in a child process.

### Payload sizes

The plate's outer surface, extracted and decimated with VTK, written as binary VTP (zlib, base64 inline) and as glTF binary with PyVista:

| Decimation | Triangles | `.vtp` bytes | `.glb` bytes |
| --- | --- | --- | --- |
| none | 5,694 | 100,662 | 169,364 |
| 50 % | 2,846 | 53,694 | 85,823 |
| 90 % | 568 | 13,654 | 18,995 |

About 18 bytes per triangle for VTP with one scalar field, about 30 for glTF with baked colours. A surface of 200,000 triangles would be about 3.5 MB of VTP by this rate (extrapolated, not measured).

## Sources

- npm registry, <https://registry.npmjs.org/>, for `@kitware/vtk.js`, `three`, `itk-vtk-viewer`, `@itk-viewer/viewer`, `@kitware/trame-react`, `@react-three/fiber`, `@react-three/drei`, `@xyflow/react`, read 2026-12-03 (`output_npm_facts.txt`).
- PyPI JSON for `vtk`, `pyvista`, `trame`, `trame-vtk`, `trame-server`, `trame-client`, `wslink`, read 2026-12-03 (`../geometry/output_wheel_sizes.txt`).
- Installed `vtk-9.7.2.dist-info/{METADATA,licenses/LICENSE}`; VTK v9.7.2 `ThirdParty/*/CMakeLists.txt`, `ThirdParty/gl2ps/vtkgl2ps/COPYING.GL2PS` and `ThirdParty/xdmf2/vtkxdmf2/Copyright.txt` at <https://raw.githubusercontent.com/Kitware/VTK/v9.7.2/>, read 2026-12-03.
- `LICENSE` files on GitHub, read 2026-12-03: Kitware/vtk-js (BSD-3-Clause), mrdoob/three.js (MIT), Kitware/trame (Apache-2.0), Kitware/itk-vtk-viewer (BSD-3-Clause), Kitware/glance (BSD-3-Clause), pyvista/pyvista (MIT).
- Spec 3, "Hardware tiers" and "Architecture"; `docs/research/spec-3-framework-check.md` (WebKitGTK 2.54.2); spec 5, scope and Q1 (#231).

## Decision

Proposed (owner to confirm with the spec 6 detailed section):

- **Split.** The service computes with VTK through PyVista (reading results, extracting and decimating surfaces, slicing, probing, colour ranges, report images). The interface draws with vtk.js inside a React component, so the view runs in the Tauri window without a second server. Trame is not used: it needs its own websocket server and a Vue page. three.js stays the fallback if vtk.js's bundle size or WebKitGTK behaviour becomes a problem; it would need product code for colour maps and scalar bars.
- **What the service sends.** For a result view: the decimated outer surface as binary VTP with the requested field arrays, once per mesh. For animation: the surface once, then one Float32 array per step and field. For a slice: the cut surface as VTP, made in the service. For a probe: JSON values at the requested points, from VTK's probe filter. Volume meshes never go to the interface. For spec 5's multibody preview: each body's surface once (VTP), then per-frame positions and orientations (7 numbers per body per frame).
- **Size limits** (proposed, to be measured on the low tier): a view's surface is decimated to at most 200,000 triangles; a single response at most 16 MB; animations stream steps on demand rather than all at once. The limits go in the tier table spec 3 leaves to Phase 3.
- **Report images.** Rendered off screen by PyVista in a child process using EGL, with Xvfb as the fallback; the Linux package depends on Mesa's EGL and DRI libraries.
- **Licences.** `vtk`, `pyvista` and vtk.js are imported or bundled; their licence texts and those of VTK's third-party libraries (taken from VTK's source, since the wheel lacks them) go on the licences page.

Open questions:

- **Blocking (`/v1`):** the viewer endpoints (surface, field step, slice, probe) and their formats are additions to `/v1`. Recommended default: binary VTP for geometry, raw little-endian Float32 for field steps, JSON for probes.
- **Blocking (platform):** WebGL in Tauri's WebKitGTK on Linux and under WSL 2 was not tried. Recommended default: a check in the desktop shell test (`tests/desktop/`) that a vtk.js canvas renders, run on CI before the viewer milestone starts.
- **Reversible:** the 200,000-triangle and 16 MB limits; three.js as fallback; whether Trame is reconsidered if server-side rendering of very large meshes is needed for the cluster target.

## Tested

Scripts and outputs in `docs/research/spec-6-trials/viewer/`; each script's docstring or header gives its install and run lines.

- `trial_offscreen.py` and `run_offscreen.py` → `output_offscreen.txt`, `plate_offscreen_egl.png`: four render windows, payload sizes.
- `web/` (`viewer_vtkjs.js`, `viewer_three.js`, `page.html`, `run.mjs`, `package.json`), run by `run_web.py` → `web/output_web.txt`: vtk.js and three.js in headless Chromium and WebKit through Playwright 1.63.0.
- `vtk_licences.py` → `output_vtk_licences.txt`; `npm_facts.py` → `output_npm_facts.txt`.
- Not tried: Trame; WebGL inside the Tauri shell (WebKitGTK) and under WSL 2; slices, probes and animation in the browser; a mesh larger than 22,211 points; picking faces in the browser to name regions.

Rewritten in Python under `docs/research/trial_children.py` on 2026-12-04, as `run_offscreen.py` and `vtk_licences.py` (review of #303, fifth finding: a shell driver passed no stop on to what it started), and rerun: every back end gave the same result and image (41,630 coloured pixels), OSMesa the same segmentation fault (reported as signal −11 rather than the shell's 139), the payload sizes were the same to the byte, and `vtk_licences.py` gave the same output as before.

`web/run.mjs` starts browsers through Playwright, so it now runs only under the Python driver `run_web.py`, which supervises node and its browsers as one process group (review of #303). Rerun on 2026-12-04 on the built copy: the same points, cells, range, WebGL version and coloured pixels in both browsers; only the times changed.
