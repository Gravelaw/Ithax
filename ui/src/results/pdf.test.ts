/**
 * The PDF writer, read back by an independent reader (Mozilla's pdf.js, a development
 * dependency): every page holds every footer item, the text wraps inside the page, the fonts and
 * pictures are in the file (issue 270), and a character the font lacks is written plainly.
 */
import { beforeAll, describe, expect, it, vi } from "vitest";
import { fetchFont } from "../test/faces";
import { readPdf } from "../test/readPdf";
import {
  type Block,
  columnWidths,
  makePdf,
  PAGE_WIDTH,
  type Picture,
  TEXT_WIDTH,
  textWidth,
  wrap,
} from "./pdf";
import { type Faces, readWoff } from "./pdfFont";
import { reportFaces } from "./reportFonts";

const FOOTER = [
  "Model: Coffee shop",
  "Run: 20261108T101502-K3QX7A",
  "Fidelity: Standard: 30 replications of 200 h, 95% confidence",
  "Replications: 30 · Confidence: 95%",
  "Engine: simpy 4.1.2",
  "Simulation results are estimates and carry no warranty.",
];

let faces: Faces;
beforeAll(async () => {
  vi.stubGlobal("fetch", fetchFont);
  faces = await reportFaces();
  vi.unstubAllGlobals();
});

const pdf = async (blocks: readonly Block[], footer = FOOTER) =>
  readPdf(await makePdf(blocks, footer, "Results", faces));

/** A picture `lines` high for its 100 pixels of width, on the whole width of the text. */
const picture = (lines: number, more: Partial<Picture> = {}): Picture => ({
  ...{ pixels: new Uint8Array(300 * lines).fill(200), columns: 100, lines },
  ...{ width: TEXT_WIDTH, ...more },
});

