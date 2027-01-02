/** What the interface reads of the expressions and conditions on an item (issue 1168). */
import { describe, expect, it } from "vitest";
import { itemTexts, parametersOf, renamedIn } from "./itemExpression";

const CONDITIONS = { name: "conditions", kind: "object", values: { kind: "condition" } };
const FACTOR = { name: "service_factor", kind: "item_expression" };

const renamed = (setting: Parameters<typeof renamedIn>[0], value: unknown, to: string) =>
  renamedIn(setting, value, ["x", to], (held) => (held === undefined ? null : ["other", held]));

describe("the expressions on an item", () => {
  it("names the parameters of an expression and of each part of a condition", () => {
    expect(parametersOf("size * $rate + order", "item_expression")).toEqual(["rate"]);
    expect(parametersOf("size > $small and order < $big or $and == 1", "condition")).toEqual([
      "small",
      "big",
      "and",
    ]);
    for (const text of ["size >", "$x > 1 and ", "$x > 1 and time > 2"])
      expect(parametersOf(text, "condition")).toEqual([]);
  });

  it("renames a parameter and leaves the rest of the text as written", () => {
    const value = {
      a: "size>$x  and ($x + 1) * 2 <= sand or -1 < $xy",
      b: "1 <  2",
      c: 4,
      d: { $param: "x" },
    };
    expect(renamed(CONDITIONS, value, "limit")).toEqual({
      a: "size>$limit  and ($limit + 1) * 2 <= sand or -1 < $xy",
      b: "1 <  2",
      c: ["other", 4],
      d: ["other", { $param: "x" }],
    });
    expect(renamed(FACTOR, "$x / size", "y")).toBe("$y / size");
  });

  it("leaves a text that cannot be read as it is", () => {
    for (const text of [
      "size > $x and",
      "$x > 1 or size >",
      "time > $x",
      "$x > 1, 1, 0) + if_then_else($x > 2",
    ])
      expect(renamed(CONDITIONS, { a: text }, "y")).toEqual({ a: text });
    expect(renamed(FACTOR, "time * $x", "y")).toBe("time * $x");
    expect(renamed(CONDITIONS, ["$x"], "y")).toEqual(["other", ["$x"]]);
    expect(renamed(CONDITIONS, { $param: "x", a: "$x > 1" }, "y")).toMatchObject({ a: "$y > 1" });
    expect(renamed(CONDITIONS, { $param: "x" }, "y")).toEqual(["other", { $param: "x" }]);
  });

  it("takes no setting of another kind", () => {
    expect(renamed({ name: "rate", kind: "expression" }, "$x", "y")).toBeNull();
    expect(renamed(undefined, "$x", "y")).toBeNull();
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
