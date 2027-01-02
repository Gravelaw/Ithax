/** What a search's form still needs, and the one batch it saves (issue 597). */
import { describe, expect, it } from "vitest";
import type { Experiment, Model } from "../api/types";
import componentTypes from "../test/component-types.json";
import { coffeeShop } from "../test/fakeModel";
import {
  addSearchPlan,
  goalMissing,
  limitUnits,
  searchMissing as missingOf,
  NEW_SEARCH,
  objectiveOf,
  type Range,
  rangesOf,
  type SearchDraft,
  searchedInScenarios,
  tickedNames,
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

const METRICS = ["till.wait.mean", "till.utilization", "exit.throughput"];
const GOAL = { metric: "till.wait.mean", sense: "minimize" };

const searchMissing = (model: Model, draft: SearchDraft) => missingOf(model, draft, METRICS);

function draftWith(ranges: Record<string, Partial<Range>>, rest: Partial<SearchDraft> = {}) {
  return { ...NEW_SEARCH, goal: GOAL, ranges: new Map(Object.entries(ranges)), ...rest };
}

const missing = (ranges: Record<string, Partial<Range>>, rest: Partial<SearchDraft> = {}) =>
  searchMissing(shop(), draftWith(ranges, rest));

describe("what the form still needs", () => {
  it("asks for the goal, then for what may change, from the top", () => {
    expect(searchMissing(shop(), NEW_SEARCH)?.at).toBe("metric");
    expect(goalMissing({ metric: "till.wait.mean", sense: "" }, METRICS)?.at).toBe("sense");
    expect(missing({ tills: { ticked: false } })).toEqual({
      at: "ranges",
      text: "Tick what may change.",
    });
    // The parameters with a Min and a Max come ticked, so the rest is complete.
    expect(missing({})).toBeNull();
  });

  it("takes an objective the model has, and says when the one chosen has gone", () => {
    const model = shop();
    model.objectives = [
      { id: "wait", ...GOAL },
      { id: "busy", ...GOAL },
    ];
    expect(objectiveOf(model, NEW_SEARCH)).toBe("wait");
    expect(searchMissing(model, NEW_SEARCH)).toBeNull();
    model.objectives = [{ id: "wait", ...GOAL }];
    expect(searchMissing(model, { ...NEW_SEARCH, objective: "busy" })).toEqual({
      at: "objective",
      text: "The model no longer has the objective busy: choose another.",
    });
  });

  it("keeps what another client changes while the form is open", () => {
    const model = shop();
    const draft = draftWith({ tills: { min: "2" } });
    model.parameters = { tills: { value: 2, type: "integer", min: 1, max: 9 } };
    expect(rangesOf(model, draft)).toEqual([["tills", { ticked: true, min: "2", max: "9" }]]);
    // What was typed is not dropped without a word.
    model.parameters = { other: { value: 2, type: "integer", min: 1, max: 9 } };
    const ticked = draftWith({ tills: { ticked: true, min: "2" } });
    expect(searchMissing(model, ticked)).toEqual({
      at: "min:tills",
      text: "The model no longer has the parameter tills: untick it.",
    });
    expect(searchMissing(model, draftWith({ tills: { ticked: false } }))).toBeNull();
    model.objectives = [{ id: "theirs", metric: "till.utilization", sense: "maximize" }];
    expect(objectiveOf(model, draft)).toBeNull();
    expect(addSearchPlan("base", draftWith({}))(model)?.at(-1)).toMatchObject({
      value: { objective: "objective_1" },
    });
  });

  it.each([
    [5, "integer", "5 min"],
    [5, "number", "9 s"],
    ["5 min", "quantity", "9 1/h"],
    ["5 1/h", "quantity", "9 min"],
    ["5 min", "quantity", "1e305 h"],
    [10000000001, "integer", "10000000000"],
  ])("refuses a bound of another kind, or below the value (%j, %s, %j)", (value, type, max) => {
    const model = shop();
    model.experiments = [];
    model.parameters = { p: { value, type } } as unknown as NonNullable<Model["parameters"]>;
    const draft = {
      ...NEW_SEARCH,
      goal: GOAL,
      ranges: new Map([["p", { ticked: true, min: "0", max }]]),
    };
    expect(searchMissing(model, draft)?.at).toBe("max:p");
  });

  it.each([
    ["till.utilization", "5 min", "a plain number"],
    ["exit.throughput", "30 min", "a rate, such as 30 per hour"],
    ["till.wait.mean", "30/h", "a time, such as 5 min"],
  ])("refuses a limit of another kind than its metric (%s, %s)", (metric, value, kind) => {
    const limit = { metric, op: "<=", value, unit: limitUnits(metric)?.[0] ?? "" };
    expect(missing({}, { limit })).toEqual({
      at: "value",
      text: `“${value}” cannot be the limit: give ${kind}.`,
    });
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
      "“1 fortnight” cannot be the Min of service: give a time, such as 5 min.",
    ],
  ])("says what is wrong with a range (%j)", (ranges, at, text) => {
    expect(missing(ranges as Record<string, Partial<Range>>)).toEqual({ at, text });
  });

  it("compares times whatever their units", () => {
    expect(missing({ service: { ticked: true, min: "1.5 min", max: "0.1 h" } })).toBeNull();
    expect(missing({ service: { ticked: true, min: "60", max: "90" } })).toBeNull();
  });

  it("says when the model no longer has a result that was chosen", () => {
    const text = "The model no longer has the result shed: average wait: choose another.";
    const metric = "shed.wait.mean";
    expect(missing({}, { goal: { ...GOAL, metric } })).toEqual({ at: "metric", text });
    const limit = { metric, op: "<=", value: "5", unit: "min" };
    expect(missing({}, { limit })).toEqual({ at: "limit-metric", text });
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
    expect(searchedInScenarios(base, tickedNames(shop(), draftWith({})))).toEqual({
      scenarios: ["busy"],
      names: ["tills"],
    });
    const unticked = tickedNames(shop(), draftWith({ tills: { ticked: false } }));
    expect(searchedInScenarios(base, unticked)).toEqual({
      scenarios: [],
      names: [],
    });
  });
});

it("gives a limit the units of its metric", () => {
  expect(limitUnits("till.wait.p95")).toContain("min");
  expect(limitUnits("exit.cycle_time.mean")).toContain("min");
  // An item type's measure is given as the measure is, whatever the type's name (issue 1164).
  expect(limitUnits("till.bread.wait.p95")).toContain("min");
  expect(limitUnits("exit.wait.throughput")).toContain("1/h");
  expect(limitUnits("exit.wait.count")).toBeNull();
  expect(limitUnits("till.bread.wait.within_target")).toBeNull();
  expect(limitUnits("exit.throughput")).toContain("1/h");
  expect(limitUnits("till.wait.within_target")).toBeNull();
  expect(limitUnits("model.wip.mean")).toBeNull();
  const all = Object.values(componentTypes)
    .flatMap((type) => [
      ...(type.metrics as string[]),
      ...Object.values<string[]>(type.metrics_with),
    ])
    .flat();
  const timed = new Set(all.filter((name) => limitUnits(`x.${name}`)?.includes("min")));
  // Every statistic of a time, in seconds in the results (spec 2; the service's MEASURE_KINDS).
  const spread = ["mean", "p50", "p90", "p95", "max"];
  expect(timed).toEqual(
    new Set(["wait", "cycle_time", "time"].flatMap((of) => spread.map((each) => `${of}.${each}`))),
  );
  expect(all.filter((name) => limitUnits(`x.${name}`)?.includes("1/h"))).toContain("rate");
});
