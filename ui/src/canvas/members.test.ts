/**
 * The members of an indexed plan's sets (issue 118, judge decision on issue 546): each change
 * reaches every table over the set or its alias, and every expanded coefficient name.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { Edit, Model } from "../api/types";
import {
  addMemberPlan,
  cellEdit,
  gridsOf,
  NEW_CELL,
  removeMemberPlan,
  renameMemberPlan,
  setEntries,
} from "./members";

function transport(): Model {
  const file = join(__dirname, "..", "..", "..", "templates", "transport_plan", "model.json");
  return JSON.parse(readFileSync(file, "utf8"));
}

/** The edits applied as the service applies `set_path` and `remove_path`. */
function applied(model: Model, edits: readonly Edit[]): Model {
  const copy = structuredClone(model) as Record<string, unknown>;
  for (const edit of edits) {
    const path = String((edit as { path: string }).path)
      .split("/")
      .slice(1)
      .map((part) => part.replace(/~1/g, "/").replace(/~0/g, "~"));
    let holder = copy as Record<string, unknown>;
    for (const part of path.slice(0, -1)) holder = holder[part] as Record<string, unknown>;
    const last = path.at(-1) ?? "";
    if (edit.edit === "remove_path") delete holder[last];
    else holder[last] = structuredClone((edit as { value: unknown }).value);
  }
  return copy as Model;
}

describe("a set's members", () => {
  it("adds a customer, with a cell in every table over customers, set to 0", () => {
    const model = transport();
    const plan = addMemberPlan(model, "customers", "airport");
    expect(plan?.grown).toEqual(["demand", "cost"]);
    const after = applied(model, plan?.edits ?? []);
    expect((after.sets as Record<string, string[]>).customers).toEqual([
      "city",
      "harbour",
      "park",
      "market",
      "airport",
    ]);
    const tables = after.tables as Record<string, { values: Record<string, unknown> }>;
    expect(tables.demand?.values.airport).toBe(NEW_CELL);
    expect((tables.cost?.values.north as Record<string, number> | undefined)?.airport).toBe(
      NEW_CELL,
    );
    // A table not over customers is not touched, and other cells keep their numbers.
    expect(plan?.edits.map((edit) => (edit as { path: string }).path)).toEqual([
      "/sets/customers",
      "/tables/demand/values",
      "/tables/cost/values",
    ]);
    expect((tables.cost?.values.south as Record<string, number> | undefined)?.market).toBe(3);
    expect(addMemberPlan(model, "customers", "city")).toBeNull();
  });

  it("renames a depot in place, in every table key, and gains no cell", () => {
    const model = transport();
    const plan = renameMemberPlan(model, "depots", "north", "hill");
    expect(plan?.grown).toEqual([]);
    const after = applied(model, plan?.edits ?? []);
    expect((after.sets as Record<string, string[]>).depots).toEqual(["hill", "centre", "south"]);
    const tables = after.tables as Record<string, { values: Record<string, unknown> }>;
    expect(Object.keys(tables.supply?.values ?? {})).toEqual(["hill", "centre", "south"]);
    expect(tables.supply?.values.hill).toBe(300);
    expect(tables.cost?.values.hill).toEqual({ city: 4, harbour: 6, park: 9, market: 5 });
    expect(JSON.stringify({ sets: after.sets, tables: after.tables })).not.toContain("north");
    expect(renameMemberPlan(model, "depots", "north", "south")).toBeNull();
    expect(renameMemberPlan(model, "depots", "east", "west")).toBeNull();
  });

  it("removes a member from every table and every expanded coefficient name", () => {
    const model = transport();
    model.objective = {
      ...(model.objective as object),
      linear: { "ship[north,park]": 2, "ship[south,park]": 1 },
    } as Model["objective"];
    const plan = removeMemberPlan(model, "depots", "north");
    const after = applied(model, plan?.edits ?? []);
    const { sets, tables, objective } = after;
    expect(JSON.stringify({ sets, tables, objective })).not.toMatch(/north/);
    expect((after.objective as { linear: object }).linear).toEqual({ "ship[south,park]": 1 });
    const renamed = applied(
      model,
      renameMemberPlan(model, "customers", "park", "green")?.edits ?? [],
    );
    expect((renamed.objective as { linear: object }).linear).toEqual({
      "ship[north,green]": 2,
      "ship[south,green]": 1,
    });
    expect(removeMemberPlan(model, "depots", "east")).toBeNull();
  });

  it("follows a set through its alias, at every place of a table over both", () => {
    const model: Model = {
      format_version: "0.4",
      domain: "optimization",
      sets: { nodes: ["s", "x"], to: { alias: "nodes" } },
      tables: { cap: { over: ["nodes", "to"], values: { s: { s: 0, x: 5 }, x: { s: 1, x: 0 } } } },
      variables: [{ id: "flow", over: ["nodes", "to"], lower: 0, upper: { $table: "cap" } }],
    } as unknown as Model;
    expect(setEntries(model)).toEqual([
      { id: "nodes", members: ["s", "x"], alias: null },
      { id: "to", members: null, alias: "nodes" },
    ]);
    const renamed = applied(model, renameMemberPlan(model, "to", "x", "t")?.edits ?? []);
    expect((renamed.sets as Record<string, unknown>).nodes).toEqual(["s", "t"]);
    expect((renamed.sets as Record<string, unknown>).to).toEqual({ alias: "nodes" });
    expect((renamed.tables as Record<string, { values: unknown }>).cap?.values).toEqual({
      s: { s: 0, t: 5 },
      t: { s: 1, t: 0 },
    });
    const added = addMemberPlan(model, "nodes", "y");
    const grown = applied(model, added?.edits ?? []);
    expect((grown.tables as Record<string, { values: unknown }>).cap?.values).toEqual({
      s: { s: 0, x: 5, y: 0 },
      x: { s: 1, x: 0, y: 0 },
      y: { s: 0, x: 0, y: 0 },
    });
  });
});

describe("a table's grids", () => {
  it("lays out one, two and three sets, the leading sets naming each grid", () => {
    const model = {
      ...transport(),
      sets: { a: ["a1", "a2"], b: ["b1"], c: ["c1", "c2", "c3"], d: { alias: "c" } },
    } as unknown as Model;
    expect(gridsOf(model, ["c"])).toEqual([{ prefix: [], rows: ["c1", "c2", "c3"], columns: [] }]);
    expect(gridsOf(model, ["a", "d"])).toEqual([
      { prefix: [], rows: ["a1", "a2"], columns: ["c1", "c2", "c3"] },
    ]);
    expect(gridsOf(model, ["a", "b", "c"])).toEqual([
      { prefix: ["a1"], rows: ["b1"], columns: ["c1", "c2", "c3"] },
      { prefix: ["a2"], rows: ["b1"], columns: ["c1", "c2", "c3"] },
    ]);
    expect(gridsOf(model, [])).toEqual([]);
  });

  it("edits one cell with one set_path, its keys escaped", () => {
    expect(cellEdit("cost", ["north", "a/b"], 7)).toEqual({
      edit: "set_path",
      path: "/tables/cost/values/north/a~1b",
      value: 7,
    });
  });
});
