/**
 * A small PDF writer for the Results export (spec 3 "Screens" 6: the PDF carries the footer on
 * every page). It writes text in the interface's own font, tables and pictures, all in the file:
 * the fonts are embedded (issue 270), nothing is fetched from outside the app, and the pages are
 * made here, offline. A character the font does not have is written as `PLAIN` says, else as "?".
 *
 * `docs/design/accessibility.md` "Text size": 11 pt body text, 10 pt for tables and the footer.
 */
import { type Faces, joined, type PdfFont, through } from "./pdfFont";

/** A paragraph of the report: its text, size in points and weight. */
export interface Paragraph {
  text: string;
  size: number;
  bold?: boolean;
  /** Space above, in points. */
  before?: number;
  /** Kept on the page of what follows, as a heading is. */
  keep?: boolean;
  /** Begins a page. */
  page?: boolean;
  /** The most lines it takes; a longer text is cut, and ends in "…". */
  most?: number;
}

/** A table, as wide as the page allows; its head is on every page it runs on to, and a row taller
 * than a page goes on over the next. */
export interface Table {
  rows: readonly (readonly string[])[];
  head?: readonly string[];
  /** Drawn in a box, as a panel of names and values is; else ruled. */
  boxed?: boolean;
  before?: number;
}

/** A picture: its pixels, three bytes each from the top left, and its width in points. */
export interface Picture {
  pixels: Uint8Array;
  columns: number;
  lines: number;
  width: number;
  before?: number;
  /** Drawn smaller, down to half its size, where it then fits on the page. */
  canShrink?: boolean;
  /** Kept on the page of the note that follows. */
  keep?: boolean;
}

export type Block = Paragraph | Table | Picture;

/** A4 in points. */
export const PAGE_WIDTH = 595.28;
export const PAGE_HEIGHT = 841.89;
export const MARGIN = 56;
/** The width of the text, and the widest a picture may be. */
export const TEXT_WIDTH = PAGE_WIDTH - 2 * MARGIN;
const FOOTER_SIZE = 10;
const TABLE_SIZE = 10;
const LINE = 1.35;
/** Between a cell's text and the next column, and above and below it. */
const GUTTER = 12;
const CELL = 3;
/** The least part of a tall row that is put on a page: three lines. */
const LEAST_PART = 3 * TABLE_SIZE * LINE + 2 * CELL;
/** Left for the headings over a table, so that its first row fits on their page. */
const HEADINGS = 80;

/** What stands for a character that the font may lack. */
const PLAIN: Readonly<Record<string, string>> = {
  "→": "->",
  "≤": "<=",
  "≥": ">=",
  "≈": "~",
  "−": "-",
  "×": "x",
  µ: "u",
  μ: "u",
  "\t": " ",
  "\u2011": "-",
  "\u202f": " ",
  "≠": "!=",
  "∞": "infinity",
};

/** A glyph of one of a face's files. */
interface Glyph {
  font: PdfFont;
  glyph: number;
  code: number;
}

function find(character: string, face: readonly PdfFont[]): Glyph | null {
  const code = character.codePointAt(0) ?? 0;
  for (const font of face) {
    const glyph = font.glyphOf(code);
    if (glyph !== undefined) return { font, glyph, code };
  }
  return null;
}

/** The glyphs that write `text`. */
export function glyphsOf(text: string, face: readonly PdfFont[]): Glyph[] {
  // A letter and its accent as one character, which the font has.
  return [...text.normalize("NFC")].flatMap((character) => {
    const own = find(character, face);
    if (own !== null) return [own];
    return [...(PLAIN[character] ?? "?")].flatMap((plain) => find(plain, face) ?? []);
  });
}

/** The width of `text` in points at `size`. */
export function textWidth(text: string, size: number, face: readonly PdfFont[]): number {
  const total = glyphsOf(text, face).reduce((sum, { font, glyph }) => sum + font.widthOf(glyph), 0);
  return (total * size) / 1000;
}

