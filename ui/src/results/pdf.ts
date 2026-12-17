/**
 * A small PDF writer for the Results export (spec 3 "Screens" 6: the PDF carries the
 * footer on every page), made in the page, offline (AKS-138). Its text is set in the
 * interface's typeface, Atkinson Hyperlegible Next, embedded whole (issue 270; research note
 * `docs/research/m21-pdf-report.md`): each weight is a Type0 font with a CIDFontType2
 * descendant, `Identity-H` encoding and the TrueType program as `FontFile2`, and a
 * `ToUnicode` map so the text can be searched and copied (PDF 32000-1 §9.7, §9.9, §9.10.3).
 * A character the font has no glyph for is written as "?".
 *
 * Text is wrapped by the font's own advance widths, so a wrapped line always fits.
 * `docs/design/accessibility.md` "Text size": 11 pt body text, 10 pt for the footer.
 */
import type { Font, ReportFonts } from "./font";

/** A paragraph of the report: its text, size in points and weight. */
export interface Block {
  text: string;
  size: number;
  bold?: boolean;
  /** Space above, in points. */
  before?: number;
  /** A picture drawn above the text, which is then its caption (a chart, issue 270). */
  picture?: Picture;
}

/** A JPEG image, held in the PDF as it is (`DCTDecode`, PDF 32000-1 §7.4.8). */
export interface Picture {
  jpeg: Uint8Array;
  /** In pixels. */
  width: number;
  height: number;
}

/** The tallest a picture is drawn, in points, so a caption fits below it on the page. */
const PICTURE_HEIGHT = 300;

/** A4 in points. */
export const PAGE_WIDTH = 595.28;
export const PAGE_HEIGHT = 841.89;
const MARGIN = 56;
const FOOTER_SIZE = 10;
const LINE = 1.35;

/** The glyph a character is written with: its own, else that of "?". */
export function glyphOf(font: Font, character: string): number {
  const glyph = font.glyph(character.codePointAt(0) ?? 63);
  return glyph !== 0 ? glyph : font.glyph(63);
}

/** The width of `text` in points at `size`. */
export function textWidth(text: string, size: number, font: Font): number {
  let total = 0;
  for (const character of text) total += font.advance(glyphOf(font, character));
  return (total * size) / 1000;
}

/** `text` broken at spaces into lines no wider than `width`; a longer word is cut. */
export function wrap(text: string, size: number, width: number, font: Font): string[] {
  const lines: string[] = [];
  for (const paragraph of text.split("\n")) {
    let line = "";
    for (const word of paragraph.split(" ")) {
      const tried = line === "" ? word : `${line} ${word}`;
      if (textWidth(tried, size, font) <= width) {
        line = tried;
        continue;
      }
      if (line !== "") lines.push(line);
      line = "";
      let rest = word;
      while (textWidth(rest, size, font) > width) {
        let cut = rest.length - 1;
        while (cut > 1 && textWidth(rest.slice(0, cut), size, font) > width) cut -= 1;
        lines.push(rest.slice(0, cut));
        rest = rest.slice(cut);
      }
      line = rest;
    }
    lines.push(line);
  }
  return lines;
}

const hex4 = (value: number) => value.toString(16).toUpperCase().padStart(4, "0");

/** The UTF-16BE hex of `text`, as a ToUnicode map or a text string writes it. */
function utf16(text: string): string {
  let out = "";
  for (let index = 0; index < text.length; index += 1) out += hex4(text.charCodeAt(index));
  return out;
}

/** The glyphs a font has written, each with the text it stands for (`ToUnicode`). */
class Used {
  readonly glyphs = new Map<number, string>();
  constructor(readonly font: Font) {}

  /** `text` as a hex string of glyph ids, noting each glyph. */
  shown(text: string): string {
    let out = "<";
    for (const character of text) {
      const glyph = glyphOf(this.font, character);
      if (!this.glyphs.has(glyph)) {
        this.glyphs.set(
          glyph,
          this.font.glyph(character.codePointAt(0) ?? 63) === 0 ? "?" : character,
        );
      }
      out += hex4(glyph);
    }
    return `${out}>`;
  }
}

type Placed =
  | { text: string; size: number; bold: boolean; y: number }
  | { picture: Picture; width: number; height: number; y: number };

/** The size a picture is drawn at: the text's width at most, and `PICTURE_HEIGHT`. */
function drawnSize(picture: Picture, width: number): { width: number; height: number } {
  const scale = Math.min(width / picture.width, PICTURE_HEIGHT / picture.height);
  return { width: picture.width * scale, height: picture.height * scale };
}

