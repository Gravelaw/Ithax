/**
 * "Try a change" (`canvas-interactions.md` "Trying a change"): one batch that makes a field
 * a parameter and adds the option as a scenario, keeping the current model as a baseline.
 */
import { describe, expect, it } from "vitest";
import type { Model } from "../api/types";
import { coffeeShop } from "../test/fakeModel";
import { alongside, isSearched, sharing, triedValue, tryChangeEdits } from "./tryChange";

const plan = {
  component: "till",
  segments: ["service", "mean"],
  kind: "quantity" as const,
  experiment: "base",
  option: "Faster coffee machine",
  tried: "1.2 min",
};

describe("the value tried", () => {
  it("is written as the parameter's type", () => {
    expect(triedValue("quantity", " 1.2 min ")).toBe("1.2 min");
    expect(triedValue("integer", "3")).toBe(3);
  });
});

describe("the batch", () => {
  it("creates the parameter, links the field, keeps a baseline and adds the option", () => {
    expect(tryChangeEdits(coffeeShop(), plan)).toEqual([
      { edit: "set_parameter", id: "till_service_mean", value: "1.5 min", type: "quantity" },
      {
        edit: "set_setting",
        id: "till",
        path: "/service/mean",
        value: { $param: "till_service_mean" },
      },
      { edit: "set_scenario", experiment_id: "base", id: "baseline", set: {} },
      {
        edit: "set_scenario",
        experiment_id: "base",
        id: "faster_coffee_machine",
        set: { till_service_mean: "1.2 min" },
      },
    ]);
  });

  it("adds only the option for a field already linked, to an experiment with scenarios", () => {
    const model = coffeeShop();
    model.experiments = [
      { id: "base", length: "8 h", scenarios: [{ id: "faster_coffee_machine", set: {} }] },
    ];
    expect(
      tryChangeEdits(model, { ...plan, segments: ["capacity"], kind: "integer", tried: "2" }),
    ).toEqual([
      {
        edit: "set_scenario",
        experiment_id: "base",
        id: "faster_coffee_machine_2",
        set: { tills: 2 },
      },
    ]);
  });

  it("turns a search off that would replace the value tried (issue 824)", () => {
    const model = coffeeShop();
    const search = { objective: "wait" };
    model.parameters = { mean: { value: "1.5 min", type: "quantity", min: "1 min", max: "2 min" } };
    model.components = [
      { id: "till", type: "server", params: { service: { mean: { $param: "mean" } } } },
    ];
    model.experiments = [
      { id: "other", length: "8 h" },
      { id: "base", length: "8 h", search },
    ];
    expect(tryChangeEdits(model, plan)?.[0]).toEqual({
      edit: "remove_path",
      path: "/experiments/1/search",
    });
    expect(isSearched(model, "base", { $param: "mean" })).toBe(true);
    // Neither a value of the block's own nor an experiment without the search is searched.
    expect(isSearched(model, "base", "1.5 min")).toBe(false);
    expect(isSearched(model, "other", { $param: "mean" })).toBe(false);
    expect(isSearched(model, null, { $param: "mean" })).toBe(false);
  });

  it("never takes a name in use: a parameter, `default`, or a baseline taken", () => {
    const model: Model = coffeeShop();
    model.parameters = {
      ...model.parameters,
      till_service_mean: { value: "9 min", type: "quantity" },
    };
    const edits = tryChangeEdits(model, { ...plan, option: "default" });
    expect(edits?.[0]).toMatchObject({ id: "till_service_mean_2" });
    expect(edits?.[3]).toMatchObject({ id: "default_2", set: { till_service_mean_2: "1.2 min" } });
  });

  it("keeps every id it makes within spec 1's identifier rule, for a 60-character block id", () => {
    const long = `b${"x".repeat(59)}`;
    const model = coffeeShop();
    const till = model.components?.find((item) => item.id === "till");
    if (till) till.id = long;
    // `<block>_service_mean` is 73 characters: cut to 64, which is taken here, so `_2`.
    const cutName = `${long}_ser`;
    model.parameters = { ...model.parameters, [cutName]: { value: 1, type: "number" } };
    const edits = tryChangeEdits(model, {
      ...plan,
      component: long,
      option: `A ${"very ".repeat(20)}long option`,
    }) as { id?: string; value?: unknown }[];
    const ids = [edits[0]?.id, edits[2]?.id, edits[3]?.id];
    for (const id of ids) expect(id).toMatch(/^[a-z][a-z0-9_]{0,63}$/);
    expect(ids[0]).toBe(`${long}_s_2`);
    expect(edits[1]).toMatchObject({ value: { $param: ids[0] } });
    expect(ids[2]).toHaveLength(64);
  });

  it("sends nothing for a block, experiment or value that is not in the model shown", () => {
    expect(tryChangeEdits(coffeeShop(), { ...plan, component: "gone" })).toBeNull();
    expect(tryChangeEdits(coffeeShop(), { ...plan, experiment: "gone" })).toBeNull();
    expect(tryChangeEdits(coffeeShop(), { ...plan, segments: ["queue_capacity"] })).toBeNull();
  });
});

