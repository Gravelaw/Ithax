/**
 * A domain is named only in `registry.ts` (spec 3 "Canvas behaviour", Notations; issue 580):
 * a screen that compares `model.domain` with a name shows a domain added later as another's.
 *
 * The scan finds a `domain` compared with, defaulted to or looked up by a literal, and any use
 * of a name that is a domain and nothing else. `"process"` and `"optimization"` alone are also
 * kinds of run (`results/summary.ts`), so they count only beside a `domain`.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";
import { NOTATIONS } from "./registry";

const SRC = join(__dirname, "..", "..");
const REGISTRY = join("canvas", "notations", "registry.ts");
const TEXT = "[\"'`][^\"'`\\n]*[\"'`]";
const BOTH = new Set(["process", "optimization"]);
const ONLY_DOMAINS = NOTATIONS.map(({ domain }) => domain).filter((domain) => !BOTH.has(domain));

const ANY = NOTATIONS.map(({ domain }) => domain).join("|");

const PATTERNS = [
  // A table with an entry for a domain, `{ process: … }`, and a list that holds one.
  new RegExp(`(?<![\\w$.])["']?\\b(?:${ANY})\\b["']?\\s*:`, "g"),
  new RegExp(`[[,]\\s*["'\`](?:${ANY})["'\`]\\s*[\\],]`, "g"),
  // `model.domain === "process"`, `own(model, "domain") !== "process"`, `domain ?? "process"`.
  new RegExp(`\\bdomain\\b["')\\]]*\\s*(?:[!=]==?|\\?\\?|\\|\\|)\\s*${TEXT}`, "g"),
  new RegExp(`${TEXT}\\s*[!=]==?\\s*[\\w$.?]*\\bdomain\\b`, "g"),
  // `["process"].includes(model.domain)`, `switch (model.domain)`.
  new RegExp(`${TEXT}\\s*,?\\s*\\]\\)?\\.(?:includes|has)\\([^)\\n]*\\bdomain\\b`, "g"),
  /\bswitch\s*\([^)\n]*\bdomain\b/g,
  new RegExp(`(["'\`])(?:${ONLY_DOMAINS.join("|")})\\1`, "g"),
];

function named(source: string): string[] {
  const code = source
    .replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, ""))
    .replace(/(^|\s)\/\/.*$/gm, "$1");
  return PATTERNS.flatMap((pattern) => [...code.matchAll(pattern)].map((match) => match[0]));
}

describe("a domain's name", () => {
  it("is written only in the registry", () => {
    const files = readdirSync(SRC, { recursive: true, encoding: "utf-8" }).filter(
      (name) => /\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name) && !/^test[\\/]/.test(name),
    );
    expect(files).toContain(REGISTRY);
    const found = files
      .filter((name) => name !== REGISTRY)
      .flatMap((name) =>
        named(readFileSync(join(SRC, name), "utf-8")).map(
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
    'const DETERMINISTIC = ["system_dynamics"];',
    'const NOUNS = { process: { components: "block" }, optimization: {} };',
    "const WORDS = { system_dynamics: true }[domain];",
    'const OPENABLE: readonly string[] = [\n  "process",\n  "optimization",\n];',
  ])("is found in: %s", (source) => expect(named(source)).not.toEqual([]));

  it.each([
    'kind === "optimization"',
    "item.domain === domain",
    'own(model, "domain")',
    '// model.domain === "process"',
    "notationOf(model.domain).canvas",
  ])("is not found in: %s", (source) => expect(named(source)).toEqual([]));
});
