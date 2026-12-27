# Performance of the canvas in each drawing (#587, #582)

Measured 2026-12-25, M23a, on a 4-core cloud container (15.71 GiB of memory, Python 3.13.18,
Chromium 159, 1,280 × 800). **Status: measured; the low tier is the owner's to confirm.**

## Question

Spec 3: "Selecting a node on a 200-component canvas paints within 100 ms in each notation that
draws a graph". M9 measured the process canvas alone, at 30 to 36 ms (`perf-M9.md`). Since then
that canvas moved onto the shared one (#582), and two drawings were added.

## Finding

Every drawing is under 100 ms. The slowest selection is the first one of a page, as at M9.

| Model of 200 components | Items drawn | Largest of 12, three runs | Median, three runs |
|---|---|---|---|
| Process: a source, 198 servers, a sink | 140 | 59.8, 74.9, 50.1 ms | 25.7, 31.2, 25.3 ms |
| Stocks and flows: 67 stocks in a line, 67 flows, 66 auxiliaries reading two stocks each | 24 | 25.4, 30.9, 28.4 ms | 19.3, 18.4, 20.3 ms |
| Agents: 10 populations of 6 states, 190 transitions | 175 | 48.2, 54.2, 42.4 ms | 23.4, 22.8, 21.7 ms |

- **The process canvas is slower than at M9**, at 50 to 75 ms for its first selection against 30 to
  36, and 25 to 31 ms at the median against 20 to 22. The side panel it opens has gained fields
  since, and the machine and Chromium differ, so the cause is not known. The margin is still 25 ms.
- **The stock-and-flow figure is of a small part of the model.** Its own layout puts 67 stocks in
  one row, wider than the smallest zoom shows, so 24 items were in view. The figure says nothing
  of 200 items on one screen; #817 asks for a layout that wraps.
- **Since 2026-12-27 the check fits the model first**, with the button (#1077): a large model now
  opens on the few items whose text can be read (#1064). All 200 process blocks are drawn, 43 of the
  stocks' items and 175 of the agents'. The largest of 12 was 45.5, 57.0 and 61.1 ms in three runs for
  the process, at most 32.8 ms for the stocks and at most 52.6 ms for the agents.
- **Items inside another are drawn by what is in view** (the design's open question): the agents
  drawing's states and transitions stand inside their populations, and those out of view are not
  mounted.

## Sources

- `docs/design/canvas-redesign.md`, "Measured per notation", names the three models.
- `perf-M9.md` for the measure: `pointerdown` to the first frame painted with the item selected and
  named in the side panel.

## Decision

The figures are baselines, not gates, until targets are set (#206). No target changes.

## Tested

`taskset -c 0-3 pytest -m perf tests/perf/test_interface.py`, after `npm run build` in `ui/`: 3
passed, three times (21 to 24 s each). The models are in `ui/perf/models.ts`.
