# Spec 3 research: motion and transitions

## Question

The interface has one CSS transition, no keyframes, still charts, and dialogs and screens that swap at once. Which durations, curves and platform features would make it feel fluid on a low-tier laptop, in Chromium, Firefox and WebKitGTK, and what exactly should move, when, and by how much?

Already settled and not reopened: motion is Full, Reduced or Off, following the operating system (`design-system.md` "Motion"); most motion lasts 100 to 400 ms and exits are shorter than entrances; the first-run celebration, the 300 ms results card, the 150 ms block settle and the 200 ms connection draw (`spec-3-engaging-design.md`).

Marks used below: **[n]** is a source; **[T]** was measured for this note (see "Tested"); **[P]** is this note's proposal.

## Finding

### 1. What the published systems say

| System | Durations | Curves (`cubic-bezier`) or springs | Guidance that applies here |
| --- | --- | --- | --- |
| Material 3 [1] | Short 50, 100, 150, 200; medium 250 to 400; long 450 to 600; extra long 700 to 1000 ms | Standard `.2,0,0,1`; enter `0,0,0,1`; exit `.3,0,1,1`; emphasized enter `.05,.7,.1,1` | Small parts, part-screen surfaces and full screens each get their own speed |
| Material 3 springs [1] | Set by physics, not time | Damping 0.9 with stiffness 1400 (fast), 700 (default), 300 (slow); for colour and opacity damping 1 with 3800, 1600, 800 | "Effects" (colour, opacity) never overshoot |
| Material 3 Expressive springs [2] | As above | Damping 0.6 with 800 (fast); 0.8 with 380 (default) and 200 (slow) | The visibly springy set |
| Fluent 2 [3][4] | 50, 100, 150, 200, 250, 300, 400, 500 ms | Enter `0,0,0,1`; ease `.33,0,.67,1`; exit `1,0,1,1` | Between main destinations use a quick fade, not a slide of large areas |
| IBM Carbon [5] | 70, 110, 150, 240, 400, 700 ms | Productive: standard `.2,0,.38,.9`; enter `0,0,.38,.9`; exit `.2,0,1,.9` | "Do not use easing curves that suggest bounce". A panel that stays nearby leaves on the standard curve, not the exit curve |
| Apple [6] | None published for the web or macOS | None | Brief, precise feedback; avoid motion on frequent actions; let people cancel it; never the only signal |
| Freiberg, interface guidelines [7] | At most 200 ms for interactions | None | No motion on frequent, low-novelty actions; no transitions when the theme changes |
| Kowalski [8][9][10] | Under 300 ms; 180 ms menu feels better than 400 ms | `ease-out` family | Press to `scale(.97)`; never enter from `scale(0)`, start at 0.9 or more; never animate what the keyboard starts |

Material's and Fluent's enter curves are identical, and the systems agree on 100 to 150 ms for small parts and 200 to 300 ms for surfaces.

**Do we need springs?** Solving Material's springs to within 1% of rest gives 137, 193 and 296 ms for its standard set, with 0.15% overshoot [T]. That cannot be told from a good ease-out of 150, 200 or 300 ms. Only the expressive fast spring is visible (221 ms, 9.5% overshoot [T]). A calm working tool can use curves alone.

**Materials.** Apple keeps its glass effect for the control layer, sparingly, and out of content [11]. Blur behind a panel is paid for by the graphics processor, and design principle 3 rules out depending on it, so depth here comes from tint, shadow and the scrim.

### 2. What the platform does without a library

First versions with support, from MDN's compatibility data [12]. WebKitGTK is read from WebKit's own release tags [13]: 2.46, 2.48, 2.50, 2.52 and 2.54 carry WebKit 620, 622, 623, 625 and 626, the numbers Safari 18.2, 26.0, 26.2, 27.0 and 27.3 carry. Equating them is an inference, as is placing 2.44 (March 2024) beside Safari 17.4 by date; rows marked † were read from the tag's own switch.

