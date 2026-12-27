/** Every button has a hover and a pressed look, and a danger button stays readable (#711). */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { contrast } from "../test/contrast";
import { designTokens } from "./tokens";

const SOURCE = join(__dirname, "..");
const css = readFileSync(join(__dirname, "states.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");

/** The class names of the rules whose selector holds `state`. */
function classesWith(state: ":hover" | ":active"): Set<string> {
  const selectors = [...css.matchAll(/([^{}]+)\{/g)].map(([, selector = ""]) => selector);
  return new Set(
    selectors
      .filter((selector) => selector.includes(state))
      .flatMap((selector) => [...selector.matchAll(/\.([a-z-]+)/g)].map(([, name = ""]) => name)),
  );
}

/** Each `<button>` of the interface: its file and its class names. */
function buttons(): { file: string; classes: string[] }[] {
  const files = readdirSync(SOURCE, { recursive: true, encoding: "utf8" }).filter(
    (path) => path.endsWith(".tsx") && !path.endsWith(".test.tsx"),
  );
  return files.flatMap((file) =>
    // The opening tag ends at the first `>` that is not an arrow's.
    [...readFileSync(join(SOURCE, file), "utf8").matchAll(/<button\b[\s\S]*?(?<!=)>/g)]
      .map(([tag]) => tag)
      // A button with one of two looks counts as two buttons.
      .flatMap((tag) => {
        const either = /className=\{[^"`{}]*\? "([^"]+)" : "([^"]+)"\}/.exec(tag)?.slice(1);
        return either ?? [/className=\{?["`]([^"`$]+)/.exec(tag)?.[1] ?? ""];
      })
      .map((names) => ({ file, classes: names.trim().split(/\s+/) })),
  );
}

describe("states", () => {
  it("every button has a hover and a pressed look", () => {
    const found = buttons();
    expect(found.length).toBeGreaterThan(60);
    const hover = classesWith(":hover");
    const pressed = classesWith(":active");
    const plain = found.filter(
      ({ classes }) =>
        !classes.some((name) => hover.has(name)) || !classes.some((name) => pressed.has(name)),
    );
    // The Plan screen's two views are styled as `.view-switch button`.
    expect(plain).toEqual([
      { file: "canvas/notations/plan/PlanScreen.tsx", classes: [""] },
      { file: "canvas/notations/plan/PlanScreen.tsx", classes: [""] },
    ]);
    expect(css).toMatch(/\.view-switch button/);
  });

  it("a hovered danger button's text keeps 4.5:1", () => {
    for (const theme of ["light", "dark"] as const) {
      const { error = "", text = "", surface = "" } = designTokens.themes[theme];
      const part = (hex: string, at: number) => Number.parseInt(hex.slice(at, at + 2), 16);
      const mixed = [1, 3, 5].map((at) =>
        Math.round(0.8 * part(error, at) + 0.2 * part(text, at))
          .toString(16)
          .padStart(2, "0"),
      );
      expect(contrast(`#${mixed.join("")}`, surface)).toBeGreaterThanOrEqual(4.5);
    }
  });
});
