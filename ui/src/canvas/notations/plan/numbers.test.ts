import { describe, expect, it } from "vitest";
import type { Model } from "../../../api/types";
import { amountTyped, readAmount } from "./numbers";

const model = {
  parameters: {
    growth: { type: "number", value: 1.1 },
    demand: { type: "number", value: 1 },
  },
  tables: { cost: { over: [], values: 1 }, demand: { over: [], values: 2 } },
} as unknown as Model;

describe("a number of a plan as it is typed (issue 835)", () => {
  it.each([
    ["45", 45],
    ["growth", { $param: "growth" }],
    ["cost", { $table: "cost" }],
    ["cost * growth", { product: [{ $table: "cost" }, { $param: "growth" }] }],
    ["2 * growth", { product: [2, { $param: "growth" }] }],
    // A parameter and a table of one name: the table is said to be one.
    ["demand", { $param: "demand" }],
    ["table demand", { $table: "demand" }],
  ])("reads %s and shows it so again", (typed, value) => {
    expect(readAmount(model, typed, true)).toEqual(value);
    expect(amountTyped(model, value)).toBe(typed);
  });

  it("takes the signs × and * without spaces", () => {
    const product = { product: [2, { $param: "growth" }] };
    expect(readAmount(model, "2×growth", true)).toEqual(product);
    expect(readAmount(model, "2*growth", true)).toEqual(product);
  });

  it("sends what it cannot read as it was typed, for the service to say what is wrong", () => {
    for (const typed of ["grwth", "2 * grwth", "2 *", "growth + 1", "12 kg"]) {
      expect(readAmount(model, typed, true)).toBe(typed);
    }
  });

  it("names no table where none can stand", () => {
    expect(readAmount(model, "cost", false)).toBe("cost");
    expect(readAmount(model, "cost * growth", false)).toBe("cost * growth");
  });

  it("shows another client's value of no known form as the file has it", () => {
    expect(amountTyped(model, { product: [{ sum: [] }] })).toBe('{"product":[{"sum":[]}]}');
    expect(amountTyped(model, undefined)).toBe("");
  });
});
