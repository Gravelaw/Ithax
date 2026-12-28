/** The sets and tables of an indexed plan as the Table view changes them (`data.ts`; issue 118). */
import { describe, expect, it } from "vitest";
import type { Edit, Model } from "../../../api/types";
import { edited } from "../../../test/fakeModel";
import { valueAt } from "../../model";
import {
  addMembers,
  boundTables,
  cellEdits,
  emptyCellPath,
  emptyCells,
  grownBy,
  layoutOf,
  memberName,
  nameTaken,
  planSets,
  planTable,
  removeMember,
  renameMembers,
  rowAt,
  rowCount,
  rowOf,
  segmentsOf,
} from "./data";

/** Flows between towns: an alias, tables over none to three sets, and names in every place. */
function flows(): Model {
  return {
    format_version: "0.7",
    domain: "optimization",
    sets: { towns: ["north", "park"], to: { alias: "towns" }, goods: ["ore", "coal"] },
    tables: {
      need: { over: ["towns"], values: { north: 1, park: 2 } },
      way: { over: ["towns", "to"], values: { north: { north: 0, park: 5 }, park: { north: 6 } } },
      load: {
        over: ["towns", "to", "goods"],
        values: { north: { park: { ore: 1, coal: 2 } }, park: {} },
      },
      fee: { over: [], values: 3 },
      price: { over: ["goods"], values: { ore: 8, coal: 9 } },
    },
    variables: [
      { id: "ship", type: "continuous", over: ["towns", "goods"] },
      { id: "north", type: "continuous" },
    ],
    objective: { sense: "minimize", linear: { "ship[north,ore]": 2, north: 1 } },
    constraints: [
      { id: "a", linear: { "ship[park,coal]": 1, "ship[north,coal]": 4 }, op: "<=", rhs: 1 },
      {
        id: "b",
        expression: { op: "*", args: [{ variable: "ship[north,ore]" }, { variable: "north" }] },
        op: "<=",
        rhs: 1,
      },
    ],
  } as unknown as Model;
}

const made = (model: Model, edits: Edit[] | null): Model => edited(model, edits ?? []);
/** What the model has at a path. */
const at = (model: Model, path: string) => valueAt(model, segmentsOf(path));
const text = (model: Model) => JSON.stringify(model);

describe("a member of a set", () => {
  it("is renamed in its set, the tables, the coefficients and the expressions", () => {
    const before = flows();
    const after = made(before, renameMembers(before, "towns", new Map([[0, "south"]])));
    const expected = text(before)
      .replaceAll('"north":{', '"south":{')
      .replaceAll('"north":0', '"south":0')
      .replaceAll('"north":6', '"south":6')
      .replaceAll('{"north":1,"park":2}', '{"south":1,"park":2}')
      .replaceAll('["north",', '["south",')
      .replaceAll("[north,", "[south,");
    // The decision that happens to be called north keeps its name; the order stays.
    expect(text(after)).toBe(expected);
    expect(after.variables).toEqual(before.variables);
    const goals = { objectives: [{ sense: "minimize", linear: { "ship[north,ore]": 1 } }] };
    expect(
      renameMembers({ ...before, trade_off: goals }, "towns", new Map([[0, "south"]])),
    ).toContainEqual({
      edit: "set_path",
      path: "/trade_off/objectives/0/linear",
      value: { "ship[south,ore]": 1 },
    });
    expect(made(after, renameMembers(after, "towns", new Map([[0, "north"]])))).toEqual(before);
  });

  it("swaps names with another in one change", () => {
    const before = flows();
    const swapped = new Map([
      [0, "park"],
      [1, "north"],
    ]);
    const after = made(before, renameMembers(before, "towns", swapped));
    expect(at(after, "/tables/need/values")).toEqual({ park: 1, north: 2 });
    expect(at(after, "/constraints/0/linear")).toEqual({
      "ship[north,coal]": 1,
      "ship[park,coal]": 4,
    });
  });

  it("goes with its numbers and coefficients, and an expression that names it stays", () => {
    const before = flows();
    const after = made(before, removeMember(before, "towns", 0));
    expect(at(after, "/sets/towns")).toEqual(["park"]);
    expect(at(after, "/tables/way/values")).toEqual({ park: {} });
    expect(at(after, "/tables/load/values")).toEqual({ park: {} });
    expect(at(after, "/objective/linear")).toEqual({ north: 1 });
    expect(at(after, "/constraints/0/linear")).toEqual({ "ship[park,coal]": 1 });
    expect(at(after, "/constraints/1")).toEqual(at(before, "/constraints/1"));
  });

  it("is added after the last, and its numbers are left to fill in", () => {
    const before = flows();
    const after = made(before, addMembers(before, "towns"));
    expect(at(after, "/sets/towns")).toEqual(["north", "park", "town_3"]);
    expect(after.tables).toEqual(before.tables);
    expect(emptyCells(after, planTable(after, "need"))).toBe(1);
    expect(grownBy(before, after)).toBe("/sets/towns/2");
    expect(grownBy(before, before)).toBeNull();
  });

  it("takes a name as a person writes it, and not one that another has", () => {
    expect(memberName(" New York ", "towns")).toBe("new_york");
    expect(memberName("2nd", "towns")).toBe("town_2nd");
    expect(nameTaken(flows(), "towns", 0, "park")).toBe("Another member of towns is called park.");
    expect(nameTaken(flows(), "towns", 1, "park")).toBeNull();
  });

  it("is read whatever the file holds", () => {
    for (const sets of [undefined, null, 3, [], { a: null, b: [1, "x"], c: { alias: 4 } }]) {
      const model = { ...flows(), sets } as unknown as Model;
      expect(() => planSets(model)).not.toThrow();
      expect(planTable(model, "need").axes).toBeNull();
    }
    const model = { sets: { b: [1, "x"], __proto__: ["y"] } } as unknown as Model;
    expect(planSets(model)[0]?.members).toEqual([{ index: 1, name: "x" }]);
  });
});

