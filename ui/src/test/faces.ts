/** The fonts of the PDF report, read from their package as the build reads them. */
import { readFileSync } from "node:fs";
import { join } from "node:path";

const FILES = join("node_modules", "@fontsource", "atkinson-hyperlegible-next", "files");

/** Stands in for `fetch` of the font files that `reportFonts.ts` names. */
export async function fetchFont(address: string | URL | Request): Promise<Response> {
  const name = String(address).split("/").pop() ?? "";
  return new Response(new Uint8Array(readFileSync(join(FILES, name))));
}
