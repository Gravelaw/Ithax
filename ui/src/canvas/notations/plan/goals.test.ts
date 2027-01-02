import { describe, expect, it } from "vitest";
import type { Model } from "../../../api/types";
import { addGoal, goalAt, goalPath, otherGoals, removeGoal, renameGoal, stepEdits } from "./goals";

const plan = (more: object = {}) => ({ domain: "optimization", ...more }) as unknown as Model;
const goal = (id: string) => ({ id, sense: "minimize", linear: {} });
const two = plan({
  trade_off: { method: "weighted_sum", objectives: [goal("carbon"), goal("noise")], points: 7 },
});

describe("the goals weighed against the first (issue 1160)", () => {
  it("adds the first with the way to weigh it, and another at the end", () => {
    expect(addGoal(plan())).toEqual([
      {
        edit: "set_path",
        path: "/trade_off",
        value: { method: "epsilon_constraint", objectives: [goal("goal_1")], points: 5 },
      },
    ]);
    expect(addGoal(two)).toEqual([
      { edit: "set_path", path: "/trade_off/objectives/-", value: goal("goal_1") },
    ]);
  });

  it("finds a goal by its name where its place has changed", () => {
    expect(otherGoals(plan())).toEqual([]);
    expect(goalAt(two, { id: "noise", index: 0 })).toMatchObject({ index: 1 });
    expect(goalAt(two, { id: "gone", index: 0 })).toBeUndefined();
    expect(goalPath({ index: 1 })).toBe("/trade_off/objectives/1");
  });

  it("removes one, and with the last the whole trade-off", () => {
    expect(removeGoal(two, { id: "carbon", index: 0 })).toEqual([
      { edit: "remove_path", path: "/trade_off/objectives/0" },
    ]);
    const one = plan({ trade_off: { method: "weighted_sum", objectives: [goal("carbon")] } });
    expect(removeGoal(one, { id: "carbon", index: 0 })).toEqual([
      { edit: "remove_path", path: "/trade_off" },
    ]);
    expect(removeGoal(one, { id: "gone", index: 0 })).toBeNull();
  });

  it("renames one, and sets or clears the steps", () => {
    expect(renameGoal(two, { id: "noise", index: 1 }, "hum")).toEqual([
      { edit: "set_path", path: "/trade_off/objectives/1/id", value: "hum" },
    ]);
    expect(renameGoal(two, { id: "noise", index: 1 }, "noise")).toBeNull();
    expect(stepEdits(two, "9")).toEqual([
      { edit: "set_path", path: "/trade_off/points", value: 9 },
    ]);
    expect(stepEdits(two, "7")).toBeNull();
    expect(stepEdits(two, " ")).toEqual([{ edit: "remove_path", path: "/trade_off/points" }]);
    expect(stepEdits(plan(), "")).toBeNull();
  });
});
