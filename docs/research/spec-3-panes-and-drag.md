# Spec 3 research: panes, dialogs and drag and drop

## Question

Which parts of the interface should a user be able to resize, collapse, move or float? Where does drag and drop help, and what replaces it for a user who cannot drag? What does Ithax have today, and which library, if any, should it add? (Owner request, December 2026.)

The canvas's own rules are in `docs/design/canvas-interactions.md`, the planned frame in `docs/design/canvas-redesign.md` (milestone M23a), and the survey of simulation tools in `spec-3-interface-study.md`. This note does not repeat them.

## Finding

### What exists today

Read on 2026-12-23 at commit 6eecff6. Paths are under `ui/src/` unless they start with `desktop/`.

| Question | Answer | Where |
| --- | --- | --- |
| Palette: resize, collapse, move? | No. 13rem, or 11rem when narrow | `canvas/canvas.css:18`, `:830` |
| Side panel: resize, move? | No. 20rem | `canvas/canvas.css:18` |
| Side panel: collapse? | Only when narrow (under 64rem), as an overlay | `canvas/SideSheet.tsx:56-80`, `app/narrow.ts:12` |
| Problems list: resize? | **No.** The height is fixed at 10rem. `design-system.md` ("resizable") and `accessibility.md` ("Resize the problems list") describe something not built | `canvas/canvas.css:613` |
| Problems list: collapse? | Yes, by a button. It opens again each time the screen is shown | `canvas/ProblemsList.tsx:23`, `:44-58` |
| Data, Experiment, Learn columns: resize? | No. Fixed grids | `canvas/screens.css:144`, `:191`; `canvas/canvas.css:1274` |
| Any pane size or state remembered? | No. The stored preferences are seven, none about layout | `settings/preferences.ts:9-17` |
| Drag a block from the palette | Yes, HTML drag and drop. The browser's own picture of the button follows the pointer; nothing on the canvas shows where the block will land | `canvas/Palette.tsx:116-119`, `:198-202`; `canvas/CanvasScreen.tsx:838-849` |
| Drag on the canvas | Yes: move (8 px snap), connect, pan, minimap. No alignment guides | `canvas/CanvasScreen.tsx:1234-1262` |
| Drop a data file | No. A file input only, and nothing handles a file dropped elsewhere | `data/DataScreen.tsx:536-552` |
| Drop or browse for a project | No. The folder's full path is typed | `screens/OpenProjectDialog.tsx:55-66` |
| Reorder rows or scenarios | No | `experiment/ExperimentScreen.tsx:473` |
| Dialogs: move or resize? | No. One modal component, centred, 37.5rem wide, everything else inert | `components/Dialog.tsx:41-46`; `theme/global.css:351-370` |
| Desktop window | 1280 × 800, minimum 800 × 600, the system's own title bar. Size and position are not remembered | `desktop/src-tauri/src/main.rs:44-47` |

Three faults found on the way:

1. **At 200% text the Data screen loses its middle column, and other screens share the cause.** Data, Experiment, Home and Settings stack by `@media (max-width: 64rem)` (`canvas/screens.css:292`, `theme/global.css:590`, `results/results.css:276`). A media query's `rem` ignores the text-size setting, as `app/narrow.ts` itself explains, so at 1,280 px and 200% text the columns do not stack. A copy of the Data grid's rules in Chromium gave widths of 448, **0** and 640 px. This fails WCAG 1.4.4.
2. **The design promises controls that are not in the code:** the context menu with "Move to…", "Find block" (Ctrl+F) and the "Stop this run?" question. The Position fields still give moving a non-drag path.
3. **In the desktop shell a file drop would never reach the page.** Tauri's own drop handler is on by default. On Linux it takes file drops and answers that they are dealt with. On a native Windows build the same default blocks HTML drag and drop completely, including today's palette.

### Every dialog, and what it hides

