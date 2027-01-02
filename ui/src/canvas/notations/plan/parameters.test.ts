import { describe, expect, it } from "vitest";
import type { Model } from "../../../api/types";
import { addParameter, parameterEdits } from "./PlanParameters";

const model = {
  parameters: {
    parameter_1: { type: "number", value: 450, min: 0 },
    pause: { type: "quantity", value: "1 min" },
  },
} as unknown as Model;

describe("a plan's parameters (issue 835)", () => {
  it("are added as a number, with the next free name", () => {
    expect(addParameter(model)).toEqual([
      { edit: "set_parameter", id: "parameter_2", type: "number", value: 0 },
    ]);
  });

  it("take a number, and lose an emptied min or max but not their value", () => {
    expect(parameterEdits(model, "parameter_1", "value", "500")).toEqual([
      { edit: "set_parameter", id: "parameter_1", value: 500 },
    ]);
    expect(parameterEdits(model, "parameter_1", "value", "450")).toBeNull();
    expect(parameterEdits(model, "parameter_1", "value", "")).toBeNull();
    expect(parameterEdits(model, "parameter_1", "max", "")).toBeNull();
    expect(parameterEdits(model, "parameter_1", "min", "")).toEqual([
      { edit: "remove_parameter_field", id: "parameter_1", field: "min" },
    ]);
  });

  it("keep the time that a file gives one of them", () => {
    expect(parameterEdits(model, "pause", "value", "2 min")).toEqual([
      { edit: "set_parameter", id: "pause", value: "2 min" },
    ]);
  });
});
