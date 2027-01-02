/** A plan's formula, typed and read back (issue 853). */
import { describe, expect, it } from "vitest";
import type { Model } from "../../../api/types";
import { faultText, formulaTyped, readFormula } from "./formula";

const v = (variable: string) => ({ variable });
const model = {
  domain: "optimization",
  parameters: { pull: { type: "number", value: 4.6 }, size: { type: "number", value: 2 } },
  sets: {
    paints: ["matt", "gloss"],
    parts: ["latex", "glycol"],
    others: { alias: "parts" },
  },
  tables: {
    price: { over: ["parts"], values: { latex: 3, glycol: 1 } },
    pull: { over: ["paints"], values: { matt: 3, gloss: 1 } },
  },
  variables: [{ id: "x" }, { id: "y" }, { id: "size" }, { id: "share", over: ["paints", "parts"] }],
} as unknown as Model;

const tree = (typed: string, bound: string[] = []) => {
  const read = readFormula(model, typed, bound);
  if ("why" in read) throw new Error(faultText(read));
  return read.expression;
};

describe("a formula as typed", () => {
  it.each([
    ["2", 2],
    ["-1.5e-3", -0.0015],
    [".5 * x", { product: [0.5, v("x")] }],
    ["x + y - 3", { sum: [v("x"), v("y"), -3] }],
    ["x - 2*y", { sum: [v("x"), { product: [-2, v("y")] }] }],
    ["-x", { product: [-1, v("x")] }],
    ["-2/x", { divide: [-2, v("x")] }],
    ["x*y/2*3", { product: [{ divide: [{ product: [v("x"), v("y")] }, 2] }, 3] }],
    ["-x^2", { product: [-1, { power: [v("x"), 2] }] }],
    ["(x+1)**-0.5", { power: [{ sum: [v("x"), 1] }, -0.5] }],
    ["x^(1/2)", { power: [v("x"), 0.5] }],
    ["2·x − y", { sum: [{ product: [2, v("x")] }, { product: [-1, v("y")] }] }],
    ["x^pull", { power: [v("x"), { $param: "pull" }] }],
    [
      "exp(4.6*x + 6*x*y)",
      {
        exp: {
          sum: [{ product: [4.6, v("x")] }, { product: [6, v("x"), v("y")] }],
        },
      },
    ],
    ["SQRT(x) × log(y)", { product: [{ sqrt: v("x") }, { log: v("y") }] }],
    // A decision before a parameter of its name, and a parameter before a table.
    ["size + parameter size", { sum: [v("size"), { $param: "size" }] }],
    [
      "sum(paints: table pull * pull)",
      { sum_over: { sets: ["paints"], of: { product: [{ $table: "pull" }, { $param: "pull" }] } } },
    ],
    ["share[matt, latex]", v("share[matt,latex]")],
  ])("%s", (typed, expression) => {
    expect(tree(typed)).toEqual(expression);
  });

  it("reads a decision over sets where each set has a member", () => {
    const of = { product: [{ $table: "price" }, v("share")] };
    const sum = { sum_over: { sets: ["parts"], of } };
    expect(tree("sum(parts: price * share)", ["paints"])).toEqual(sum);
    expect(tree("sum(parts: price[parts] * share[paints, parts])", ["paints"])).toEqual(sum);
    expect(tree("sum(others: share[paints, others])", ["paints"])).toEqual({
      sum_over: { sets: ["others"], of: { variable: "share", index: ["paints", "others"] } },
    });
  });

  it.each([
    ["4.6*latexx", 5, "latexx is no decision, parameter or table of this plan."],
    ["x +", 4, "a number or a name is missing at the end."],
    ["x y", 3, "y does not go on from what is before it. Is a * missing?"],
    ["(x + 1", 1, "this bracket is never closed."],
    ["(x y)", 4, "a * or a closing bracket is missing before y"],
    ["x + 1)", 6, "this bracket closes none."],
    ["x^y", 3, "a power must be a number, a parameter or a table."],
    ["max(x)", 1, "max is no function."],
    ["x + * 2", 5, "a number or a name is needed here, not *"],
    ["1e999", 1, "1e999 is too large a number."],
    ["parts", 1, "parts is a set. To add over it, write sum(parts: ...)."],
    ["share", 1, "share has a number for each of paints, and nothing says which."],
    ["price", 1, "price has a number for each of parts"],
    ["share[matt]", 6, "share takes 2 names: share[paints, parts]."],
    ["share[matt, wax]", 6, "wax is no member of parts."],
    ["share[matt, parts]", 6, "share[...] takes sets or members, not some of each."],
    ["share[parts, paints]", 6, "parts does not go in the place of paints"],
    ["share[3]", 7, "the name of a set or a member is needed here."],
    ["share[matt", 11, 'the list needs a "]" here.'],
    ["x[matt]", 2, "x is one decision, with no set to choose from."],
    ["price[paints]", 6, "the table price is read as price[parts]."],
    ["sum(x)", 5, "x is no set of this plan."],
    ["sum(2)", 5, "a sum names its sets first: sum(parts: ...)."],
    ["sum(parts, parts: 1)", 12, "parts has one member here already"],
    ["sum(parts price)", 11, 'a sum needs a ":" here.'],
    ["table x", 1, "the plan has no table called x."],
    ["", 1, "a number or a name is missing at the end."],
    [`${"(".repeat(30)}x`, 25, "the brackets go too deep here."],
  ])("%s is wrong at character %i", (typed, character, why) => {
    const read = readFormula(model, typed, []);
    expect("why" in read && faultText(read)).toContain(`Character ${character}: ${why}`);
  });
});

