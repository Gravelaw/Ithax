# Design

## Verdict
The foundations are unusually good: clean accessibility checks, a computed colour system, one undo history, honest wording. The product still looks and behaves like a well-made form around a small diagram, not a modelling tool. Version 3 of the design system makes that form feel better, but it does not make it a modelling tool. It polishes panes, states and charts, and says nothing about layout quality, copy and paste, finding things, or seeing a model run. **Fix first:** opening a model of 500 blocks takes about 8 s, 1,000 takes 53 s, and 2,000 had drawn nothing after 60 s (DSN-1).

## Keep
1. Accessibility as a build gate. axe found nothing on 14 screens in each theme, and a block can be added and the Connect dialog opened by keyboard alone.
2. Tokens with computed contrast, a second visual cue for every state, and bundled fonts and icons.
3. Autosave, named undo steps, one history across screens, and review of outside changes.
4. The notation registry and the derived-link rule in `canvas-redesign.md`. Stock-and-flow, agents and physical diagrams should each look like their own field.
5. Interaction speed once a model is open: selecting a block took 16 to 29 ms at 500 blocks, and panning held about 50 to 60 frames a second.

## Findings
Scripts are in `/tmp/council/design/`, screenshots in `/tmp/council/design/shots/`. Timings come from a shared 4-core machine in headless Chromium.