/** `text` broken at spaces into lines no wider than `width`; a longer word is cut. */
export function wrap(
  text: string,
  size: number,
  width: number,
  face: readonly PdfFont[],
): string[] {
  // A column just as wide as its text is not to be missed by a rounding.
  const most = width + 0.01;
  // Each character is measured once, so that a long text without spaces costs no more than another.
  const known = new Map<string, number>();
  const widthOf = (character: string) => {
    const found = known.get(character) ?? textWidth(character, size, face);
    known.set(character, found);
    return found;
  };
  const lines: string[] = [];
  for (const paragraph of text.normalize("NFC").split(/\r\n|\r|\n/)) {
    let line = "";
    let used = 0;
    for (const word of paragraph.split(" ")) {
      const characters = [...word];
      const whole = characters.reduce((sum, character) => sum + widthOf(character), 0);
      const before = line === "" ? 0 : used + widthOf(" ");
      if (before + whole <= most) {
        line = line === "" ? word : `${line} ${word}`;
        used = before + whole;
        continue;
      }
      if (line !== "") lines.push(line);
      [line, used] = ["", 0];
      for (const character of characters) {
        if (line !== "" && used + widthOf(character) > most) {
          lines.push(line);
          [line, used] = ["", 0];
        }
        line += character;
        used += widthOf(character);
      }
    }
    lines.push(line);
  }
  return lines;
}

/** `lines` cut to `most`, the last then ending in "…". */
function atMost(lines: string[], most: number): string[] {
  if (lines.length <= most) return lines;
  return [...lines.slice(0, most - 1), `${(lines[most - 1] ?? "").slice(0, -2)}…`];
}

/** How wide each column is: as wide as its text when all fit, else a share of what is left over
 * once each has its longest word. */
export function columnWidths(
  rows: readonly (readonly string[])[],
  width: number,
  measure: (text: string) => number,
): number[] {
  const columns = Math.max(0, ...rows.map((row) => row.length));
  const widest = (at: number, of: (text: string) => number) =>
    Math.max(0, ...rows.map((row) => of(row[at] ?? "")));
  const places = Array.from({ length: columns }, (_, at) => at);
  const whole = places.map((at) => widest(at, measure) + GUTTER);
  const spare = width - whole.reduce((sum, each) => sum + each, 0);
  if (spare >= 0) return whole;
  const word = (text: string) =>
    text.split(/\s/).reduce((most, each) => Math.max(most, measure(each)), 0);
  const least = places.map((at) => Math.min(widest(at, word) + GUTTER, width / columns));
  const left = width - least.reduce((sum, each) => sum + each, 0);
  const wants = places.map((at) => (whole[at] ?? 0) - (least[at] ?? 0));
  const all = wants.reduce((sum, each) => sum + each, 0);
  return places.map((at) => (least[at] ?? 0) + (left * (wants[at] ?? 0)) / all);
}

/** One thing drawn on a page, from its bottom left. */
type Drawn =
  | { kind: "text"; text: string; size: number; bold: boolean; x: number; y: number }
  | { kind: "rule"; y: number }
  | { kind: "box"; y: number; height: number }
  | { kind: "picture"; picture: Picture; y: number; width: number; height: number };

/** Lays blocks out on pages, from the top down. */
class Layout {
  readonly pages: Drawn[][] = [[]];
  private y = PAGE_HEIGHT - MARGIN;

  constructor(
    private readonly faces: Faces,
    private readonly bottom: number,
  ) {}

  private get page(): Drawn[] {
    return this.pages.at(-1) ?? [];
  }

  private turn(): void {
    this.pages.push([]);
    this.y = PAGE_HEIGHT - MARGIN;
  }

  /** Whether `height` is left on the page. */
  private has(height: number): boolean {
    return this.y - height >= this.bottom;
  }

  /** How much of the block at `at` must follow a heading. */
  private start(blocks: readonly Block[], at: number): number {
    const block = blocks[at];
    if (block === undefined) return 0;
    const before = block.before ?? 0;
    if ("pixels" in block) {
      const { height } = this.sized(block);
      return before + height * (block.canShrink ? 0.5 : 1) + this.note(blocks, at);
    }
    if ("rows" in block) return before + this.shaped(block).start;
    return before + block.size * LINE;
  }

