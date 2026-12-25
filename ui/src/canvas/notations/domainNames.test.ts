/**
 * A domain is named only in `registry.ts` (spec 3 "Canvas behaviour", Notations; issue 580):
 * a screen that compares `model.domain` with a name shows a domain added later as another's.
 *
 * The scan finds every domain's name in quotes or as a key of a table, and a `domain` compared
 * with, defaulted to or looked up by any text. `"process"` and `"optimization"` are also kinds
 * of run (`RunKind` in `results/summary.ts`), so the files of `KINDS_OF_RUN` may say those two.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";
import { NOTATIONS } from "./registry";

const SRC = join(__dirname, "..", "..");
const REGISTRY = join("canvas", "notations", "registry.ts");
const TEXT = "[\"'`][^\"'`\\n]*[\"'`]";
const NAMES = NOTATIONS.map(({ domain }) => domain).join("|");
const KINDS_OF_RUN = ["ResultsScreen.tsx", "report.ts", "summary.ts"].map((name) =>
  join("results", name),
);

const QUOTED = new RegExp(`(["'\`])(?:${NAMES})\\1`, "g");
const PATTERNS = [
  // A table with an entry for a domain, `{ process: … }`.
  new RegExp(`(?<![\\w$.])(?:${NAMES})\\s*:`, "g"),
  // `model.domain === "process"`, `own(model, "domain") !== "process"`, `domain ?? "process"`.
  new RegExp(`\\bdomain\\b["')\\]]*\\s*(?:[!=]==?|\\?\\?|\\|\\|)\\s*${TEXT}`, "g"),
  new RegExp(`${TEXT}\\s*[!=]==?\\s*[\\w$.?]*\\bdomain\\b`, "g"),
  // `["process"].includes(model.domain)`, `switch (model.domain)`.
  new RegExp(`${TEXT}\\s*,?\\s*\\]\\)?\\.(?:includes|has)\\([^)\\n]*\\bdomain\\b`, "g"),
  /\bswitch\s*\([^)\n]*\bdomain\b/g,
];

function named(source: string, file = ""): string[] {
  const code = source
    .replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, ""))
    .replace(/(^|\s)\/\/.*$/gm, "$1")
    // A noun that is counted is a word people read: "1,000 agents".
    .replace(/\bplural\(([^()\n]*),\s*"[^"\n]*"\)/g, "plural($1)");
  const patterns = KINDS_OF_RUN.includes(file) ? PATTERNS : [QUOTED, ...PATTERNS];
  return patterns.flatMap((pattern) => [...code.matchAll(pattern)].map((match) => match[0]));
}

describe("a domain's name", () => {
  it("is written only in the registry", () => {
    const files = readdirSync(SRC, { recursive: true, encoding: "utf-8" }).filter(
      (name) => /\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name) && !/^test[\\/]/.test(name),
    );
    expect(files).toEqual(expect.arrayContaining([REGISTRY, ...KINDS_OF_RUN]));
    const found = files
      .filter((name) => name !== REGISTRY)
      .flatMap((name) =>
        named(readFileSync(join(SRC, name), "utf-8"), name).map(
          (text) => `${relative(".", name)}: ${text}`,
        ),
      );
    expect(found).toEqual([]);
  });

  it.each([
    'model.domain === "optimization"',
    'if ("process" !== state.model?.domain)',
    'own(model, "domain") !== "process"',
    'template.domain ?? "process"',
    'own<{ domain: string }>(types, type)?.domain === "process"',
    '["process", "optimization"].includes(model.domain)',
    "switch (model.domain) {",
    'useState<Domain>("process")',
    '{ value: "process", label: "Process" }',
    'model.domain === "a domain of its own"',
    'const DETERMINISTIC = ["system_dynamics"];',
    'const NOUNS = { process: { components: "block" }, optimization: {} };',
    "const WORDS = { system_dynamics: true }[domain];",
    'const OPENABLE: readonly string[] = [\n  "process",\n  "optimization",\n];',
  ])("is found in: %s", (source) => expect(named(source)).not.toEqual([]));

  it("lets a file of the kinds of run name those", () => {
    const [file] = KINDS_OF_RUN;
    expect(named('kind === "optimization"', file)).toEqual([]);
    expect(named('kind === "optimization"')).not.toEqual([]);
    expect(named('model.domain === "optimization"', file)).not.toEqual([]);
  });

  it.each([
    "item.domain === domain",
    'own(model, "domain")',
    '// model.domain === "process"',
    "notationOf(model.domain).canvas",
    'plural(count, "agent")',
  ])("is not found in: %s", (source) => expect(named(source)).toEqual([]));
});
