import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";

/**
 * A media query's rem is the browser's, not the root's, so a layout that depends on the
 * window's size through one ignores the text-size setting (#93, #710). Such a rule is a
 * `@container window` query, or `app/narrow.ts` where the code must know.
 */
it("no style sheet asks a media query for the window's size", () => {
  const source = join(__dirname, "..");
  const sheets = readdirSync(source, { recursive: true, encoding: "utf8" }).filter((path) =>
    path.endsWith(".css"),
  );
  expect(sheets.length).toBeGreaterThan(3);
  const sized = sheets.flatMap((path) =>
    [...readFileSync(join(source, path), "utf8").matchAll(/@media[^{]*/g)]
      .map(([query]) => `${path}: ${query.trim()}`)
      .filter((query) => /width|height|orientation|aspect-ratio/.test(query)),
  );
  expect(sized).toEqual([]);
});
