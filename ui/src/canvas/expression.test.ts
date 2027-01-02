/** A nonlinear `expression` read in words (spec 1 "Nonlinear expressions"; issue 414). */
import { describe, expect, it } from "vitest";
import type { Model } from "../api/types";
import { expressionText, hasExpression } from "./expression";

const v = (name: string) => ({ variable: name });

describe("an expression read out", () => {
  it.each([
    [2, "2"],
    [-1.5, "-1.5"],
    [v("x1"), "x1"],
    [v("ship[north,city]"), "ship[north,city]"],
    [{ sum: [v("x1"), v("x2"), 3] }, "x1 + x2 + 3"],
    [{ sum: [v("x1"), -2] }, "x1 - 2"],
    // HS71's objective and limits (benchmarks/hs71)
    [
      { sum: [{ product: [v("x1"), v("x4"), { sum: [v("x1"), v("x2"), v("x3")] }] }, v("x3")] },
      "x1 × x4 × (x1 + x2 + x3) + x3",
    ],
    [{ sum: [{ power: [v("x1"), 2] }, { power: [v("x2"), 2] }] }, "x1^2 + x2^2"],
    [
      { sum: [v("x1"), { product: [-1, v("x2")] }, { product: [-2, v("x3")] }] },
      "x1 - x2 - 2 × x3",
    ],
    [{ sum: [{ product: [v("a")] }] }, "a"],
    [{ power: [{ sum: [v("a"), 1] }, 0.5] }, "(a + 1)^0.5"],
    [{ divide: [v("a"), { sum: [v("b"), 1] }] }, "a / (b + 1)"],
    // Review of pull request 454: a power or a negative number as a power's base keeps its brackets.
    [{ power: [{ power: [v("x"), 2] }, 3] }, "(x^2)^3"],
    [{ power: [-2, 2] }, "(-2)^2"],
    [{ power: [v("x"), -1] }, "x^(-1)"],
    [{ product: [v("x"), -2] }, "x × -2"],
    [{ divide: [{ product: [v("a"), 2] }, v("b")] }, "(a × 2) / b"],
    [{ exp: { product: [v("a"), 2] } }, "exp(a × 2)"],
    [{ sqrt: v("a") }, "sqrt(a)"],
    [{ product: [{ log: v("a") }, { abs: v("b") }] }, "log(a) × abs(b)"],
  ])("%j reads %s", (expression, text) => {
    expect(expressionText(expression)).toBe(text);
  });

  it("gives each decision and table its sets, and says which one a shared name is", () => {
    const model = {
      parameters: { w: { type: "number", value: 1 }, price: { type: "number", value: 1 } },
      tables: { price: { over: ["parts"], values: {} } },
      variables: [{ id: "w", over: ["blends", "parts"] }],
    } as unknown as Model;
    const of = { product: [{ $table: "price" }, v("w"), { $param: "w" }, { $param: "price" }] };
    expect(expressionText({ sum_over: { sets: ["blends", "parts"], of } }, model)).toBe(
      "sum(blends, parts: table price[parts] × w[blends, parts] × parameter w × price)",
    );
    expect(expressionText({ variable: "w", index: ["blends", "others"] }, model)).toBe(
      "w[blends, others]",
    );
  });

  it("marks a node of no known form, as the loader's E520 does, without failing", () => {
    expect(expressionText({ odd: 1 })).toBe("?");
    expect(expressionText({ sum: "x" })).toBe("?");
    expect(expressionText({ variable: 3 })).toBe("?");
    expect(expressionText(null)).toBe("?");
    expect(expressionText({ power: [v("a")] })).toBe("?");
  });

  it("stops at a depth no file reaches, rather than overflowing the stack", () => {
    let deep: unknown = v("x");
    for (let level = 0; level < 5000; level += 1) deep = { sum: [deep] };
    expect(expressionText(deep)).toContain("…");
  });
});

describe("a plan with an expression", () => {
  it("is told apart by its goal or a limit", () => {
    expect(hasExpression({ objective: { sense: "minimize", expression: v("x") } })).toBe(true);
    expect(hasExpression({ constraints: [{ id: "a", expression: 1, op: "<=", rhs: 2 }] })).toBe(
      true,
    );
    expect(hasExpression({ objective: { sense: "minimize", linear: { x: 1 } } })).toBe(false);
    expect(hasExpression({})).toBe(false);
  });
});
