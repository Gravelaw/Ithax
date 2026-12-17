/**
 * Reads a bundled font file from disk by the name at the end of its URL, in place of the
 * page's `fetch` (issue 270). It imports nothing of the interface, so a test can mock the
 * font module with it.
 */
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const resolve = createRequire(import.meta.url).resolve;

export async function fromDisk(url: string): Promise<Uint8Array> {
  const name = url.split("/").at(-1)?.split("?")[0] ?? "";
  return new Uint8Array(
    readFileSync(resolve(`@fontsource/atkinson-hyperlegible-next/files/${name}`)),
  );
}