  /** The height of the note of the picture at `at`, which stays with it. */
  private note(blocks: readonly Block[], at: number): number {
    const [picture, note] = [blocks[at], blocks[at + 1]];
    if (picture === undefined || !("pixels" in picture) || !picture.keep) return 0;
    if (note === undefined || !("text" in note)) return 0;
    return (note.before ?? 0) + this.lines(note).length * note.size * LINE;
  }

  place(blocks: readonly Block[]): void {
    blocks.forEach((block, at) => {
      if ("pixels" in block) this.picture(block, this.note(blocks, at));
      else if ("rows" in block) this.table(block);
      else this.paragraph(block, block.keep ? this.start(blocks, at + 1) : 0);
    });
  }

  private lines({ text, size, bold = false, most }: Paragraph): string[] {
    const lines = wrap(text, size, TEXT_WIDTH, bold ? this.faces.bold : this.faces.regular);
    return most === undefined ? lines : atMost(lines, most);
  }

  private paragraph(block: Paragraph, after: number): void {
    const bold = block.bold ?? false;
    const height = block.size * LINE;
    const lines = this.lines(block);
    if (block.page && this.page.length > 0) this.turn();
    this.y -= block.before ?? 0;
    if (after > 0 && !this.has(height * lines.length + after)) this.turn();
    for (const text of lines) {
      if (!this.has(height)) this.turn();
      this.y -= height;
      const y = this.y + (height - block.size);
      this.page.push({ kind: "text", text, size: block.size, bold, x: MARGIN, y });
    }
  }

  private sized({ columns, lines, width }: Picture): { width: number; height: number } {
    // One taller than a page would never be placed.
    const most = PAGE_HEIGHT - MARGIN - this.bottom - 40;
    const height = (width * lines) / columns;
    const part = Math.min(1, most / height);
    return { width: width * part, height: height * part };
  }

  /** Draws `picture`, with `after` left under it. */
  private picture(picture: Picture, after: number): void {
    let { width, height } = this.sized(picture);
    this.y -= picture.before ?? 0;
    const part = (this.y - this.bottom - after) / height;
    if (picture.canShrink && part < 1 && part >= 0.5)
      [width, height] = [width * part, height * part];
    else if (!this.has(height + after)) this.turn();
    this.y -= height;
    this.page.push({ kind: "picture", picture, y: this.y, width, height });
  }

  /** The cells of a table in lines, and how much of it is not to be parted. */
  private shaped({ rows, head, boxed = false }: Table) {
    const inset = boxed ? GUTTER : 0;
    const width = TEXT_WIDTH - inset;
    // Measured in bold, the wider, so that the head and the names of a box fit too.
    const measure = (text: string) => textWidth(text, TABLE_SIZE, this.faces.bold);
    const widths = columnWidths(head === undefined ? rows : [head, ...rows], width, measure);
    const isBold = (part: "head" | "row", column: number) =>
      part === "head" || (boxed && column === 0);
    const cells = (part: "head" | "row", row: readonly string[]) =>
      row.map((text, column) =>
        wrap(
          text,
          TABLE_SIZE,
          Math.max(TABLE_SIZE, (widths[column] ?? 0) - GUTTER),
          isBold(part, column) ? this.faces.bold : this.faces.regular,
        ),
      );
    const heightOf = (lines: readonly string[][]) =>
      Math.max(1, ...lines.map(({ length }) => length)) * TABLE_SIZE * LINE + 2 * CELL;
    // A head always leaves most of the page to its rows.
    const top = head === undefined ? null : cells("head", head).map((lines) => atMost(lines, 6));
    const header = top === null ? 0 : heightOf(top);
    /** The tallest row that is kept whole: a page holds it under the head and its headings. */
    const most = PAGE_HEIGHT - MARGIN - this.bottom - header - HEADINGS;
    const first = rows[0] === undefined ? 0 : heightOf(cells("row", rows[0]));
    const start = header + (first > most ? LEAST_PART : first);
    return { inset, widths, isBold, cells, heightOf, top, most, start };
  }

