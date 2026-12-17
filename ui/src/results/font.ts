/**
 * The PDF report's typeface (issue 270; research note `docs/research/m21-pdf-report.md`):
 * Atkinson Hyperlegible Next, the interface's own, read from its static Latin WOFF files
 * (`@fontsource/atkinson-hyperlegible-next`, OFL-1.1, which allows embedding).
 *
 * A WOFF 1.0 file is a TrueType font with each table compressed by zlib (W3C WOFF 1.0 §5);
 * `unwoff` gives the font back, and `readFont` reads what the PDF writer needs from it:
 * the glyph of each character (`cmap`, formats 4 and 12), the advance widths (`hmtx`) and
 * the metrics of its font descriptor (`head`, `hhea`, `OS/2`). Nothing here draws a glyph.
 */

import regularUrl from "@fontsource/atkinson-hyperlegible-next/files/atkinson-hyperlegible-next-latin-400-normal.woff?url";
import boldUrl from "@fontsource/atkinson-hyperlegible-next/files/atkinson-hyperlegible-next-latin-700-normal.woff?url";

/** A font as the PDF writer uses it. */
export interface Font {
  /** The PostScript name, as `BaseFont`. */
  name: string;
  /** The whole TrueType font, embedded as `FontFile2`. */
  program: Uint8Array;
  /** The glyph id of a code point; 0 (`.notdef`) when the font has none. */
  glyph: (code: number) => number;
  /** A glyph's advance width, in thousandths of the font size. */
  advance: (glyph: number) => number;
  /** In thousandths of the font size, as a font descriptor gives them. */
  ascent: number;
  descent: number;
  capHeight: number;
  box: readonly [number, number, number, number];
}

export interface ReportFonts {
  regular: Font;
  bold: Font;
}

/** The bytes of a URL; the browser's `fetch`, or a test's reader. */
export type Fetch = (url: string) => Promise<Uint8Array>;

async function fetchBytes(url: string): Promise<Uint8Array> {
  const answer = await fetch(url);
  if (!answer.ok) throw new Error(`The report's font could not be read (${answer.status}).`);
  return new Uint8Array(await answer.arrayBuffer());
}

/** The report's two weights, read once their files are fetched. */
export async function loadReportFonts(read: Fetch = fetchBytes): Promise<ReportFonts> {
  const [regular, bold] = await Promise.all([read(regularUrl), read(boldUrl)]);
  return {
    regular: readFont(await unwoff(regular), "AtkinsonHyperlegibleNext-Regular"),
    bold: readFont(await unwoff(bold), "AtkinsonHyperlegibleNext-Bold"),
  };
}

async function inflate(bytes: Uint8Array): Promise<Uint8Array> {
  const source = new ReadableStream<BufferSource>({
    start(controller) {
      controller.enqueue(new Uint8Array(bytes));
      controller.close();
    },
  });
  const reader = source.pipeThrough(new DecompressionStream("deflate")).getReader();
  const chunks: Uint8Array[] = [];
  // bound: the inflated table, a chunk at a time, until the stream says it is done.
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
  }
  const out = new Uint8Array(chunks.reduce((sum, chunk) => sum + chunk.length, 0));
  let at = 0;
  for (const chunk of chunks) {
    out.set(chunk, at);
    at += chunk.length;
  }
  return out;
}

/** The TrueType font a WOFF 1.0 file holds: its tables inflated, in the same order. */
export async function unwoff(woff: Uint8Array): Promise<Uint8Array> {
  const view = new DataView(woff.buffer, woff.byteOffset, woff.byteLength);
  if (view.getUint32(0) !== 0x774f4646) throw new Error("The report's font is not a WOFF file.");
  const count = view.getUint16(12);
  const tables: { tag: number; checksum: number; data: Uint8Array }[] = [];
  for (let index = 0; index < count; index += 1) {
    const at = 44 + 20 * index;
    const offset = view.getUint32(at + 4);
    const stored = woff.subarray(offset, offset + view.getUint32(at + 8));
    const length = view.getUint32(at + 12);
    const data = stored.length < length ? await inflate(stored) : stored;
    tables.push({ tag: view.getUint32(at), checksum: view.getUint32(at + 16), data });
  }
  const padded = (length: number) => (length + 3) & ~3;
  const size = 12 + 16 * count + tables.reduce((sum, table) => sum + padded(table.data.length), 0);
  const font = new Uint8Array(size);
  const out = new DataView(font.buffer);
  out.setUint32(0, view.getUint32(4));
  out.setUint16(4, count);
  const power = 2 ** Math.floor(Math.log2(count));
  out.setUint16(6, power * 16);
  out.setUint16(8, Math.log2(power));
  out.setUint16(10, count * 16 - power * 16);
  let offset = 12 + 16 * count;
  tables.forEach((table, index) => {
    const at = 12 + 16 * index;
    out.setUint32(at, table.tag);
    out.setUint32(at + 4, table.checksum);
    out.setUint32(at + 8, offset);
    out.setUint32(at + 12, table.data.length);
    font.set(table.data, offset);
    offset += padded(table.data.length);
  });
  return font;
}