describe("the PDF writer", () => {
  it("puts every footer item on every page of a long report", async () => {
    const blocks: Block[] = Array.from({ length: 150 }, (_, index) => ({
      text: `Line ${index}: till.wait.mean is 4.46 min, likely range ± 0.163 min (a long line that has to wrap because it does not fit on one line of an A4 page at eleven points)`,
      size: 11,
    }));
    const pages = await pdf(blocks);
    expect(pages.length).toBeGreaterThan(2);
    pages.forEach((page, index) => {
      for (const item of FOOTER) expect(page.text).toContain(item);
      expect(page.text).toContain(`Page ${index + 1} of ${pages.length}`);
      for (const item of page.items)
        expect(item.x + item.width).toBeLessThanOrEqual(PAGE_WIDTH - 50);
    });
    expect(pages.map((page) => page.text).join(" ")).toContain("Line 149:");
  });

  it("embeds the fonts it writes with, and no other", async () => {
    const [plain] = await pdf([{ text: "Plain", size: 11 }]);
    expect(plain?.fonts).toEqual([{ name: "AtkinsonHyperlegibleNext-Regular", isEmbedded: true }]);
    const [mixed] = await pdf([{ text: "Łódź", size: 11, bold: true }]);
    // The reader gives the letters of each font as a text of its own.
    expect(mixed?.text.replaceAll(" ", "")).toContain("Łódź");
    expect(mixed?.fonts.map(({ name }) => name).sort()).toEqual([
      "AtkinsonHyperlegibleNext-Bold",
      "AtkinsonHyperlegibleNext-BoldExt",
      "AtkinsonHyperlegibleNext-Regular",
    ]);
    expect(mixed?.fonts.every(({ isEmbedded }) => isEmbedded)).toBe(true);
  });

  it("writes what the font has, and stands in for what it lacks", async () => {
    const [page] = await pdf([{ text: "A (b) \\ c ± 2 – é € − a → b ≤ 漢 😀", size: 11 }]);
    expect(page?.text).toContain("A (b) \\ c ± 2 – é € − a -> b <= ? ?");
  });

  it("wraps at spaces, cuts a word too long for a line, and keeps empty lines", () => {
    const { regular, bold } = faces;
    expect(wrap("a b", 11, 1000, regular)).toEqual(["a b"]);
    const long = "x".repeat(200);
    const cut = wrap(long, 11, 100, regular);
    expect(cut.join("")).toBe(long);
    for (const line of cut) expect(textWidth(line, 11, regular)).toBeLessThanOrEqual(100);
    expect(wrap("one\n\ntwo", 11, 100, regular)).toEqual(["one", "", "two"]);
    expect(wrap("漢漢", 11, 1, regular)).toEqual(["漢", "漢"]);
    expect(textWidth("a", 10, bold)).toBeGreaterThan(textWidth("a", 10, regular));
  });

  it("shares a table's width by what its columns hold", () => {
    const measure = (text: string) => text.length;
    expect(columnWidths([["ab", "abcd"], ["a"]], 100, measure)).toEqual([14, 16]);
    const [name = 0, text = 0] = columnWidths([["ab", "word ".repeat(40)]], 60, measure);
    expect(name).toBe(14);
    expect(name + text).toBeCloseTo(60);
    const words = columnWidths([["x".repeat(90), "y".repeat(90)]], 60, measure);
    expect(words.reduce((sum, width) => sum + width)).toBeCloseTo(60);
  });

  it("repeats a table's head on each page, and holds it in the page", async () => {
    const rows = Array.from({ length: 90 }, (_, at) => [`row ${at}`, "a value ".repeat(15), "end"]);
    const pages = await pdf([{ head: ["Name", "What it is", "Last"], rows }]);
    expect(pages.length).toBeGreaterThan(2);
    for (const { text, items } of pages) {
      expect(text).toContain("Name What it is Last");
      for (const { x, width } of items) expect(x + width).toBeLessThanOrEqual(PAGE_WIDTH - 50);
    }
    expect(pages.at(-1)?.text).toContain("row 89");
  });

  it("goes on with a row taller than a page over the next (review)", async () => {
    const told = Array.from({ length: 1500 }, (_, at) => `word${at}`).join(" ");
    const rows = [
      ["before", "short"],
      ["tall", told],
      ["after", "short"],
    ];
    const pages = await pdf([
      { text: "Up to here\n".repeat(20), size: 11 },
      { head: ["Name", "Text"], rows },
    ]);
    expect(pages.length).toBeGreaterThan(2);
    const all = pages.map(({ text }) => text).join(" ");
    for (const at of [0, 700, 1499]) expect(all).toContain(`word${at} `);
    for (const { text, items } of pages) {
      expect(text).toContain("Name Text");
      // Nothing is under the footer's first line but the footer.
      const top = Math.max(...items.filter(({ str }) => FOOTER.includes(str)).map(({ y }) => y));
      const under = items.filter(({ str, y }) => /^word|after/.test(str) && y <= top);
      expect(under).toEqual([]);
    }
  });

  it.each([true, false])(
    "tells each word of tall rows once, boxed or not: %s (review)",
    async (boxed) => {
      const told = (name: string, count: number) =>
        Array.from({ length: count }, (_, at) => `${name}${at}`).join(" ");
      const rows = [
        ["one", told("a", 900)],
        ["two", told("b", 1300)],
        ["three", "short"],
      ];
      const head = boxed ? undefined : ["Name", "Text"];
      const heading: Block = { text: "Under this", size: 12, keep: true };
      const table = { rows, boxed, ...(head && { head }) };
      const pages = await pdf([{ text: "Up to here\n".repeat(38), size: 11 }, heading, table]);
      const words = pages.flatMap(({ text }) => text.split(" "));
      const seen = words.filter((word) => /^[ab]\d+$/.test(word));
      expect(seen).toEqual(`${told("a", 900)} ${told("b", 1300)}`.split(" "));
      // The heading is on the page where its table begins.
      expect(pages.find(({ text }) => text.includes("Under this"))?.text).toContain(" a0 ");
    },
  );

  it("ends with a model name longer than a page, which the footer cuts (review)", async () => {
    const pages = await pdf(
      [{ text: "Body", size: 11 }],
      [`Model: ${"name ".repeat(2000)}`, "Run: r1"],
    );
    expect(pages).toHaveLength(1);
    expect(pages[0]?.text).toContain("…");
    expect(pages[0]?.text).toContain("Run: r1");
    const title: Block = { text: "name ".repeat(2000), size: 18, bold: true, most: 3 };
    expect(await pdf([title, { text: "Answer", size: 14 }])).toHaveLength(1);
    const under = await pdf([{ head: ["head ".repeat(2000)], rows: [["row"], ["last"]] }]);
    expect(under).toHaveLength(1);
    expect(under[0]?.text).toContain("last");
  });

  it("wraps a long text without spaces at once (review)", () => {
    const long = "漢".repeat(20_000);
    const start = performance.now();
    const lines = wrap(long, 11, 480, faces.regular);
    expect(performance.now() - start).toBeLessThan(2000);
    expect(lines.join("")).toBe(long);
  });

  it("reads the line ends of Windows and accents of their own (review)", () => {
    expect(wrap("one\r\ntwo", 11, 100, faces.regular)).toEqual(["one", "two"]);
    expect(wrap("Cafe\u0301", 11, 100, faces.regular)).toEqual(["Café"]);
  });

  it("holds a picture, smaller where that keeps it on the page", async () => {
    const filled: Block = { text: "\n".repeat(25), size: 11 };
    const [one, other] = await pdf([filled, picture(70, { canShrink: true }), picture(70)]);
    const [first] = one?.pictures ?? [];
    expect(first?.width).toBeLessThan(TEXT_WIDTH);
    expect((first?.height ?? 0) / (first?.width ?? 1)).toBeCloseTo(0.7);
    expect(other?.pictures[0]?.width).toBeCloseTo(TEXT_WIDTH);
    // One taller than a page is made to fit it.
    const [tall] = await pdf([picture(400)]);
    expect(tall?.pictures[0]?.height).toBeLessThan(700);
  });

  it("leaves room for the note of a picture (review)", async () => {
    const note: Block = { text: "Dot: the average. ".repeat(8), size: 10, before: 2 };
    const chart = picture(60, { canShrink: true, keep: true });
    const heading: Block = { text: "Chart", size: 12, keep: true };
    for (let lines = 0; lines < 45; lines += 1) {
      const pages = await pdf([{ text: "\n".repeat(lines), size: 11 }, heading, chart, note]);
      const page = pages.find(({ pictures }) => pictures.length > 0);
      expect(page?.text).toContain("Chart");
      expect(page?.text.match(/Dot:/g)).toHaveLength(8);
    }
  });

  it("keeps a heading with a first row nearly as tall as a page (review)", async () => {
    const heading: Block = { text: "Under this", size: 14, bold: true, before: 12, keep: true };
    for (let words = 700; words <= 900; words += 20) {
      const rows = [["one", Array.from({ length: words }, (_, at) => `a${at}`).join(" ")]];
      const pages = await pdf([{ text: "\n".repeat(38), size: 11 }, heading, { rows }]);
      expect(pages.find(({ text }) => text.includes("Under this"))?.text).toContain(" a0 ");
      expect(pages.map(({ text }) => text).join(" ")).toContain(`a${words - 1}`);
    }
  });

  it("keeps a heading with what it is of, and begins a page where asked", async () => {
    const heading: Block = { text: "Heading", size: 14, bold: true, keep: true };
    const pages = await pdf([
      { text: "\n".repeat(30), size: 11 },
      heading,
      picture(60),
      { text: "Apart", size: 11, page: true },
    ]);
    expect(pages).toHaveLength(3);
    expect(pages[0]?.text).not.toContain("Heading");
    expect(pages[1]?.text).toContain("Heading");
    expect(pages[2]?.text).toContain("Apart");
  });

  it("refuses a file that is no WOFF", async () => {
    await expect(readWoff(new Uint8Array(64), "This")).rejects.toThrow("This is not a WOFF file");
  });
});
