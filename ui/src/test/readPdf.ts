/**
 * Reads a PDF's text page by page with Mozilla's pdf.js (a development dependency), an
 * independent reader for the tests of the PDF export (AKS-138): the one place that opens a
 * PDF, for the component and the end-to-end tests, and so the one that releases it.
 */
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { getDocument } from "pdfjs-dist/legacy/build/pdf.mjs";

const UI = dirname(dirname(dirname(fileURLToPath(import.meta.url))));

export interface PageText {
  text: string;
  items: { str: string; x: number; width: number }[];
}

export async function readPdf(bytes: Uint8Array): Promise<PageText[]> {
  const loading = getDocument({
    data: Uint8Array.from(bytes),
    useSystemFonts: false,
    standardFontDataUrl: `${join(UI, "node_modules", "pdfjs-dist", "standard_fonts")}/`,
  });
  try {
    const document = await loading.promise;
    const pages: PageText[] = [];
    for (let number = 1; number <= document.numPages; number += 1) {
      const page = await document.getPage(number);
      const content = await page.getTextContent();
      const items = content.items.flatMap((item) =>
        "str" in item ? [{ str: item.str, x: item.transform[4] as number, width: item.width }] : [],
      );
      pages.push({
        text: items
          .map((item) => item.str)
          .join(" ")
          .replace(/\s+/g, " "),
        items,
      });
    }
    return pages;
  } finally {
    // Since version 6 the loading task releases the document and its worker (issue 705).
    await loading.destroy();
  }
}
