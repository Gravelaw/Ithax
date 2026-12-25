/**
 * Every part of a model is read through the readers of `model.ts` (reviews of pull request
 * 757): a file broken by hand can hold any value at `components`, `connections`,
 * `experiments` or `parameters`, and a read that trusts the type there threw while a Reject
 * was handled. This scan finds the next one in the files of the Canvas and of the Data and
 * Experiment screens and the Run monitor (issue 758): a part read off anything but the holders below, by a name in brackets, by `own` or by taking a model apart.
 *
 * `review.ts` compares the file as it is, entry by entry, through keys held in variables, and
 * checks the kind of all it reads; a key in a variable is not found here.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const PART = "(?:components|connections|experiments|parameters)";
/** What holds a field of such a name and is no model: the selection, the item with the focus, the marks drawn, the
 * plan of a deletion, and the keys of the rows (`rows.ts`). */
const HOLDERS = new Set(["selection", "focused", "marks", "plan", "rowKeys"]);

/** The raw reads in `source`, each with its line; its comments are left out. */
function rawReads(source: string): string[] {
  const code = source
    .replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, ""))
    .replace(/(^|\s)\/\/.*$/gm, "$1");
  const found: { at: number; text: string }[] = [];
  const find = (pattern: RegExp, counts: (match: RegExpMatchArray) => boolean = () => true) => {
    for (const match of code.matchAll(pattern)) {
      if (counts(match)) found.push({ at: match.index, text: match[0].replace(/\s+/g, " ") });
    }
  };
  // `model.components`, `state.model?.components`, `(await read()).components`.
  find(
    new RegExp(`([\\w$]*)[)\\]!]*\\s*(?:\\?\\.|(?<!\\.)\\.)\\s*${PART}\\b`, "g"),
    (match) => !HOLDERS.has(match[1] ?? ""),
  );
  // `model["components"]`; a list of names, `["components"]`, has nothing before it.
  find(new RegExp(`[\\w$)\\]!.]\\[\\s*["'\`]${PART}["'\`]\\s*\\]`, "g"));
  // `own(model, "components")`.
  find(new RegExp(`\\bown\\s*(?:<[^;()]*>)?\\([^;()]*,\\s*["'\`]${PART}["'\`]`, "g"));
  // `const { components } = model`, `({ components }: Model) =>`.
  find(new RegExp(`\\{[^{}]*\\b${PART}\\b[^{}]*\\}\\s*(?::\\s*Model\\b|=(?![=>]))`, "g"));
  return found.map(({ at, text }) => `${code.slice(0, at).split("\n").length}: ${text}`);
}

describe("the parts of a model", () => {
  it.each([
    ["canvas", "session.ts"],
    ["canvas", join("notations", "registry.ts")],
    ["data", "DataScreen.tsx"],
    ["experiment", "experiment.ts"],
    ["monitor", "RunMonitor.tsx"],
  ])("are read through model.ts in every file of %s", (folder, one) => {
    const at = join(__dirname, "..", folder);
    const files = readdirSync(at, { recursive: true, encoding: "utf8" }).filter(
      (name) => /\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name) && name !== "model.ts",
    );
    expect(files).toContain(one);
    const found = files.flatMap((name) =>
      rawReads(readFileSync(join(at, name), "utf-8")).map((read) => `${name}:${read}`),
    );
    expect(found).toEqual([]);
  });

  it.each([
    "(before.components ?? []).map((item) => item.id)",
    "state.model?.connections",
    "model!.experiments",
    "model\n  .parameters",
    "(await read()).components",
    "models[0].components",
    'model["parameters"]',
    'own<Component[]>(model, "components")',
    "const { components, ...rest } = model;",
    "const { components: all }: Model = model;",
    "function f({ parameters }: Model) {}",
  ])("finds a raw read: %s", (source) => {
    expect(rawReads(source)).toHaveLength(1);
  });

  it.each([
    "components(model).map((item) => item.id)",
    "selection.connections.length",
    'item.ref.key === "components"',
    'const MAPS = ["parameters"];',
    "return { live, removed, connections: linked };",
    "// reads model.components",
    "/* model.components */",
    "[...parameters(model)]",
    'import { components, parameters } from "./model";',
  ])("leaves alone: %s", (source) => {
    expect(rawReads(source)).toEqual([]);
  });
});
