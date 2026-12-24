# Spec 3 research: premium feel, cognitive load and charts

## Question

The owner asked whether the interface feels fluid, premium and Mac-like, whether it is light on the mind, and whether its charts are beautiful. This note asks: which measurable details make an app feel well made, and which does Ithax lack? What competes for attention on each screen? What should each chart look like in ECharts 6, drawn as SVG and offline? What should be avoided?

It keeps what the owner settled: the Wada palette, softened dark theme, fonts and icons (`docs/design/design-system.md`), the chart list (`spec-3-results-visualization.md`) and the redesigns already in spec 3 "Words, starting state and layout" and "The answer first". "UX n" is finding n of `reassessment-2026-12-17/product-and-ux.md`. File and line numbers are at 6eecff6, under `ui/src/`.

## Finding

### 1. What "premium" is made of, and what is missing

No source measures "premium". Two published redesigns agree on the direction: less chrome, not more effect. Linear (2026) dimmed its sidebar, cut separators and shrank icons: "don't compete for attention you haven't earned"; "structure should be felt not seen". Figma (2024) shipped floating panels, found that "they slowed people down", and docked them again, still resizable. Peer-reviewed work is consistent but narrower: Tuch et al. (2012) link visual complexity and familiarity to first impressions of websites, not to long use of an app.

| Rank | Detail | What the sources say | What Ithax does |
| --- | --- | --- | --- |
| 1 | **Hover, pressed and selected states** | Geist gives backgrounds three steps: default, hover, active | Only `.project` and `.block` react to the pointer (`theme/global.css:560`, `canvas/canvas.css:420`). There is no `:active` rule anywhere. Buttons animate `filter` (`global.css:261`), but nothing ever changes `filter`, so the transition is dead. Selected rows and hovered rows are both `surface-alt` (`canvas/screens.css:133`, `global.css:561`) |
| 2 | **Elevation** | Geist: separate levels for raised, menu and modal. Refactoring UI: a fixed set, five at most, each of two shadows | One `--shadow` (`global.css:24`) for the top bar, cards, notices, panels and dialogs alike (`:212`, `:369`, `:504`). Cards are the same colour as the page behind them (`:242`, `:503`), so only the shadow separates them, and in the dark theme that barely shows |
| 3 | **Fewer outlines** | Refactoring UI: "use fewer borders". Linear softened its own | 20 rules draw a 1 px `border-strong` box, on inputs (right, WCAG 1.4.11) but also on palette items, findings and project rows (`canvas.css:214`, `results/results.css:52`, `global.css:532`). Everything has the same weight |
| 4 | **Context menu** | Apple: few items, consistent across the app, every item also elsewhere, unavailable items hidden | Specified in `canvas-interactions.md` "Context menu", but no `onContextMenu` exists in `ui/src` |
| 5 | **Keyboard reach** | Raycast shows each action's shortcut in view; Things opens any list by typing | Canvas shortcuts exist, but only in `title` text (`canvas/CanvasScreen.tsx:434`). No command palette, no shortcut list |
| 6 | **Tooltips** | Geist: delay the first, not its neighbours | Browser `title` only: slow, unstyled, and never shown on keyboard focus |
| 7 | **Loading and empty states** | Geist: wait 150 to 300 ms before showing a loader, then keep it 300 to 500 ms; skeletons match the final layout | Plain "Loading…" at once, so it can flash (`screens/Home.tsx:208`, `results/ResultsScreen.tsx:231`) |
| 8 | **Optical size of headings** | Apple's system font changes its shape and spacing with size | Bricolage Grotesque has an optical-size axis, but `main.tsx:6` loads the weight-only file. The `opsz` file is 77 kB against 41 kB (Latin) |
| 9 | **Numbers** | Tabular figures for comparison | Present in tables and mono (`screens.css:114`), but columns of numbers are left-aligned (`screens.css:121`), so digits do not line up |
| 10 | **Layers and scrollbars** | Geist: tie depth to `z-index`; no needless scrollbars | `z-index` is 1, 4, 5 or 10 by hand. Scrollbars follow the theme through `color-scheme`; leave them native. The double scrollbar is UX 15 |

**Already good, keep:** 2 px focus ring, named undo, 14 px body text (macOS uses 13 pt), 32 to 36 px controls, tinted icon discs.

