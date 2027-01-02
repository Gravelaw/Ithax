/**
 * The Experiment screen's plans (spec 3 "Model edits"), built from the model shown.
 */
import { describe, expect, it } from "vitest";
import type { ComponentType, Model } from "../api/types";
import { scenariosOf, searchable, searchedBy } from "../canvas/model";
import componentTypeFixture from "../test/component-types.json";
import { coffeeShop } from "../test/fakeModel";
import {
  addScenarioPlan,
  addWrittenPlan,
  appendPlan,
  clearFieldPlan,
  experimentPointer,
  isAsWritten,
  metricNames,
  moveScenarioPlan,
  nextName,
  parameterKind,
  renameObjectivePlan,
  renameScenarioPlan,
  roundedIn,
  scenarioColumns,
  scenarioValuePlan,
  searchOptionsPlan,
  searchPlan,
  selectionNote,
  setFieldPlan,
  typedValue,
} from "./experiment";

const componentTypes = componentTypeFixture as unknown as Record<string, ComponentType>;

function withScenarios(): Model {
  const model = coffeeShop();
  model.parameters = {
    tills: { value: 1, type: "integer", min: 1, max: 5 },
    service: { value: "1.5 min", type: "quantity" },
  };
  model.experiments = [
    { id: "base", length: "8 h", replications: 30 },
    {
      id: "busy",
      length: "8 h",
      scenarios: [
        { id: "one", set: { tills: 1 } },
        { id: "two", set: { tills: 2, service: "1 min" } },
      ],
      search: { objective: "wait", variables: ["tills"] },
    },
  ];
  model.objectives = [{ id: "wait", metric: "till.wait.mean", sense: "minimize" }];
  return model;
}

describe("experiment fields", () => {
  it("types a time as text and a number by spec 1's grammar", () => {
    expect(typedValue("quantity", " 200 h ")).toBe("200 h");
    expect(typedValue("integer", "30")).toBe(30);
    expect(typedValue("number", "0.9")).toBe(0.9);
    // Text that is not a number goes as typed, so the service says what is wrong.
    expect(typedValue("integer", "thirty")).toBe("thirty");
    // A whole number the interface cannot hold exactly is never rounded.
    expect(typedValue("integer", "9223372036854775807")).toBe("9223372036854775807");
    expect(typedValue("integer", "9007199254740991")).toBe(9007199254740991);
  });

  it("sets one field of the experiment shown, and nothing for one that is gone", () => {
    const model = withScenarios();
    expect(setFieldPlan("base", "seed", 12345)(model)).toEqual([
      { edit: "set_experiment", id: "base", seed: 12345 },
    ]);
    expect(setFieldPlan("gone", "seed", 1)(model)).toBeNull();
  });

  it("clears a field with remove_experiment_field (issue 262)", () => {
    const model = withScenarios();
    expect(clearFieldPlan("base", "replications")(model)).toEqual([
      { edit: "remove_experiment_field", id: "base", field: "replications" },
    ]);
    expect(clearFieldPlan("base", "seed")(model)).toBeNull();
    expect(clearFieldPlan("gone", "seed")(model)).toBeNull();
  });

  it("names a new item one more than the highest number of its form", () => {
    expect(nextName([], "objective")).toBe("objective_1");
    expect(nextName(["objective_2", "objective_x", "other_7"], "objective")).toBe("objective_3");
  });

  it("counts the entries of a file that cannot be read, which its pointers do too (issue 758)", () => {
    const model = withScenarios();
    (model as { experiments: unknown }).experiments = [null, ...(model.experiments ?? [])];
    expect(experimentPointer(model, "busy")).toBe("/experiments/2");
    expect(renameObjectivePlan(0, "queue")(model)).toContainEqual({
      edit: "set_path",
      path: "/experiments/2/search/objective",
      value: "queue",
    });
  });

  it("points at the first experiment of an id", () => {
    expect(experimentPointer(withScenarios(), "busy")).toBe("/experiments/1");
    expect(experimentPointer(withScenarios(), "none")).toBeNull();
  });
});