  private table(block: Table): void {
    const { rows, boxed = false, before = 0 } = block;
    const { inset, widths, isBold, cells, heightOf, top, most, start } = this.shaped(block);
    this.y -= before;
    const draw = (part: "head" | "row", lines: readonly string[][]) => {
      const height = heightOf(lines);
      this.y -= height;
      if (boxed) this.page.push({ kind: "box", y: this.y, height });
      else this.page.push({ kind: "rule", y: this.y });
      let x = MARGIN + inset;
      lines.forEach((column, at) => {
        column.forEach((text, line) => {
          const y = this.y + height - CELL - (line + 1) * TABLE_SIZE * LINE + 3;
          const bold = isBold(part, at);
          this.page.push({ kind: "text", text, size: TABLE_SIZE, bold, x, y });
        });
        x += widths[at] ?? 0;
      });
    };
    if (top !== null) {
      if (!this.has(start)) this.turn();
      draw("head", top);
    }
    const next = () => {
      this.turn();
      if (top !== null) draw("head", top);
    };
    for (const row of rows) {
      let lines = cells("row", row);
      if (heightOf(lines) <= most) {
        if (!this.has(heightOf(lines)) && this.page.length > 0) next();
      } else {
        if (!this.has(LEAST_PART)) next();
        while (!this.has(heightOf(lines))) {
          // bound: each part takes three lines or more
          const fit = Math.floor((this.y - this.bottom - 2 * CELL) / (TABLE_SIZE * LINE));
          draw(
            "row",
            lines.map((column) => column.slice(0, fit)),
          );
          lines = lines.map((column) => column.slice(fit));
          next();
        }
      }
      draw("row", lines);
    }
  }
}

const ENCODER = new TextEncoder();

/** The numbered objects of a PDF file (ISO 32000-1, 7.3.10 and 7.5). */
class Objects {
  private readonly bodies: Uint8Array[] = [];

  /** A place for an object that `set` gives later. */
  reserve(): number {
    this.bodies.push(new Uint8Array());
    return this.bodies.length;
  }

  set(id: number, body: string): void {
    this.bodies[id - 1] = ENCODER.encode(body);
  }

  add(body: string): number {
    const id = this.reserve();
    this.set(id, body);
    return id;
  }

  /** A stream, packed with the browser's own deflate, which is what `FlateDecode` reads. */
  async stream(bytes: Uint8Array, entries = ""): Promise<number> {
    const id = this.reserve();
    const packed = await through(bytes, new CompressionStream("deflate"));
    const head = `<< /Length ${packed.length} /Filter /FlateDecode ${entries}>>\nstream\n`;
    this.bodies[id - 1] = joined([ENCODER.encode(head), packed, ENCODER.encode("\nendstream")]);
    return id;
  }

  file(root: number, info: number): Uint8Array {
    // The second line's bytes above 127 say that the file is binary.
    const parts: Uint8Array[] = [
      ENCODER.encode("%PDF-1.4\n%"),
      Uint8Array.of(226, 227, 207, 211, 10),
    ];
    let length = parts.reduce((sum, part) => sum + part.length, 0);
    const push = (part: Uint8Array) => {
      parts.push(part);
      length += part.length;
    };
    const offsets = this.bodies.map((body, index) => {
      const offset = length;
      push(ENCODER.encode(`${index + 1} 0 obj\n`));
      push(body);
      push(ENCODER.encode("\nendobj\n"));
      return offset;
    });
    const start = length;
    const rows = offsets.map((offset) => `${String(offset).padStart(10, "0")} 00000 n \n`);
    push(
      ENCODER.encode(
        `xref\n0 ${offsets.length + 1}\n0000000000 65535 f \n${rows.join("")}` +
          `trailer\n<< /Size ${offsets.length + 1} /Root ${root} 0 R /Info ${info} 0 R >>\n` +
          `startxref\n${start}\n%%EOF\n`,
      ),
    );
    return joined(parts);
  }
}

const hex = (value: number) => value.toString(16).padStart(4, "0");

/** A text of the file's information: UTF-16 with its mark, in hexadecimal. */
function infoText(text: string): string {
  const units = Array.from({ length: text.length }, (_, at) => hex(text.charCodeAt(at)));
  return `<feff${units.join("")}>`;
}