describe("a capacity that a shift holds back (issue 1035)", () => {
  const bakery = (capacity: unknown, shifts: unknown[], crew?: string): Model => ({
    ...coffeeShop(),
    parameters: { staff: { value: 1, type: "integer" } },
    components: [
      { id: "oven", type: "server", params: capacity === undefined ? {} : { capacity } },
      {
        id: "rota",
        type: "schedule",
        params: { target: "oven", shifts: shifts.map((units) => ({ capacity: units })) },
      },
      ...(crew === undefined
        ? []
        : [{ id: "breaks", type: "failure", params: { target: "oven", crew } }]),
    ],
  });
  const oven = { component: "oven", segments: ["capacity"] };
  const shift = (at: number) => ({ component: "rota", segments: ["shifts", at, "capacity"] });

  it("raises both, each with its own parameter, in the one option", () => {
    const tried = { ...plan, ...oven, kind: "integer" as const, option: "Two ovens", tried: "2" };
    expect(tryChangeEdits(bakery(1, [1]), tried)).toEqual([
      { edit: "set_parameter", id: "oven_capacity", value: 1, type: "integer" },
      {
        edit: "set_setting",
        id: "oven",
        path: "/capacity",
        value: { $param: "oven_capacity" },
      },
      { edit: "set_parameter", id: "rota_shifts_0_capacity", value: 1, type: "integer" },
      {
        edit: "set_setting",
        id: "rota",
        path: "/shifts/0/capacity",
        value: { $param: "rota_shifts_0_capacity" },
      },
      { edit: "set_scenario", experiment_id: "base", id: "baseline", set: {} },
      {
        edit: "set_scenario",
        experiment_id: "base",
        id: "two_ovens",
        set: { oven_capacity: 2, rota_shifts_0_capacity: 2 },
      },
    ]);
    expect(tryChangeEdits(bakery(1, [1]), { ...tried, ...shift(0) })).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ set: { rota_shifts_0_capacity: 2, oven_capacity: 2 } }),
      ]),
    );
  });

  it.each([
    ["the fullest shifts, not a smaller one", bakery(2, [2, 1, 2, 0]), oven, "3", [0, 2]],
    ["all below the block's own", bakery(3, [2, 1]), oven, "4", [0]],
    ["one that has enough already", bakery(1, [3]), oven, "2", []],
    ["nothing for fewer units", bakery(2, [2]), oven, "1", []],
    ["nothing for no number", bakery(1, [1]), oven, "two", []],
    ["spare units a crew moves to", bakery(2, [1], "moves"), oven, "3", []],
    ["a crew that moves, with none spare", bakery(1, [1], "moves"), oven, "2", [0]],
    ["one that is not filled in", bakery(1, [undefined, 1]), oven, "2", [1]],
    ["a crew that stays", bakery(1, [1], "stays"), oven, "2", [0]],
    [
      "a parameter that both use",
      bakery({ $param: "staff" }, [{ $param: "staff" }]),
      oven,
      "2",
      [],
    ],
  ])("finds the shifts: %s", (_name, model, place, tried, shifts) => {
    expect(alongside(model, place, tried)).toEqual(shifts.map(shift));
  });

  it("raises the block for a shift that asks for more, and nothing else for its other settings", () => {
    expect(alongside(bakery(2, [1]), shift(0), "2")).toEqual([]);
    expect(alongside(bakery(2, [2]), shift(0), "3")).toEqual([oven]);
    expect(alongside(bakery(undefined, [1]), shift(0), "2")).toEqual([]);
    expect(alongside(bakery(2, [2]), { ...oven, segments: ["service", "mean"] }, "3")).toEqual([]);
  });

  it("finds what else uses the parameter of a setting that it raises", () => {
    const model = bakery(1, [{ $param: "staff" }, 1]);
    model.components?.push({
      id: "grill",
      type: "server",
      params: { capacity: { $param: "staff" }, service: { dist: "constant", value: "1 min" } },
    });
    expect(sharing(model, shift(0))).toEqual([{ ...oven, component: "grill" }]);
    expect(sharing(model, shift(1))).toEqual([]);
  });
});
