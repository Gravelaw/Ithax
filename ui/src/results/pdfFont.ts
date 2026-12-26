/**
 * A font for the PDF writer (`pdf.ts`): a WOFF file's TrueType tables, unpacked with the
 * browser's own inflate, and the glyph and width of each character it has (OpenType 1.9 "cmap"
 * format 4, "hmtx"). WOFF 1.0 holds each table as zlib data, so no decoder is needed.
 */

export interface PdfFont {
  /** The font as a TrueType file, with the tables a PDF reader draws with. */
  file: Uint8Array;
  name: string;
  /** In thousandths of the font size, as `widthOf`. */
  ascent: number;
  descent: number;
  box: [number, number, number, number];
  /** The glyph of a character; `undefined` where the font has none. */
  glyphOf: (code: number) => number | undefined;
  widthOf: (glyph: number) => number;
}

/** The regular and bold faces, each the files that share its characters, asked in turn. */
export interface Faces {
  regular: readonly PdfFont[];
  bold: readonly PdfFont[];
}

/** What a PDF reader needs of an embedded TrueType font whose glyphs are named by number
 * (ISO 32000-1, 9.9 "Embedded font programs"). */
const DRAWN = ["cvt ", "fpgm", "glyf", "head", "hhea", "hmtx", "loca", "maxp", "prep"];

/** `bytes` through a stream of the browser's, such as a `CompressionStream`. */
export async function through(
  bytes: Uint8Array,
  stream: CompressionStream | DecompressionStream,
): Promise<Uint8Array<ArrayBuffer>> {
  const writer = stream.writable.getWriter();
  // Not awaited: the write ends only as the output is read; a fault reaches the reader too.
  void writer.write(bytes as BufferSource).catch(() => undefined);
  void writer.close().catch(() => undefined);
  const parts: Uint8Array[] = [];
  const reader = stream.readable.getReader();
  for (let part = await reader.read(); !part.done; part = await reader.read()) {
    parts.push(part.value);
  }
  return joined(parts);
}

export function joined(parts: readonly Uint8Array[]): Uint8Array<ArrayBuffer> {
  const whole = new Uint8Array(parts.reduce((sum, { length }) => sum + length, 0));
  let at = 0;
  for (const part of parts) {
    whole.set(part, at);
    at += part.length;
  }
  return whole;
}

const viewOf = (bytes: Uint8Array) =>
  new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);

/** The font in the bytes of a WOFF file. */
export async function readWoff(bytes: Uint8Array, name: string): Promise<PdfFont> {
  const view = viewOf(bytes);
  if (view.getUint32(0) !== 0x774f4646) throw new Error(`${name} is not a WOFF file`);
  const tables = new Map<string, Uint8Array>();
  for (let at = 44; at < 44 + 20 * view.getUint16(12); at += 20) {
    const tag = String.fromCharCode(...bytes.subarray(at, at + 4));
    const start = view.getUint32(at + 4);
    const packed = bytes.subarray(start, start + view.getUint32(at + 8));
    const isPacked = packed.length < view.getUint32(at + 12);
    tables.set(tag, isPacked ? await through(packed, new DecompressionStream("deflate")) : packed);
  }
  const table = (tag: string) => {
    const found = tables.get(tag);
    if (found === undefined) throw new Error(`${name} has no ${tag} table`);
    return viewOf(found);
  };
  const [head, hhea, hmtx] = [table("head"), table("hhea"), table("hmtx")];
  const scale = 1000 / head.getUint16(18);
  const long = hhea.getUint16(34);
  const glyphs = glyphsOf(table("cmap"));
  return {
    file: trueType(new Map([...tables].filter(([tag]) => DRAWN.includes(tag)))),
    name,
    ascent: hhea.getInt16(4) * scale,
    descent: hhea.getInt16(6) * scale,
    box: [36, 38, 40, 42].map((at) => head.getInt16(at) * scale) as PdfFont["box"],
    glyphOf: (code) => glyphs.get(code),
    // The glyphs after the last width given are as wide as it.
    widthOf: (glyph) => hmtx.getUint16(4 * Math.min(glyph, long - 1)) * scale,
  };
}

/** The glyph of each character, from the table's Unicode part in format 4. */
function glyphsOf(cmap: DataView): Map<number, number> {
  const glyphs = new Map<number, number>();
  for (let record = 4; record < 4 + 8 * cmap.getUint16(2); record += 8) {
    const at = cmap.getUint32(record + 4);
    if (cmap.getUint16(at) !== 4) continue;
    const span = cmap.getUint16(at + 6);
    for (let part = 0; part < span; part += 2) {
      const last = cmap.getUint16(at + 14 + part);
      const first = cmap.getUint16(at + 16 + span + part);
      const delta = cmap.getUint16(at + 16 + 2 * span + part);
      const place = at + 16 + 3 * span + part;
      const offset = cmap.getUint16(place);
      for (let code = first; code <= last && code < 0xffff; code += 1) {
        const listed = offset === 0 ? code : cmap.getUint16(place + offset + 2 * (code - first));
        const glyph = offset !== 0 && listed === 0 ? 0 : (listed + delta) & 0xffff;
        if (glyph !== 0) glyphs.set(code, glyph);
      }
    }
    return glyphs;
  }
  return glyphs;
}

/** A TrueType file of `tables` (OpenType 1.9 "Organization of an OpenType font"). */
function trueType(tables: ReadonlyMap<string, Uint8Array>): Uint8Array {
  const sorted = [...tables].sort(([a], [b]) => (a < b ? -1 : 1));
  const power = Math.floor(Math.log2(sorted.length));
  const start = 12 + 16 * sorted.length;
  const padded = (length: number) => Math.ceil(length / 4) * 4;
  const file = new Uint8Array(sorted.reduce((sum, [, { length }]) => sum + padded(length), start));
  const view = viewOf(file);
  view.setUint32(0, 0x00010000);
  view.setUint16(4, sorted.length);
  view.setUint16(6, 16 * 2 ** power);
  view.setUint16(8, power);
  view.setUint16(10, 16 * (sorted.length - 2 ** power));
  let at = start;
  sorted.forEach(([tag, table], index) => {
    const entry = 12 + 16 * index;
    for (let letter = 0; letter < 4; letter += 1) file[entry + letter] = tag.charCodeAt(letter);
    file.set(table, at);
    let sum = 0;
    for (let word = at; word < at + padded(table.length); word += 4) {
      sum = (sum + view.getUint32(word)) >>> 0;
    }
    view.setUint32(entry + 4, sum);
    view.setUint32(entry + 8, at);
    view.setUint32(entry + 12, table.length);
    at += padded(table.length);
  });
  return file;
}