describe("a table", () => {
  it("has a row for each combination of all its sets but the last", () => {
    const { axes } = planTable(flows(), "load");
    const layout = layoutOf(axes ?? []);
    expect(rowCount(layout)).toBe(4);
    expect([0, 1, 2, 3].map((at) => rowAt(layout, at).join())).toEqual([
      "north,north",
      "north,park",
      "park,north",
      "park,park",
    ]);
    expect(rowOf(layout, ["park", "north", "ore"])).toBe(2);
    expect(rowOf(layout, ["mill", "north"])).toBe(-1);
    // One set is read down, and no set is one number.
    expect(layoutOf(planTable(flows(), "need").axes ?? [])).toEqual({
      down: [["north", "park"]],
      across: null,
    });
    expect(rowCount(layoutOf([]))).toBe(1);
  });

  it("counts and finds what is to fill in", () => {
    const model = flows();
    expect(emptyCells(model, planTable(model, "load"))).toBe(6);
    expect(emptyCells(model, planTable(model, "fee"))).toBe(0);
    expect(emptyCellPath(model, "/tables/load/values/park")).toBe(
      "/tables/load/values/park/north/ore",
    );
    expect(emptyCellPath(model, "/tables/way/values/park")).toBe("/tables/way/values/park/park");
    expect(emptyCellPath(model, "/tables/need/values/north")).toBe("/tables/need/values/north");
    expect(emptyCellPath(model, "/constraints/0")).toBe("/constraints/0");
  });

  it("takes a number in a cell, with the levels above it, and gives it up", () => {
    const model = flows();
    expect(cellEdits(model, "need", ["park"], "7")).toEqual([
      { edit: "set_path", path: "/tables/need/values/park", value: 7 },
    ]);
    expect(cellEdits(model, "need", ["park"], "2")).toBeNull();
    expect(cellEdits(model, "need", ["park"], " ")).toEqual([
      { edit: "remove_path", path: "/tables/need/values/park" },
    ]);
    const deep = made(model, cellEdits(model, "load", ["park", "north", "ore"], "4"));
    expect(at(deep, "/tables/load/values")).toEqual({
      north: { park: { ore: 1, coal: 2 } },
      park: { north: { ore: 4 } },
    });
    expect(cellEdits(model, "fee", [], "")).toBeNull();
    expect(cellEdits(model, "fee", [], "4")).toEqual([
      { edit: "set_path", path: "/tables/fee/values", value: 4 },
    ]);
  });

  it("may bound a decision over its sets", () => {
    expect(boundTables(flows(), ["towns", "goods"])).toEqual(["need", "fee", "price"]);
  });
});
