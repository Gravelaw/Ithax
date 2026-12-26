/**
 * A key a user named is shown as written wherever a place is put in words (issue 264; the
 * third finding of this class in pull request 521, guide rule 8): only a setting's name
 * from the component type is respaced. Each row is one caller of the place helpers, with an
 * underscored user key in one position; a new caller gets a row here.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { ComponentType, Model } from "../api/types";
import { targetsOf, usedText } from "../data/DataScreen";
import { changeRows } from "../learn/lesson";
import componentTypes from "../test/component-types.json";
import { coffeeShop } from "../test/fakeModel";
import { placeWords, settingPlaceWords, settingWords } from "./model";
import type { Change } from "./review";
import { describeChange, fieldName } from "./review";

const source = {
  id: "tagged",
  type: "source",
  params: {
    interarrival: { dist: "exponential", mean: "1 min" },
    attributes: { service_time: { dist: "constant", value: 1 } },
  },
};
const plan = {
  domain: "optimization",
  sets: { product_types: ["a", "b"] },
  tables: { unit_cost: { values: { a: 1 } } },
} as unknown as Model;

function changed(key: string, before: unknown, after: unknown): Change {
  return { key: `top:${key}`, ref: { kind: "top", key }, before, after };
}

const ROWS: readonly [string, () => string, string][] = [
  [
    "settingWords, an attribute's key",
    () => settingWords(source, ["attributes", "service_time"]),
    "service_time of attributes of tagged",
  ],
  [
    "settingPlaceWords, an attribute's key",
    () => settingPlaceWords(source.params, ["attributes", "service_time"]),
    "service_time of attributes",
  ],
  [
    "settingPlaceWords, a setting's own name",
    () => settingPlaceWords({ time_to_repair: {} }, ["time_to_repair", "mean"]),
    "mean of time to repair",
  ],
  [
    "placeWords, a set's key",
    () => placeWords(plan, ["sets", "product_types"]),
    "product_types of sets",
  ],
  [
    "placeWords, a table's key",
    () => placeWords(plan, ["tables", "unit_cost", "values", "a"]),
    "a of values of unit_cost of tables",
  ],
  ["fieldName, a set's key", () => fieldName("/product_types", plan.sets), "product_types"],
  [
    "fieldName, a table's key",
    () => fieldName("/unit_cost/values/a", plan.tables),
    "a of values of unit_cost",
  ],
  [
    "fieldName, a block's attribute",
    () => fieldName("/params/attributes/service_time", source),
    "service_time of attributes",
  ],
  [
    "describeChange, a set",
    () => describeChange(changed("sets", { product_types: ["a"] }, plan.sets), "optimization"),
    "product_types",
  ],
  [
    "describeChange, a table",
    () =>
      describeChange(
        changed("tables", { unit_cost: { values: { a: 2 } } }, plan.tables),
        "optimization",
      ),
    "a of values of unit_cost",
  ],
  [
    "the Data screen's target and notice, an attribute",
    () => {
      const model = coffeeShop();
      model.components?.push(source);
      const target = targetsOf(
        model,
        componentTypes as unknown as Record<string, ComponentType>,
      ).find((item) => item.key === "tagged/attributes/service_time");
      return target === undefined ? "" : usedText(target, "constant, 2");
    },
    "Set service_time of attributes of tagged to constant, 2.",
  ],
  [
    "the lesson's change, a setting's user key",
    () => {
      const model = coffeeShop();
      model.components?.push(source);
      const edits = [
        { edit: "set_setting" as const, id: "tagged", path: "/attributes/service_time", value: 2 },
      ];
      return changeRows(model, edits)[0]?.where ?? "";
    },
    "service_time of attributes of tagged",
  ],
  [
    "the lesson's change, a path's user key",
    () =>
      changeRows(plan, [{ edit: "set_path", path: "/tables/unit_cost/values/a", value: 2 }])[0]
        ?.where ?? "",
    "unit_cost",
  ],
];

describe("a key a user named, in every place put in words", () => {
  it.each(ROWS)("%s keeps it as written", (_name, shown, expected) => {
    expect(shown()).toContain(expected);
    expect(shown()).not.toMatch(/service time|product types|unit cost/);
  });
});

/**
 * `words()` respaces and capitalises, so it takes only a name the component types or the
 * edit kinds give, never a key a user named (the fourth finding of this class in pull
 * request 521: an attribute's legend and "Use parameter for" a part). A new argument is
 * added here only when it cannot hold a user's key; a field showing one takes `label`. A
 * bare `name` is not one (`keys.map((name) => words(name))`), nor is `words` passed as a
 * value (`.map(words)`), since neither shows where the text came from.
 */
