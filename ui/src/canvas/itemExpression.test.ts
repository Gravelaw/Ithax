/** What the interface reads of the expressions and conditions on an item (issue 1168). */
import { describe, expect, it } from "vitest";
import { itemTexts, parametersOf, renamedIn } from "./itemExpression";

const CONDITIONS = { name: "conditions", kind: "object", values: { kind: "condition" } };
const FACTOR = { name: "service_factor", kind: "item_expression" };

describe("the expressions on an item", () => {
  it("names the parameters of an expression and of each part of a condition", () => {
    expect(parametersOf("size * $rate + order", "item_expression")).toEqual(["rate"]);
    expect(parametersOf("size > $small and order < $big or $and == 1", "condition")).toEqual([
      "small",
      "big",
      "and",
    ]);
    expect(parametersOf("size >", "condition")).toEqual([]);
  });

  it("renames a parameter and leaves the rest of the text as written", () => {
    const value = { a: "size>$x  and ($x + 1) * 2 <= sand or -1 < $xy", b: "1 <  2", c: 4 };
    expect(renamedIn(CONDITIONS, value, "x", "limit")).toEqual({
      a: "size>$limit  and ($limit + 1) * 2 <= sand or -1 < $xy",
      b: "1 <  2",
      c: 4,
    });
    expect(renamedIn(FACTOR, "$x / size", "x", "y")).toBe("$y / size");
  });

  it("leaves a text that cannot be read as it is", () => {
    for (const text of ["size > $x and", "$x > 1 or size >", "time > $x"])
      expect(renamedIn(CONDITIONS, { a: text }, "x", "y")).toEqual({ a: text });
    expect(renamedIn(FACTOR, "time * $x", "x", "y")).toBe("time * $x");
    expect(renamedIn(CONDITIONS, ["$x"], "x", "y")).toEqual(["$x"]);
  });

  it("takes no setting of another kind", () => {
    expect(renamedIn({ name: "rate", kind: "expression" }, "$x", "x", "y")).toBeNull();
    expect(renamedIn(undefined, "$x", "x", "y")).toBeNull();
  });

  it("finds each text of a block's settings", () => {
    const params = { conditions: { a: "size > 1", b: 2 }, service_factor: "size" };
    expect(itemTexts([CONDITIONS, FACTOR, { name: "routes", kind: "list" }], params)).toEqual([
      { text: "size > 1", kind: "condition" },
      { text: "size", kind: "item_expression" },
    ]);
    expect(itemTexts([CONDITIONS, FACTOR], {})).toEqual([]);
  });
});
