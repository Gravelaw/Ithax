/** The palette's filters and order (issue 272; the M9 design review, choice 12). */
import { describe, expect, it } from "vitest";
import type { ComponentType } from "../api/types";
import componentTypes from "../test/component-types.json";
import { paletteGroups } from "./Palette";

const TYPES = componentTypes as unknown as Record<string, ComponentType>;
const ALL = { domain: "process", filter: "", kind: "all", order: "kind", counts: {} } as const;
const shown = (options: Partial<Parameters<typeof paletteGroups>[1]>) =>
  paletteGroups(TYPES, { ...ALL, ...options }).map((group) => [group.label, group.types]);

describe("the palette's groups", () => {
  it("lists the process types by kind, and no other domain's", () => {
    expect(shown({})).toEqual([
      ["Flow", ["source", "sink", "delay", "assign", "measure", "branch"]],
      ["Work", ["server", "queue", "batch", "unbatch", "assemble", "store"]],
      ["Resources", ["resource_pool", "schedule", "opening_hours", "failure"]],
    ]);
  });

  it("filters by kind", () => {
    expect(shown({ kind: "resource" })).toEqual([
      ["Resources", ["resource_pool", "schedule", "opening_hours", "failure"]],
    ]);
    expect(shown({ kind: "other" })).toEqual([]);
  });

  it("filters by text in the name, the id or the description", () => {
    // Those of a server, a schedule, opening hours and a failure speak of pools, so they are found too.
    expect(shown({ filter: "pool" })).toEqual([
      ["Work", ["server"]],
      ["Resources", ["resource_pool", "schedule", "opening_hours", "failure"]],
    ]);
    expect(shown({ filter: "Resource pool" })).toEqual([["Resources", ["resource_pool"]]]);
    // The store's description speaks of stock; its name does not.
    expect(shown({ filter: "stock" }).flatMap(([, types]) => types)).toContain("store");
    expect(shown({ filter: "nothing like it" })).toEqual([]);
    // In a single list too, and the query's spaces do not count.
    expect(shown({ filter: "nothing like it", order: "name" })).toEqual([]);
    expect(shown({ filter: "nothing like it", order: "used" })).toEqual([]);
    expect(shown({ filter: "  pool  " })).toEqual(shown({ filter: "pool" }));
  });

  it("sorts A to Z, and most used in this model first", () => {
    const [byName] = paletteGroups(TYPES, { ...ALL, order: "name" });
    if (byName === undefined) throw new Error("no list");
    expect(byName.label).toBe("A to Z");
    expect(byName.types.slice(0, 3)).toEqual(["assemble", "assign", "batch"]);
    expect(byName.types).toHaveLength(16);
    const counts = { server: 2, sink: 1, source: 1 };
    const [used] = paletteGroups(TYPES, { ...ALL, order: "used", counts });
    if (used === undefined) throw new Error("no list");
    expect(used.label).toBe("Most used");
    expect(used.types.slice(0, 4)).toEqual(["server", "sink", "source", "assemble"]);
    // The kind filter holds in every order.
    expect(shown({ order: "name", kind: "flow" })).toEqual([
      ["A to Z", ["assign", "branch", "delay", "measure", "sink", "source"]],
    ]);
  });
});
