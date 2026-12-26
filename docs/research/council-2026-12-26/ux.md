# UX and visual design (AUX)

Commit 840411f. Run each script as `node /tmp/council/ux/<ID>.cjs`. Each starts its own service and was run at least twice with the same findings; screenshots are in `/tmp/council/ux/shots/`.

## Verdict
The base is sound: automated accessibility checks are clean in both themes, a small model can be laid out by keyboard, and long tables and imported data are handled well.
The Model screen is the weak point. At the size it was designed for, a 6-block model is drawn with 8 px text, on a canvas that takes under half the window and is over 90% empty.
The owner's "design changes look limited" is fair: version 3 improved states, panes and charts, but the frame of the Model and Results screens stayed the same.
I found no P0. The only P1 is on Results, which M21a is building now.

## Findings

| id | sev | What a user sees | Expected and actual | Command | Status | Root cause | Fix | Size |
|---|---|---|---|---|---|---|---|---|
| AUX-10 | P1 | Results does not lead with an answer, and the picture is far down the page. **M21a screen.** | At 1440x900 the first chart starts at 826 to 1,208 px in all four simulation templates tried, below 13 to 25 table rows (7 of the clinic's 21 are a constant 0 or 100%). Three of the four lead with "No finding rule fired at the thresholds in Settings". The epidemic's curve starts at 923 px. | `AUX-10` | TRACKED, TOO NARROW #593 and #595: neither puts the chart before the table, nor gives a domain its own order (DSN-7 asked for it) | `ui/src/results/ResultsScreen.tsx` (one order for all domains) | Answer, then the main picture, then the numbers. See change 2. | M |
| AUX-1 | P2 | Text on the canvas is too small to read when a template opens, and a larger text size can make it smaller still. | Principle 3 of `design-system.md`: "Text sizes start at 12 px". At 1280x800, type lines are 8.3 px (clinic, three-machine line, warehouse) and 7.3 px (drug infusion). At 200% text the warehouse falls to **4.8 px** and the clinic to 6.4 px. The canvas is 46% of the window, and in these four the blocks cover 5 to 9% of it. | `AUX-1` | NEW. #615 asks for a usable canvas at 200% and does not mention this. The lower zoom at 200% is a recorded choice (`2026-12-25-the-drawing-grows-with-the-text`), but its effect is not stated. | `ui/src/canvas/fit.ts:75` shrinks to fit with no floor for text; two open panes take 528 px | Change 1. Also stop the opening fit where text reaches 11 px, and let the user pan. | M |
| AUX-2 | P2 | Typing "3 min" in a time field gives an error about "3 min min". | The design system calls this a field "holding number and unit together ("2 min")", and the error's hint says to write "1.5 min". Doing that saves `"3 min min"`, raises E141, blocks Run and removes the unit picker. | `AUX-2` | NEW | `ui/src/canvas/SettingFields.tsx:492` always appends the picker's unit | If the text already ends in a known unit, use it and set the picker. | S |
| AUX-4 | P2 | Widening the panes pushes blocks under the side panel. Enlarging the window leaves the drawing small. | Nobody moved the view, so it should be fitted again, as it is when a notice covers a block. Panes at their widest: 3 blocks cut off and Home out of sight, still 69% (Fit gives 41%). Window from 1280 to 1920: still 77% (Fit gives 100%). | `AUX-4` | NEW (#753, closed, covers notices only) | `ui/src/canvas/fitOnce.ts` fits once; nothing watches the canvas size | While the view is still the fitted one, fit again after a resize. | S |
| AUX-5 | P2 | A block's panel opens on its id and position. A mistake then moves the field away from the user. | For a server at 1280x800, Id, Label, x and y come first; Capacity is at 415 px and the mean service time at 625. After a wrong value the error appears at the top and everything moves **down 150 px**, taking the wrong field to 775 of 800. | `AUX-5` | NEW (#596 covers the wording and repetition of errors) | `ui/src/canvas/SidePanel.tsx:173` (issues), then `PlaceFields` at `:206`, before the settings | Settings first; name in the heading; id and position under "Details". Show an error only at its field, with a count in the heading. | S |
| AUX-7 | P2 | A screen reader is not told that a block is selected. | Space draws the selection outline, but the block's name, role, states and every live region stay the same. `accessibility.md` (4.1.2) says toggles expose their state. Delete and arrow keys act on the selection. | `AUX-7` | NEW (#886, closed, fixed only the look) | `ui/src/canvas/notations/process/graph.ts:92` | Add "selected" to the name, or announce it. Check with a real screen reader. | S |
| AUX-3 | P2 | Arrowheads are pale grey on cream, so a line's direction is hard to see. | `edge`, 4.80:1 (3:1 needed). Actual: a fixed `#B1B1B7`, **1.93:1** in light, for connections and information links. The contrast test reads tokens only, so it passes. | `AUX-3` | NEW | `notations/process/graph.ts:189`, `notations/stockflow/graph.tsx:150`: no `color`, so React Flow's default is used | `color: "var(--color-edge)"`, and a browser check of drawn colours. | S |
| AUX-8 | P3 | A 120-block model opens as rows of specks. | Two design documents say titles are hidden below 50% zoom, leaving icon and badges. Actual at 1280x800: 22% zoom with 240 texts at 2.6 to 3.1 px. | `AUX-8` | NEW as an issue (noted in DSN-5; #850 does not list it) | Not built in the block component | Below 50%, hide text and enlarge icon and badge. | S |
| AUX-6 | P3 | "Straight" lines have a small step in them. | 5 of the 7 process templates have one connection that is 5.5 px off level, the simplest one included. | `AUX-6` | NEW | "Source · every 2 min" does not fit in 11 rem and wraps, so that block is 75 px high and its neighbour 64 (`canvas.css:501`) | Keep the type line on one line; one height for each kind. | S |
| AUX-9 | P3 | A long name runs off the screen. A stopped service is reported five times at once. | A 58-character name is cut at the window's edge in "Key measure" (64 px too wide). When the service stops during a drag, "Not saved…" shows 3 times and "Lost contact…" twice. | `AUX-9` | NEW (#596's "shown up to three times" is about model errors) | `ModelAbout.tsx` (no `overflow-wrap`); `Toolbar.tsx:38` and `:154`; `frame.tsx:153` | Break long words. Keep one message, in the top bar. | S |

## Attacks that failed
- **Accessibility engine.** axe found nothing on 16 screens, the selected state and two dialogs, in both themes, nor on eight screens at 200% text and at 640x400 (1280x800 at 200% zoom). It misses AUX-1, AUX-3 and AUX-7.
- **Keyboard only.** Source, server and sink took 31 key presses to add. C opens Connect, and Escape returns the focus to the block. I did not go on to a run.
- **Quick hands.** Three quick drags, three quick placements and ten arrow presses at 30 a second all landed. Three undos sent with no pause at all undid only two steps in four of five trials, as documented (keys are ignored while saving); from 30 ms apart all three worked.
- **Leaving a field.** A typed value was saved when I went to another screen or another block.
- **Data without a unit.** A column of plain numbers is not offered for a time setting until its unit is given. This is the best guard in the app.
- **Wide plans and extreme numbers.** 24 decisions with goals in the tens of millions and coefficients near 10^-6 stayed readable, and the table scrolled in its own box.
- **Speed**, 120 blocks, headless, shared machine: opens in 0.9 to 1.2 s; selection 72 to 182 ms; an arrow move 94 to 227 ms; other screens about 50 ms.

## Workflow and design changes
These change what the screens look like, not only their finish.

1. **Model: the drawing takes the window and gives the answer** (AUX-1, AUX-4, #269, #595). The strongest single change; mock below.
   - *Goes:* the 208 px palette, the side panel while nothing is selected, the empty Problems strip and the minimap on small models.
   - *Moves:* block types to a 52 px strip over the canvas, expandable to names; model facts and parameters behind the project's name; Experiment and Fidelity into Run's menu.
   - *Grows:* the canvas from 46% to about 88% of the window; blocks from 176x64 to 212x96, each with its own result after a run.
   - *New:* one answer card with the next step ("Try 3 nurses").
2. **Results: answer, picture, numbers** (AUX-10; M21a). The answer card grows to a 32 px title with three key numbers. The main picture follows at full width: curves for stocks and agents, waits for processes, decisions for plans. One table comes last. The four export buttons become one menu.
3. **Side panel: settings first** (AUX-5, AUX-2). Show capacity and time at the top, one line each, with number and unit in one field. "Use parameter" and "Try a change" move into a small menu for each field.
4. **Home: pictures, not paragraphs.** Each template card shows a small drawing of its model above one line of text. Recent projects show their last answer and lose the folder path (#613).
5. **Tokens.** Add a `display` type size (32 px). Make block titles 16 px and type lines 13 px. Use pure `surface` for large areas and keep cream (`canvas`) for the drawing, so that the two separate; today most pages are one beige field. No new hues.

**Mock:** `/tmp/council/ux/mock.html` (add `#dark` for dark), with screenshots `mock.png` and `mock-dark.png`. It uses the project's colours, fonts and icons, and the figures of a real clinic run. Compare it with `shots/light-1280-canvas-clinic_patient_flow.png`. It is a static picture. Its sentence about the nurses comes from the template's lesson, because no finding rule writes it today. A 6-block model fits at 100%; a larger one will still need zoom or groups.

## Not checked
- A real screen reader, the desktop window, touch, and Firefox or Safari.
- The full grid of sizes: light at 1280 and 1920, dark at 1440. 200% was in light only.
- The read-only outline (no template uses it), the review of outside changes, search and trade-off results, a run in progress, and lessons past step 1.
- Calculators beyond opening the screen, and motion (its own tests cover it).
- Whether users prefer the mock: it is a design judgement, not a test result.