**Letter spacing: leave it alone.** Apple's tracking table is for its own font (−11/1000 em at 14 pt, −23 at 20 pt, +3 at 24 pt) and does not carry over. Refactoring UI says to trust the type designer. The optical-size file is the honest fix.

### 2. Cognitive load per screen

What the evidence supports:

- Working memory holds about three to five chunks (Cowan 2001).
- Progressive disclosure helps learning, speed and errors; more than two levels usually harms (NN/g).
- Grouping speeds up search only when the groups mean something. Boxing unrelated items slowed people down (Brumby and Zhuang, CHI 2015).
- **Hick's law is a weak argument here.** Liu et al. (CHI 2020) show it rarely applies to interfaces and, read strictly, favours showing all choices at once. We fold things away because of visual search and importance, not because of Hick.

Ranked by expected effect (judgement, not measured). Items marked † are already specified; this note adds only the visual part.

1. **Results** (`ResultsScreen.tsx:353-441`). Up to six sections in one column share a 20 px heading, and the headline card is also 20 px (`results.css:33`; the design system asks for Title, 24 px), so the answer has no more weight than "Repeat runs". The four export buttons sit above the answer (`:303-340`). *Do:* the headline at 24 px, the one large object; exports in one "Export" menu; "Repeat runs" and the full key numbers folded†; one comparison table†; charts two across from 1,280 px.
2. **Settings** (`SettingsScreen.tsx:165-440`). Nine sections at once. Run targets that are "not available" come first; Appearance, the likeliest reason to visit, is sixth, at the top of the right column on a wide window and far down on a narrow one. *Do:* Appearance, Canvas, Runs first; "Advanced" (limits, hardware, engines, thresholds, service) folded; hide unavailable targets behind one line; one "takes effect" note per group, not in warning colour (`results.css:242`), since nothing is wrong.
3. **Canvas.** Palette, canvas, 20 rem side panel, 10 rem problems list and top bar all show at once (`canvas.css:18`, `:613`). The palette puts Filter, Kind and Order above the first block (`canvas/Palette.tsx:131-170`). Problems starts open even when empty (`canvas/ProblemsList.tsx:23`)†. *Do:* Kind and Order behind one filter button; each panel can be resized and hidden, docked not floating; side panel shows the needed settings first, Id and Position under "Details" (UX 3).
4. **Experiment.** Three columns: list, form, and an Optimization card with the only raised card, so the least-used part draws the eye (`screens.css:162`). Each hint prints the model-file key (`ExperimentScreen.tsx:354`). *Do:* one column of questions, "How long, how many", "Options to compare", then "Search for the best" folded until wanted†; the run count beside Run.
5. **Data.** Files, columns, preview, fit table, chart and use form share one view; the fit panel is there before a column is chosen (`data/DataScreen.tsx:697`). *Do:* stage it: file, then column, then fit; the preview folds once a column is chosen.
6. **Home.** Two entry cards, the gallery, recent projects and two links compete. *Do:* for a returning user put "Continue: <last project>" first; for a new one, one marked starting lesson. Gallery buttons become quiet until the card is hovered or focused, but stay visible.
7. **Run monitor.** Lightest already. The title is a run id in 24 px mono (`monitor/RunMonitor.tsx:303`), and "Key numbers" is a box saying there are none (`:364`). *Do:* title is the experiment's name; remove the empty box until numbers exist; time left†.

### 3. Charts: why they look plain, and what each deserves

**Shared causes** (`results/charts.ts`, `charts/histogram.ts`, `charts/draw.ts:8-13`):

- No tooltip, axis pointer or highlight: neither the component nor any `emphasis` is loaded.
- `animation: false` in all six options, so a changed filter or metric jumps.
- Gridlines are `border-strong` at 30 to 40% on both axes, plus an axis line, so the frame is as strong as the data.
- A legend above instead of names at the line ends. Datawrapper: label directly, so the eye need not travel.
- Rotated axis titles use space that a unit on the tick ("40%", "10 min") would not.

**One is a defect, not a matter of taste.** `barsOption` draws the likely range in `text-muted` over the bar (`charts.ts:125`, `:161`). Against the bar that line has a contrast of **1.00 to 1.82:1** over all eight series colours in the light theme and 1.00 to 1.29:1 in the dark one; 3:1 is needed. The lower half of every range disappears, so the reader sees only "it might be higher". Bars with error bars are a poor form even when visible: readers judge values inside the bar likelier than those just outside it (Newman and Scholl 2012; Correll and Gleicher 2014).