describe("scenarios", () => {
  it("shows a column for every parameter and any other name a set holds", () => {
    const model = withScenarios();
    const scenarios = scenariosOf(model.experiments?.[1]);
    expect(scenarios.map((item) => item.id)).toEqual(["one", "two"]);
    expect(scenarioColumns(model, scenarios)).toEqual(["tills", "service"]);
    expect(scenarioColumns(model, [{ id: "x", set: { unknown: 1, constructor: 2 } }])).toEqual([
      "tills",
      "service",
      "unknown",
      "constructor",
    ]);
    expect(scenariosOf(undefined)).toEqual([]);
    expect(scenariosOf({ id: "a", scenarios: [null, { id: 1 }, { id: "b", set: {} }] })).toEqual([
      { id: "b", set: {} },
    ]);
  });

  it("writes a parameter's value by its type", () => {
    const model = withScenarios();
    expect(parameterKind(model, "service")).toBe("quantity-parameter");
    expect(parameterKind(model, "tills")).toBe("integer");
    expect(parameterKind(model, "constructor")).toBe("number");
    expect(typedValue(parameterKind(model, "service"), "2 min")).toBe("2 min");
  });

  it("changes one value and keeps the rest of the set; an empty cell leaves it out", () => {
    const model = withScenarios();
    expect(scenarioValuePlan("busy", "two", "tills", 3)(model)).toEqual([
      {
        edit: "set_scenario",
        experiment_id: "busy",
        id: "two",
        set: { tills: 3, service: "1 min" },
      },
    ]);
    expect(scenarioValuePlan("busy", "two", "service", undefined)(model)).toEqual([
      { edit: "set_scenario", experiment_id: "busy", id: "two", set: { tills: 2 } },
    ]);
    // Leaving out what the set does not hold sends nothing.
    expect(scenarioValuePlan("busy", "one", "service", undefined)(model)).toBeNull();
    expect(scenarioValuePlan("busy", "gone", "tills", 1)(model)).toBeNull();
    // A parameter named like an Object property is an ordinary name.
    const named = scenarioValuePlan("busy", "one", "constructor", 4)(model);
    expect(JSON.parse(JSON.stringify(named))).toEqual([
      { edit: "set_scenario", experiment_id: "busy", id: "one", set: { tills: 1, constructor: 4 } },
    ]);
  });

  it("finds the value a batch would send back rounded, and no other (review)", () => {
    const model = withScenarios();
    const busy = model.experiments?.[1] as unknown as { scenarios: unknown[] };
    const large = { id: "large", set: { tills: 2 ** 53 } };
    busy.scenarios = [
      { id: "one", set: { tills: 2 ** 53 - 1, service: "9007199254740993 s" } },
      large,
      { id: "last", set: {} },
    ];
    expect(roundedIn(renameScenarioPlan("busy", "one", "uno")(model))).toBe("tills");
    expect(roundedIn(moveScenarioPlan("busy", 0, 2)(model))).toBe("tills");
    expect(roundedIn(addWrittenPlan("busy")(model))).toBe("tills");
    expect(roundedIn(scenarioValuePlan("busy", "large", "service", "1 min")(model))).toBe("tills");
    // The value typed is not one sent back, and a scenario not sent again keeps its own.
    expect(
      roundedIn(scenarioValuePlan("busy", "large", "tills", 1e300)(model), "tills"),
    ).toBeNull();
    expect(roundedIn(renameScenarioPlan("busy", "last", "end")(model))).toBeNull();
    expect(roundedIn(null)).toBeNull();
    large.set.tills = -(2 ** 53);
    expect(roundedIn(addWrittenPlan("busy")(model))).toBe("tills");
  });

  it("adds a scenario with an empty set, never over one of the same id", () => {
    const model = withScenarios();
    expect(addScenarioPlan("base", "faster")(model)).toEqual([
      { edit: "set_scenario", experiment_id: "base", id: "faster", set: {} },
    ]);
    expect(addScenarioPlan("busy", "one")(model)).toBeNull();
    expect(addScenarioPlan("gone", "x")(model)).toBeNull();
  });
});

