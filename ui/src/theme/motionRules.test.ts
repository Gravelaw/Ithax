/**
 * The rules a coder can check of docs/research/spec-3-motion-and-transitions.md, over every
 * style sheet: times and curves come from the tokens, only what the choreography table names
 * moves, toggles are transitions (so they turn back midway), and nothing stands by for motion.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const SOURCE = join(__dirname, "..");
const sheets = readdirSync(SOURCE, { recursive: true, encoding: "utf8" })
  .filter((path) => path.endsWith(".css"))
  .map((path) => ({
    path,
    css: readFileSync(join(SOURCE, path), "utf8").replace(/\/\*[\s\S]*?\*\//g, ""),
  }));

/** Every declaration of `property` in the style sheets, as `file: value`. */
function values(property: RegExp): { path: string; value: string }[] {
  return sheets.flatMap(({ path, css }) =>
    [...css.matchAll(/(?<=[;{]\s*)([a-z-]+)\s*:\s*([^;{}]+)(?=[;}])/g)]
      .filter(([, name = ""]) => property.test(name))
      .map(([, , value = ""]) => ({ path, value: value.replace(/\s+/g, " ").trim() })),
  );
}

/** What may move: the first four never lay out or paint; the rest are the table's exceptions. */
const MOVES = ["opacity", "translate", "scale", "rotate"];
const TINT = ["background-color", "border-color", "color"];
const EXCEPTIONS = ["visibility", "stroke-dashoffset"];

describe("motion rules", () => {
  it("a transition names what moves, a duration token and a curve token", () => {
    const transitions = values(/^transition$/);
    expect(transitions.length).toBeGreaterThan(5);
    const allowed = [...MOVES, ...TINT, ...EXCEPTIONS].join("|");
    const part = new RegExp(
      `^(${allowed}) var\\(--duration-(press|fast|base|slow)\\) (var\\(--ease-(enter|move|exit)\\)|linear)$`,
    );
    const wrong = transitions.filter(({ value }) =>
      value.split(/, (?![^(]*\))/).some((each) => !part.test(each)),
    );
    expect(wrong).toEqual([]);
  });

  it("only theme/motion.css and theme/states.css hold transitions", () => {
    const files = new Set(values(/^transition/).map(({ path }) => path));
    expect([...files].sort()).toEqual([join("theme", "motion.css"), join("theme", "states.css")]);
    expect(values(/^transition-/)).toEqual([]);
  });

  it("no style sheet writes its own time or curve, loops, stands by or blurs", () => {
    for (const { path, css } of sheets) {
      expect(css.match(/\b\d+(\.\d+)?m?s\b|cubic-bezier|\bease(-in|-out)?\b(?!-)/g), path).toBe(
        null,
      );
      expect(css.match(/@keyframes|backdrop-filter|will-change|\banimation\b/g), path).toBe(null);
    }
  });
});
