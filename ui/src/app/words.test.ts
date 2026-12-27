/**
 * What the screens say holds no code of the project's own: no issue code, spec number or
 * issue number (issue 695, "E174 otherwise"). An issue the service sends has its code under
 * "Details" (issue 596); those codes come from the service, and are in no source file but where a
 * code is compared with one, or keys the sentence that says it.
 */
import { describe, expect, it } from "vitest";

const SOURCES = import.meta.glob<string>("../**/*.{ts,tsx}", {
  query: "?raw",
  import: "default",
  eager: true,
});
const CODE = /\b[EW]\d{3}\b|\(proposals?\)|\b(?:build )?spec \d|\bAKS-\d|\bissue \d|#\d{2,}\b/i;

/** The lines of `source` that say a code outside a comment. */
function codesIn(source: string): string[] {
  return source
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .split("\n")
    .map((line) => line.replace(/(^|\s)\/\/.*$/, "").replace(/"[EW]\d{3}"|^\s*[EW]\d{3}: /g, ""))
    .filter((line) => CODE.test(line));
}

describe("the words on the screens", () => {
  it("finds a code in a text, not in a comment or a comparison", () => {
    expect(codesIn("<p>Metrics are those spec 2 defines (E174 otherwise).</p>")).toHaveLength(1);
    expect(codesIn('/** Spec 3. */\nif (code === "E189") return; // issue 751')).toEqual([]);
  });

  it("holds no code of the project's own", () => {
    const shown = Object.entries(SOURCES).filter(
      ([name]) => !/\.test\.tsx?$|^\.\.\/test\/|\/schema\.ts$/.test(name),
    );
    expect(shown.length).toBeGreaterThan(80);
    expect(
      shown.flatMap(([name, source]) => codesIn(source).map((at) => `${name}: ${at}`)),
    ).toEqual([]);
  });
});