/** The fonts used, each by its name on the pages, with the characters it writes. */
class UsedFonts {
  private readonly used = new Map<PdfFont, { name: string; codes: Map<number, number> }>();

  /** The operators that write `text` from `x`, `y`. */
  write({ text, size, bold, x, y }: Extract<Drawn, { kind: "text" }>, faces: Faces): string {
    const runs: { font: PdfFont; codes: string }[] = [];
    for (const { font, glyph, code } of glyphsOf(text, bold ? faces.bold : faces.regular)) {
      this.entry(font).codes.set(glyph, code);
      const last = runs.at(-1);
      if (last?.font === font) last.codes += hex(glyph);
      else runs.push({ font, codes: hex(glyph) });
    }
    const shown = runs.map(
      ({ font, codes }) => `/${this.entry(font).name} ${size} Tf <${codes}> Tj`,
    );
    return `BT ${x.toFixed(2)} ${y.toFixed(2)} Td ${shown.join(" ")} ET`;
  }

  private entry(font: PdfFont) {
    const found = this.used.get(font) ?? {
      name: `F${this.used.size + 1}`,
      codes: new Map<number, number>(),
    };
    this.used.set(font, found);
    return found;
  }

  /** The font resources of the pages, with each font's file. */
  async embed(objects: Objects): Promise<string> {
    const entries: string[] = [];
    for (const [font, { name, codes }] of this.used) {
      entries.push(`/${name} ${await embedded(objects, font, codes)} 0 R`);
    }
    return `<< ${entries.join(" ")} >>`;
  }
}

/** `font` in the file, its glyphs by number (ISO 32000-1, 9.7 "Composite fonts"), with the
 * character of each so that text can be searched, copied and read aloud. */
async function embedded(
  objects: Objects,
  font: PdfFont,
  codes: ReadonlyMap<number, number>,
): Promise<number> {
  const file = await objects.stream(font.file, `/Length1 ${font.file.length} `);
  const round = (value: number) => Math.round(value);
  const descriptor = objects.add(
    `<< /Type /FontDescriptor /FontName /${font.name} /Flags 4 /ItalicAngle 0 /StemV 80 ` +
      `/FontBBox [${font.box.map(round).join(" ")}] /Ascent ${round(font.ascent)} ` +
      `/Descent ${round(font.descent)} /CapHeight ${round(font.ascent)} /FontFile2 ${file} 0 R >>`,
  );
  const glyphs = [...codes].sort(([a], [b]) => a - b);
  const widths = glyphs.map(([glyph]) => `${glyph} [${font.widthOf(glyph).toFixed(1)}]`);
  const descendant = objects.add(
    `<< /Type /Font /Subtype /CIDFontType2 /BaseFont /${font.name} /CIDToGIDMap /Identity ` +
      `/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> ` +
      `/FontDescriptor ${descriptor} 0 R /W [${widths.join(" ")}] >>`,
  );
  const unicode = await objects.stream(ENCODER.encode(characterMap(glyphs)));
  return objects.add(
    `<< /Type /Font /Subtype /Type0 /BaseFont /${font.name} /Encoding /Identity-H ` +
      `/DescendantFonts [${descendant} 0 R] /ToUnicode ${unicode} 0 R >>`,
  );
}

/** The character of each glyph (ISO 32000-1, 9.10.3 "ToUnicode CMaps"); a part holds 100. */
function characterMap(glyphs: readonly (readonly [number, number])[]): string {
  const parts: string[] = [];
  for (let at = 0; at < glyphs.length; at += 100) {
    const part = glyphs
      .slice(at, at + 100)
      .map(([glyph, code]) => `<${hex(glyph)}> <${hex(code)}>`);
    parts.push(`${part.length} beginbfchar\n${part.join("\n")}\nendbfchar`);
  }
  return [
    "/CIDInit /ProcSet findresource begin 12 dict begin begincmap",
    "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
    "/CMapName /Adobe-Identity-UCS def /CMapType 2 def",
    "1 begincodespacerange <0000> <ffff> endcodespacerange",
    ...parts,
    "endcmap CMapName currentdict /CMap defineresource pop end end",
  ].join("\n");
}

