# Design system

The design system for the Phase 1 interface: colour tokens, type, icons, spacing, layout, controls, block, port and line styles, motion, charts, and the light and dark themes. It serves spec 3 "Design before building" (fourth item). The canvas behaviour it styles is in `canvas-interactions.md`; the accessibility checks are in `accessibility.md`.

Version 2, from the owner design review of 2026-11-06 (`docs/DECISIONS.md`, "Owner design review"). The owner found version 1 functional but plain, "like a traditional ERP interface", and approved the look shown in the review's preview (`preview/owner-review.html`, section "Proposed new look"). Version 3 (accepted by the owner on 2026-12-23, `docs/decisions/2026-12-23-interface-feel.md`) adds states, elevation, motion tokens, resizable panes and a chart theme. It keeps every colour, font, icon and shape of version 2. Version 3 was built in milestone M23i (#716).

The research behind version 2 is in `docs/research/spec-3-wada-palette.md`, `spec-3-engaging-design.md`, `spec-3-icons-and-type.md` and `spec-3-results-visualization.md`.

Principles, from spec 0, the interface study and the owner review:

1. **Warm, clear and alive.** Students and business users with no code are the main users (spec 0 "Users"). The interface should invite them back: a warm paper-and-ink palette, rounded shapes with meaning, icons on every button, a model that visibly works after a run. Every flourish carries information or can be turned off.
2. **Never colour alone.** Every state shown in colour also has a shape, a pattern, an icon or a word (WCAG 2.2 success criterion 1.4.1).
3. **Readable at a distance and on a low-tier laptop.** Text sizes start at 12 px and scale with the text-size setting; no effect depends on graphics hardware (spec 3 "Hardware tiers").
4. **Works offline.** Fonts and icons are bundled with the app; nothing is downloaded at run time (spec 0 principle 6).

## Colour tokens

The single source is `docs/design/tokens.json`. Interface code reads token names, never raw colours. Each theme defines every token.

The palette is drawn from Sanzo Wada's *A Dictionary of Color Combinations* (*Haishoku Sōkan*, 1933 to 1934), mainly combinations 247 (Raw Sienna, Apricot Yellow, Benzol Green, Deep Lyons Blue) and 335 (Vandyke Red, Yellow Orange, Violet, Slate Color), with 38 and 344 for success and Learn. Values come from the MIT-licensed dataset `mattdesl/dictionary-of-colour-combinations` 1.0.2; they approximate printed inks. "Derived" means a Wada colour lightened, darkened or mixed so that it passes its contrast threshold. The dark theme uses softer, less saturated versions of the Wada hues, at the owner's request ("too sharp to the eye"). Wada is credited here as the source only; no theme or feature is named after him.

| Token | Light | Light source | Dark | Dark source | Used for |
| --- | --- | --- | --- | --- | --- |
| `canvas` | `#F9F3E5` | Ivory Buff tint | `#1B2023` | Slate Color with Black | Background of the canvas and of every page |
| `canvas-grid` | `#BBB49D` | Ivory Buff with Warm Gray | `#4A5A5B` | Slate Color with Andover Green | Dot grid (decorative) |
| `surface` | `#FDFAF4` | Ivory Buff tint | `#232B2F` | Slate Color with Black | Panels, blocks, cards |
| `surface-alt` | `#F7EEDC` | Ivory Buff tint | `#2B353A` | Slate Color with Black | Navigation rail, table headers, disabled buttons |
| `border` | `#CABD9E` | Ivory Buff with Warm Gray | `#3A4A4F` | Slate Color with Andover Green | Dividers (decorative) |
| `border-strong` | `#6D7E77` | Andover Green | `#7D8A88` | Mineral Gray, derived | Outlines of inputs and blocks |
| `text` | `#34454C` | Slate Color | `#D8D1AD` | Sulpher Yellow, softened | Body text |
| `text-muted` | `#547076` | Dark Medici Blue | `#A4ADAF` | Neutral Gray, softened | Secondary text, hints, footers |
| `accent`, `focus` | `#1C4286` | Deep Lyons Blue | `#96A8BE` | Salvia Blue, softened | Primary buttons, links, selection, focus ring |
| `on-accent` | `#FDFAF4` | = `surface` | `#1B2023` | = `canvas` | Text on an `accent` background |
| `edge` | `#547076` | Dark Medici Blue | `#95A3A0` | Mineral Gray, softened | Flow connections, ports |
| `error`, `error-bg` | `#82241F`, `#F1E5DF` | Vandyke Red | `#D2908A`, `#3A2A2A` | Coral Red, softened | Errors, bottleneck tag |
| `warning`, `warning-bg` | `#915604`, `#FCEBD1` | Yellow Orange, derived | `#C99B39`, `#312C21` | Orange Yellow, softened | Warnings |
| `success`, `success-bg` | `#1A7444`, `#E9EEE4` | Diamine Green | `#96C0A4`, `#20382F` | Cobalt Green, softened | Saved, run done, "Added" review mark |
| `learn` | `#8F5891` | Aconite Violet, derived | `#B588AD` | Lilac, softened | Learn-mode highlight |
| `cat-flow` | `#00978D` | Benzol Green | `#69A9A5` | Venice Green, softened | Flow blocks |
| `cat-work` | `#4F4086` | Violet | `#B2AFCD` | Grayish Lavender A, softened | Work blocks |
| `cat-resource` | `#BB7125` | Raw Sienna | `#CBA786` | Pinkish Cinnamon, softened | Resource blocks and their reference lines |
| `surface-overlay` | `#FFFEFB` | `surface`, lightened | `#2E393F` | `surface`, lightened | Menus, tooltips, dialogs |
| `hover` | `#F2E8D3` | Ivory Buff tint | `#313D43` | Slate Color with Black | Hovered row, item or quiet button |
| `pressed` | `#E9DCC1` | Ivory Buff tint | `#3B494F` | Slate Color with Black | The same while pressed |
| `selected` | `#EAEDF0` | Deep Lyons Blue tint | `#313E4A` | Salvia Blue with Slate | Selected row, current item; always with the 3 px `accent` marker |
| `accent-hover` | `#153468` | Deep Lyons Blue, darkened | `#ABBACC` | Salvia Blue, lightened | Primary button hovered or pressed |
| `hairline` | `#E7DDC8` | `border`, lightened | `#354247` | `border`, darkened | Row lines of a table; chart gridlines (decorative) |
| `chart-1` to `chart-4` | `#1C4286`, `#BB7125`, `#00978D`, `#8F5891` | Deep Lyons Blue, Raw Sienna, Benzol Green, Aconite Violet | `#96A8BE`, `#CBA786`, `#69A9A5`, `#B588AD` | Softened | Chart series, in order |
| `chart-cb-1` to `chart-cb-4` | `#0072B2`, `#C35A00`, `#008061`, `#B5528F` | Okabe and Ito hues, darkened | `#56B4E9`, `#E69F00`, `#2CB38A`, `#D98CBA` | Okabe and Ito hues | Chart series, colour-blind safe option |

The block categories group spec 2's block reference by role: what moves items (flow), what holds or works on them (work), and what changes other blocks without items passing through (resource). The palette uses the same three groups (owner review choice 12). A block type that a future adapter adds with no category falls under "Other", drawn with `edge`.

### Charts

