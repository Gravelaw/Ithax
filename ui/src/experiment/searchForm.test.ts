/** What a search's form still needs, and the one batch it saves (issue 597). */
import { describe, expect, it } from "vitest";
import type { Experiment, Model } from "../api/types";
import componentTypes from "../test/component-types.json";
import { coffeeShop } from "../test/fakeModel";
import {
  addSearchPlan,
  goalMissing,
  limitUnits,
  newSearch,
  type Range,
  type SearchDraft,
  searchedInScenarios,
  searchMissing,
} from "./searchForm";

function shop(): Model {
  const model = coffeeShop();
  model.parameters = {
    tills: { value: 2, type: "integer", min: 1, max: 5 },
    service: { value: "90 s", type: "quantity" },
  };
  model.experiments = [
    { id: "base", length: "8 h", scenarios: [{ id: "busy", set: { tills: 4 } }] },
  ] as Experiment[];
  return model;
}

const GOAL = { metric: "till.wait.mean", sense: "minimize" };

function draftWith(ranges: Record<string, Partial<Range>>, rest: Partial<SearchDraft> = {}) {
  const draft = newSearch(shop());
  const all = new Map(draft.ranges);
  for (const [name, range] of Object.entries(ranges)) {
    all.set(name, { ticked: true, min: "", max: "", ...all.get(name), ...range });
  }
  return { ...draft, goal: GOAL, ranges: all, ...rest };
}

const missing = (ranges: Record<string, Partial<Range>>, rest: Partial<SearchDraft> = {}) =>
  searchMissing(shop(), draftWith(ranges, rest));

describe("what the form still needs", () => {
  it("asks for the goal, then for what may change, from the top", () => {
    const empty = newSearch(shop());
    expect(searchMissing(shop(), empty)?.at).toBe("metric");
    expect(goalMissing({ metric: "till.wait.mean", sense: "" })?.at).toBe("sense");
    expect(missing({ tills: { ticked: false } })).toEqual({
      at: "ranges",
      text: "Tick what may change.",
    });
    // The parameters with a Min and a Max come ticked, so the rest is complete.
    expect(missing({})).toBeNull();
  });

  it("takes an objective the model has", () => {
    const model = shop();
    model.objectives = [{ id: "wait", ...GOAL }];
    expect(newSearch(model).objective).toBe("wait");
    expect(searchMissing(model, newSearch(model))).toBeNull();
  });

  it.each([
    [{ tills: { max: "" } }, "max:tills", "Give the Max of tills."],
    [
      { tills: { min: "one" } },
      "min:tills",
      "“one” cannot be the Min of tills: give a whole number.",
    ],
    [
      { tills: { max: "4.5" } },
      "max:tills",
      "“4.5” cannot be the Max of tills: give a whole number.",
    ],
    [{ tills: { max: "1" } }, "max:tills", "The Max of tills must be above its Min."],
    [{ tills: { min: "3" } }, "min:tills", "tills is 2: choose a Min and a Max around it."],
    [
      { tills: { max: "3" } },
      "max:tills",
      "Scenario busy sets tills to 4: choose a Min and a Max around it.",
    ],
    [
      { service: { ticked: true, min: "2 min", max: "3 min" } },
      "min:service",
      "service is 90 s: choose a Min and a Max around it.",
    ],
    [
      { service: { ticked: true, min: "1 fortnight", max: "3 min" } },
      "min:service",
      "“1 fortnight” cannot be the Min of service: give a number.",
    ],
  ])("says what is wrong with a range (%j)", (ranges, at, text) => {
    expect(missing(ranges as Record<string, Partial<Range>>)).toEqual({ at, text });
  });

  it("compares times whatever their units", () => {
    expect(missing({ service: { ticked: true, min: "1.5 min", max: "0.1 h" } })).toBeNull();
    expect(missing({ service: { ticked: true, min: "60", max: "90" } })).toBeNull();
  });

  it("asks for a limit's value only where there is a limit", () => {
    const limit = { metric: "till.wait.mean", op: "<=", value: "", unit: "min" };
    expect(missing({}, { limit })?.at).toBe("value");
    expect(missing({}, { limit: { ...limit, value: "soon" } })?.at).toBe("value");
    expect(missing({}, { limit: { ...limit, value: "5" } })).toBeNull();
  });
});

describe("what the form saves", () => {
  it("makes the goal, the limit, the ranges that changed and the search in one batch", () => {
    const draft = draftWith(
      { service: { ticked: true, min: "1 min", max: "120" } },
      { limit: { metric: "till.wait.mean", op: "<=", value: "5", unit: "min" } },
    );
    expect(addSearchPlan("base", draft)(shop())).toEqual([
      { edit: "set_path", path: "/objectives", value: [{ id: "objective_1", ...GOAL }] },
      {
        edit: "set_path",
        path: "/constraints",
        value: [{ id: "constraint_1", metric: "till.wait.mean", op: "<=", value: "5 min" }],
      },
      { edit: "set_parameter", id: "service", min: "1 min", max: "120 s" },
      {
        edit: "set_path",
        path: "/experiments/0/search",
        value: { objective: "objective_1", variables: ["tills", "service"] },
      },
    ]);
    expect(addSearchPlan("gone", draft)(shop())).toBeNull();
  });

  it("names the scenarios that set what the search changes", () => {
    const [base] = shop().experiments ?? [];
    if (base === undefined) throw new Error("the model has an experiment");
    expect(searchedInScenarios(base, draftWith({}))).toEqual({
      scenarios: ["busy"],
      names: ["tills"],
    });
    expect(searchedInScenarios(base, draftWith({ tills: { ticked: false } }))).toEqual({
      scenarios: [],
      names: [],
    });
  });
});

it("gives a limit the units of its metric", () => {
  expect(limitUnits("till.wait.p95")).toContain("min");
  expect(limitUnits("exit.cycle_time.mean")).toContain("min");
  expect(limitUnits("exit.throughput")).toContain("1/h");
  expect(limitUnits("till.wait.within_target")).toBeNull();
  expect(limitUnits("model.wip.mean")).toBeNull();
  const all = Object.values(componentTypes).flatMap(({ metrics }) => metrics as string[]);
  const timed = new Set(all.filter((name) => limitUnits(`x.${name}`)?.includes("min")));
  expect([...timed].map((name) => name.split(".")[0])).toEqual(
    expect.arrayContaining(["wait", "cycle_time"]),
  );
});