const WORDS_TAKES = new Set([
  "type", // a component type's name
  "edit.edit", // an edit's kind
  "setting.name", // a setting's name from its component type
  "field.name", // a distribution's field: mean, min, max
  "formatKey", // the outline and the report: a top-level part of the model format, or a field of its entries
  "noun", // the outline: the registry's word for an entry
  'setting.keyed_by ?? ""', // the setting a keyed one follows
]);

function sources(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return sources(path);
    return /\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) ? [path] : [];
  });
}

/** `code` without its comments, so prose naming `words` is not read as a use. */
function withoutComments(code: string): string {
  return code.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`\\])\/\/.*$/gm, "$1");
}

/** The spans of `code` that are import lists, where `words` is named, not used. */
function importLists(code: string): [number, number][] {
  return [...code.matchAll(/\bimport\s*(?:type\s*)?\{[^}]*\}/g)].map((match) => [
    match.index ?? 0,
    (match.index ?? 0) + match[0].length,
  ]);
}

/**
 * Each use of `words` in `code`: a call's argument, to its matching parenthesis, or
 * "(as a value)" where it is passed or kept without a call (`.map(words)`, `const w = words`).
 * Its declaration, the import lists that name it and another object's `words` are not uses.
 */
function wordsUses(source: string): string[] {
  const code = withoutComments(source).replace(/\bfunction\s+words\s*\(/g, "function declared(");
  const imports = importLists(code);
  const found: string[] = [];
  for (const match of code.matchAll(/(?<![\w$)\]]\.)\bwords\b/g)) {
    const at = match.index ?? 0;
    if (imports.some(([from, to]) => at >= from && at < to)) {
      // An alias in an import list (`words as label`) is a use under another name.
      if (/^words\s+as\b/.test(code.slice(at))) found.push("(as a value)");
      continue;
    }
    const call = /^words\s*\(/.exec(code.slice(at));
    if (call === null) {
      found.push("(as a value)");
      continue;
    }
    const start = at + call[0].length;
    let depth = 1;
    let end = start;
    // bound: the code's length
    while (end < code.length && depth > 0) {
      if (code[end] === "(") depth += 1;
      if (code[end] === ")") depth -= 1;
      end += 1;
    }
    found.push(code.slice(start, end - 1).trim());
  }
  return found;
}

/** Whether `code` imports `words` from the Canvas's model, or is that model. */
function bringsWords(path: string, code: string): boolean {
  return (
    path.endsWith(join("canvas", "model.ts")) ||
    importLists(code).some(([from, to]) => {
      const rest = code.slice(to, to + 80);
      return /\bwords\b/.test(code.slice(from, to)) && /^\s*from\s*["'][^"']*model["']/.test(rest);
    })
  );
}

describe("words() takes no key a user named", () => {
  it("finds each call's argument and each use as a value, and skips its declaration", () => {
    expect(
      wordsUses(
        [
          'import { settingWords, words } from "./model";',
          "export function words(name: string): string {",
          "  return a(words(String(segments.at(-1))), words(type));",
          "}",
          "// words(user_key) in a comment is prose",
          "Object.keys(v).map((name) => words(name));",
          "keys.map(words);",
          "const label = words;",
        ].join("\n"),
      ),
    ).toEqual(["String(segments.at(-1))", "type", "name", "(as a value)", "(as a value)"]);
    expect(wordsUses('import { words as label } from "./model";')).toEqual(["(as a value)"]);
  });

  it("reads the files that bring words in", () => {
    const read = sources("src").filter((path) => bringsWords(path, readFileSync(path, "utf8")));
    expect(read.map((path) => path.split("src/")[1]).sort()).toEqual([
      "canvas/SettingFields.tsx",
      "canvas/model.ts",
      "canvas/outline/outline.ts",
      "learn/lesson.ts",
      "results/reportInputs.ts",
    ]);
  });

  it("is given only a name from a component type or an edit kind", () => {
    const stray = sources("src").flatMap((path) => {
      const code = readFileSync(path, "utf8");
      if (!bringsWords(path, code)) return [];
      return wordsUses(code)
        .filter((use) => !WORDS_TAKES.has(use))
        .map((use) => `${path}: words ${use}`);
    });
    expect(stray).toEqual([]);
  });

  it("sees no setting renamed to a user's key", () => {
    const renamed = sources("src").filter((path) =>
      /\.\.\.\w+,\s*name:/.test(readFileSync(path, "utf8")),
    );
    expect(renamed).toEqual([]);
  });
});
