/** A nonlinear `expression` read in words (spec 1 "Nonlinear expressions"; issue 414). */
import { describe, expect, it } from "vitest";
import { expressionText, hasExpression } from "./expression";

const v = (name: string) => ({ variable: name });

describe("an expression read out", () => {
  it.each([
    [2, "2"],
    [-1.5, "-1.5"],
    [v("x1"), "x1"],
    [v("ship[north,city]"), "ship[north,city]"],
    [{ sum: [v("x1"), v("x2"), 3] }, "x1 + x2 + 3"],
    [{ sum: [v("x1"), -2] }, "x1 + -2"],
    // HS71's objective and limits (benchmarks/hs71)
    [
      { sum: [{ product: [v("x1"), v("x4"), { sum: [v("x1"), v("x2"), v("x3")] }] }, v("x3")] },
      "x1 × x4 × (x1 + x2 + x3) + x3",
    ],
    [{ sum: [{ power: [v("x1"), 2] }, { power: [v("x2"), 2] }] }, "x1^2 + x2^2"],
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

/**
 * Review of pull request 454: every rendering, parsed back by the usual rules (× and /
 * before +, ^ before both and right-associative, brackets first), has the input's structure.
 */
type Tree = number | string | { op: string; args: Tree[] };

function parse(text: string): Tree {
  const tokens = text.match(/\d+(\.\d+)?|[A-Za-z_][\w[\],]*|[-+×/^()]/g) ?? [];
  let at = 0;
  const next = () => tokens[at++];
  const peek = () => tokens[at];
  const atom = (): Tree => {
    const token = next();
    if (token === "(") {
      const inner = sum();
      next(); // ")"
      return inner;
    }
    if (token === "-") {
      const value = atom();
      return typeof value === "number" ? -value : { op: "neg", args: [value] };
    }
    if (token !== undefined && /^\d/.test(token)) return Number(token);
    if (token !== undefined && peek() === "(") {
      next();
      const inner = sum();
      next();
      return { op: token, args: [inner] };
    }
    return token ?? "";
  };
  const power = (): Tree => {
    const base = atom();
    if (peek() !== "^") return base;
    next();
    return { op: "power", args: [base, power()] };
  };
  const product = (): Tree => {
    let left = power();
    while (peek() === "×" || peek() === "/") {
      const op = next() === "×" ? "product" : "divide";
      const right = power();
      left =
        op === "product" && typeof left === "object" && left.op === "product"
          ? { op, args: [...left.args, right] }
          : { op, args: [left, right] };
    }
    return left;
  };
  const sum = (): Tree => {
    let left = product();
    while (peek() === "+") {
      next();
      const right = product();
      left =
        typeof left === "object" && left.op === "sum"
          ? { op: "sum", args: [...left.args, right] }
          : { op: "sum", args: [left, right] };
    }
    return left;
  };
  return sum();
}

/** An expression as a tree, as `parse` builds it. */
function tree(node: unknown): Tree {
  if (typeof node === "number") return node;
  const plain = node as Record<string, unknown>;
  if (typeof plain.variable === "string") return plain.variable;
  const [op, value] = Object.entries(plain)[0] as [string, unknown];
  return { op, args: Array.isArray(value) ? value.map(tree) : [tree(value)] };
}

describe("a read-out expression parses back to itself (review of pull request 454)", () => {
  const x = v("x");
  it.each([
    { power: [{ power: [x, 2] }, 3] },
    { power: [x, { power: [2, 3] }] },
    { power: [-2, 2] },
    { power: [x, -1] },
    { power: [{ product: [x, 2] }, 2] },
    { divide: [v("a"), { product: [v("b"), v("c")] }] },
    { divide: [{ divide: [v("a"), v("b")] }, v("c")] },
    { divide: [v("a"), { divide: [v("b"), v("c")] }] },
    { product: [{ sum: [v("a"), 1] }, { sum: [v("b"), 2] }] },
    { sum: [v("a"), { sum: [v("b"), v("c")] }] },
    { product: [-1, { power: [x, 2] }] },
    { exp: { power: [x, 2] } },
    { sum: [{ product: [v("x1"), v("x4"), { sum: [v("x1"), v("x2"), v("x3")] }] }, v("x3")] },
  ])("%j", (expression) => {
    const expected = tree(expression);
    const flat = (node: Tree): Tree =>
      typeof node === "object"
        ? {
            op: node.op,
            args: node.args.flatMap((arg) =>
              (node.op === "sum" || node.op === "product") &&
              typeof arg === "object" &&
              arg.op === node.op
                ? (flat(arg) as { args: Tree[] }).args
                : [flat(arg)],
            ),
          }
        : node;
    expect(flat(parse(expressionText(expression)))).toEqual(flat(expected));
  });
});
