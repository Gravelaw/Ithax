# The PDF report holds its fonts, its charts and the run's inputs

## Status

Accepted, 2026-12-26 (M21a, #270). A reading (guide rule 5).

## Context

The PDF named two standard fonts without holding them, left out every chart and said nothing of the
inputs. A reader who has only the file could not tell what an option such as `two_ovens` changed.
The expert council (JRN-11, SIM-14) asked for a first page that answers, and for the inputs with
where they come from.

## Decision

1. The writer stays our own and small. It now embeds TrueType fonts, and draws tables and pictures.
   A PDF library was not taken: the browser packs and unpacks the data (`CompressionStream`), so
   what is left is page layout, which a library would not do for us.
2. The font is the interface's body font in two fixed weights. The variable file that the interface
   uses cannot be used, since a PDF reader draws only its default weight, and its WOFF2 packing has
   no decoder in every browser. The fixed files are WOFF, whose tables are plain zlib data. They
   are read only when a report is made.
3. Charts are pictures at about 230 dots to the inch, drawn by ECharts on a canvas from the same
   options as on the screen, always in the light theme on white. Drawing them as lines in the PDF
   would need a translation of each kind of chart.
4. The inputs are those of the run, not of the project, whose model may have changed since. The
   service gives them with `GET /v1/runs/{rid}/model`.
5. "Where it comes from" is the input's `description` in the model, the one place a model has for
   it. An input without one says "not given", so that the gap can be seen.

6. The report waits for the repeat runs, so that it does not depend on when the button is pressed.
   A run whose numbers hang on its simulation step (W212) has no numbers and no chart on the first
   page; they are in full after it.

## Consequences

The chart code loaded with the first chart grows by about 13 KB, for the canvas renderer. A text in
a script that the font lacks, such as Greek or Chinese, reads as "?" as it did before.

Not built: a picture of the model itself, and a measured value beside the model's, which needs a
place in the model format.

## Dependencies added

`@fontsource/atkinson-hyperlegible-next` 5.3.1 (OFL-1.1, the licence and the font of
`@fontsource-variable/atkinson-hyperlegible-next`, which the interface has already).
