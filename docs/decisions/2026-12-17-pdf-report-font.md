# The PDF report embeds Atkinson Hyperlegible Next

## Status

Accepted, 2026-12-17, M21 (#270). Follows `docs/research/m21-pdf-report.md`.

## Context

The PDF report (`ui/src/results/pdf.ts`, AKS-138 in `docs/DECISIONS.md`) set its text in the
standard Helvetica fonts with the WinAnsi encoding, embedding nothing. #270 asks that the
PDF embed its fonts. The interface's typeface is Atkinson Hyperlegible Next
(`docs/research/spec-3-icons-and-type.md`), installed as a variable WOFF2 font, which a PDF
cannot hold as it is.

## Decision

- The writer embeds the static Latin regular (400) and bold (700) weights of Atkinson
  Hyperlegible Next, each as a Type0 font with a CIDFontType2 descendant, `Identity-H`, the
  TrueType program as `FontFile2` and a `ToUnicode` map. The whole Latin font is embedded,
  about 15 KB a weight, not a subset.
- The files come from `@fontsource/atkinson-hyperlegible-next`, unwrapped from WOFF 1.0 in
  the page with the browser's `DecompressionStream`; no font library is added.
- The page fetches the two files from its own bundle when a PDF is exported; if they cannot
  be read, the export says so and saves nothing, rather than falling back to Helvetica.

| Package | Version | Licence | Read from |
| --- | --- | --- | --- |
| @fontsource/atkinson-hyperlegible-next | 5.3.0 | OFL-1.1 | `license` in its `package.json` and its `LICENSE` |

5.3.0 is the version of `@fontsource-variable/atkinson-hyperlegible-next` the interface
already uses (released 2026-07-19). The SIL Open Font License 1.1 permits embedding the font
in documents (§2); the build's third-party notices list the package with its licence.

## Consequences

- Spec 3 "Screens" (Results) says the PDF's typeface, with a dated line.
- The writer's tests read the PDF back with pdf.js through the `ToUnicode` map and count
  the two `FontFile2` streams.
- The charts in the PDF (#270's second part) follow in their own change.

## Dependencies added

`@fontsource/atkinson-hyperlegible-next` 5.3.0 (OFL-1.1), in `ui/package.json`.