| Dialog | Where | Does it block something the user needs? | Recommendation |
| --- | --- | --- | --- |
| Welcome | `screens/FirstStartNotice.tsx:23` | No | Stay modal: shown once, must be read |
| New empty project | `screens/NewProjectDialog.tsx:59` | No, it is on Home | Stay modal |
| Open a project folder | `screens/OpenProjectDialog.tsx:50` | No, but the user must know the path | Replace by the system's folder picker in the desktop shell; stay modal in a browser |
| Connect | `canvas/Dialogs.tsx:86` | **Yes.** It asks which block to connect to and dims the canvas that shows the blocks | Non-modal popover beside the block |
| Delete blocks | `canvas/Dialogs.tsx:37` | Slightly: it names the blocks, but the user cannot check them | Stay modal (owner's choice), but move it off the selection. See decision 6 |
| Remove a data file | `data/DataScreen.tsx:1022` | **Yes, by omission.** It says a block "that uses its data" will fail, not which | Stay modal: there is no undo. List the blocks |
| Restore all defaults | `settings/SettingsScreen.tsx:586` | No | Stay modal |

There are seven. None is long enough to need resizing.

### What other products do

| Product | Panes | Lesson |
| --- | --- | --- |
| Apple HIG | Set sensible minimum and maximum sizes, so the divider stays visible. Let people hide panes, with several ways to bring them back. Prefer a split view to a new window. An inspector may be a pane or a panel | Resizable and collapsible inside one window. A Mac feel does not need floating panels |
| GNOME HIG | A pane that affects the main view goes left, one that depends on it goes right. It overlaps the view when there is no room. F9 toggles it. Widths should feel right "without requiring manual resizing". Many small panes "are hard to make adaptive" | Ithax's order is already right. Good defaults matter more than handles |
| Windows (Fluent) | A pane is inline or overlay. Dialogs are for questions that must be answered, flyouts for gathering a little more information | Connect is a flyout |
| VS Code | Side bars and panel can be hidden, moved to set places and reset. Editors can float in windows. The layout is remembered | Suited to experts. Even so, a reset command is needed |
| Xcode | Navigator left, inspector right, debug area below the editor | The same frame as ours, in fixed places |
| JetBrains | Five modes per tool window (pinned, unpinned, undocked, float, window), and saved layouts | Five modes are five things to learn |
| Blender | The window is divided into areas that do not overlap; areas can be split, joined and resized | No pane hides the work |
| AnyLogic | All views can be moved, minimised and maximised; "Reset Perspective" puts them back | The nearest competitor has docking, and its reviewers complain of a steep learning curve and a dated look (interface study). That does not prove docking is the cause |
| Figma | Tried floating side panels in 2024 and went back to fixed ones. A moderator gave "the overwhelming amount of negative feedback" as the reason. "Minimize UI" folds the panels, and the right one returns on selection | The strongest evidence here: professional designers rejected floating panels round a canvas |

**On dialogs,** Nielsen Norman Group advises against modal dialogs for decisions that need information the dialog covers, and keeps them for important warnings and missing critical input. GNOME says undo is "typically a better option than a confirmation dialog", and that action dialogs "obscure the parent window", so inline controls are often better.

**On access,** WCAG 2.2 criterion 2.5.7 (AA) asks for a single-pointer way to do whatever dragging does. A keyboard path alone does not meet it. For a divider that means buttons to click. The ARIA window-splitter pattern gives the keyboard side: a focusable `separator` with `aria-valuenow`, `-valuemin`, `-valuemax` and `aria-controls`; arrow keys move it, Enter collapses and restores, and Home and End are optional. Its authors mark the review as unfinished until an example exists.

### Is full docking worth it?

No. It gives users who never write code more states to get lost in, and each layout must work at 200% text, in Learn mode (whose steps point at places on the screen) and with a screen reader. It also costs code: dockview adds 102 kB gzipped, against a start budget of 248,500 bytes with about 12 kB spare when it was set on 2026-12-15. Ithax has three panes and one main view, so there is little to rearrange.

### Libraries

Versions, dates, licences and React ranges are from npm on 2026-12-23. Every one accepts React 19. Sizes are our own esbuild bundles, minified and gzipped, without React.

| Library | Version, date | Licence | Size | Judgement |
| --- | --- | --- | --- | --- |
| react-resizable-panels | 4.28.0, 2026-12-22 | MIT | 18.5 kB | Best of the split libraries: `rem` sizes, collapse, double-click reset, keyboard. Faults below |
| allotment | 1.20.6, 2026-10-12 | MIT | 10.4 kB | VS Code's split view. Keyboard support not checked |
| dockview-react | 8.11.1, 2026-12-03 | MIT | 102.5 kB | Full docking. Not needed |
| flexlayout-react | 0.11.2, 2026-11-16 | MIT | 50.5 kB | Full docking. Not needed |
| rc-dock; react-mosaic-component | 5.2.0; 7.3.0, both December 2026 | Apache-2.0 | Not measured | Not needed |
| @dnd-kit/react | 0.5.4, 2026-12-12 | MIT | 39.7 kB | Keyboard sorting, but not yet 1.0. The older `@dnd-kit/core` was last released in December 2024 |
| @atlaskit/pragmatic-drag-and-drop | 4.0.2, 2026-12-20 | Apache-2.0 | 7.1 kB | Small. Built on HTML drag and drop, so the Tauri Windows limit applies |
| react-rnd | 10.5.6, 2026-12-06 | MIT | 14.2 kB | Movable, resizable boxes. No use for it here |
| Base UI; Radix Popover | 1.10.0; 1.4.1, both December 2026 | MIT | 42.0; 28.4 kB | Good popovers, larger than one popover justifies |
| Ark UI (floating panel); React Aria Components | 5.40.3; 1.23.0, both December 2026 | MIT; Apache-2.0 | Not measured | Ark has a true floating panel, which we do not want |

**react-resizable-panels, tried** on Ithax's three columns in headless Chromium at 1,280 px. The left divider worked by pointer, arrows, Enter, Home, End and double-click. Three things did not suit us:

- On the right divider Enter did nothing. The library names the pane before the divider as its primary, so there it controls the canvas, not the side panel.
- One arrow press moved the divider 64 px.
- After the text size changed to 200%, sizes stayed as they were until the window was resized.

Each needs code of our own. Our three splits are also the simplest kind: one fixed pane beside one that takes the rest. CSS does that in a single `clamp()` in `rem`, which follows the text size by itself.

**React Flow already has the rest** (`@xyflow/react`, MIT, installed): `NodeToolbar` places a popover beside a block at any zoom, and `ViewportPortal` draws inside the canvas, for a landing preview and guides. Its "Helper Lines" example is under the Pro licence, so it must not be copied; the guides are to be written from scratch.

**The desktop window.** `tauri-plugin-window-state` (Apache-2.0 or MIT) remembers size, position and maximised state. Two cautions: version 2.5.1 needs Tauri 2.13 and the shell pins 2.12.5 (2.5.0 accepts 2.12); and issue 3553, open when read, reports the window growing about 52 × 109 px at each start on Ubuntu 24.04 with GNOME on Wayland, which is the system we build on. An overlay title bar (`titleBarStyle`) exists on macOS only. On Linux and Windows a custom bar means removing the system's frame and giving the page window permissions. The page is served over `http://127.0.0.1` and has no permissions today, which is worth keeping.

## Sources

Read on 2026-12-23.

- Apple HIG, split views, sidebars, panels, sheets, windows, toolbars, drag and drop: https://developer.apple.com/design/human-interface-guidelines/split-views (and sibling pages). The "Inspectors" address returned no page; inspectors are covered under "Panels".
- Apple, "Configuring the Xcode project window": https://developer.apple.com/documentation/xcode/configuring-the-xcode-project-window
- GNOME HIG: https://developer.gnome.org/hig/patterns/containers/utility-panes.html, https://developer.gnome.org/hig/patterns/feedback/dialogs.html, https://developer.gnome.org/hig/guidelines/adaptive.html
- Microsoft: https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/split-view, https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/dialogs-and-flyouts/, https://learn.microsoft.com/en-us/windows/apps/develop/data/drag-and-drop
- VS Code, "Custom Layout": https://code.visualstudio.com/docs/configure/custom-layout
- JetBrains, "Tool window view modes": https://www.jetbrains.com/help/idea/viewing-modes.html
- Figma, "Hide or minimize the UI": https://help.figma.com/hc/en-us/articles/41414918021271-Hide-or-minimize-the-UI. Floating panels: https://forum.figma.com/suggest-a-feature-11/shortcut-to-bring-back-floating-panels-in-ui3-20189 (forum; read as a search summary)
- Blender manual, "Areas" (2.80): https://docs.blender.org/manual/en/2.80/interface/window_system/areas.html; AnyLogic, "Working with views" and "Perspectives": https://anylogic.help/anylogic/ui/working-with-views.html, https://anylogic.help/anylogic/ui/perspectives.html. Both sites refused direct reading; these are search summaries.
- Nielsen Norman Group, "Modal & Nonmodal Dialogs": https://www.nngroup.com/articles/modal-nonmodal-dialog/
- W3C: https://www.w3.org/TR/WCAG22/, https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html, https://www.w3.org/WAI/ARIA/apg/patterns/windowsplitter/
- React Flow, "Drag and Drop" and "Helper Lines": https://reactflow.dev/examples/interaction/drag-and-drop, https://reactflow.dev/examples/interaction/helper-lines
- Tauri: https://v2.tauri.app/reference/config/, https://v2.tauri.app/plugin/window-state/, https://v2.tauri.app/learn/window-customization/, https://github.com/tauri-apps/plugins-workspace/issues/3553; source of `wry` (`src/webkitgtk/drag_drop.rs`) and `tauri-runtime-wry` (`src/lib.rs`)
- npm registry and crates.io, for versions, dates and licences.

## Decision

**Later the same day:** the owner accepted the design, and `docs/decisions/2026-12-23-interface-feel.md` says what was taken. It is built in M23i, before M23a, as a component that the M23a frame takes as it is, so it is written once for every notation. The text below is the proposal as researched; its milestone steps are replaced by M23i.

**1. Fixed places, adjustable sizes.** Panes resize and collapse. None docks elsewhere or floats. The canvas always keeps at least 24rem.

| Surface | Kind | Default (min to max) | Under 64rem, or 200% text at 1,280 px |
| --- | --- | --- | --- |
| Navigation rail | Fixed | 4.75rem | The same |
| Top bar | Fixed | Grows with text | Wraps, as today |
| Palette | Resizable, collapsible | 13rem (11 to 20) | 11rem, collapsible, no divider |
| Side panel | Resizable, collapsible | 20rem (17 to 30) | Overlay, as today; no divider |
| Problems list | Resizable, collapsible | 10rem (6rem to half the centre column) | The same, starting collapsed to its header |
| Learn step card | Fixed at the top of the side panel | The panel's width | In the overlay, as today |
| Minimap | Fixed, collapsible | React Flow's | Starts collapsed |
| Data: fit pane | Resizable | 24rem (20 to 36) | Columns stack |
| Experiment: search pane | Resizable, collapsible | 22rem (18 to 34) | Columns stack |
| Data and Experiment lists | Fixed | 14rem, 13rem | Columns stack |
| Results, Run monitor, Home, Settings, Help | Fixed page | None | Stack |

- **No room:** the side panel gives way first, then the palette. The size asked for is kept and returns when there is room.
- **Dividers** look 1 px wide and turn `accent` on hover, focus and drag. The area that takes the pointer is about 8 px, so it does not cover a scrollbar. That is under 24 px, which criterion 2.5.8 allows because the buttons below do the same job.
- **Pointer:** drag to resize; drag past half the minimum to collapse; double-click for the default size; Escape during a drag puts it back.
- **Without dragging:** each pane's header has Collapse and a small size menu (Narrow, Standard, Wide). A collapsed pane leaves a button in the top bar.
- **Keyboard:** the ARIA pattern. Arrows move 1rem, Shift+arrow 4rem, Enter collapses and restores, Home and End go to the limits. Nothing more is added, since new keyboard work is deferred (owner decision C5); F9 is a later option.
- **Selecting a block** does not reopen a side panel the user collapsed at full width. Following a problem or a review does.
- **"Reset layout"** in Settings puts every pane back.

**2. Remembered per user, not per project,** in `settings.json`. Pane widths suit a person and a screen, not a model, and a project file is shared. Browser storage cannot be used, as the port changes at each start. The service refuses unknown preferences, so this needs one new optional key, for example `interface.layout`, holding sizes in `rem` and collapsed states: an additive spec 3 change with its compatibility fixture. It is written once, on release. It is never a model edit and never an undo step.

**3. Library: none for panes.** One `Splitter` component of our own on the existing CSS grid, roughly 200 lines (an estimate). If M23a turns out to need nested splits, use react-resizable-panels (MIT) and handle the right-hand Enter key ourselves.

**4. Connect becomes a popover** on `NodeToolbar`, so blocks stay visible, valid targets are ringed, and clicking one on the canvas fills "Goes to". It does not trap focus; Escape closes it and returns focus to the block. This is M23a's shared Link dialog in another shell.

**5. Modal dialogs stay modal** and do not move or resize. A dialog that needs moving should have been a popover or a pane section. No floating windows.

**6. Delete:** the owner chose this confirmation, so it stays. Since delete can be undone, the evidence favours turning it off by default and relying on the Undo notice. That is a question for the owner.

**7. Drag and drop,** in this order. Each drag has another way to do it.

| Drag | What happens | Without dragging | Library |
| --- | --- | --- | --- |
| Any file, anywhere | A drop outside a target does nothing. By default a browser may open the file in place of the app | None needed | None |
| Data file onto the Data screen | The whole screen is a target: "Drop to import sales.csv". Wrong types and several files are refused in words before anything is sent | The Import button | None; plus `disable_drag_drop_handler()` in the shell |
| Block from the palette | Pointer events replace HTML drag and drop. A translucent block in its real shape and at the current zoom shows the snapped landing place. Escape cancels. It then works by touch and on Windows too | Click, then click; Enter | None (`ViewportPortal`) |
| Block on the canvas | Thin guides when edges or centres line up with a nearby block, within 6 px on screen; Alt turns them off. A guide wins over the 8 px grid | Position fields; later "Align" for a selection | None |
| Rows: scenarios, limits, decisions, routes | A handle, a line at the landing place, one undo step | "Move up" and "Move down" on each row | None at first; pragmatic-drag-and-drop if lists grow |
| Data file onto a block | Imports the file, then opens Data with that block as the target. It never changes a setting silently, since a column must be chosen | The Data screen | None |
| Project onto Home | Not now. A browser hides a folder's path, and the page has no permissions in the shell. Build the shell's folder picker first | Type the path | n/a |

Row order is not only looks: a comparison is the later scenario minus the earlier one, so moving a scenario can turn a difference's sign. The control must say so, and the order of decisions may change which of several equal optima a solver returns (`m13-alternate-optima.md`). Build Move up and Move down before the handles.

**8. Desktop window.** Keep the system's title bar and the 800 × 600 minimum. Remember size and maximised state, and position where the system allows it, but only after ten restarts on Ubuntu 24.04 with Wayland show no growth. A saved window that no longer fits the screen opens at the default size.

**9. Order of work.** First the 200% text fault, the file-drop guard and the two documents' "resizable" claim. Then the splitter and layout setting with M23a step 3 or 4, the Connect popover, the palette preview and data drop, and guides and reordering last.

## Tested

Tested on 2026-12-23, in headless Chromium only: react-resizable-panels 4.28.0 on a three-column copy of the layout; and a copy of the Data grid's CSS at 200% text. Library sizes were measured by bundling. The existing behaviour was read from the code, not exercised in the running app.

Not tested:

- No part of the proposed design has been built or shown to a user. The pane sizes and the 6 px guide distance are judgement, checked only by adding up widths at 64rem and 80rem.
- Nothing was run in WebKitGTK, which is what the desktop shell uses. File drop, pointer capture and `NodeToolbar` need checking there. The shell's drop behaviour is read from the current Tauri source, not from the pinned version.
- The window-state growth fault is one report by another user. We did not reproduce it.
- No screen reader was used, and keyboard support was tried in one library only.
- What a browser does with a file dropped outside a target was not tried.
- The claim that docking burdens beginners rests on guidelines, Figma's reversal and reviews of other tools, not on a study with Ithax's users.