| Feature | Chromium | Firefox | Safari | WebKitGTK |
| --- | --- | --- | --- | --- |
| `linear()` easing | 113 | 112 | 17.2 | 2.44 |
| `@starting-style` | 117 | 129 | 17.5 | 2.44† |
| `transition-behavior: allow-discrete` | 117 | 129, but not for `display` | 17.4; `display` from 18 | 2.46 |
| the same, on a `<dialog>`'s `display` | 117 | No | 18, **turned off again in 27** | Off in 2.52 (inferred) |
| `overlay` (keeps a closing dialog on top) | 117 | No | No | No |
| `interpolate-size` (animate to `auto` height) | 129 | No | Preview only | No |
| Same-document View Transitions | 111 | 144 | 18 | 2.46† |
| Scroll-driven animation | 115 | 159 | 26 | 2.48† |
| `<dialog>` | 37 | 98 | 15.4 | 2.44 |

Which WebKitGTK people have: Ubuntu 24.04 shipped 2.44.0 and now updates to 2.52.6; 26.04 also has 2.52.6 [14]; Debian 13 has 2.52.6 [15]. So a fully updated machine has every row but three; a never-updated 24.04 has no View Transitions and must still work.

**Consequence for dialogs.** Entering needs only `@starting-style`. Leaving cannot be done in CSS alone across our engines, whether or not we move to `<dialog>`. It needs a small helper that keeps the node until its animation ends.

**React's `<ViewTransition>`** is stable in React 19.3 [16], the version we use. It is a poor fit for our screen changes, for three reasons:

- React runs `useEffect` only after the animation finishes [17]. Our screens start loading data and charts there. With a 200 ms transition, a new screen's effect ran 215 to 255 ms after the click, against 1 ms without [T].
- While it runs, the browser's overlay covers the page: a hit test on a button in the new screen did not find the button [T].
- A second change waits for the first to end [17]. One asked for 60 ms into a transition appeared 188 ms later [T]. This breaks "let people cancel motion".

It stays a candidate for one later case: a shared element that travels between places, such as a project card growing into its canvas.

### 3. Libraries

Sizes were measured here: esbuild, minified, gzip, React excluded, only the parts named [T]. Licences are from npm.

| Library | Version, licence | Size | Verdict |
| --- | --- | --- | --- |
| Motion (was framer-motion) | 15.0.3, MIT | 59 KB (`motion`, `AnimatePresence`). Its own docs say about 33 KB for `motion` alone and 5 KB at start with lazy loading [18]. `motion/mini`: 3.3 KB | The one to choose if panes must be reordered with layout animation or thrown by gesture. Not needed now |
| React Spring | 10.1.2, MIT | 19 KB | Runs springs in JavaScript; no need for springs |
| AutoAnimate | 0.11.0, MIT | 4.4 KB | Lists only; adds motion to frequent edits, which we do not want |
| GSAP | 3.15.1, own "no charge" licence [19] | 28 KB | **Rule out.** It bans use in some visual builders and stays Webflow's property. A field-of-use ban reads as a further restriction the AGPL does not allow. The owner's lawyer has not confirmed this |

### 4. Smoothness and perceived speed

- A 60 Hz frame is 16.66 ms, of which about 10 ms is ours [20]. `transform` and `opacity` can skip layout and paint; most other properties cannot [21].
- CSS transitions reverse from where they are: one reversed at 41 px of 100 went straight back from 41 px [T]. Keyframes restart. So use transitions for anything that toggles.
- React Flow names animations, shadows and gradients as costly on many blocks [22].
- Limits of attention: 0.1 s feels instant, 1 s keeps the train of thought, 10 s needs a percentage and a way to stop [23]. Spinners suit 2 to 10 s and progress bars more than 10 s; under 1 s show nothing [24]. Vercel delays a spinner by 150 to 300 ms and then keeps it 300 to 500 ms so it never flickers [25].
- Optimistic change: draw the result at once where success is likely, and undo it with a message on failure [7][25].