| id | sev | finding | evidence | status | fix | size | where |
|---|---|---|---|---|---|---|---|
| DSN-1 | P1 | **Opening a large model freezes the window, and the time grows faster than the square of the size.** Each block, as it is measured, redraws the whole screen. Each redraw rebuilds the "Blocks" table in the side panel, which searches every connection for every row. | `perf.mjs`, table below. `cause.mjs`: 506 side-panel renders to open 500 blocks. With the table switched off, the same instrumented run fell from 21.8 s to 4.0 s. `SidePanel.tsx`, `BlocksTable`; `CanvasScreen.tsx`, `onNodesChange` into `setNodes`. The 200-block budget checks selection only; it records opening time but sets no limit. | NEW (#752 is about parameters and problems) | Index connections and issues once. Memoise the panel and draw only visible rows. Keep block measurements out of the screen's state. Add an opening budget at 500 and 2,000 blocks. | S, then M | M23i, before #582 moves the code |
| DSN-2 | P1 | **Every template opens with an accidental layout.** No template stores positions, and the fallback places blocks four to a row in file order, ignoring connections. In Clinic, the route to `treatment_rooms` runs behind `exam_rooms`, exit lines cross the staffing lines, and route names print over the block's own name. In Warehouse, the "sets hours" label is half hidden. A model built by an assistant that sets no positions gets the same grid. | `model.ts:158` `positionOf`; no `ui` key in any of 12 templates; `canvas-clinic_patient_flow-1440.png`, `canvas-warehouse_pick_pack-1920.png` | NEW for process (`canvas-redesign.md` plans `layout` for unplaced nodes, but says nothing changes on the process canvas) | A layered layout for any model without positions, a "Tidy" command as one undo step, and hand-placed positions in the templates. Put route labels outside the block. | M | Templates now; layout in M23a |
| DSN-3 | P1 | **The editing a modeller expects is missing.** There is no copy, paste or duplicate, no align, no notes, no groups. Selecting 25 blocks by a box works, but the panel then offers only "Delete". | `edit.mjs`: Ctrl+C, V and D leave 200 blocks at 200. `canvas-interactions.md:207` lists these as later; no open issue matched. [JaamSim 2026-01](https://groups.google.com/g/jaamsim-users/c/sGcEQC-HDXQ) (24 Feb 2026), which is free, has "Paste Clone" and cloned SubModels. | NEW (deferred, then dropped) | Copy, paste and duplicate first, including between projects. Then edit one setting across a selection, insert on a line, align, and notes. | M | Straight after M23a, before beta |
| DSN-4 | P1 | **After a run the canvas shows nothing.** The design promises busy rings, wait chips, a bottleneck mark and items moving along the lines, "a model that visibly works after a run". None is built. Watching a model run is what people expect from simulation software. | `design-system.md` "After a run"; no code for "Pause flow", "Hide run" or moving items; the canvas of a finished run is unchanged | TRACKED BUT TOO SMALL (#269 covers numbers only; motion has no issue) | First the overlay from `summary.json`. Then a replay of one repeat run from a recorded event trace, with a time slider and pause. Dots paced from averages must be labelled "illustration". | M, then L | Overlay in M21a; replay before M29 |
| DSN-5 | P1 | **No sub-models, so large models cannot be read.** Zoom stops at 20%, and 500 blocks in rows of 40 do not fit even then. The design says text hides below 50% zoom; it does not, so users see grey specks. | `perf-500.png`; `CanvasScreen.tsx:114` | NEW; the owner put grouping "first in line". Agrees with ARC-4 | Groups that collapse to one block with ports, a breadcrumb, and the promised simplified blocks below 50%. | L | With ARC-4 |
| DSN-6 | P2 | **There is no way to find anything.** The accessibility and interaction documents list Ctrl+F and a right-click menu as if they existed. Neither does. | `kb2.mjs`: Shift+F10 opens no menu; no handler in `ui/src` for either | NEW (noted in `spec-3-panes-and-drag.md`, no open issue found) | One Ctrl+K palette for commands, blocks, settings, screens, templates and help, plus the context menu. Correct the documents today. | M | M23a |
| DSN-7 | P2 | **System dynamics and agent results put the answer last.** These models are read as curves. Results leads with "No finding rule fired at the thresholds in Settings", then 15 or more rows such as "infected time of max", with the first chart about 900 px down. It shows one state at a time, not susceptible, infected and recovered together. | `results-epidemic_agents-1440.png`, `results-drug_infusion-1440.png` | PARTLY TRACKED (#595, #593, #713; none sets a results layout per domain) | A results layout per domain, chosen as the canvas notation is: curves first for stepped models, plan table first for optimisation, Gantt for schedules, map for routes. | M | M21a |
| DSN-8 | P2 | **An inline error breaks the form it is in.** Typing `45,5` in a goal coefficient pushes the next field about 640 px to the right. | `dec.mjs`, `decimal-comma.png` | NEW | Put the message on its own row, at a fixed measure. | S | M23i |
| DSN-9 | P2 | **English only, with no route to anything else.** Text is written into components. Dates and numbers are fixed to en-GB and en-US. A decimal comma is stored as text and reported as E123. Stylesheets have 26 left/right rules and no logical ones. | `results/display.ts:77,183`; `components/counts.ts:7`; no translation library | NEW (#610 covers the comma in data import only) | Accept a decimal comma where it is unambiguous. Route all numbers through one formatter. Move text to a catalogue before M23a adds screens. Service messages need a code and parameters, not only a sentence. Defer right-to-left layout, but write logical CSS from now on. | L | Catalogue at M23a; first language after beta |
| DSN-10 | P2 | **The canvas is a minority of its own screen.** At 1280 × 800 it gets 39% of the window. An empty Problems panel takes 160 px, and with nothing selected the side panel shows an "Add parameter" form and a table whose words break ("Sele ct"). | `canvas-warehouse_pick_pack-1280.png` | PARTLY TRACKED (#714, #614, #697) | With nothing selected, show a model summary: name, question, run length, key measure, last result. Move the block list to an Outline tab. | M | M23i or M23a |
| DSN-11 | P2 | **The information architecture is process-shaped.** Five equal rail items are really steps of one project. "Experiment" means little for a plan; "Run monitor" is a state, not a place. | Rail in every screenshot; previously raised in the product review, with no issue found for the rail | TRACKED BUT DROPPED | Rail: Home, Model, Data, Study, Results. Fold the monitor into Results, with a run chip in the top bar. | M | Before the beta walkthroughs |
| DSN-12 | P2 | **Visual hierarchy is flat.** Screens use one near-cream surface, similar outlines on every control, and half-empty pages at 1440 and above. Text size is five full-width radio boxes. Selects in the Plan view, and chart text, fall back to a system font. | `settings-1440.png`, `canvas-product_mix-1440.png`, `results-staff_rota-1440.png` | PARTLY TRACKED (#711, #713) | Segmented controls for short choices, a page grid with a second column, `font: inherit` for the Plan's selects, and the design font in the chart theme. | S | M23i |
| DSN-13 | P3 | **Below about 900 px the canvas is not practical, and on a phone it should not try to be.** At 820 px the palette cuts its own controls, and blocks open at 58%. | `narrow-820.png` | NEW | Declare desktop first. Make Results readable on a phone through export or share, not editing. | S | M29 |

**DSN-1 measurement** (one run each; the 500 row is from two runs)

| Blocks | First block drawn |
|---|---|
| 50 | 0.4 s |
| 100 | 0.5 s |
| 200 | 1.3 s |
| 500 | 7.9 s and 8.4 s |
| 1,000 | 53 s |
| 2,000 | nothing after 60 s, stopped |

The service took 0.44 s to store the 2,000-block model, so the delay is in the interface.

## Future state

**Is version 3 ambitious enough?** No. It is a good second coat, and it should ship as planned. A reviewer would then call Ithax tidy, not excellent. It lacks:
- a canvas quality bar: no line through a block, no label over text, at any template's opening view;
- the replay of a run, and rules for honest animation;
- patterns for Gantt, map, tree, matrix and 3D views, all of which are on the roadmap;
- a results layout per domain, and a data table component for thousands of rows;
- a compact density for expert users;
- content rules: names not identifiers, one voice, translated text length.

**Does the direction hold for each domain?** The warm palette and plain words do. The single canvas does not, and M23a's notations are the right answer. The frame needs a *view* contract beside the notation contract:

| Domain | Main view | Needs |
|---|---|---|
| Process, physical | Graph | Groups, layout, replay |
| System dynamics, agents | Graph | Curves beside the model, live sliders where a run is short |
| Optimisation | Table | A real grid with paste from a spreadsheet; the diagram stays a teaching view |
| Scheduling (M31) | Gantt | Canvas 2D drawing, zoom by time, drag to test a change |
| Routing (M33) | Plane plot | Works with no map tiles; an optional user-supplied map later |
| CAD, mesh, fields | 3D viewer | Outline tree, region picking, legend, slice, probe |

**Rendering**
- Keep React Flow. Its drawing was not the bottleneck I found. Do not move the graph to WebGL on this evidence; measure again after DSN-1.
- For 3D, keep spec 6's choice of vtk.js. three.js is a general scene library, so slices, probes and colour maps for fields would be ours to write. Load it only when a 3D view opens.
- Target WebGL2, not WebGPU. The [WebKitGTK bug for WebGPU](https://bugs.webkit.org/show_bug.cgi?id=257694) is still open, though its last comment is from 2023, and vtk.js calls its own WebGPU support ["preliminary"](https://kitware.github.io/vtk-js/docs/develop_webgpu.html).
- WebGL in the Tauri window is a real risk. [Tauri's page](https://v2.tauri.app/develop/debug/linux-graphics/) (25 Nov 2026) says WebGL2 can start and still run on a slow path, hides the renderer's name, and advises a fallback without WebGL on Linux. Before Phase 3, #602 tests only the WSL 2 case; spec 6 checks Linux just before the viewer milestone, which is late. **Add plain Linux with an NVIDIA and an Intel card to #602**, and let "open in your browser" be the fallback.

**Frontend code.** The shared session store is sound. The large screens are not a problem of size but of scope: `ProcessCanvas` holds drawing state, so any drawing change redraws panel, palette and problems. #582 is right, but "moving with no behaviour change" would carry DSN-1 into every new notation. Fix DSN-1 first. Compressed JavaScript is about 454 kB in three main files, which is fine for a desktop app.

**Five moves that would visibly beat AnyLogic, Simio and JaamSim for a newcomer.** This is a design judgement; I did not run those products.
1. **The model tells you the answer in place.** After a run the bottleneck glows on the canvas, with one sentence and a "Try one more" button (DSN-4).
2. **Replay.** Drag a time slider and see the queue form at 10:40, then share that moment (DSN-4).
3. **Always tidy.** Any model, from a template or an assistant, opens as a drawing you would put in a report (DSN-2).
4. **Today against the change, side by side.** "Try a change" is already the best flow here. Make it a split view, with both canvases and one difference.
5. **Ask, or press Ctrl+K.** One box finds a block, runs a command or explains a word (DSN-6).

**Suggested order:** DSN-1, DSN-8 and DSN-12 in M23i. Hand-placed templates now. M23a with layout, find and the view contract. A short "canvas editing" milestone (DSN-3 and the DSN-4 overlay) before beta, because beta testers will judge the canvas first. This moves the beta later than the owner's plan.

## Packages

Versions and licences were read from the npm registry on 2026-12-25.

| Package | Advice | Licence |
|---|---|---|
| [@xyflow/react](https://registry.npmjs.org/@xyflow/react) 13.1.0 | Keep | MIT |
| echarts 6.1.0 | Keep; not re-checked against the registry | Apache-2.0, per the repository |
| [@dagrejs/dagre](https://registry.npmjs.org/@dagrejs/dagre) 3.1.5 | Add for DSN-2. React Flow's [guide](https://reactflow.dev/learn/layouting/layouting) warns of a fault with links that leave a sub-flow, so test it again for groups | MIT |
| [elkjs](https://registry.npmjs.org/elkjs) 0.12.2 | Second choice, for nested groups. It now offers GPL-3.0-or-later as an alternative to EPL-2.0, which reopens the project's earlier objection; have the licence choice recorded | EPL-2.0 or GPL-3.0-or-later |
| [@kitware/vtk.js](https://registry.npmjs.org/@kitware/vtk.js) 38.3.3 | Keep as planned, loaded on demand | BSD-3-Clause |
| [three](https://registry.npmjs.org/three) 0.188.0 | Do not add beside vtk.js | MIT |
| [@lingui/core](https://registry.npmjs.org/@lingui/core) 6.13.0 | Candidate for DSN-9; not trialled | MIT |
| Command palette | Build it on the existing dialog; no package needed | n/a |

## Journeys

| Persona | Task | Done when |
|---|---|---|
| Hospital analyst | Copy a finished ward five times and change the staffing of all five at once | Two actions, one undo step each |
| Consultant | Open a model an assistant built, and present it | The drawing needs no rearranging, and the replay explains the queue |
| Engineer | Open a 1,000-block model and find one machine | It is on screen within 3 s of opening, by Ctrl+K |
| Planner in Germany | Enter `45,5` and read results in local form | Accepted, or a clear question; never stored as text |
| Screen-reader user | Build and run source, server, sink, then hear the answer | Done with a real screen reader and written down |
| Teacher | Show the class an epidemic, moving one slider | All three curves redraw without leaving the model |

## Not checked
- The Tauri window, WebGL in it, or any real graphics card. Everything here ran in Chromium.
- A real screen reader. I did not finish a keyboard-only build through to a run: I added three blocks and opened Connect.
- axe on dialogs, error states and lesson steps; it finds only part of what a person would.
- AnyLogic, Simio, Simulink and the others were not opened. Only JaamSim's release note was read.
- Selection and dragging at 1,000 and 2,000 blocks, and 200% text.
- The Learn lesson flow and the Data screen with a file loaded, which the journeys seat covers.