- **Library:** Apache ECharts (Apache-2.0), drawn with SVG or canvas, never WebGL (`docs/research/spec-3-results-visualization.md`). Added at M9 (AKS-120): `echarts` 6.1.0 with `zrender` 6.1.0, imported part by part (`echarts/core` with the custom and line charts, the grid and the SVG renderer) and bundled; no `echarts-for-react`, since a small component of the interface's own sets the option (`ui/src/charts/Chart.tsx`). The Data histogram is the first chart.
- **Series colours:** `chart-1` to `chart-4` in order, each series with its own marker shape (circle, square, triangle, diamond) and a direct label. Beyond four series the colours repeat and the shape and label tell them apart.
- **Colour-blind safe option** (owner review): Settings, Appearance, "Colour-blind safe charts". When on, charts use `chart-cb-1` to `chart-cb-4`, hues chosen by Okabe and Ito to stay distinct for the common forms of colour blindness. It is off by default; shapes and labels are always on, so charts never rely on colour alone either way.
- **Every chart has a data table** beside it with the same numbers ("Show as table").
- **The charts per screen** are listed in `docs/research/spec-3-results-visualization.md` "Decision": the Data histogram with the fitted curve, live key-number trends on the Run monitor, the search's best-so-far chart (one dot per candidate, filled when feasible, hollow when not), one dot per replication with the mean and its interval on Results, and the sortable table of all search candidates. Uncertainty is shown in plain words: "likely range of the average", not "95% confidence interval" (the term appears in the hover explanation). Built at M9 (AKS-138), each with "Show as table": on Results, the bars of every server's busy share and wait per scenario with their likely ranges, the average of the repeat runs over time of one `timeseries` metric, a search's trials (filled when within the limits, hollow when not) with a dashed line at the best found, and an optimization's decisions; the live trends and the search's live best-so-far wait for engines that report while they run (`metrics` and candidate events), and the step line for the objective's sense, which `summary.json` does not hold (`docs/DECISIONS.md`, AKS-138).

### Chart theme