/** Lays the blocks out on pages, leaving room at the bottom for the footer. */
function paginate(blocks: readonly Block[], footerHeight: number, fonts: ReportFonts): Placed[][] {
  const width = PAGE_WIDTH - 2 * MARGIN;
  const bottom = MARGIN + footerHeight + 12;
  const pages: Placed[][] = [[]];
  let y = PAGE_HEIGHT - MARGIN;
  for (const block of blocks) {
    const bold = block.bold ?? false;
    const height = block.size * LINE;
    y -= block.before ?? 0;
    if (block.picture !== undefined) {
      const drawn = drawnSize(block.picture, width);
      if (y - drawn.height < bottom) {
        pages.push([]);
        y = PAGE_HEIGHT - MARGIN;
      }
      y -= drawn.height;
      pages.at(-1)?.push({ picture: block.picture, ...drawn, y });
      y -= 4;
    }
    for (const line of wrap(block.text, block.size, width, bold ? fonts.bold : fonts.regular)) {
      if (y - height < bottom) {
        pages.push([]);
        y = PAGE_HEIGHT - MARGIN;
      }
      y -= height;
      pages.at(-1)?.push({ text: line, size: block.size, bold, y: y + (height - block.size) });
    }
  }
  return pages;
}

/** An object's body: text, or a dictionary with a binary stream. */
type Body = string | { dictionary: string; data: Uint8Array };

/** A `ToUnicode` CMap for the glyphs `used` (PDF 32000-1 §9.10.3), at most 100 a block. */
function toUnicode(used: Used): string {
  const entries = [...used.glyphs].map(([glyph, text]) => `<${hex4(glyph)}> <${utf16(text)}>`);
  const blocks: string[] = [];
  for (let at = 0; at < entries.length; at += 100) {
    const part = entries.slice(at, at + 100);
    blocks.push(`${part.length} beginbfchar\n${part.join("\n")}\nendbfchar`);
  }
  return [
    "/CIDInit /ProcSet findresource begin 12 dict begin begincmap",
    "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
    "/CMapName /Adobe-Identity-UCS def /CMapType 2 def",
    "1 begincodespacerange <0000> <FFFF> endcodespacerange",
    ...blocks,
    "endcmap CMapName currentdict /CMap defineresource pop end end",
  ].join("\n");
}

/** The objects of one embedded font; `add` numbers them. Gives the Type0 font's number. */
function embed(used: Used, add: (body: Body) => number): number {
  const { font } = used;
  const program = add({
    dictionary: `<< /Length ${font.program.length} /Length1 ${font.program.length} >>`,
    data: font.program,
  });
  const descriptor = add(
    `<< /Type /FontDescriptor /FontName /${font.name} /Flags 32 /FontBBox [${font.box.join(" ")}] ` +
      `/ItalicAngle 0 /Ascent ${font.ascent} /Descent ${font.descent} /CapHeight ${font.capHeight} ` +
      `/StemV 80 /FontFile2 ${program} 0 R >>`,
  );
  const widths = [...used.glyphs.keys()]
    .sort((a, b) => a - b)
    .map((glyph) => `${glyph} [${font.advance(glyph)}]`)
    .join(" ");
  const cid = add(
    `<< /Type /Font /Subtype /CIDFontType2 /BaseFont /${font.name} ` +
      "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> " +
      `/FontDescriptor ${descriptor} 0 R /W [${widths}] /CIDToGIDMap /Identity >>`,
  );
  const map = toUnicode(used);
  const unicode = add(`<< /Length ${map.length} >>\nstream\n${map}\nendstream`);
  return add(
    `<< /Type /Font /Subtype /Type0 /BaseFont /${font.name} /Encoding /Identity-H ` +
      `/DescendantFonts [${cid} 0 R] /ToUnicode ${unicode} 0 R >>`,
  );
}

/** A picture's image object; `add` numbers it. */
function image(picture: Picture, add: (body: Body) => number): number {
  return add({
    dictionary:
      `<< /Type /XObject /Subtype /Image /Width ${picture.width} /Height ${picture.height} ` +
      `/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${picture.jpeg.length} >>`,
    data: picture.jpeg,
  });
}

/** ASCII text as bytes (every character the writer puts outside a stream's data is). */
function ascii(text: string): Uint8Array {
  const bytes = new Uint8Array(text.length);
  for (let index = 0; index < text.length; index += 1) bytes[index] = text.charCodeAt(index);
  return bytes;
}