/** The value of an expression over sets, by hand, for the comparison below. */
function valued(node: unknown, at: Record<string, string>): number {
  if (typeof node === "number") return node;
  const [kind, value] = Object.entries(node as object)[0] as [string, never];
  const all = () => (value as unknown[]).map((one) => valued(one, at));
  const hash = (text: string) => [...text].reduce((sum, one) => sum + one.charCodeAt(0), 0) / 400;
  switch (kind) {
    case "sum":
      return all().reduce((a, b) => a + b, 0);
    case "product":
      return all().reduce((a, b) => a * b, 1);
    case "divide":
      return all().reduce((a, b) => a / b);
    case "power":
      return all().reduce((a, b) => a ** b);
    case "sum_over": {
      const { sets, of } = value as { sets: string[]; of: unknown };
      const [set = "", ...rest] = sets;
      const inner = rest.length === 0 ? of : { sum_over: { sets: rest, of } };
      return ["latex", "glycol"].reduce(
        (sum, one) => sum + valued(inner, { ...at, [set]: one }),
        0,
      );
    }
    case "variable": {
      const index = (node as { index?: string[] }).index;
      const sets = index ?? (value === "share" ? ["paints", "parts"] : []);
      return hash(`${value}${sets.map((one) => at[one])}`);
    }
    case "$param":
    case "$table":
      return hash(`${kind}${value}`);
    default:
      return (Math[kind as "exp"] as (x: number) => number)(valued(value, at));
  }
}

describe("a formula written back", () => {
  // A small generator with a fixed seed, so that a failure can be made again.
  let seed = 7;
  const draw = (count: number) => {
    seed = (seed * 48271) % 2147483647;
    return seed % count;
  };
  const LEAVES = [
    v("x"),
    v("y"),
    v("share"),
    { variable: "share", index: ["paints", "parts"] },
    { $param: "pull" },
    { $param: "size" },
    { $table: "price" },
    { $table: "pull" },
    v("share[matt,latex]"),
  ];
  const grown = (depth: number): unknown => {
    if (depth === 0 || draw(5) === 0) {
      return draw(3) === 0 ? (draw(9) - 4) / 2 : (LEAVES[draw(LEAVES.length)] as unknown);
    }
    const some = () => Array.from({ length: 1 + draw(3) }, () => grown(depth - 1));
    switch (draw(6)) {
      case 0:
      case 1:
        return { sum: some() };
      case 2:
        return { product: some() };
      case 3:
        return { divide: [grown(depth - 1), grown(depth - 1)] };
      case 4:
        return { power: [grown(depth - 1), [2, -1, 0.5, 3][draw(4)]] };
      default:
        return draw(2) === 0
          ? { sin: grown(depth - 1) }
          : { sum_over: { sets: ["others"], of: grown(depth - 1) } };
    }
  };

  it("reads back to the same value, and the same text", () => {
    for (let count = 0; count < 3000; count += 1) {
      const before = grown(4);
      const typed = formulaTyped(model, before);
      // A sum over `others` inside one is refused, as the service does.
      const read = readFormula(model, typed, ["paints", "parts"]);
      if ("why" in read) {
        expect(read.why, typed).toContain("others has one member here already");
        continue;
      }
      const at = { paints: "gloss", parts: "glycol" };
      const [was, is] = [valued(before, at), valued(read.expression, at)];
      if (Number.isNaN(was)) expect(is, typed).toBeNaN();
      else if (Number.isFinite(was))
        expect(Math.abs(is - was), typed).toBeLessThanOrEqual(1e-9 * Math.abs(was) + 1e-9);
      expect(formulaTyped(model, read.expression)).toBe(typed);
    }
  });

  // Review of pull request 454: the brackets that a reading needs are written, and no others.
  const x = v("x");
  const [a, b, c] = [v("x"), v("y"), v("size")];
  it.each([
    { power: [{ power: [x, 2] }, 3] },

    { power: [-2, 2] },
    { power: [x, -1] },
    { power: [{ product: [x, 2] }, 2] },
    { divide: [a, { product: [b, c] }] },
    { divide: [{ divide: [a, b] }, c] },
    { divide: [a, { divide: [b, c] }] },
    { product: [{ sum: [a, 1] }, { sum: [b, 2] }] },
    { sum: [a, { sum: [b, c] }] },
    { product: [-1, { power: [x, 2] }] },
    { exp: { power: [x, 2] } },
    { sum: [{ product: [x, b, { sum: [x, b, c] }] }, c] },
  ])("%j", (expression) => {
    expect(tree(formulaTyped(model, expression))).toEqual(expression);
  });

  it("refuses a name that is both a set and a member, and one too deep for the file", () => {
    const both = {
      ...model,
      sets: { paints: ["parts", "gloss"], parts: ["latex"] },
    } as unknown as Model;
    expect(readFormula(both, "share[parts, latex]", [])).toMatchObject({
      why: expect.stringMatching(/^parts is both a set and a member/),
      at: 5,
    });
    expect(readFormula(model, `x${" / y".repeat(40)}`, [])).toMatchObject({
      why: expect.stringMatching(/^the formula is too deep/),
    });
    expect(readFormula(model, `x${" / y".repeat(20)}`, [])).toHaveProperty("expression");
  });

  it.each([
    ["x = 3", 2, /^a formula has no =/],
    ["(x ≤ 3)", 3, /^a formula has no ≤/],
    ["1,5*x", 1, /^write a point for the decimals, 1\.5, not/],
    ["10% * x", 2, /^write a share as a number/],
  ])("says what to write for %s", (typed, at, why) => {
    expect(readFormula(model, typed, [])).toMatchObject({ at, why: expect.stringMatching(why) });
  });

  it("is empty where there is none", () => {
    expect(formulaTyped(model, undefined)).toBe("");
  });
});
