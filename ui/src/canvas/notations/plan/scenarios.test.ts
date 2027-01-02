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
    expect(scenarioValue(model, { id: "more", index: 0 }, "hours", "600")).toEqual([
      { edit: "set_path", path, value: 600 },
    ]);
    expect(scenarioValue(model, { id: "more", index: 0 }, "hours", "500")).toBeNull();
    expect(scenarioValue(model, { id: "more", index: 0 }, "hours", " ")).toEqual([
      { edit: "remove_path", path },
    ]);
    expect(scenarioValue(model, { id: "more", index: 0 }, "least", "")).toBeNull();
  });

  it("of one name are told apart by their places, so that they can be repaired", () => {
    expect(renameScenario(model, { id: "twice", index: 3 }, "busy")).toEqual([
      { edit: "set_path", path: "/scenarios/3/id", value: "busy" },
    ]);
    expect(removeScenario(model, { id: "twice", index: 2 })).toEqual([
      { edit: "remove_path", path: "/scenarios/2" },
    ]);
  });

  it("are renamed and removed by name once moved, but not where two have it", () => {
    expect(renameScenario(model, { id: "more", index: 0 }, "busy")).toEqual([
      { edit: "set_path", path: "/scenarios/0/id", value: "busy" },
    ]);
    expect(removeScenario(model, { id: "more", index: 0 })).toEqual([
      { edit: "remove_path", path: "/scenarios/0" },
    ]);
    for (const made of [
      renameScenario(model, { id: "twice", index: 9 }, "busy"),
      removeScenario(model, { id: "twice", index: 9 }),
      scenarioValue(model, { id: "twice", index: 9 }, "hours", "1"),
    ]) {
      expect(made).toBeNull();
    }
  });
});