/**
 * A PDF of `blocks`, with `footer` (one item per entry, wrapped) at the bottom of every page and
 * `title` in its information.
 */
export async function makePdf(
  blocks: readonly Block[],
  footer: readonly string[],
  title: string,
  faces: Faces,
): Promise<Uint8Array> {
  const footerLines = footer.flatMap((item) => {
    // A model's name may be of any length, and the page is for the report.
    return atMost(wrap(item, FOOTER_SIZE, TEXT_WIDTH, faces.regular), 2);
  });
  const footerHeight = footerLines.length * FOOTER_SIZE * LINE;
  const layout = new Layout(faces, MARGIN + footerHeight + 12);
  layout.place(blocks);

  const objects = new Objects();
  const [catalog, tree, resources] = [objects.reserve(), objects.reserve(), objects.reserve()];
  const fonts = new UsedFonts();
  const pictures: string[] = [];
  const kids: number[] = [];
  for (const [index, drawn] of layout.pages.entries()) {
    const ops: string[] = [];
    const right = (PAGE_WIDTH - MARGIN).toFixed(2);
    const rule = (y: number) =>
      `0.75 G 0.5 w ${MARGIN} ${y.toFixed(2)} m ${right} ${y.toFixed(2)} l S`;
    // Boxes first, so that no box covers a word of the row above.
    for (const item of drawn) {
      if (item.kind !== "box") continue;
      ops.push(
        `0.95 g ${MARGIN} ${item.y.toFixed(2)} ${TEXT_WIDTH} ${item.height.toFixed(2)} re f`,
      );
    }
    ops.push("0 g");
    for (const item of drawn) {
      if (item.kind === "text") ops.push(fonts.write(item, faces));
      if (item.kind === "rule") ops.push(rule(item.y));
      if (item.kind === "picture") {
        const name = `P${pictures.length + 1}`;
        pictures.push(`/${name} ${await picture(objects, item.picture)} 0 R`);
        ops.push(
          `q ${item.width.toFixed(2)} 0 0 ${item.height.toFixed(2)} ${MARGIN} ${item.y.toFixed(2)} cm /${name} Do Q`,
        );
      }
    }
    ops.push(rule(MARGIN + footerHeight + 6));
    const line = { kind: "text", size: FOOTER_SIZE, bold: false } as const;
    footerLines.forEach((text, at) => {
      const y = MARGIN + footerHeight - FOOTER_SIZE - at * FOOTER_SIZE * LINE;
      ops.push(fonts.write({ ...line, text, x: MARGIN, y }, faces));
    });
    const count = `Page ${index + 1} of ${layout.pages.length}`;
    const x = PAGE_WIDTH - MARGIN - textWidth(count, FOOTER_SIZE, faces.regular);
    ops.push(fonts.write({ ...line, text: count, x, y: MARGIN - 24 }, faces));
    const contents = await objects.stream(ENCODER.encode(ops.join("\n")));
    kids.push(
      objects.add(
        `<< /Type /Page /Parent ${tree} 0 R /MediaBox [0 0 ${PAGE_WIDTH} ${PAGE_HEIGHT}] ` +
          `/Resources ${resources} 0 R /Contents ${contents} 0 R >>`,
      ),
    );
  }
  const used = await fonts.embed(objects);
  objects.set(resources, `<< /Font ${used} /XObject << ${pictures.join(" ")} >> >>`);
  objects.set(catalog, `<< /Type /Catalog /Pages ${tree} 0 R /Lang (en) >>`);
  objects.set(
    tree,
    `<< /Type /Pages /Kids [${kids.map((kid) => `${kid} 0 R`).join(" ")}] /Count ${kids.length} >>`,
  );
  return objects.file(catalog, objects.add(`<< /Title ${infoText(title)} /Producer (Ithax) >>`));
}

function picture(objects: Objects, { pixels, columns, lines }: Picture): Promise<number> {
  return objects.stream(
    pixels,
    `/Type /XObject /Subtype /Image /Width ${columns} /Height ${lines} ` +
      "/ColorSpace /DeviceRGB /BitsPerComponent 8 ",
  );
}