/** The file: the header, each object, the cross-reference table and the trailer. */
function serialise(objects: readonly Body[], catalog: number, info: number): Uint8Array {
  const parts: Uint8Array[] = [ascii("%PDF-1.4\n%\u00e2\u00e3\u00cf\u00d3\n")];
  let length = parts[0]?.length ?? 0;
  const offsets: number[] = [];
  const push = (part: Uint8Array) => {
    parts.push(part);
    length += part.length;
  };
  objects.forEach((body, index) => {
    offsets.push(length);
    if (typeof body === "string") {
      push(ascii(`${index + 1} 0 obj\n${body}\nendobj\n`));
      return;
    }
    push(ascii(`${index + 1} 0 obj\n${body.dictionary}\nstream\n`));
    push(body.data);
    push(ascii("\nendstream\nendobj\n"));
  });
  let tail = `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets) tail += `${String(offset).padStart(10, "0")} 00000 n \n`;
  tail += `trailer\n<< /Size ${objects.length + 1} /Root ${catalog} 0 R /Info ${info} 0 R >>\nstartxref\n${length}\n%%EOF\n`;
  push(ascii(tail));
  const bytes = new Uint8Array(length);
  let at = 0;
  for (const part of parts) {
    bytes.set(part, at);
    at += part.length;
  }
  return bytes;
}

/**
 * A PDF of `blocks` set in `fonts`, with `footer` (one item per entry, wrapped) at the
 * bottom of every page and `title` in its information dictionary.
 */
export function makePdf(
  blocks: readonly Block[],
  footer: readonly string[],
  title: string,
  fonts: ReportFonts,
): Uint8Array {
  const width = PAGE_WIDTH - 2 * MARGIN;
  const footerLines = footer.flatMap((item) => wrap(item, FOOTER_SIZE, width, fonts.regular));
  const footerHeight = footerLines.length * FOOTER_SIZE * LINE;
  const pages = paginate(blocks, footerHeight, fonts);

  const objects: Body[] = [];
  const add = (body: Body): number => {
    objects.push(body);
    return objects.length;
  };
  const regular = new Used(fonts.regular);
  const bold = new Used(fonts.bold);
  const catalog = add("");
  const pagesObject = add("");
  const info = add(`<< /Title <FEFF${utf16(title)}> /Producer (Ithax) >>`);
  const contents: number[] = [];
  const images: string[] = [];
  pages.forEach((placed, index) => {
    const ops: string[] = [];
    const text = (line: string, size: number, isBold: boolean, x: number, y: number) => {
      const shown = (isBold ? bold : regular).shown(line);
      ops.push(
        `BT /${isBold ? "F2" : "F1"} ${size} Tf ${x.toFixed(2)} ${y.toFixed(2)} Td ${shown} Tj ET`,
      );
    };
    const pictures: string[] = [];
    for (const item of placed) {
      if ("text" in item) {
        text(item.text, item.size, item.bold, MARGIN, item.y);
        continue;
      }
      const name = `Im${pictures.length + 1}`;
      pictures.push(`/${name} ${image(item.picture, add)} 0 R`);
      const at = `${MARGIN} ${item.y.toFixed(2)}`;
      ops.push(`q ${item.width.toFixed(2)} 0 0 ${item.height.toFixed(2)} ${at} cm /${name} Do Q`);
    }
    let y = MARGIN + footerHeight - FOOTER_SIZE;
    ops.push(
      `0.5 w ${MARGIN} ${(MARGIN + footerHeight + 6).toFixed(2)} m ${PAGE_WIDTH - MARGIN} ${(MARGIN + footerHeight + 6).toFixed(2)} l S`,
    );
    for (const line of footerLines) {
      text(line, FOOTER_SIZE, false, MARGIN, y);
      y -= FOOTER_SIZE * LINE;
    }
    text(
      `Page ${index + 1} of ${pages.length}`,
      FOOTER_SIZE,
      false,
      PAGE_WIDTH - MARGIN - 60,
      MARGIN - 24,
    );
    const stream = ops.join("\n");
    contents.push(add(`<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`));
    images.push(pictures.length === 0 ? "" : ` /XObject << ${pictures.join(" ")} >>`);
  });
  // The fonts last, once every page has noted the glyphs it uses.
  const f1 = embed(regular, add);
  const f2 = embed(bold, add);
  const kids = contents.map((content, index) =>
    add(
      `<< /Type /Page /Parent ${pagesObject} 0 R /MediaBox [0 0 ${PAGE_WIDTH} ${PAGE_HEIGHT}] ` +
        `/Resources << /Font << /F1 ${f1} 0 R /F2 ${f2} 0 R >>${images[index] ?? ""} >> ` +
        `/Contents ${content} 0 R >>`,
    ),
  );
  objects[catalog - 1] = `<< /Type /Catalog /Pages ${pagesObject} 0 R >>`;
  objects[pagesObject - 1] =
    `<< /Type /Pages /Kids [${kids.map((kid) => `${kid} 0 R`).join(" ")}] /Count ${kids.length} >>`;
  return serialise(objects, catalog, info);
}
