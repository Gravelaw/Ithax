import { describe, expect, it } from "vitest";
import type { Model } from "../../../api/types";
import {
  addScenario,
  planScenarios,
  removeScenario,
  renameScenario,
  scenarioParameters,
  scenarioValue,
} from "./scenarios";

const model = {
  parameters: { hours: { type: "number", value: 450 } },
  scenarios: [
    { id: "more", set: { hours: 500, old: 1 } },
    "not one",
    { id: "twice", set: {} },
    { id: "twice", set: {} },
  ],
} as unknown as Model;

describe("a plan's scenarios (issue 835)", () => {
  it("are read with their places, and their parameters with any that one sets", () => {
    expect(planScenarios(model).map(({ id, index }) => [id, index])).toEqual([
      ["more", 0],
      ["twice", 2],
      ["twice", 3],
    ]);
    expect(scenarioParameters(model)).toEqual(["hours", "old"]);
  });

  it("are added at the end, and as a list of one where the plan has none", () => {
    const value = { id: "scenario_1", set: {} };
    expect(addScenario(model)).toEqual([{ edit: "set_path", path: "/scenarios/-", value }]);
    expect(addScenario({})).toEqual([{ edit: "set_path", path: "/scenarios", value: [value] }]);
  });

  it("take a value, and give it up when it is emptied", () => {
    const path = "/scenarios/0/set/hours";
    expect(scenarioValue(model, "more", "hours", "600")).toEqual([
      { edit: "set_path", path, value: 600 },
    ]);
    expect(scenarioValue(model, "more", "hours", "500")).toBeNull();
    expect(scenarioValue(model, "more", "hours", " ")).toEqual([{ edit: "remove_path", path }]);
    expect(scenarioValue(model, "more", "least", "")).toBeNull();
  });

  it("are renamed and removed by name, but not where two have it", () => {
    expect(renameScenario(model, "more", "busy")).toEqual([
      { edit: "set_path", path: "/scenarios/0/id", value: "busy" },
    ]);
    expect(removeScenario(model, "more")).toEqual([{ edit: "remove_path", path: "/scenarios/0" }]);
    for (const made of [
      renameScenario(model, "twice", "busy"),
      removeScenario(model, "twice"),
      scenarioValue(model, "twice", "hours", "1"),
    ]) {
      expect(made).toBeNull();
    }
  });
});
