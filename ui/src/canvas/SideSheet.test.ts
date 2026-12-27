/**
 * The class of review findings 1 and 3 of pull request 192: an action that moves the focus
 * into the side panel while it is a closed overlay finds the target hidden and inert. Every
 * such move goes through `useSheet`'s `reveal`, which opens the overlay first; the Canvas
 * looks up no element by id itself. Every file of the canvas is read, wherever its code moves
 * (findings 1 of pull requests 964 and 966), but for the screens that have no such overlay.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

/** `reveal` itself, and the screens whose panel is never a closed overlay. */
const OWN_LOOKUPS = [
  "SideSheet.tsx",
  "ModelFrame.tsx",
  join("notations", "fleet", "FleetScreen.tsx"),
  join("notations", "plan", "PlanScreen.tsx"),
  join("outline", "OutlineScreen.tsx"),
];

describe("moving the focus into the side panel", () => {
  it("goes through reveal: the Canvas calls no getElementById of its own", () => {
    const all = readdirSync(__dirname, { recursive: true, encoding: "utf-8" });
    const files = all.filter(
      (name) => /\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name) && !OWN_LOOKUPS.includes(name),
    );
    expect(all).toEqual(expect.arrayContaining(OWN_LOOKUPS));
    const source = files.map((name) => readFileSync(join(__dirname, name), "utf-8")).join("\n");
    // The check reads the code that moves the focus: it calls `reveal`.
    expect(source).toMatch(/\breveal\(/);
    expect(source.match(/getElementById\(/g) ?? []).toEqual([]);
  });
});