describe("objectives, constraints and the search", () => {
  it("knows a scenario that changes nothing, whatever unit it writes a time in", () => {
    const model = withScenarios();
    const written = (set: Record<string, unknown>) => isAsWritten(model, { id: "x", set });
    expect(written({})).toBe(true);
    expect(written({ tills: 1, service: "1.5 min" })).toBe(true);
    expect(written({ service: "90 s" })).toBe(true);
    expect(written({ tills: 1, service: "2 min" })).toBe(false);
    expect(written({ gone: 1 })).toBe(false);
  });

  it.each([
    ["1.1 h", "66 min", true],
    ["0.55 h", "33 min", true],
    ["24 1/d", "1 1/h", true],
    ["60 1/h", "1 1/min", true],
    ["0.1 1/s", "360 1/h", true],
    ["1.50e1 min", "900 s", true],
    ["0 h", "-0 s", true],
    ["0.1 h", "0.10000000000000000001 h", false],
    ["1e-400 s", "0 s", false],
    ["1e99999999999999999999 s", "1e99999999999999999998 s", false],
    ["25 1/d", "1 1/h", false],
    ["0 s", "0 1/s", false],
    ["1 h", "1 1/h", false],
    ["1 hour", "60 min", false],
  ])("compares the decimals as written: %s against %s is %s", (one, other, same) => {
    const model = withScenarios();
    for (const [value, service] of [
      [one, other],
      [other, one],
    ]) {
      model.parameters = { service: { value, type: "quantity" } };
      expect(isAsWritten(model, { id: "x", set: { service } })).toBe(same);
    }
  });

  it("adds the model as written first, under a name not taken, keeping the others", () => {
    const model = withScenarios();
    const busy = model.experiments?.[1] as unknown as { scenarios: unknown[] };
    const at = { experiment_id: "busy" };
    const others = [{ id: "baseline", set: { tills: 2 } }];
    busy.scenarios = others;
    expect(addWrittenPlan("busy")(model)).toEqual([
      { edit: "remove_scenario", ...at, id: "baseline" },
      { edit: "set_scenario", ...at, id: "baseline_2", set: {} },
      { edit: "set_scenario", ...at, ...others[0] },
    ]);
    // Scenarios that edits cannot name apart are left where they are.
    busy.scenarios = [...others, ...others];
    expect(addWrittenPlan("busy")(model)).toEqual([
      { edit: "set_scenario", ...at, id: "baseline_2", set: {} },
    ]);
    expect(addWrittenPlan("gone")(model)).toBeNull();
  });

  it("leaves to the search what it changes, out of the options (issue 824)", () => {
    const model = withScenarios();
    const busy = model.experiments?.[1] as Record<string, unknown>;
    const at = { experiment_id: "busy" };
    expect(searchedBy(model, model.experiments?.[0])).toEqual([]);
    expect(searchedBy(model, model.experiments?.[1])).toEqual(["tills"]);
    expect(searchOptionsPlan("busy")(model)).toEqual([
      { edit: "set_scenario", ...at, id: "one", set: {} },
      { edit: "set_scenario", ...at, id: "two", set: { service: "1 min" } },
    ]);
    // Options that only the search told apart are one, and that one is the model as written.
    busy.scenarios = [
      { id: "one", set: { tills: 1 } },
      { id: "two", set: { tills: 2 } },
    ];
    busy.search = { objective: "wait" };
    expect(searchOptionsPlan("busy")(model)).toEqual([
      { edit: "remove_scenario", ...at, id: "one" },
      { edit: "remove_scenario", ...at, id: "two" },
    ]);
    // One that the search leaves alone is not sent again.
    busy.scenarios = [
      { id: "fast", set: { service: "1 min" } },
      { id: "two", set: { tills: 2 } },
      { id: "same", set: { tills: 3, service: "60 s" } },
    ];
    expect(searchOptionsPlan("busy")(model)).toEqual([
      { edit: "set_scenario", ...at, id: "two", set: {} },
      { edit: "remove_scenario", ...at, id: "same" },
    ]);
    expect(searchOptionsPlan("base")(model)).toBeNull();
    expect(searchOptionsPlan("gone")(model)).toBeNull();
  });

  it("lists the metrics of each block's type, and the model's", () => {
    const names = metricNames(coffeeShop(), componentTypes);
    expect(names).toContain("till.state.blocked");
    expect(names).toContain("exit.cycle_time.p95");
    const isMore = /\.state\.|\.p\d\d$|(wait|time)\.max$/;
    expect(names.filter((name) => !isMore.test(name))).toEqual([
      "arrivals.created",
      "arrivals.discarded",
      "till.wait.mean",
      "till.utilization",
      "till.utilization.working",
      "till.availability",
      "till.scheduled_fraction",
      "till.queue_length.mean",
      "till.queue_length.max",
      "till.reneged",
      "exit.throughput",
      "exit.cycle_time.mean",
      "exit.count",
      "exit.items",
      "model.wip.mean",
      "model.wip.start",
      "model.wip.end",
    ]);
  });

  it("lists the share within a target only where there is one (issue 819)", () => {
    const model = coffeeShop();
    const share = "till.wait.within_target";
    expect(metricNames(model, componentTypes)).not.toContain(share);
    const till = (model.components as { id: string; params: Record<string, unknown> }[])[1];
    if (till !== undefined) till.params.wait_target = "4 min";
    expect(metricNames(model, componentTypes)).toContain(share);
  });

  it("lists what a measure block reports by what it measures (issue 1172)", () => {
    const names = (params: Record<string, unknown>) =>
      metricNames({ components: [{ id: "m", type: "measure", params }] }, componentTypes)
        .filter((name) => name.startsWith("m."))
        .map((name) => name.slice(2));
    expect(names({})).toEqual(["passed", "rate"]);
    expect(names({ value: "size", since: "n", time_target: "5 min" })).toEqual([
      ...["passed", "rate", "time.within_target"],
      ...["value.mean", "value.min", "value.max", "value.total"],
      ...["time.mean", "time.p50", "time.p90", "time.p95", "time.max"],
    ]);
  });

  it("lists the measures of each item type (issue 1164)", () => {
    const model = coffeeShop();
    const blocks = model.components as { params: Record<string, unknown> }[];
    const types = { attribute: "product", each: { bread: { equals: 1 }, cake: { equals: 2 } } };
    for (const block of blocks.slice(1)) block.params.types = types;
    const names = metricNames(model, componentTypes);
    expect(names).toEqual(
      expect.arrayContaining([
        "till.state.setup",
        "till.bread.wait.mean",
        "till.cake.wait.p95",
        "exit.cake.throughput",
      ]),
    );
    expect(names).not.toContain("till.bread.wait.within_target");
    expect(names).not.toContain("till.bread.utilization");
  });

  it("appends to a list, creating it when absent", () => {
    const model = withScenarios();
    const item = { id: "c", metric: "till.utilization", op: "<=", value: 0.85 };
    expect(appendPlan("objectives", item)(model)).toEqual([
      { edit: "set_path", path: "/objectives/-", value: item },
    ]);
    expect(appendPlan("constraints", item)(model)).toEqual([
      { edit: "set_path", path: "/constraints", value: [item] },
    ]);
  });

  it("sets and removes inside an experiment's search, sending nothing for what is absent", () => {
    const model = withScenarios();
    expect(searchPlan("busy", ["budget"], 20)(model)).toEqual([
      { edit: "set_path", path: "/experiments/1/search/budget", value: 20 },
    ]);
    expect(searchPlan("busy", ["variables"], undefined)(model)).toEqual([
      { edit: "remove_path", path: "/experiments/1/search/variables" },
    ]);
    expect(searchPlan("busy", ["budget"], undefined)(model)).toBeNull();
    expect(searchPlan("base", [], { objective: "wait" })(model)).toEqual([
      { edit: "set_path", path: "/experiments/0/search", value: { objective: "wait" } },
    ]);
    expect(searchPlan("base", [], undefined)(model)).toBeNull();
    expect(searchPlan("gone", [], undefined)(model)).toBeNull();
  });

  it("lists the parameters a search can vary: those with a min and a max", () => {
    expect(searchable(withScenarios())).toEqual(["tills"]);
  });

  it("renames an objective with every search that names it", () => {
    const model = withScenarios();
    expect(renameObjectivePlan(0, "queue")(model)).toEqual([
      { edit: "set_path", path: "/objectives/0/id", value: "queue" },
      { edit: "set_path", path: "/experiments/1/search/objective", value: "queue" },
    ]);
    expect(renameObjectivePlan(0, "wait")(model)).toBeNull();
    expect(renameObjectivePlan(3, "x")(model)).toBeNull();
    // A name another objective has: only the id, and the service reports the duplicate.
    model.objectives = [
      ...(model.objectives as unknown[]),
      { id: "cost", metric: "x", sense: "minimize" },
    ];
    expect(renameObjectivePlan(0, "cost")(model)).toEqual([
      { edit: "set_path", path: "/objectives/0/id", value: "cost" },
    ]);
  });
});

