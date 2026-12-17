# The PDF report's fonts and charts (#270)

M21, 2026-12-17. Issue #270 (M9-88): the PDF report uses the standard fonts and leaves the
charts out. Done when the PDF embeds its fonts and includes the results charts, with a test
that checks both.

## What the report is now

`ui/src/results/pdf.ts` is a small PDF writer of the interface's own (AKS-138,
`docs/DECISIONS.md`): text only, Helvetica and Helvetica-Bold with the WinAnsi encoding,
nothing embedded, A4, made in the page, offline. A character WinAnsi lacks is written "?".
`report.ts` builds the blocks; the Results screen draws its charts with ECharts' SVG renderer
(`ui/src/charts/Chart.tsx`), each with a data table beside it.

Two limits follow from the standard fonts:

- the PDF does not look like the interface, whose type is Atkinson Hyperlegible Next
  (`docs/design/design-system.md`, chosen for legibility);
- a reader without Helvetica substitutes another font, so the layout measured with
  Helvetica's widths can differ (PDF 32000-1 §9.6.2.2 allows the substitution).

## Options for the fonts

1. **Embed a TrueType font in the writer we have.** A Type0 font with a CIDFontType2
   descendant, `Identity-H` encoding, the font program as `FontFile2`, a `W` array of the
   widths used and a `ToUnicode` CMap so text can be searched and copied (PDF 32000-1 §9.7,
   §9.9, §9.10.3). Text is written as two-byte glyph ids. The font is Atkinson Hyperlegible
   Next, the interface's own, from `@fontsource/atkinson-hyperlegible-next` (OFL-1.1, which
   allows embedding; its Latin static files are TrueType outlines in WOFF 1.0, about 15 KB a
   weight). WOFF 1.0 is the SFNT with each table zlib-compressed (W3C WOFF 1.0 §5), so the
   browser's `DecompressionStream("deflate")` unwraps it; no font library is needed. The
   cost is a small reader of `head`, `hhea`, `hmtx`, `cmap` (formats 4 and 12) and `OS/2`.
2. **pdf-lib with @pdf-lib/fontkit** (MIT). Subsets fonts and reads WOFF, but replaces the
   writer, adds two dependencies of about 700 KB, and has had no release since 2021.
3. **jsPDF** (MIT). Embeds TTF but not WOFF, and brings its own layout; it is the library
   AKS-138 chose not to take.

**Chosen: 1.** It keeps the writer and its tests, adds only the font files, and the PDF
uses the interface's typeface. The whole Latin font is embedded, not a subset: at about
15 KB a weight, subsetting would save little and cost a glyph-table rewriter.

## Options for the charts

1. **The charts the screen shows, as images.** Each chart's SVG (ECharts' SVG renderer) is
   drawn onto a canvas at twice its size on white and taken as a JPEG
   (`canvas.toDataURL("image/jpeg")`), which a PDF holds as it is with `DCTDecode`
   (PDF 32000-1 §7.4.8). Each image is followed by its name as a caption, the chart's text
   alternative, and its numbers stay in the report's tables.
2. **The charts as PDF vector paths.** Sharp at any zoom, but needs an SVG-path-to-PDF
   translator for what ECharts draws (paths, text, clip paths): far more code.
3. **PNG images.** Need a PNG decoder or re-encoding with predictors and a soft mask for the
   alpha channel.

**Chosen: 1.** A chart that cannot be drawn (no canvas, as in the component tests) is left
out with its caption saying so, and the export still succeeds.

## Tested

- The fonts: a component test reads the exported PDF with `pdfjs-dist` and finds the text,
  which needs the `ToUnicode` map; the PDF's bytes hold two `FontFile2` streams and no
  `Type1` font.
- The charts: an end-to-end test exports the PDF of a finished run in Chromium and finds
  an image per chart the screen shows, through pdfjs's operator list.

## Sources

- ISO 32000-1:2008, *Document management: Portable document format*, §7.4.8 (DCTDecode),
  §9.6.2.2 (standard fonts), §9.7 (composite fonts), §9.9 (embedded font programs),
  §9.10.3 (ToUnicode CMaps).
- W3C, *WOFF File Format 1.0*, Recommendation, 13 December 2012, §4 and §5.
- Microsoft, *OpenType specification 1.9*, the `cmap`, `head`, `hhea`, `hmtx` and `OS/2`
  tables.
- SIL Open Font License 1.1, §2 (embedding permitted).