**Chart per result**

| Result | Now | Deserves |
| --- | --- | --- |
| Busy share, average wait | Vertical bars, rotated labels | **Dot and range**, horizontal, value at the right; busy share fixed at 0 to 100% with the user's bottleneck threshold as a labelled dashed line. Options: one row each under the component |
| Over time | Average only (`charts.ts:220`), which hides how much runs differ | Line with a **band for the middle 80% of runs** (already proposed in the results note), from 10 repeat runs; below 10, every run as a thin line (the 10 is a judgement). Two or more options: side-by-side panels on one scale, since overlapping bands turn to mud (tried, see Tested). Settling-in time shaded |
| Difference between options | Table only | **Interval against a zero line**, "cannot be told apart yet" in words where it crosses |
| Repeat runs | Table only | One dot per run with the average and its range; box plot above 100 (already decided) |
| Search trials | Dots, flat dashed line | Same dots with a **best-so-far step line**, once the summary holds the goal's sense (known gap); best dot labelled; hovering a dot marks its table row |
| Decisions of a plan | Bars with values | Keep; drop gridlines, since every bar has its value |
| Trade-off front | Joined line | Unjoined dots, or a step: a straight join suggests plans in between that nobody found. Hover links to the table row |
| Data histogram | Good already | Keep the form; new theme, tooltip "12 values between 1 and 2 min" |

**Honest uncertainty, as rules.** The likely range of the average and the spread of runs are different things: never the same mark, and the caption says which. A band is a flat tint with visible edges, never a gradient fading to nothing, unless the fade is computed from the distribution. No smoothed lines. Bars start at zero. Animation never overshoots, or a value briefly shown was never true.

**What ECharts 6.1 offers with SVG, offline:** tooltip, axis pointer, `emphasis.focus`, `endLabel`, `markLine`, `markArea`, custom series, scatter `jitter`, update animation, `setTheme`. Its handbook suggests canvas above about 1,000 items. Its new default theme is not used: its colours are not our tokens. `setTheme` is not needed: the option is already rebuilt when the theme changes.

### 4. What to avoid

