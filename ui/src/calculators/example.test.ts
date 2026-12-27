/** The worked example's entries apart from the user's (issue 1031). */
import { describe, expect, it } from "vitest";
import type { CalculatorSchema } from "../api/types";
import { fieldsOf, inputsOf } from "./draft";
import { changeAlone, keepsList, putBack } from "./example";

const NUMBER = { type: "number" };
const SCHEMA: CalculatorSchema = {
  type: "object",
  properties: {
    values: { type: "array", items: NUMBER },
    action: { type: "object", properties: { stress: NUMBER } },
    diagnosis: { type: "object", properties: { stress: NUMBER, time: NUMBER } },
  },
};
const EXAMPLE = {
  values: [4, 9, 2, 7, 5],
  action: { stress: 1 },
  diagnosis: { stress: 3, time: 10 },
};

describe("a list of the example", () => {
  it.each([
    ["one more", [4, 9, 2, 7, 5, 60], true],
    ["both ends changed", [50, 9, 2, 7, 60], true],
    ["another list", [50, 60, 9, 70], false],
    ["nothing", [], false],
  ])("with %s", (_name, values, kept) => {
    const now = fieldsOf(SCHEMA, { values });
    expect(keepsList(SCHEMA, fieldsOf(SCHEMA, EXAMPLE), now)).toBe(kept);
  });
});

describe("what is put back", () => {
  it("fills what is still empty in a part ticked again", () => {
    const example = fieldsOf(SCHEMA, EXAMPLE);
    const whole = { ...example, action: { is: "part", fields: { stress: text("2") } } as const };
    const alone = changeAlone(SCHEMA, example, whole);
    expect(inputsOf(SCHEMA, alone)).toEqual({ action: { stress: 2 } });
    const typed = { stress: text("8"), time: text("") };
    const now = { ...alone, diagnosis: { is: "part", fields: typed } as const };
    expect(inputsOf(SCHEMA, putBack(now, { whole, alone }))).toEqual({
      values: EXAMPLE.values,
      action: { stress: 2 },
      diagnosis: { stress: 8, time: 10 },
    });
  });
});

const text = (value: string) => ({ is: "text" as const, text: value });