On Results each chart sits on a `surface` card at the raised level, with its caption and its "Show as table" (#693).

One theme function (`chartTheme` in `ui/src/charts/theme.ts`) gives every chart its frame and marks, so no chart sets its own; `theme.test.ts` fails on a colour, size or duration set elsewhere (#713).

| Part | Look |
| --- | --- |
| Grid and axis | `hairline`, on the value axis only, about four lines, and between two components when each has a row per option. No axis line. `%` or a time unit on the ticks, a rate's in the axis's name; no rotated title |
| Names of rows | On the left, level, on at most two lines; a longer name loses its middle, which the tooltip and the table give. The row's value is at the right |
| Line | 2.5 px, never smoothed, its name in `text` at the line's end |
| Band | The series colour at 12% with 1 px full-strength edges |
| Average with its likely range | A dot on a rounded bar: the bar is the series colour at 30% with a full-strength edge, and the dot has a 2 px ring of `surface`, so that it stands out from the bar in every series colour (without the ring, some are under 3:1). A range narrower than the dot is hidden by it, and the caption says so |
| Bar | Solid series colour, no gradient, 4 px corners at the value end. A plan's chart draws the largest decisions that fit in 32 rem and says how many it left out (#693). A curve over bars (the fitted distribution) has a ring of `surface` 2 px wide, as the dot has |
| Reference line | Dashed `text-muted`, always labelled |
| Limits of a control chart | As a reference line, a step where they change from point to point; one that stops before the last point has no word at its end, and the tooltip and the table name it; a point that signals has a larger diamond of the second series colour over its dot, named in the legend (#951) |
| Routes on a plane | One scale both ways and no axes. A line for each route through its stops, a dot each, in the four series colours in turn, so the route's number stands in a ring at the stop furthest from its start; depots are squares in `text`. Names beside the stops up to 25 of them, where the plot is wide enough (440 px). The tooltip is that of the mark under the pointer, and the whole route lights up (#627) |
| Tooltip | `surface-overlay`, plain words: "till: busy 90%, likely 86% to 94%". Repeats a row of the table, never the only copy, so the table is the keyboard's way to it |
| Highlight | What is pointed at stays, the others fade to 35%; a chart's mark and its table's row light up together, from either, and from a control focused in the row. In a chart it is the row the tooltip says: the nearest along the axis. The focused row is lit again when the pointer leaves |
| Motion | First draw `duration-slow`, a change of data `duration-base`; none on resize or theme change, nor with Reduced or Off |

The likely range of the average and the spread of the runs are different things and never share a mark.
On the strip of repeat runs each run is a dot at 55%, and the average with its likely range has a row of its own under them (#269).

### Themes

- **Light, Dark and System** (default: System). Set in Settings, "Appearance".
- Both themes define every token, and both pass the contrast table below.
- The canvas, panels and charts change together.

### Contrast

Computed by `python scripts/contrast.py` from `tokens.json`, with the WCAG 2.2 formulas for relative luminance and contrast ratio. Text pairs need 4.5:1 (success criterion 1.4.3, Level AA). Outlines, focus rings, markers, lines, category colours and chart series need 3:1 against what is next to them (success criterion 1.4.11, Level AA). Decorative tokens (`canvas-grid`, `border`) carry no information and are not listed. `tests/test_design.py` runs the script with `--check` and fails if this table and the script's output differ.

<!-- contrast:start -->

| Theme | Foreground | Background | Used for | Ratio | Needed | Criterion | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| light | `text` | `surface` | Body text on panels and blocks | 9.59:1 | 4.5:1 | 1.4.3 | pass |
| light | `text` | `surface-alt` | Text on the nav rail, table headers | 8.66:1 | 4.5:1 | 1.4.3 | pass |
| light | `text` | `canvas` | Text placed on the canvas (notices, empty-canvas hint) | 9.03:1 | 4.5:1 | 1.4.3 | pass |
| light | `text-muted` | `surface` | Secondary text: block type line, hints, footer | 5.09:1 | 4.5:1 | 1.4.3 | pass |
| light | `text-muted` | `surface-alt` | Secondary text on the nav rail and table headers | 4.60:1 | 4.5:1 | 1.4.3 | pass |
| light | `text-muted` | `canvas` | Secondary text on the canvas | 4.79:1 | 4.5:1 | 1.4.3 | pass |
| light | `accent` | `surface` | Links and accent text | 9.27:1 | 4.5:1 | 1.4.3 | pass |
| light | `on-accent` | `accent` | Text on primary buttons (Run, Continue) | 9.27:1 | 4.5:1 | 1.4.3 | pass |
| light | `error` | `surface` | Error text and inline field errors | 9.07:1 | 4.5:1 | 1.4.3 | pass |
| light | `error` | `error-bg` | Error text in the problems list and banners | 7.65:1 | 4.5:1 | 1.4.3 | pass |
| light | `warning` | `surface` | Warning text | 5.69:1 | 4.5:1 | 1.4.3 | pass |
| light | `warning` | `warning-bg` | Warning text in the problems list and banners | 5.07:1 | 4.5:1 | 1.4.3 | pass |
| light | `success` | `surface` | Run done, saved state | 5.55:1 | 4.5:1 | 1.4.3 | pass |
| light | `success` | `success-bg` | Success banner text | 4.91:1 | 4.5:1 | 1.4.3 | pass |
| light | `learn` | `surface` | Learn-mode step label | 5.07:1 | 4.5:1 | 1.4.3 | pass |
| light | `border-strong` | `surface` | Input, checkbox and block outlines | 4.11:1 | 3.0:1 | 1.4.11 | pass |
| light | `border-strong` | `canvas` | Block outline against the canvas | 3.87:1 | 3.0:1 | 1.4.11 | pass |
| light | `focus` | `surface` | Focus ring on panels | 9.27:1 | 3.0:1 | 1.4.11 | pass |
| light | `focus` | `canvas` | Focus ring and selection outline on the canvas | 8.73:1 | 3.0:1 | 1.4.11 | pass |
| light | `edge` | `canvas` | Connection lines and ports | 4.79:1 | 3.0:1 | 1.4.11 | pass |
| light | `edge` | `surface` | Port circles on a block | 5.09:1 | 3.0:1 | 1.4.11 | pass |
| light | `error` | `canvas` | Error marker on the canvas | 8.54:1 | 3.0:1 | 1.4.11 | pass |
| light | `warning` | `canvas` | Warning marker on the canvas | 5.36:1 | 3.0:1 | 1.4.11 | pass |
| light | `learn` | `canvas` | Learn-mode highlight ring | 4.77:1 | 3.0:1 | 1.4.11 | pass |
| light | `cat-flow` | `surface` | Category stripe and icon: flow blocks | 3.46:1 | 3.0:1 | 1.4.11 | pass |
| light | `cat-work` | `surface` | Category stripe and icon: work blocks | 8.36:1 | 3.0:1 | 1.4.11 | pass |
| light | `cat-resource` | `surface` | Category stripe and icon: resource blocks | 3.66:1 | 3.0:1 | 1.4.11 | pass |
| light | `accent` | `surface` | Selected nav item marker, toggle on | 9.27:1 | 3.0:1 | 1.4.11 | pass |
| light | `cat-resource` | `canvas` | Resource reference lines (pool, schedule, failure) on the canvas | 3.44:1 | 3.0:1 | 1.4.11 | pass |
| light | `chart-1` | `surface` | Chart series 1 (Sanzo Wada order) | 9.27:1 | 3.0:1 | 1.4.11 | pass |
| light | `chart-2` | `surface` | Chart series 2 (Sanzo Wada order) | 3.66:1 | 3.0:1 | 1.4.11 | pass |
| light | `chart-3` | `surface` | Chart series 3 (Sanzo Wada order) | 3.46:1 | 3.0:1 | 1.4.11 | pass |
| light | `chart-4` | `surface` | Chart series 4 (Sanzo Wada order) | 5.07:1 | 3.0:1 | 1.4.11 | pass |
| light | `chart-cb-1` | `surface` | Chart series 1, colour-blind safe option (Okabe and Ito hues) | 4.97:1 | 3.0:1 | 1.4.11 | pass |
| light | `chart-cb-2` | `surface` | Chart series 2, colour-blind safe option (Okabe and Ito hues) | 4.21:1 | 3.0:1 | 1.4.11 | pass |
| light | `chart-cb-3` | `surface` | Chart series 3, colour-blind safe option (Okabe and Ito hues) | 4.73:1 | 3.0:1 | 1.4.11 | pass |
| light | `chart-cb-4` | `surface` | Chart series 4, colour-blind safe option (Okabe and Ito hues) | 4.41:1 | 3.0:1 | 1.4.11 | pass |
| light | `text` | `surface-overlay` | Text in menus, tooltips and dialogs | 9.90:1 | 4.5:1 | 1.4.3 | pass |
| light | `text-muted` | `surface-overlay` | Secondary text in menus, tooltips and dialogs | 5.26:1 | 4.5:1 | 1.4.3 | pass |
| light | `error` | `surface-overlay` | Error text in dialogs | 9.37:1 | 4.5:1 | 1.4.3 | pass |
| light | `text` | `hover` | Text on a hovered row, item or quiet button | 8.21:1 | 4.5:1 | 1.4.3 | pass |
| light | `text` | `pressed` | Text on the same while pressed | 7.36:1 | 4.5:1 | 1.4.3 | pass |
| light | `text` | `selected` | Text on the selected row or item | 8.50:1 | 4.5:1 | 1.4.3 | pass |
| light | `text-muted` | `selected` | Secondary text on the selected row or item | 4.51:1 | 4.5:1 | 1.4.3 | pass |
| light | `on-accent` | `accent-hover` | Text on a hovered or pressed primary button | 11.69:1 | 4.5:1 | 1.4.3 | pass |
| light | `accent` | `selected` | Selected marker beside its row | 8.22:1 | 3.0:1 | 1.4.11 | pass |
| light | `accent` | `canvas` | Links on a page | 8.73:1 | 4.5:1 | 1.4.3 | pass |
| light | `error` | `canvas` | Error text on a page | 8.54:1 | 4.5:1 | 1.4.3 | pass |
| light | `warning` | `canvas` | Warning text on a page | 5.36:1 | 4.5:1 | 1.4.3 | pass |
| light | `success` | `canvas` | Saved and done text on a page | 5.23:1 | 4.5:1 | 1.4.3 | pass |
| light | `accent` | `selected` | Text of the review count and the "Changed" chip | 8.22:1 | 4.5:1 | 1.4.3 | pass |
| light | `accent-hover` | `canvas` | Hovered link on a page | 11.01:1 | 4.5:1 | 1.4.3 | pass |
| light | `accent-hover` | `surface` | Hovered link on a panel or card | 11.69:1 | 4.5:1 | 1.4.3 | pass |
| light | `accent-hover` | `surface-overlay` | Hovered link in a dialog | 12.08:1 | 4.5:1 | 1.4.3 | pass |
| light | `error` | `pressed` | Error icon on a hovered or pressed row | 6.96:1 | 3.0:1 | 1.4.11 | pass |
| light | `warning` | `pressed` | Warning icon on a hovered or pressed row | 4.37:1 | 3.0:1 | 1.4.11 | pass |
| dark | `text` | `surface` | Body text on panels and blocks | 9.35:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text` | `surface-alt` | Text on the nav rail, table headers | 8.15:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text` | `canvas` | Text placed on the canvas (notices, empty-canvas hint) | 10.67:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text-muted` | `surface` | Secondary text: block type line, hints, footer | 6.29:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text-muted` | `surface-alt` | Secondary text on the nav rail and table headers | 5.48:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text-muted` | `canvas` | Secondary text on the canvas | 7.18:1 | 4.5:1 | 1.4.3 | pass |
| dark | `accent` | `surface` | Links and accent text | 5.92:1 | 4.5:1 | 1.4.3 | pass |
| dark | `on-accent` | `accent` | Text on primary buttons (Run, Continue) | 6.76:1 | 4.5:1 | 1.4.3 | pass |
| dark | `error` | `surface` | Error text and inline field errors | 5.55:1 | 4.5:1 | 1.4.3 | pass |
| dark | `error` | `error-bg` | Error text in the problems list and banners | 5.24:1 | 4.5:1 | 1.4.3 | pass |
| dark | `warning` | `surface` | Warning text | 5.64:1 | 4.5:1 | 1.4.3 | pass |
| dark | `warning` | `warning-bg` | Warning text in the problems list and banners | 5.44:1 | 4.5:1 | 1.4.3 | pass |
| dark | `success` | `surface` | Run done, saved state | 7.11:1 | 4.5:1 | 1.4.3 | pass |
| dark | `success` | `success-bg` | Success banner text | 6.21:1 | 4.5:1 | 1.4.3 | pass |
| dark | `learn` | `surface` | Learn-mode step label | 4.86:1 | 4.5:1 | 1.4.3 | pass |
| dark | `border-strong` | `surface` | Input, checkbox and block outlines | 4.02:1 | 3.0:1 | 1.4.11 | pass |
| dark | `border-strong` | `canvas` | Block outline against the canvas | 4.58:1 | 3.0:1 | 1.4.11 | pass |
| dark | `focus` | `surface` | Focus ring on panels | 5.92:1 | 3.0:1 | 1.4.11 | pass |
| dark | `focus` | `canvas` | Focus ring and selection outline on the canvas | 6.76:1 | 3.0:1 | 1.4.11 | pass |
| dark | `edge` | `canvas` | Connection lines and ports | 6.28:1 | 3.0:1 | 1.4.11 | pass |
| dark | `edge` | `surface` | Port circles on a block | 5.50:1 | 3.0:1 | 1.4.11 | pass |
| dark | `error` | `canvas` | Error marker on the canvas | 6.33:1 | 3.0:1 | 1.4.11 | pass |
| dark | `warning` | `canvas` | Warning marker on the canvas | 6.44:1 | 3.0:1 | 1.4.11 | pass |
| dark | `learn` | `canvas` | Learn-mode highlight ring | 5.54:1 | 3.0:1 | 1.4.11 | pass |
| dark | `cat-flow` | `surface` | Category stripe and icon: flow blocks | 5.36:1 | 3.0:1 | 1.4.11 | pass |
| dark | `cat-work` | `surface` | Category stripe and icon: work blocks | 6.79:1 | 3.0:1 | 1.4.11 | pass |
| dark | `cat-resource` | `surface` | Category stripe and icon: resource blocks | 6.45:1 | 3.0:1 | 1.4.11 | pass |
| dark | `accent` | `surface` | Selected nav item marker, toggle on | 5.92:1 | 3.0:1 | 1.4.11 | pass |
| dark | `cat-resource` | `canvas` | Resource reference lines (pool, schedule, failure) on the canvas | 7.36:1 | 3.0:1 | 1.4.11 | pass |
| dark | `chart-1` | `surface` | Chart series 1 (Sanzo Wada order) | 5.92:1 | 3.0:1 | 1.4.11 | pass |
| dark | `chart-2` | `surface` | Chart series 2 (Sanzo Wada order) | 6.45:1 | 3.0:1 | 1.4.11 | pass |
| dark | `chart-3` | `surface` | Chart series 3 (Sanzo Wada order) | 5.36:1 | 3.0:1 | 1.4.11 | pass |
| dark | `chart-4` | `surface` | Chart series 4 (Sanzo Wada order) | 4.86:1 | 3.0:1 | 1.4.11 | pass |
| dark | `chart-cb-1` | `surface` | Chart series 1, colour-blind safe option (Okabe and Ito hues) | 6.24:1 | 3.0:1 | 1.4.11 | pass |
| dark | `chart-cb-2` | `surface` | Chart series 2, colour-blind safe option (Okabe and Ito hues) | 6.39:1 | 3.0:1 | 1.4.11 | pass |
| dark | `chart-cb-3` | `surface` | Chart series 3, colour-blind safe option (Okabe and Ito hues) | 5.43:1 | 3.0:1 | 1.4.11 | pass |
| dark | `chart-cb-4` | `surface` | Chart series 4, colour-blind safe option (Okabe and Ito hues) | 5.76:1 | 3.0:1 | 1.4.11 | pass |
| dark | `text` | `surface-overlay` | Text in menus, tooltips and dialogs | 7.69:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text-muted` | `surface-overlay` | Secondary text in menus, tooltips and dialogs | 5.17:1 | 4.5:1 | 1.4.3 | pass |
| dark | `error` | `surface-overlay` | Error text in dialogs | 4.56:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text` | `hover` | Text on a hovered row, item or quiet button | 7.26:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text` | `pressed` | Text on the same while pressed | 6.05:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text` | `selected` | Text on the selected row or item | 7.11:1 | 4.5:1 | 1.4.3 | pass |
| dark | `text-muted` | `selected` | Secondary text on the selected row or item | 4.78:1 | 4.5:1 | 1.4.3 | pass |
| dark | `on-accent` | `accent-hover` | Text on a hovered or pressed primary button | 8.31:1 | 4.5:1 | 1.4.3 | pass |
| dark | `accent` | `selected` | Selected marker beside its row | 4.50:1 | 3.0:1 | 1.4.11 | pass |
| dark | `accent` | `canvas` | Links on a page | 6.76:1 | 4.5:1 | 1.4.3 | pass |
| dark | `error` | `canvas` | Error text on a page | 6.33:1 | 4.5:1 | 1.4.3 | pass |
| dark | `warning` | `canvas` | Warning text on a page | 6.44:1 | 4.5:1 | 1.4.3 | pass |
| dark | `success` | `canvas` | Saved and done text on a page | 8.11:1 | 4.5:1 | 1.4.3 | pass |
| dark | `accent` | `selected` | Text of the review count and the "Changed" chip | 4.50:1 | 4.5:1 | 1.4.3 | pass |
| dark | `accent-hover` | `canvas` | Hovered link on a page | 8.31:1 | 4.5:1 | 1.4.3 | pass |
| dark | `accent-hover` | `surface` | Hovered link on a panel or card | 7.28:1 | 4.5:1 | 1.4.3 | pass |
| dark | `accent-hover` | `surface-overlay` | Hovered link in a dialog | 5.99:1 | 4.5:1 | 1.4.3 | pass |
| dark | `error` | `pressed` | Error icon on a hovered or pressed row | 3.59:1 | 3.0:1 | 1.4.11 | pass |
| dark | `warning` | `pressed` | Warning icon on a hovered or pressed row | 3.65:1 | 3.0:1 | 1.4.11 | pass |

<!-- contrast:end -->

The lowest text pairs are 4.50:1 (dark `accent` on `selected`), 4.51:1 (light `text-muted` on `selected`) and 4.56:1 (dark `error` on `surface-overlay`); in version 2 they were 4.60:1 (light `text-muted` on `surface-alt`) and 4.86:1 (dark `learn` on `surface`); the lowest non-text pairs are 3.44:1 (light `cat-resource` on `canvas`) and 3.59:1 (dark `error` on `pressed`). No pair relies on the large-text exception. These margins are thin; a later palette change must keep them at or above 4.5:1.

### States

Every control that can be pressed has a hover and a pressed look; the tint changes at `duration-press`.

- Quiet items (list rows, palette items, cards that act, pickers, secondary and icon buttons): `hover`, then `pressed`. A pressed secondary button also goes to `scale-press`. A primary button: `accent-hover`, then the same at `scale-press`.
- Muted text turns to `text` on `hover` and `pressed`, where it would fall below 4.5:1. `error` and `warning` text is never placed on `hover`, `pressed` or `selected`. Only the allowed pairs are in `tokens.json`, so the contrast check keeps the rule.
- A destructive button: `error` mixed with 20% `text`, which is darker in the light theme and lighter in the dark, then the same at `scale-press`. A link: `accent-hover`, then a thicker underline.
- A row of the problems list is the same quiet item: on `hover` and `pressed` its words turn to `text`, and its icon keeps the severity's colour and shape.
- A selected item keeps `selected` under the pointer. A control that is off does not answer.
- The tint is never the only cue: selection keeps its `accent` marker, and focus keeps its ring.
- `border-strong` outlines are for inputs, blocks and secondary buttons only. Palette items, project rows, findings and icon buttons separate by space and tint.
- `ui/src/theme/states.css` holds every one of these looks, and `states.test.ts` fails on a button that has none.

## Type

Fonts are bundled with the app and never downloaded at run time (owner review choice 11). All three are under the SIL Open Font License 1.1 (`docs/research/spec-3-icons-and-type.md`).

| Role | Family | Size | Weight | Line height | Used for |
| --- | --- | --- | --- | --- | --- |
| Title | Bricolage Grotesque | 24 px | 700 | 32 px | Screen titles, the results headline card, first-start notice heading |
| Heading | Bricolage Grotesque | 20 px | 650 | 28 px | Panel and section headings |
| Subheading | Atkinson Hyperlegible Next | 16 px | 700 | 24 px | Card titles, block-type names in the palette, block titles |
| Body | Atkinson Hyperlegible Next | 14 px | 400 | 21 px | Forms, lists, findings |
| Small | Atkinson Hyperlegible Next | 12 px | 400 | 18 px | Results footer, table notes; at 13 px in a process drawing: block type line, port and line labels, chips |
| Mono | JetBrains Mono | 13 px | 400 | 20 px | Component ids, run ids. Metric names are shown in words, the component's id then its statistic ("till: average wait"), with the name (`till.wait.mean`) on hover (#91, 2026-11-15) |

- **Why these.** Bricolage Grotesque gives headings character without hurting reading. Atkinson Hyperlegible Next was designed for readers with low vision; its I, l and 1, and O and 0, are clearly different, which matters for ids such as `till_1`. JetBrains Mono lines up digits and separates similar characters.
- **Fallback stacks.** Sans: `"Atkinson Hyperlegible Next", system-ui, "Segoe UI", "Noto Sans", sans-serif`. Display: `"Bricolage Grotesque", system-ui, sans-serif`. Mono: `"JetBrains Mono", ui-monospace, "Cascadia Mono", "DejaVu Sans Mono", monospace`.
- **Units.** Sizes are set in `rem` against a 16 px root. The text-size setting (100% to 200%) changes the root size, so all text scales together (success criterion 1.4.4).
- **Numbers** use tabular figures in tables and the run monitor.
- **Plain words.** The interface uses everyday words and explains the technical one on hover or focus: "repeat runs" (replications), "settling-in time" (warm-up), "likely range of the average" (confidence interval), "how well the pattern fits" (fit score). Ids, the names the user gives, stay as they are, in Mono; block types are words ("Resource pool", not `resource_pool`), a lesson's change names its place in words ("till: service", "objective coefficient of tables"), not a JSON pointer, and an issue's code comes last and small, after its message and hint, for a report (#91, 2026-11-15).

## Icons

Phosphor Icons (`@phosphor-icons/react`, MIT), bundled with the app (`docs/research/spec-3-icons-and-type.md`). Regular weight on buttons, fill weight for the current screen in the navigation rail, duotone on blocks and in the palette. Every icon has a visible word beside it or an accessible name; no icon is the only cue.

| Where | Item | Icon |
| --- | --- | --- |
| Navigation rail | Home, Model, Data, Study, Results, Calculators, Settings | `House`, `FlowArrow`, `Table`, `Flask`, `ChartBar`, `Calculator`, `GearSix` |
| Run chip | A run going on, done, failed | `Pulse`, `CheckCircle`, `WarningCircle` |
| Canvas buttons | Zoom in, Zoom out, Fit, Undo, Redo, Run, Delete, Connect, Find | `MagnifyingGlassPlus`, `MagnifyingGlassMinus`, `CornersOut`, `ArrowUUpLeft`, `ArrowUUpRight`, `Play`, `Trash`, `PlugsConnected`, `MagnifyingGlass` |
| Flow blocks | `source`, `sink`, `delay`, `branch` | `SignIn`, `SignOut`, `Timer`, `ArrowsSplit` |
| Work blocks | `server`, `queue`, `batch`, `unbatch`, `store` | `UserGear`, `Rows`, `BoxArrowDown`, `BoxArrowUp`, `Warehouse` |
| Resource blocks | `resource_pool`, `schedule`, `failure` | `UsersThree`, `CalendarDots`, `Wrench` |
| States | Saved, error, warning, finding headline | `CheckCircle`, `WarningCircle`, warning triangle badge, `Trophy` |
| Review of an outside change (AKS-137) | "N changes to review" and the Changed and Removed chips, Added chip, Accept, Reject | `ListChecks`, `Plus`, `Check`, `ArrowCounterClockwise` |
| Optimization views (AKS-137) | Table view, Diagram view, Decisions, Goal, Limits, Add, Remove | `Table`, `Graph`, `SlidersHorizontal`, `Target`, `Gauge`, `Plus`, `Trash` |

`failure` uses a wrench, not a warning triangle, because the triangle marks warnings. `Rows` for `queue` is to be checked by eye at M9; if it does not read as a queue, a custom icon on Phosphor's 256-unit grid replaces it.

## Spacing and layout

- **Spacing scale:** 4, 8, 12, 16, 24, 32, 48 px. Inside controls 8 px; between controls 12 px; between sections 24 px.
- **Radius:** 8 px for controls, 14 px for work blocks and cards, full (pill) for primary buttons, chips and flow blocks.
- **Elevation:** three levels, in `tokens.json` under `elevation`. *Raised* (cards, docked panels), *overlay* (menus, tooltips, the side panel when it lies over the canvas, notices over content) and *dialog*. In the dark theme overlay and dialog also have a 1 px `border` edge, since a shadow barely shows there. A page's background is `canvas` and its cards are `surface`, so a card separates by colour as well as shadow. No blur or glass effect: it costs frames on Linux and its text has no fixed contrast.
- **Depth:** panels and cards sit on soft shadows instead of grey divider lines (light: `0 1px 2px` and `0 4px 14px` of `text` at 8 to 10%; dark: black at 35 to 40%). Dialogs sit on the scrim in `tokens.json` under `elevation`.
- **Window:** designed at 1280 × 800 and usable at 1024 × 640. Below 1024 px wide the panes over the drawing have their smallest sizes (below). "1024 px" is 64 rem of the text size, so 200% text at 1280 px is narrow as well (#93, 2026-11-15); the columns of Home, Data, Experiment and Settings then stack (#710). In a window under 768 px, whatever the text size, the screens that change the model say that editing needs a wide window (#845). No style sheet asks a media query for the window's size, since its rem ignores the text-size setting. The top bar's 52 px is its least height: it grows with the text and wraps its tools, so none is clipped.
- **Dropped files:** a file dropped outside a drop area does nothing, on every screen (#710). A drop area is a file input that covers it while a file is held over it, since the desktop shell's engine gives dropped files to nothing else (#715; `useFileDrop` in `ui/src/app/fileDrop.ts`). The Data screen is one: a dashed `accent` edge and "Drop a CSV, Excel or Parquet file to import it".

The Model screen changes in M21c (#1064, #1030; `docs/decisions/2026-12-26-panes-over-the-drawing-and-a-readable-opening.md`; `wireframes/01-canvas.svg`, `01d-canvas-selected.svg`). A model drawn as a graph has the regions below. A plan and the outline are read in rows, which nothing should cover: they have all but the rail and the top bar, and what else they show takes its own room (the problems list and the answer card under them, a lesson or the details of the row selected beside them). On this screen:

- **Below 64 rem** of the text size nothing changes place, since nothing docks. The side panel is as wide as its smallest size, or as the drawing less the strip where that is less; the answer card's buttons go under its text where the two do not fit side by side; the names of the block types close again once a type is chosen. The project's name opens the panel on the model.
- **What gives way.** The answer card stands above the problems list when both are shown. The problems list takes at most half the drawing's height, each notice at most a third and the card at most half; each scrolls in itself, and the card's buttons stay in sight. Where they do not fit together the card and the list give up height first, and in a drawing under 17 rem high the card waits until the list is collapsed, and is then its buttons.
- **The side panel** opens with a selection and closes with it, so it is not collapsed.

| Region | Size at 1280 × 800 | Content |
| --- | --- | --- |
| Navigation rail | 76 px wide, left | Home, the steps of the open project (Model, Data, Study, Results), then Calculators and Settings, each an icon with its word under it; the current screen has a tinted rounded background and a filled icon |
| Top bar | 52 px high | Project name, the run chip while a run goes on or has just ended, the reason Run waits, save state, "N changes to review" when present, "Your numbers", Undo and Redo (their pictures alone in a window narrower than 64rem), Run, "Run options" (a caret); "Next run: …" beside the save state when the next run is not as usual; what comes and goes stands before Undo, so that no button moves |
| Drawing | All but the rail and the top bar: 1204 × 748 px, 88% of the window | The model; everything below lies over it, 16 px from its edges, at the *raised* level |
| Block types | A strip 52 px wide; opened to names 208 px, resizable | One icon button a type, 40 px high, in three groups, with its name as accessible name and tooltip; opened, a filter box and each type with its icon disc and name |
| Answer card | Along the bottom, as high as its text | After a run: the headline, the run and its option, "Hide the run", "See all results"; an `accent` stripe at the left |
| Main area | The rest | The current screen |
| Side panel, only while something is selected, or a lesson, a review or the model is open | 320 px wide, right, resizable (Canvas screen only) | The selection's settings; or, from the project's name, the model's name, question, run length, key measure and last answer, then its parameters; or "Changes to review" |
| Problems list | 160 px high, resizable, over the bottom of the drawing; absent while there are none | Issues from the last validation |

### Panes

Places are fixed and sizes are the user's. No pane docks elsewhere or floats; on the Model screen every pane lies over the drawing at its fixed place (#1064). The middle column of Data and Experiment keeps at least 24 rem where the window allows it: a pane beside it gives way down to its smallest, and has its size again when there is room.

| Pane | Default | Smallest | Largest | Collapses |
| --- | --- | --- | --- | --- |
| Palette, opened to names | 13 rem | 11 rem | 20 rem | Yes, to the strip of icons, as it is at first ("Show names", "Hide names") |
| Side panel | 20 rem | 17 rem | 30 rem | No: it opens and closes with what it shows |
| Problems list | 10 rem | 6 rem | Half the centre column | Yes; it is absent while there are none |
| Data: fit pane | 24 rem | 20 rem | 36 rem | No |
| Experiment: search pane | 22 rem | 18 rem | 34 rem | Yes |

- **Divider:** drawn 1 px, takes the pointer over 8 px, turns `accent` on hover, focus and drag. Drag resizes with no transition; past half the smallest size it collapses; a double-click restores the default; Escape during a drag puts it back.
- **Without dragging:** each pane's header has a size menu (Narrow, Standard, Wide; Short, Standard, Tall for the problems list), and Collapse where the table says the pane collapses. The divider follows the ARIA window splitter pattern: arrows 1 rem, Shift with an arrow 4 rem, Home and End the limits, Enter collapses and restores.
- **Collapsed,** a pane leaves its heading and an Expand button in its place, and keeps what was typed in it. "N errors" beside Run opens the problems list.
- **Below 64 rem** a pane has no divider and no size menu; the palette and the search pane still collapse. Where the columns stack, a pane is as tall as what it holds.
- **Remembered** per user in `settings.json`, in `rem`, never in the model (spec 3 "Service rules", Panes). Settings has "Reset layout".

## Rows with an order

Only where the order means something: an experiment's scenarios, and a branch's routes under a rule that reads their order (`docs/decisions/2026-12-24-rows-whose-order-matters.md`). A line of text says what it means.

- **Handle:** six dots in `text-muted`. While a row is dragged it takes `selected`, and a 2 px `accent` line shows the edge where it will land. Nothing glides, and Escape puts it back.
- **Without dragging:** "Move up" and "Move down" on each row, as icon buttons. At an end the button is off and keeps the focus.

## Controls

| Control | Style |
| --- | --- |
| Primary button | `accent` background, `on-accent` text, pill shape, 36 px high, icon then word (Run, Continue, Start run); one per view |
| Secondary button | `surface` background, 1 px `border-strong` outline, `text` |
| Icon button | 34 × 34 px, 8 px radius, no outline, icon with an accessible name and a tooltip |
| Disabled button | `surface-alt` background, `text-muted` text, and the reason as visible text beside it (spec 3 "Run"). Pointer: "not allowed" (circle with a line) when blocked by errors; "progress" (arrow with spinner) while saving or checking (owner review choice 9) |
| Destructive button | `error` background, `surface` text, with an icon (Delete) |
| Text field | 32 px high, 1 px `border-strong` outline, label above, hint below in `text-muted`, error below in `error` with an error icon |
| Quantity field | Text field holding number and unit together ("2 min"); spec 1 units |
| Distribution field | A type picker and the fields that type needs (spec 1 distribution list) |
| Parameter link | A toggle "Use parameter" beside a number or quantity field. Next to it, a "Try a change" button creates the parameter and a scenario in one step (`canvas-interactions.md`, "Trying a change") |
| Tabs, lists, tables | Row height 32 px; selected row `selected` with a 3 px `accent` marker at the left |
| Table wider or taller than its page | Scrolls in its own box (`surface`, `hairline` edge, 14 px radius), never the page. The header and the first column stay, and a field that takes the focus is not left under them (the plan's Decisions and Limits, #796) |
| Notice (one line) | `surface` with a 4 px stripe in `accent`, `warning` or `error`, an icon, the text, and a close button |
| Chip | Pill, Small text, an icon and a word: "Bottleneck", "Queue avg 4.5 min", "Added", "Changed", "Removed" |
| Confirmation dialog | 14 px radius card on the scrim; title, one sentence saying what will happen, optional "Don't ask me again" tick box, Cancel and the action; focus starts on Cancel |
| Focus ring | 2 px solid `focus`, 2 px offset, on every focusable element; on an item of the canvas dashed and 7 px out, outside the selection's solid outline |

Every pointer target is at least 24 × 24 px (success criterion 2.5.8); buttons are 34 to 36 px high.

## Block styles

A block draws one model component (spec 1 "Components and ports"). Each category has its own shape, so the category reads without colour (owner review, Step 5).

| Category | Shape | Outline |
| --- | --- | --- |
| Flow (`source`, `sink`, `delay`, `branch`) | Capsule (fully rounded ends) | 1.5 px, category colour mixed with `border-strong` |
| Work (`server`, `queue`, `batch`, `unbatch`, `store`) | Rounded rectangle, 14 px radius | Same |
| Resource (`resource_pool`, `schedule`, `failure`) | Tag: 4 px radius on the left, 16 px on the right, dashed outline | Same, dashed |
| Other (future adapters) | Rounded rectangle | `edge` |

```text
 ( (icon) Arrivals          o)     capsule: flow
 [o (icon) Till            o]      rounded: work
 [ (icon) Baristas         >       tag, dashed: resource
```

- **Size.** 211 × 96 px at 100% zoom, with the title at 16 px, the type line at 13 px and a line for the block's own result (#1064). The places in a model file are for blocks of 176 × 64 px and stay as they are: the drawing spreads them by 1.2 across and 1.5 down. A `branch` with more than two routes grows by 30 px per extra route, and one whose routes have names longer than five characters by up to 24 px in width.
- **Icon disc.** A 34 px circle at the left, filled with the category colour at 18% and holding the block's duotone icon in the category colour.
- **Title.** The component's `label` when it has one, otherwise its `id` (Subheading). When a label is shown, the id appears in Mono in the type line.
- **Type line.** The type in words and one key setting: "Server · capacity = tills", "Source · every 2 min" (#91), "Branch · shortest queue".
- **Resource blocks each look different** (owner review choice 3): `resource_pool` shows a people icon and a count badge ("3 baristas"); `schedule` shows a calendar icon and a small strip of on and off hours; `failure` shows a wrench icon and a striped edge.

### After a run

The canvas of a `process` model shows the project's newest finished run on the blocks, read from its `summary.json` (#269; `docs/decisions/2026-12-26-the-last-run-on-the-canvas.md`):

- **Work blocks and pools** show a ring at the right with their busy share ("75%"), filled in proportion. On the block that the bottleneck finding names (spec 4) the ring is drawn in `error`, with a "Bottleneck" chip with a warning icon on the block's top edge.
- **Queues and servers** show the average wait under their text ("average wait 4.5 min"), and a source and a sink the mean number of items ("2,880 arrived", "2,879 went out").
- The marks stand inside the block (#1064). From before a change of the model they are in `text-muted`, and the chip is dashed.
- **The answer card** (#1064), for every model drawn as a graph: the headline of Results as an H2, after the run's warnings; in Small the run ("Run of 26 Dec 2026, 09:13", or "The model has changed since the run of …"), its option where it has several and the choice changes what is shown; and the buttons "Hide the run" (secondary) and "See all results" (primary). It says only what a finding or a warning says. Hidden, it is one button at the bottom right, "Show the last run".
- **Flow lines** with items moving along them (see "Motion"), and "Pause flow" with them, are not built.

### Block states

| State | Shown by |
| --- | --- |
| Default | Outline as in the category table |
| Hover | The outline in `border-strong` and 1 px thicker, outwards so that nothing in the block moves; a dashed one only changes its colour |
| Selected | 2.5 px `accent` outline, 3 px offset |
| Keyboard focus | 2 px `focus` ring, 2 px outside the outline (with selection both show) |
| Error | `error` outline, 1 px thicker outwards, and a 20 px round badge at the top right with "!" and the number of errors |
| To fill in (no errors; #600) | A pill at the top right with a pencil and "To fill in", `border-strong` on `surface`; after a press of Run the pill and the outline are in `error` |
| Warning (nothing else) | A 20 px triangular badge at the top right with "!" and the number of warnings |
| Learn highlight | 3 px `learn` ring and a tag above the block, "Step 2 of 5" |
| Review: added | Dashed 2 px `success` box around the block and an "Added" chip |
| Review: changed | Dashed 2 px `accent` box and a "Changed" chip; changed fields marked in the side panel with the old value beside the new |
| Review: removed | A ghost outline (dashed `border-strong`, no fill) where the block was, and a "Removed" chip |

Badges and chips sit inside the block's bounding box or just above it so they are never clipped; below 50% zoom the title and type line are hidden and only the shape, icon disc, badges and chips remain.

## Port styles

- **Input ports** on the left edge, **output ports** on the right edge, vertically centred; a `source` has only `out`, a `sink` only `in`, a `branch` one output per route.
- **Circle:** 12 px, `edge` fill with a 2 px `surface` ring. Unconnected ports are hollow.
- **Hit target:** 24 × 24 px around each circle (success criterion 2.5.8).
- **Labels:** a `branch` route port shows its route id in Small text, beside the block's own text and never over it; a name of more than ten characters ends in dots, and the port's title has it whole. Other ports are labelled only in their accessible name.
- **While connecting:** ports that can accept the connection get a 2 px `accent` ring.
- **Errors are shown on the block, not the port.**

## Line styles

| Line | Pattern | Colour | Ends | Label |
| --- | --- | --- | --- | --- |
| Flow connection | Solid 2.5 px, right-angled with rounded corners | `edge` | Arrowhead at the input | None |
| `resource_pool` reference (from a server's `pool`) | Long dashes, 1.5 px | `cat-resource` | Small round dot on the target, no arrowhead | Chip with the people icon: "staffs" |
| `resource_pool` reference (from a failure's `repair_pool`, #922) | Long dashes, 1.5 px | `cat-resource` | Small round dot on the target, no arrowhead | Chip with the people icon: "repairs" |
| `schedule` reference (`target`) | Dots, 1.5 px | `cat-resource` | Round dot, no arrowhead | Chip with the calendar icon: "sets hours" |
| `failure` reference (`target`) | Dash-dot, 1.5 px | `cat-resource` | Round dot, no arrowhead | Chip with the wrench icon: "breaks down" |

Hover: 3 px. Selected flow connection: 3 px `accent`. A reference line is not a connection: it cannot be selected or deleted on the canvas, and it changes only when the setting changes in the side panel. The lines of a pool, a schedule and a failure differ by pattern, icon and word; the two of a pool by their word and the block they end at, so they read in greyscale (owner review choice 3). Giving each its own colour is left for later if needed.

## Notation styles

The nodes and lines of the other domains (M23a, #538; `wireframes/10-stock-and-flow.svg`, `11-agents.svg`). States, badges, chips, focus and review marks are those of "Block states"; a line that stands for a component takes them too. Everything here uses existing colour tokens.

| Item | Shape | Outline and colour | Text |
| --- | --- | --- | --- |
| Stock | Rectangle with square corners, 112 × 64 px or wider for its text | 1.5 px `border-strong`, `surface` fill | Title; "starts at 1000" |
| Flow's valve | Bow-tie, 20 × 18 px, in a 36 × 36 px target | 1.5 px `edge`, `surface` fill | Under it: title, then the rate in Mono |
| Cloud (an end outside the model) | Small cloud, 32 × 24 px | 1.5 px `edge` | None; its accessible name says "outside the model" |
| Auxiliary | Circle, 76 px or wider | 1.5 px `border-strong`, `surface` fill | Title; the equation in Mono |
| Parameter use | Pill | `surface-alt`, 1 px `border` | "uses infusion_rate", Small |
| Population | Container, 14 px radius, with a title bar and a corner to resize it | 1.5 px `cat-work`, `surface` fill | Title; "1,000 agents"; "Add state" |
| State | Rounded box inside its population, 18 px radius, 120 × 56 px or wider | 1.5 px `border-strong`, `surface-alt` fill | Name; "990 at the start" |
| Transition's label | Card, 8 px radius, joined to its arrow by a hairline | 1 px `border`, `surface` fill; selected as a block is | Title; the rate in Mono |

| Line | Pattern | Colour | Ends | Label |
| --- | --- | --- | --- | --- |
| Flow (pipe) | Two parallel 1.5 px lines, 6 px apart, right-angled | `edge` | Filled arrowhead at `to` | At the valve |
| Information link | Solid 1.2 px curve | `edge` | Small arrowhead at the item that uses the name | None |
| Information link that only a stock's `initial` uses | Dotted 1.2 px curve | `edge` | Same | "starts from" |
| Transition | Solid 2.5 px | `edge`; selected 3 px `accent` | Arrowhead at `to` | Its label card |
| Contact | Long dashes, 1.5 px | `cat-resource` | Round dot on the transition's label | Pill: "by contact with", left out where no place near the line is clear |

An item's grip, where a line starts, is a port's circle in a port's 24 × 24 px target.

A long text is cut with dots inside its shape, and the item's tooltip and the side panel have it whole. An end that names a missing item is drawn as a gap with a "!" badge on the item that holds it.

## Motion

- **What moves.** Items flowing along connections while a run's results are shown; short feedback on buttons and panels (100 to 300 ms); a small celebration on a first finished run and a finished lesson. Nothing moves by itself while the user is editing; an answer to the user's own action may, for up to 200 ms.
- **Setting:** Settings, Appearance, "Motion": Full, Reduced, Off. The default follows the operating system's "reduce motion" preference (Reduced when it is set). Reduced keeps the flow dots but removes celebrations and transitions; Off removes all motion and shows counts on lines instead.
- **Pausing.** Moving items always have a visible "Pause flow" control (success criterion 2.2.2).

### Motion tokens

| Token | Value | Use |
| --- | --- | --- |
| `duration-press` | 100 ms | Hover, press, tick, side panel content |
| `duration-fast` | 150 ms | Small parts, block settle, every exit |
| `duration-base` | 200 ms | Dialog, panel, screen, notice, connection, chart update |
| `duration-slow` | 300 ms | Results card and a chart's first draw only |
| `ease-enter` | `cubic-bezier(0, 0, 0, 1)` | Arriving, or answering a press |
| `ease-move` | `cubic-bezier(0.2, 0, 0, 1)` | Staying on screen |
| `ease-exit` | `cubic-bezier(0.3, 0, 1, 1)` | Leaving |
| `shift`, `scale-in`, `scale-press` | 8 px, 0.96, 0.97 | Travel, start size, pressed size |

With Reduced or Off every duration is 0, `shift` is 0 and both scales are 1. The full list of what moves at each moment is the choreography table in `docs/research/spec-3-motion-and-transitions.md`; a new animation names its row there or adds one. `ui/src/theme/motion.css` holds them, and `motionRules.test.ts` and `ui/e2e/motion.spec.ts` hold them to these rules. The palette drag and the dropped block are built (#715).

- Only `opacity`, `translate`, `scale` and `rotate` move, with the exceptions that table names; the tint of a state changes by `background-color`, `color` and `border-color`, not by `filter`. Never width, height or a shadow.
- Nothing waits for motion: focus, loading and the next click work from the first frame.
- Undo, redo, paste, load, a theme change and anything started from the keyboard do not animate. In code: every token is still until the pointer is used, and again from a key press until the next press of the pointer (`ui/src/theme/motion.ts`). At the start of the page and after a change of theme, a move of the mouse 500 ms later is a use too, so a first screen that takes longer to load may fade in.
- An element that leaves takes no click and no focus, and is waited for at most 500 ms (`Presence`).
- No spring, no stagger, no overshoot: a chart that overshoots shows a value that was never true.
- No library: CSS transitions with `@starting-style`, one small helper for elements that leave, and ECharts' own animation.

## Where the app does not meet this yet

Found by the design seat on 2026-12-26 (`docs/research/council-2026-12-26/ux.md`), with the issue that closes each:

- Text on the Canvas opens at 7.3 to 8.3 px, where this file starts at 12 px, and is not fitted again when the
  window or a pane changes size (#1030).
- Arrowheads have 1.93:1 contrast in light and need `edge`; a selected block is not announced (#615).
- On Results the main picture starts below 13 to 25 rows of numbers (#593).
- A block's panel opens on its id and position and not on its settings (#596).
- A field for a time does not take a unit that is typed in it (#597).
- Titles are not hidden below 50% zoom (#850).

A larger change of the Model screen, with the drawing at about 88% of the window, waits for the owner.

## Changes

- 2026-11-06: first version (AKS-118).
- 2026-11-06: version 2 from the owner design review (AKS-118): Sanzo Wada palette with a softened dark theme; chart and colour-blind safe chart tokens; bundled fonts; Phosphor icons; block shapes per category; distinct resource boxes and lines; review marks for outside changes; after-run overlay; motion setting; charts with ECharts; confirmation dialog; disabled-Run pointers; plain words.
- 2026-12-23: version 3, accepted by the owner and not built yet (`docs/decisions/2026-12-23-interface-feel.md`): six colour tokens (states, overlay, hairline); three elevation levels; motion tokens; resizable panes; one chart theme. The problems list was called resizable and never was; the table now says so.
- 2026-12-24: the three faults of #710: a ring round the likely range on the bar charts, stacking by the text size on Home, Data, Experiment and Settings, and files dropped outside a drop area ignored.
- 2026-12-24: states and elevation are built (#711). Pages take `canvas` and their parts `surface` cards; ten colour pairs join the contrast table; icon buttons lose their outline and dialogs take the cards' 14 px radius.
- 2026-12-24: motion is built for screens, dialogs, notices, the side panel and side sheet, the problems list, a new connection, the run's bar and result card, and "Show as table" (#712). The canvas view glides when its buttons or a chosen problem move it. On the graph's canvas a notice lies over the drawing.
- 2026-12-24: the chart theme is built (#713, `docs/decisions/2026-12-24-one-chart-theme.md`).
- 2026-12-25: Results places each chart on a card, and a plan's chart draws as many decisions as fit (#693).
- 2026-12-24: the panes are built (#714, `docs/decisions/2026-12-24-panes-as-built.md`). An empty problems list takes one line, and the palette's order "Most used in this model" is "Most used", which fits at 11 rem (#697).
- 2026-12-24: a block dragged from the palette shows where it will land, and joins the connection it is let go on (#715).
- 2026-12-24: the Data screen is a drop area for one data file (#715, `docs/decisions/2026-12-24-a-file-input-takes-the-drop.md`).
- 2026-12-24: rows whose order means something can be dragged by a handle, or moved with two buttons (#715, `docs/decisions/2026-12-24-rows-whose-order-matters.md`).
- 2026-12-25: a branch's text keeps clear of its routes' names, and its type line gives the rule in words (#753).
- 2026-12-25: a table wider or taller than its page scrolls in its own box, its header and first column in view (#796).
- 2026-12-25: "Notation styles" for stocks, flows, populations, states and transitions (#579); built with #585 and #586.
- 2026-12-25: "Limits of a control chart" in the chart theme (#951).
- 2026-12-26: the last run is shown on the canvas, and Results has a strip of the repeat runs (#269): "After a run" says what is built.
- 2026-12-26: the Model screen's larger drawing is designed (#1064, #1030): what lies over the drawing, larger blocks with their own results, the answer card and a readable opening view; each part is marked until it is built.
- 2026-12-26: on a drawn model the panes lie over the drawing, the block types are a strip, the side panel opens with what it shows, and the opening view stays readable (#1064, #1030).
- 2026-12-27: "Routes on a plane" in the chart theme (#627).
- 2026-12-27: a drawn model has all of it (#1064): the larger blocks hold their own results, and the answer card replaces the bar that named the run.