- **Glass.** Apple itself says not to use Liquid Glass in the content layer, and to use it sparingly. On Linux the shell is WebKitGTK, where filters cost main-thread time in proportion to area: a WebKit report (bug 240865, updated December 2026) measured 16 ms a frame with no filter and 89 to 94 ms with four blurred window-sized boxes. An app with `backdrop-filter` dialogs reported a steady 120 to 145% of a core. Text over a blur also has no fixed contrast, so `scripts/contrast.py` could not check it.
- **Imitation macOS chrome:** traffic-light buttons, a drawn title bar, SF fonts, ⌘ signs on Linux or Windows. Follow the platform: Ctrl or ⌘ by system, native file dialogs and title bar.
- **Floating panels over the canvas** (Figma's reversal).
- **Decoration:** gradients on bars, shadows on marks, shine, parallax, number roll-ups, bounce. Large or animated `box-shadow`: another Tauri app's Linux slowness was traced partly to one; animate `opacity` and `transform` only.

## Sources

Read on 2026-12-23.

- Apple, Human Interface Guidelines: Materials, Typography, Layout, Toolbars, Sidebars, Context menus, Motion, Charts, Charting data: https://developer.apple.com/design/human-interface-guidelines/
- Vercel Geist: https://vercel.com/geist/materials , https://vercel.com/geist/colors , https://vercel.com/design/guidelines
- Linear: https://linear.app/now/how-we-redesigned-the-linear-ui (2024), https://linear.app/now/behind-the-latest-design-refresh (2026)
- Figma, "Our approach to designing UI3" (2024): https://www.figma.com/blog/our-approach-to-designing-ui3/
- Raycast, "A fresh look and feel" (2022): https://www.raycast.com/blog/a-fresh-look-and-feel ; Things shortcuts: https://culturedcode.com/things/support/articles/2785159/
- Stripe, "Designing accessible color systems" (2019), for hand-picked colours checked by computed contrast: https://stripe.com/blog/accessible-color-systems
- Wathan and Schoger, *Refactoring UI* (search extracts of the elevation, borders and letter-spacing chapters): https://refactoringui.com/
- NN/g: https://www.nngroup.com/articles/minimize-cognitive-load/ , https://www.nngroup.com/articles/progressive-disclosure/
- Cowan 2001 (abstract): https://doi.org/10.1017/s0140525x01003922
- Tuch et al. 2012 (record only, not open access): https://doi.org/10.1016/j.ijhcs.2012.06.003
- Brumby and Zhuang, CHI 2015: https://doi.org/10.1145/2702123.2702177 ; "How Relevant is Hick's Law for HCI?", CHI 2020: https://doi.org/10.1145/3313831.3376878 (extracts of both)
- Correll and Gleicher 2014 (abstract and introduction): https://doi.org/10.1109/tvcg.2014.2346298 ; Newman and Scholl 2012 (record; finding as Datawrapper and Correll report it): https://doi.org/10.3758/s13423-012-0247-5
- Heer and Robertson 2007, animated transitions (abstract): https://doi.org/10.1109/tvcg.2007.70539
- Datawrapper: https://www.datawrapper.de/blog/text-in-data-visualizations , https://www.datawrapper.de/blog/confidence-intervals-value-markers-bar-charts ; Observable: https://old.observablehq.com/blog/five-techniques-to-improve-chart-annotations ; Financial Times Visual Vocabulary: https://github.com/Financial-Times/chart-doctor
- ECharts: https://echarts.apache.org/handbook/en/basics/release-note/v6-feature/ , https://echarts.apache.org/handbook/en/how-to/animation/transition/ , https://echarts.apache.org/handbook/en/best-practices/canvas-vs-svg/ ; types and source of the installed 6.1.0
- WebKit bug 240865: https://bugs.webkit.org/show_bug.cgi?id=240865 ; `backdrop-filter` report: https://github.com/block/buzz-app/issues/4522 ; shadow report: https://github.com/modrinth/code/issues/3057

## Decision

**Later the same day:** the owner accepted the design, and `docs/decisions/2026-12-23-interface-feel.md` says what was taken. The text below is the proposal as researched. They restyle and add states; they do not replace an approved colour, font or icon.

### A. Six new colour tokens

Hand-picked beside the Wada tints, then computed with `scripts/contrast.py`. Contrast is light / dark.

| Token | Light | Dark | Use | Contrast |
| --- | --- | --- | --- | --- |
| `surface-overlay` | `#FFFEFB` | `#2E393F` | Menus, tooltips, dialogs | `text` 9.90 / 7.69; `text-muted` 5.26 / 5.17; `error` 9.37 / 4.56 |
| `hover` | `#F2E8D3` | `#313D43` | Hovered row, item, quiet button | `text` 8.21 / 7.26; `text-muted` 4.36 / 4.88, light **fails** |
| `pressed` | `#E9DCC1` | `#3B494F` | The same while pressed | `text` 7.36 / 6.05; `text-muted` 3.91 / 4.07, **fails** |
| `selected` | `#EAEDF0` | `#313E4A` | Selected row, current item, with the 3 px `accent` marker | `text` 8.50 / 7.11; `text-muted` 4.51 / 4.78; `accent` 8.22 / 4.50 |
| `accent-hover` | `#153468` | `#ABBACC` | Primary button hovered or pressed | `on-accent` 11.69 / 8.31 |
| `hairline` | `#E7DDC8` | `#354247` | Dividers inside a surface and chart gridlines | 1.29 / 1.38 on `surface`; decorative, not a gate |

- **Rule:** on `hover` and `pressed`, muted text turns to `text`. `error` and `warning` text is not placed on them, nor on `selected` (4.22 to 4.38 on dark `hover` and `selected`). `tokens.json` gains only the pairs that are allowed, so CI keeps the rule.
- **State is never the tint alone:** the tints differ from `surface` by 1.12 to 1.54:1. Selected keeps its marker; hover also has the pointer.
- **Not added:** `surface-raised` (put pages on the existing `canvas`; cards on `surface` then separate by colour, 1.06 / 1.14, as well as shadow); `chart-band` (the series colour at 12%); `chart-grid` (it is `hairline`).
- **Scrim and shadows** have alpha; `tokens.json` now holds them under `elevation`, apart from the colours: scrim `rgb(27 32 35 / 0.4)` light, `rgb(0 0 0 / 0.55)` dark.

| Level | Light shadow | Dark | For | `z-index` |
| --- | --- | --- | --- | --- |
| Raised | today's `--shadow` | today's | Cards, docked panels | 1 |
| Overlay | `0 2px 4px / 0.08, 0 8px 24px / 0.14` of `text` | `0 8px 24px` black 0.45, 1 px `border` edge | Menu, tooltip, notice over content | 20 |
| Dialog | `0 4px 8px / 0.06, 0 20px 48px / 0.20` of `text` | `0 20px 48px` black 0.55, 1 px `border` edge | Dialogs | 30 |

### B. Chart theme

One function, `chartTheme(tokens, motion)`, used by every option, so no chart sets its own frame.

| Part | Value |
| --- | --- |
| Grid | `hairline`, 1 px solid, value axis only, about 4 lines; none when every mark has its value |
| Axis | No line or ticks; labels 12 px `text-muted`, category names 13 px `text`; unit on the tick; no rotated title |
| Line | 2.5 px, no smoothing; name at the line's end in `text`; marker shape on hover and at the end |
| Band | Series colour at 12% with 1 px edges at full strength (edge on its own band at least 3.01:1, light `chart-3`; at 18% it fails at 2.80) |
| Range | 10 px rounded bar, series at 30%, 1 px full-strength edge; average as a 10 px dot with a 2 px `surface` ring |
| Bar | Solid series colour, no gradient, 4 px corners at the value end |
| Reference line | 1 px dashed `text-muted`, always labelled |
| Tooltip | `surface-overlay`, 1 px `border`, 8 px radius, 13 px; "till: busy 90%, likely 86% to 94%". One per axis position; axis pointer 1 px `border-strong`. Kept inside the chart |
| Highlight | `emphasis.focus: "series"`; others fade, none vanish; chart and table row linked both ways |
| Number format | `display.ts` in ticks, labels and tooltip: one unit per chart, three significant figures |
| Motion | First draw 300 ms, update 200 ms, `cubicOut`, no stagger (the durations of `spec-3-motion-and-transitions.md`); instant on theme change or resize; `animation: false` when motion is Reduced or Off |

- The tooltip repeats what the table gives, never the only copy. Its text may hold names the user typed: build it as DOM text, not an HTML string.
- `Chart.tsx:112` may keep `setOption(option, true)`; give each series a stable `id`.
- Tooltip, mark line and mark area add 15 kB gzipped to the lazy chart chunk (184.6 to 199.5 kB), nothing to the start budget. No new dependency.

### C. Order of work

1. **The range on the bar charts**, as a bug: dot and range. Small.
2. Tokens, three elevation levels, hover, pressed and selected on every control, pages on `canvas`. A test that every interactive class has a hover and an active rule stops the class of gap returning.
3. The chart theme with tooltip and update motion; then the band over time and the difference chart.
4. Results and Settings regrouped, with M21c's "answer first", not before it.
5. One menu component for the canvas context menu and "Export"; one tooltip component that also opens on focus; resizable docked panels.
6. A command palette (Ctrl+K or ⌘K): screens, blocks, runs, commands with their shortcuts. Last: it serves returning users, and `canvas-interactions.md` must first be checked for a clash.

For the owner: the six tokens; replacing bars by dot and range (this changes the approved bar chart); whether the command palette is wanted at all.

## Tested

- **Contrast** was computed with the functions of `scripts/contrast.py` for every new token and series band in both themes. Band figures treat the tint as mixed in sRGB over `surface`.
- **A throwaway prototype** outside the repository drew today's bars and over-time chart beside the proposals, with ECharts 6.1.0, the SVG renderer and invented data, in headless Chromium, both themes, and was looked at. The hidden half of the range was plain to see. A first version with two overlapping bands was unreadable, hence side-by-side panels. The band must state its bounds in `encode`, or the axis cuts it off.
- `setOption(option, true)` still animated: about 20 distinct frames in 400 ms.
- One draw of 1,000 dots took 42 to 108 ms and of 5,000 dots 105 to 189 ms on this container: single runs, not a benchmark.
- Bundle sizes come from a separate rolldown build of the chart parts, not from the app's build.
- **Not tested:** the running app was not opened, so the gaps come from its code and the earlier walkthrough. Nothing was run in Tauri, WebKitGTK, WebView2, macOS or on a low-tier laptop; the filter costs are other people's reports. The prototype used a fallback font and did not cover tooltips on touch, a screen reader, 200% text or the colour-blind palette by eye. No user has seen any of it: "premium" and the cognitive-load ranking are judgements. Test them with the walkthrough's four counts and by asking a student and a business user to find one answer on the old and new Results.