**What makes motion feel cheap or slow:** the same fade on everything; `ease-in` on something arriving; bounce on text; growing from nothing; staggered lists people see every day; content that waits for an animation; numbers that count up (they show false values on the way); a spinner that flashes; `transition: all`, which animates theme changes and focus rings.

## Sources

Read on 2026-12-23.

1. Material Components for Android, "Motion" (Google's published token values; m3.material.io did not render for our reader): https://github.com/material-components/material-components-android/blob/master/docs/theming/Motion.md
2. AndroidX, `ExpressiveMotionTokens.kt`: https://github.com/androidx/androidx/tree/androidx-main/compose/material3/material3/src/commonMain/kotlin/androidx/compose/material3/tokens
3. Fluent UI tokens, `durations.ts` and `curves.ts`: https://github.com/microsoft/fluentui/tree/master/packages/tokens/src/global
4. Fluent 2, "Motion": https://fluent2.microsoft.design/motion
5. Carbon, "Motion": https://carbondesignsystem.com/elements/motion/overview/ (read from the site's source repository)
6. Apple, Human Interface Guidelines, "Motion": https://developer.apple.com/design/human-interface-guidelines/motion
7. Freiberg, R., "Web Interface Guidelines": https://github.com/raunofreiberg/interfaces
8. Kowalski, E., "Great animations": https://emilkowal.ski/ui/great-animations
9. Kowalski, E., "7 practical animation tips": https://emilkowal.ski/ui/7-practical-animation-tips
10. Kowalski, E., "You don't need animations": https://emilkowal.ski/ui/you-dont-need-animations
11. Apple, Human Interface Guidelines, "Materials": https://developer.apple.com/design/human-interface-guidelines/materials
12. MDN browser-compat-data (the data behind MDN's and part of Can I use's tables), including the note citing WebKit bug 311648: https://github.com/mdn/browser-compat-data
13. WebKit tags `webkitgtk-2.44.0` to `webkitgtk-2.54.0`, `UnifiedWebPreferences.yaml` and `Version.xcconfig`: https://github.com/WebKit/WebKit
14. Launchpad, published `webkit2gtk` versions: https://launchpad.net/ubuntu/+source/webkit2gtk
15. Debian sources, `webkit2gtk`: https://sources.debian.org/src/webkit2gtk/
16. React 19.3: https://react.dev/blog/2026/09/09/react-19-3
17. React, `<ViewTransition>`: https://react.dev/reference/react/ViewTransition
18. Motion, "Reduce bundle size": https://motion.dev/docs/react-reduce-bundle-size
19. GSAP standard licence: https://gsap.com/standard-license
20. web.dev, "Rendering performance": https://web.dev/articles/rendering-performance
21. web.dev, "Animations guide": https://web.dev/articles/animations-guide
22. React Flow, "Performance": https://reactflow.dev/learn/advanced-use/performance
23. NN/g, "Response times: the 3 important limits": https://www.nngroup.com/articles/response-times-3-important-limits/
24. NN/g, "Skeleton screens": https://www.nngroup.com/articles/skeleton-screens/
25. Vercel, "Web Interface Guidelines": https://vercel.com/design/guidelines
26. ECharts 6.1.0, `globalDefault.ts`: https://github.com/apache/echarts/blob/6.1.0/src/model/globalDefault.ts

## Decision

**Later the same day:** the owner accepted the design, and `docs/decisions/2026-12-23-interface-feel.md` says what was taken. The text below is the proposal as researched. `design-system.md` and `tokens.json` now hold the tokens and win where they differ: a state changes tint by colour, not by `filter`.

### Tokens

| Token | Value | Use | Basis |
| --- | --- | --- | --- |
| `--duration-press` | 100 ms | Press, hover, tick | [1][3] |
| `--duration-fast` | 150 ms | Small parts, block settle, every exit | [1][3][5]; today's `--duration` |
| `--duration-base` | 200 ms | Dialog, panel, screen, notice, connection, chart update | [1][3]; the ceiling in [7] |
| `--duration-slow` | 300 ms | Results card and first chart draw only | [1][3]; settled earlier |
| `--ease-enter` | `cubic-bezier(0, 0, 0, 1)` | Anything arriving or answering a press | [1][3] |
| `--ease-move` | `cubic-bezier(0.2, 0, 0, 1)` | Anything that stays on screen, or a panel that will return | [1], use from [5] |
| `--ease-exit` | `cubic-bezier(0.3, 0, 1, 1)` | Anything leaving for good | [1] |
| `--shift` | 8 px | Travel of an arriving panel or notice | [P] |
| `--scale-in` | 0.96 | Start size of a dialog or block | [P], within the "0.9 or more" of [9] |
| `--scale-press` | 0.97 | Pressed button | [9] |

Under Reduced and Off, and under the system's reduce-motion preference, every duration is `0ms`, `--shift` is `0px` and both scales are `1`, set in the one place that sets `--duration` today. No spring token: section 1 shows why.

### Choreography

"Instant" means the end state appears at once. **Reduced and Off are instant in every row**; the last column says what still tells the user. Item flow is the only motion Reduced keeps.

| Moment | What moves | Properties | Duration, easing | Still there in Reduced and Off |
| --- | --- | --- | --- | --- |
| Screen change | New screen's content fades in; old one goes at once; rail and top bar stay still | `opacity` | base, enter | Title, rail marker |
| Dialog opens | Scrim fades; card fades and grows from `--scale-in`. Focus moves at once | `opacity`, `scale` | base, enter | Dialog, focus |
| Dialog closes | Card and scrim fade; page usable and focus back at once | `opacity` | fast, exit | Focus return |
| Side panel, new selection | Panel frame still; its content fades from 0.6, never from blank. No motion when selection moves by keyboard | `opacity` | press, enter | New heading |
| Side sheet or collapsible panel | Sheet slides over from its edge. A panel in the layout takes its new size in one step, then its content fades | `translate`, `opacity` | base in, fast out; move | Button's expanded state |
| Pane resized by dragging | Follows the pointer with no transition | None | None | Same |
| Problems list | Content fades and rises by `--shift` when the list is opened by hand; new rows appear at once; the count badge does not pulse | `opacity`, `translate` | fast, enter | Count, icon |
| Palette drag | Palette item dims to 0.5 while dragged; ghost follows the pointer | `opacity` | press, enter | Dimmed item |
| Block dropped | Block settles from `--scale-in` where it was dropped. Not on paste, undo, load or keyboard add | `scale`, `opacity` | fast, enter | Selection ring |
| Connection drawn | The new line draws from output to input. Only one the user just made | `stroke-dashoffset` | base, move | Line, arrowhead |
| Run in progress | Run button's own bar advances between reports | `scaleX` | base, `linear` | Percentage or message |
| Run finished, Results opens | Result card fades and rises; headline number is final from the first frame; the existing first-run celebration follows | `opacity`, `translate` | slow, enter | Card, "Run finished" text |
| Chart, first draw | Bars grow from the axis, lines reveal left to right, once per visit | ECharts `animationDuration` | slow, `cubicOut` | Chart, data table |
| Chart, new data | Marks move to new values; instant on theme change, resize or typing | ECharts `animationDurationUpdate` | base, `cubicOut` | Same |
| Button press | Button shrinks to `--scale-press`; hover changes tint | `scale`, `filter` | press, enter | Tint, focus ring |
| Notice | Fades and drops by `--shift`; leaves by fading; the rest closes up in one step | `opacity`, `translate` | base in, fast out | Text, icon, live region |
| Canvas view, moved by its buttons, a chosen problem or a lesson's step (added 2026-12-24, #712) | The view glides; not from the keyboard, the wheel or a drag | React Flow's own `duration` | base | The new place and zoom |
| Table row expands | Chevron turns; row takes its height in one step; content fades | `rotate`, `opacity` | fast, move | Chevron, expanded state |

`stroke-dashoffset` and `filter` repaint. They are allowed here because one small element changes briefly. ECharts draws in JavaScript and is likewise an exception, limited to charts with fewer marks than its own 2,000 cut-off [26]. Its defaults of 1,000 ms and 500 ms [26] are too slow; pass ours. The custom-drawn charts (histogram, intervals) stay still until tried.

### How to build it

- **No library.** CSS transitions with `@starting-style`, one helper of about 40 lines [P], and ECharts' own animation. Look again at Motion (MIT) only if a movable-pane design needs animated reordering.
- **Screens:** a plain fade on the new screen, not `<ViewTransition>`.
- **The helper** (`usePresence`) keeps a closing element until `Promise.allSettled(element.getAnimations().map((a) => a.finished))`, with a 500 ms limit [P]. Do not wait for `transitionend`: a 0 ms transition never fires it. While leaving, the element is `inert`, takes no pointer events and no longer makes the page inert.
- **Charts** read the durations through one function that returns 0 for Reduced and Off, since CSS variables do not reach ECharts.
- **Waiting:** nothing for 300 ms, then a spinner in place, kept at least 400 ms [P, inside the ranges of 25]; a progress bar and Cancel for runs. No skeletons: the service is on the same machine.

### Rules a coder can check

1. No raw milliseconds, `cubic-bezier` or `ease` in CSS outside `global.css`; never `transition: all`. (Can be a test over the CSS files.)
2. Only `opacity`, `translate`, `scale`, `rotate` move, plus the exceptions named above. Never `width`, `height`, `top`, `margin` or `box-shadow`. (Same test.)
3. Nothing waits for motion: focus, data loading and the next click work from the first frame.
4. Toggles use transitions, not keyframes, so they reverse midway.
5. An action started from the keyboard, undo, redo, paste, load and theme change do not animate.
6. One moment, one mover, at most two properties; no stagger; nothing loops except item flow, which has "Pause flow".
7. No standing `will-change`, and no `backdrop-filter`.
8. With Off, `document.getAnimations()` is empty after every action. (End-to-end test.)
9. Other end-to-end and axe runs use Reduced: a half-faded text would fail contrast.
10. A new animation says which row of the table it is, or adds one.

**Order of work.** First dialogs and the side panel (seen most), then a finished run arriving at Results with its charts (the peak), then block drop and connection (the feel of building).

**Conflict to settle.** `design-system.md` says "Nothing moves while the user is editing", yet the owner-reviewed proposals include the block settle and connection draw. Proposed wording: "Nothing moves by itself while the user is editing; an answer to the user's own action may, for up to 200 ms."

## Tested

On 2026-12-23, with small throwaway pages outside the repository, in headless Chromium 159 with React 19.3.1 and ECharts 6.1.0:

- `<ViewTransition>` at 200 ms: effect delay (five runs: 255, 229, 221, 215, 224 ms), the covered button, and the queued second change. The same swap with `@starting-style` ran its effect in 1 ms, and its button could be hit mid-fade.
- A CSS transition reversed midway; a `linear()` spring played with its overshoot.
- ECharts bar and line charts animate on first draw and on update, including with the "replace everything" call `ui/src/charts/Chart.tsx` uses.
- Library sizes, and the spring times (calculated from the damped-spring formula).

**Not tested:** anything in WebKitGTK, Safari or Firefox; the support table is from published data and source, not a running browser. No frame rate was measured on a low-tier laptop, or with a large model on the canvas. Native drag images in the Tauri shell, custom-drawn chart animation and `usePresence` were not tried. Nothing was built in `ui/`, and no user has judged whether the result feels better. Apple publishes no timings, and no post by Linear's team giving timings was found, so neither is cited for a number.
