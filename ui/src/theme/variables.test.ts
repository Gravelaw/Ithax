import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";
import { themeCss } from "./tokens";

/**
 * A browser drops a declaration whose variable is not defined, without a word: a chart's
 * tooltip lost its shadow when the token was renamed (#711, #713).
 */
it("every CSS variable the interface uses is defined", () => {
  const source = join(__dirname, "..");
  const files = readdirSync(source, { recursive: true, encoding: "utf8" })
    .filter((path) => /\.(css|tsx?)$/.test(path) && !/\.test\.tsx?$/.test(path))
    .map((path) => ({
      path,
      text: readFileSync(join(source, path), "utf8").replace(/\/\*[\s\S]*?\*\//g, ""),
    }));
  // In a style sheet or the tokens `--name: value`; in a component's style `"--name": value`.
  const defined = new Set(
    [themeCss(), ...files.map(({ text }) => text)].flatMap((text) =>
      [...text.matchAll(/(?<![\w-])(--[a-z][\w-]*)["'`]?\]?\s*:/g)].map(([, name]) => name),
    ),
  );
  const used = files.flatMap(({ path, text }) =>
    [...text.matchAll(/var\(\s*(--[a-z][\w-]*)/g)].map(([, name]) => ({ path, name })),
  );
  expect(used.length).toBeGreaterThan(100);
  expect(used.filter(({ name }) => !defined.has(name))).toEqual([]);
});