describe("the search note (issue 417)", () => {
  it("names Kim and Nelson's procedure with a zone and no constraints", () => {
    expect(selectionNote("30 s", false, "30")).toBe(
      "With an indifference zone of 30 s and no constraints, Kim and Nelson's procedure picks " +
        "the best of the settings compared (when there are 2 to 500 of them); it and the " +
        "starting values are then run again with the experiment's 30 repeat runs before the " +
        "result is reported.",
    );
  });

  it("says a sketch preview confirms without KN, whatever the zone (review of pull request 470)", () => {
    expect(selectionNote("30 s", false, "30", true)).toBe(
      "The best candidates are run again with at most 5 repeat runs, as this is a sketch " +
        "preview, before the result is reported. A sketch preview gives no correct-selection " +
        "guarantee; run at Standard fidelity for one.",
    );
  });

  it("says the best candidates are confirmed, and why there is no guarantee", () => {
    expect(selectionNote(null, false, "30")).toBe(
      "The best candidates are run again with the experiment's 30 repeat runs before the " +
        "result is reported. With no indifference zone, the choice carries no guarantee of " +
        "being the best.",
    );
    expect(selectionNote("30 s", true, "10")).toBe(
      "The best candidates are run again with the experiment's 10 repeat runs before the " +
        "result is reported. The model has constraints, so the indifference zone of 30 s is " +
        "not used and the choice carries no guarantee of being the best.",
    );
  });
});
