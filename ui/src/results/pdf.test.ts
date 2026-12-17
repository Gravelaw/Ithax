/**
 * The PDF writer, read back by an independent reader (Mozilla's pdf.js, a development
 * dependency): every page holds every footer item, the text wraps inside the page, the
 * interface's typeface is embedded with a map back to the text (issue 270), and a
 * character the font lacks is written as "?".
 */
import { beforeAll, describe, expect, it } from "vitest";
import { readPdf } from "../test/readPdf";
import { reportFonts } from "../test/reportFonts";
import type { ReportFonts } from "./font";
import { type Block, makePdf, PAGE_WIDTH, textWidth, wrap } from "./pdf";

let fonts: ReportFonts;
beforeAll(async () => {
  fonts = await reportFonts();
});

/** The number of times `word` occurs in the file's bytes, read as Latin-1. */
function occurrences(bytes: Uint8Array, word: string): number {
  return new TextDecoder("latin1").decode(bytes).split(word).length - 1;
}

const FOOTER = [
  "Model: Coffee shop",
  "Run: 20261108T101502-K3QX7A",
  "Fidelity: Standard: 30 replications of 200 h, 95% confidence",
  "Replications: 30 · Confidence: 95%",
  "Engine: simpy 4.1.2",
  "Simulation results are estimates and carry no warranty.",
];

describe("the PDF writer", () => {
  it("puts every footer item on every page of a long report", async () => {
    const blocks: Block[] = Array.from({ length: 150 }, (_, index) => ({
      text: `Line ${index}: till.wait.mean is 4.46 min, likely range ± 0.163 min (a long line that has to wrap because it does not fit on one line of an A4 page at eleven points)`,
      size: 11,
    }));
    const pages = await readPdf(makePdf(blocks, FOOTER, "Results", fonts));
    expect(pages.length).toBeGreaterThan(2);
    pages.forEach((page, index) => {
      for (const item of FOOTER) expect(page.text).toContain(item);
      expect(page.text).toContain(`Page ${index + 1} of ${pages.length}`);
      for (const item of page.items)
        expect(item.x + item.width).toBeLessThanOrEqual(PAGE_WIDTH - 50);
    });
    expect(pages.map((page) => page.text).join(" ")).toContain("Line 149:");
  });

  it("embeds both weights of the typeface, and maps the glyphs back to the text", async () => {
    const bytes = makePdf(
      [
        { text: "A (b) \\ c ± 2 – é € − 漢", size: 11, bold: true },
        { text: "Wait at the till: 4.46 min", size: 11 },
      ],
      ["F"],
      "Résumé (1)",
      fonts,
    );
    // Two font programs, no standard font: nothing is left to the reader's own fonts.
    expect(occurrences(bytes, "/FontFile2")).toBe(2);
    expect(occurrences(bytes, "/Type1")).toBe(0);
    expect(occurrences(bytes, "/BaseFont /AtkinsonHyperlegibleNext-Bold")).toBe(2);
    const [page] = await readPdf(bytes);
    // The text is read back through the ToUnicode map; the font has no glyph for 漢.
    expect(page?.text).toContain("A (b) \\ c ± 2 – é € − ?");
    expect(page?.text).toContain("Wait at the till: 4.46 min");
  });

  it("draws a picture above its caption, as an image held as JPEG", async () => {
    // Not decoded here: the writer holds the bytes as they are, and the end-to-end test
    // draws a real chart's JPEG through pdf.js.
    const jpeg = new Uint8Array([0xff, 0xd8, 0xff, 0xd9]);
    const bytes = makePdf(
      [{ text: "Busy share by component", size: 11, picture: { jpeg, width: 1200, height: 600 } }],
      ["F"],
      "T",
      fonts,
    );
    expect(occurrences(bytes, "/Subtype /Image /Width 1200 /Height 600")).toBe(1);
    expect(occurrences(bytes, "/Filter /DCTDecode /Length 4")).toBe(1);
    // Drawn at the text's width, keeping its shape: 483.28 by 241.64 points.
    expect(occurrences(bytes, "q 483.28 0 0 241.64 56")).toBe(1);
    expect(occurrences(bytes, "/XObject << /Im1")).toBe(1);
    const [page] = await readPdf(bytes);
    expect(page?.text).toContain("Busy share by component");
  });

  it("wraps at spaces, cuts a word too long for a line, and keeps empty lines", () => {
    const { regular, bold } = fonts;
    expect(wrap("a b", 11, 1000, regular)).toEqual(["a b"]);
    const long = "x".repeat(200);
    const cut = wrap(long, 11, 100, regular);
    expect(cut.join("")).toBe(long);
    for (const line of cut) expect(textWidth(line, 11, regular)).toBeLessThanOrEqual(100);
    expect(wrap("one\n\ntwo", 11, 100, regular)).toEqual(["one", "", "two"]);
    expect(textWidth("m", 10, bold)).toBeGreaterThan(textWidth("m", 10, regular));
    // A character with no glyph is measured as the "?" it is written as.
    expect(textWidth("漢", 10, regular)).toBe(textWidth("?", 10, regular));
  });
});
