/**
 * Reads a PDF's text page by page with Mozilla's pdf.js (a development dependency), an
 * independent reader for the tests of the PDF export (AKS-138): the one place that opens a
 * PDF, for the component and the end-to-end tests, and so the one that releases it.
 */
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { getDocument, OPS, type PDFPageProxy } from "pdfjs-dist/legacy/build/pdf.mjs";

const UI = dirname(dirname(dirname(fileURLToPath(import.meta.url))));

export interface PageText {
  text: string;
  /** The fonts that draw the page, and whether each one's file is in the PDF. */
  fonts: { name: string; isEmbedded: boolean }[];
  /** The width and height in points of each picture drawn. */
  pictures: { width: number; height: number }[];
  items: { str: string; x: number; y: number; width: number }[];
}

export async function readPdf(bytes: Uint8Array): Promise<PageText[]> {
  const loading = getDocument({
    data: Uint8Array.from(bytes),
    useSystemFonts: false,
    // The fonts by name.
    fontExtraProperties: true,
    standardFontDataUrl: `${join(UI, "node_modules", "pdfjs-dist", "standard_fonts")}/`,
  });
  try {
    const document = await loading.promise;
    const pages: PageText[] = [];
    for (let number = 1; number <= document.numPages; number += 1) {
      const page = await document.getPage(number);
      const content = await page.getTextContent();
      const items = content.items.flatMap((item) =>
        "str" in item
          ? [
              {
                ...{ str: item.str, width: item.width },
                ...{ x: item.transform[4] as number, y: item.transform[5] as number },
              },
            ]
          : [],
      );
      pages.push({
        text: items
          .map((item) => item.str)
          .join(" ")
          .replace(/\s+/g, " "),
        items,
        ...(await drawnOn(page)),
      });
    }
    return pages;
  } finally {
    // Since version 6 the loading task releases the document and its worker (issue 705).
    await loading.destroy();
  }
}

async function drawnOn(page: PDFPageProxy): Promise<Pick<PageText, "fonts" | "pictures">> {
  const { fnArray, argsArray } = await page.getOperatorList();
  const fonts = new Map<string, boolean>();
  const pictures: PageText["pictures"] = [];
  fnArray.forEach((operator, at) => {
    if (operator === OPS.setFont) {
      const font = page.commonObjs.get(argsArray[at][0]);
      fonts.set(font.name, !font.missingFile);
    }
    if (operator === OPS.paintImageXObject) {
      // The last matrix before it gives the picture its size.
      const [width, , , height] = argsArray[fnArray.lastIndexOf(OPS.transform, at)];
      pictures.push({ width, height });
    }
  });
  return { fonts: [...fonts].map(([name, isEmbedded]) => ({ name, isEmbedded })), pictures };
}
