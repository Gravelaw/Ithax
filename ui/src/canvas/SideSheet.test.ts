/**
 * The class of review findings 1 and 3 of pull request 192: an action that moves the focus
 * into the side panel while it is a closed overlay finds the target hidden and inert. Every
 * such move goes through `useSheet`'s `reveal`, which opens the overlay first; the Canvas
 * looks up no element by id itself.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

describe("moving the focus into the side panel", () => {
  it("goes through reveal: the Canvas calls no getElementById of its own", () => {
    const drawn = readdirSync(join(__dirname, "graph")).map((name) => join("graph", name));
    const files = ["CanvasScreen.tsx", ...drawn].filter((name) => name.endsWith(".tsx"));
    const source = files.map((name) => readFileSync(join(__dirname, name), "utf-8")).join("\n");
    // The check reads the code that moves the focus: it calls `reveal`.
    expect(source).toMatch(/\breveal\(/);
    expect(source.match(/getElementById\(/g) ?? []).toEqual([]);
  });
});