/** The tables of a TrueType font, by tag, as views over its bytes. */
function tablesOf(font: Uint8Array): Map<string, DataView> {
  const view = new DataView(font.buffer, font.byteOffset, font.byteLength);
  const found = new Map<string, DataView>();
  for (let index = 0; index < view.getUint16(4); index += 1) {
    const at = 12 + 16 * index;
    const tag = String.fromCharCode(...font.subarray(at, at + 4));
    const offset = view.getUint32(at + 8);
    found.set(tag, new DataView(font.buffer, font.byteOffset + offset, view.getUint32(at + 12)));
  }
  return found;
}

function table(tables: Map<string, DataView>, tag: string): DataView {
  const found = tables.get(tag);
  if (found === undefined) throw new Error(`The report's font has no '${tag}' table.`);
  return found;
}

/** The code point to glyph map of a `cmap` subtable of format 4 or 12. */
function characterMap(cmap: DataView): Map<number, number> {
  const glyphs = new Map<number, number>();
  const subtables = cmap.getUint16(2);
  let format4: number | null = null;
  let format12: number | null = null;
  for (let index = 0; index < subtables; index += 1) {
    const offset = cmap.getUint32(4 + 8 * index + 4);
    const format = cmap.getUint16(offset);
    if (format === 12) format12 = offset;
    if (format === 4) format4 = offset;
  }
  if (format12 !== null) {
    const groups = cmap.getUint32(format12 + 12);
    for (let group = 0; group < groups; group += 1) {
      const at = format12 + 16 + 12 * group;
      const [start, end, first] = [
        cmap.getUint32(at),
        cmap.getUint32(at + 4),
        cmap.getUint32(at + 8),
      ];
      for (let code = start; code <= end; code += 1) glyphs.set(code, first + code - start);
    }
    return glyphs;
  }
  if (format4 === null) throw new Error("The report's font has no Unicode character map.");
  const segments = cmap.getUint16(format4 + 6) / 2;
  const ends = format4 + 14;
  const starts = ends + 2 * segments + 2;
  const deltas = starts + 2 * segments;
  const ranges = deltas + 2 * segments;
  for (let segment = 0; segment < segments; segment += 1) {
    const end = cmap.getUint16(ends + 2 * segment);
    const start = cmap.getUint16(starts + 2 * segment);
    const delta = cmap.getInt16(deltas + 2 * segment);
    const range = cmap.getUint16(ranges + 2 * segment);
    for (let code = start; code <= end && code !== 0xffff; code += 1) {
      const glyph =
        range === 0
          ? (code + delta) & 0xffff
          : cmap.getUint16(ranges + 2 * segment + range + 2 * (code - start));
      if (glyph !== 0) glyphs.set(code, range === 0 ? glyph : (glyph + delta) & 0xffff);
    }
  }
  return glyphs;
}

/** What the PDF writer needs of a TrueType font (see `Font`). */
export function readFont(program: Uint8Array, name: string): Font {
  const tables = tablesOf(program);
  const head = table(tables, "head");
  const hhea = table(tables, "hhea");
  const hmtx = table(tables, "hmtx");
  const os2 = tables.get("OS/2");
  const em = head.getUint16(18);
  const scale = (value: number) => Math.round((value * 1000) / em);
  const metrics = hhea.getUint16(34);
  const glyphs = characterMap(table(tables, "cmap"));
  const advance = (glyph: number) => scale(hmtx.getUint16(4 * Math.min(glyph, metrics - 1)));
  const ascent = scale(hhea.getInt16(4));
  return {
    name,
    program,
    glyph: (code) => glyphs.get(code) ?? 0,
    advance,
    ascent,
    descent: scale(hhea.getInt16(6)),
    capHeight: os2 !== undefined && os2.getUint16(0) >= 2 ? scale(os2.getInt16(88)) : ascent,
    box: [
      scale(head.getInt16(36)),
      scale(head.getInt16(38)),
      scale(head.getInt16(40)),
      scale(head.getInt16(42)),
    ],
  };
}
