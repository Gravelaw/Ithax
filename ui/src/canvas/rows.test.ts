/** Where a write takes each row (`rows.ts`; issue 795): read from its edits, never guessed. */
import { describe, expect, it } from "vitest";
import type { Edit, Model } from "../api/types";
import { GONE, matched, movedKeys, NO_ROWS, rowPlaces, scenariosIn, UNKNOWN, undone } from "./rows";

const plan = (...ids: unknown[]): Model => ({ constraints: ids.map((id) => ({ id })) });
const at = "/constraints";

describe("the place of a row after a write of edits", () => {
  const cases: [string, Model, Edit[], Model, number[]][] = [
    [
      "a rename",
      plan("a", "b"),
      [{ edit: "set_path", path: `${at}/1/id`, value: "x" }],
      plan("a", "x"),
      [0, 1],
    ],
    [
      "a rename to a name another has",
      plan("a", "b"),
      [{ edit: "set_path", path: `${at}/1/id`, value: "a" }],
      plan("a", "a"),
      [0, 1],
    ],
    [
      "the removal of the first of one name",
      plan("a", "a", "b"),
      [{ edit: "remove_path", path: `${at}/0` }],
      plan("a", "b"),
      [GONE, 0, 1],
    ],
    [
      "an addition of the same name",
      plan("a", "b"),
      [{ edit: "set_path", path: `${at}/-`, value: { id: "a" } }],
      plan("a", "b", "a"),
      [0, 1],
    ],
    [
      "a removal and a rename",
      plan("a", "b", "c"),
      [
        { edit: "remove_path", path: `${at}/0` },
        { edit: "set_path", path: `${at}/0/id`, value: "a" },
      ],
      plan("a", "c"),
      [GONE, 0, 1],
    ],
    [
      "a value in a row",
      plan("a", "a"),
      [{ edit: "set_path", path: `${at}/1/rhs`, value: 3 }],
      plan("a", "a"),
      [0, 1],
    ],
  ];
  it.each(cases)("follows %s, and its undo", (_, before, edits, after, places) => {
    const found = rowPlaces(before, after, edits);
    expect(found.constraints).toEqual(places);
    const back = undone(found, after).constraints;
    places.forEach((to, from) => {
      if (to >= 0) expect(back[to]).toBe(from);
    });
    expect(back).toHaveLength((after.constraints as unknown[]).length);
  });

  it("follows a block's rename, removal and addition", () => {
    const blocks = (...ids: string[]): Model => ({
      components: ids.map((id) => ({ id, type: "sink", params: {} })),
    });
    const edits: Edit[] = [
      { edit: "rename_component", id: "a", new_id: "x" },
      { edit: "remove_component", id: "b" },
      { edit: "add_component", id: "a", type: "sink", params: {} },
    ];
    const found = rowPlaces(blocks("a", "b", "c"), blocks("x", "c", "a"), edits);
    expect(found.components).toEqual([0, GONE, 1]);
  });
});

describe("the place of a member of a set", () => {
  const sets = (towns: string[]): Model => ({ sets: { towns, to: { alias: "towns" } } });
  const path = "/sets/towns";
  it.each<[string, string[], Edit[], string[], number[]]>([
    [
      "a rename",
      ["a", "b"],
      [
        { edit: "set_path", path: `${path}/0`, value: "x" },
        { edit: "set_path", path: "/tables/need/values", value: { x: 1, b: 2 } },
      ],
      ["x", "b"],
      [0, 1],
    ],
    [
      "two that swap names",
      ["a", "b"],
      [
        { edit: "set_path", path: `${path}/0`, value: "b" },
        { edit: "set_path", path: `${path}/1`, value: "a" },
      ],
      ["b", "a"],
      [0, 1],
    ],
    [
      "a removal and an addition",
      ["a", "b"],
      [
        { edit: "remove_path", path: `${path}/0` },
        { edit: "set_path", path: `${path}/-`, value: "a" },
      ],
      ["b", "a"],
      [GONE, 0],
    ],
  ])("follows %s, and its undo", (_, was, edits, is, places) => {
    const found = rowPlaces(sets(was), sets(is), edits);
    expect(found.sets).toEqual({ towns: places });
    const back = undone(found, sets(is)).sets.towns;
    expect(back).toHaveLength(is.length);
    places.forEach((to, from) => {
      if (to !== GONE) expect(back?.[to]).toBe(from);
    });
  });

  it("is told by name after a write of a whole model, and keeps its key", () => {
    const [before, after] = [sets(["a", "b", "c"]), sets(["c", "a", "new"])];
    const places = rowPlaces(before, after, null);
    expect(places.sets).toEqual({ towns: [1, GONE, 0] });
    const none = rowPlaces(null, before, null);
    const keys = movedKeys(NO_ROWS, none, before, null);
    const [a, , c] = keys.sets.towns ?? [];
    expect(movedKeys(keys, places, after, before).sets.towns?.slice(0, 2)).toEqual([c, a]);
    expect(new Set([...(keys.sets.towns ?? [])]).size).toBe(3);
  });
});

describe("the place of a row after a write of the whole model", () => {
  it.each([
    ["one replaced at its place is gone", plan("steel", "b"), plan("wood", "b"), [GONE, 1]],
    ["another order", plan("a", "b"), plan("b", "a"), [1, 0]],
    ["one of two with one name", plan("a", "a", "b"), plan("a", "b"), [UNKNOWN, UNKNOWN, 1]],
    ["a name two then have", plan("a", "b"), plan("a", "a"), [UNKNOWN, GONE]],
    ["two of one name, unchanged", plan("a", "a"), plan("a", "a"), [0, 1]],
    ["a list that is not one", { constraints: 3 }, plan("a"), []],
  ])("%s", (_, before, after, places) => {
    expect(rowPlaces(before as Model, after, null).constraints).toEqual(places);
  });
});

describe("the rows of a list without edits of its own (issue 872)", () => {
  const rows = (text: string) => [...text].map((capacity) => ({ capacity }));

  it.each([
    ["the first removed", "123", "23", [GONE, 0, 1]],
    ["the last removed", "123", "12", [0, 1, GONE]],
    ["one put back before", "23", "123", [1, 2]],
    ["one added at the end of two alike", "00", "000", [0, 1]],
    ["one changed in its place", "123", "193", [0, 1, 2]],
    ["two changed in their places", "1234", "1894", [0, 1, 2, 3]],
    ["one changed among those alike", "111", "151", [0, 1, 2]],
    ["the only one changed", "1", "5", [0]],
    ["one of two alike removed", "557", "57", [UNKNOWN, UNKNOWN, 1]],
    ["one of three alike removed", "555", "55", [UNKNOWN, UNKNOWN, UNKNOWN]],
    ["one moved down", "123", "231", [2, 0, 1]],
    // A new first row and no more last: the row that was last is not the new one.
    ["another at each end", "234", "123", [1, 2, GONE]],
    ["one removed as another changes", "123", "93", [GONE, GONE, 2 - 1]],
    ["all removed", "12", "", [GONE, GONE]],
  ])("follows them with %s", (_, before, after, places) => {
    expect(matched(rows(before), rows(after))).toEqual(places);
  });

  it("counts the scenarios that the screen can read", () => {
    const shop = (...scenarios: unknown[]) =>
      ({ experiments: [{ id: "base", scenarios }] }) as unknown as Model;
    const of = (id: string) => ({ id, set: {} });
    const [before, after] = [
      shop({ id: "broken" }, of("a"), of("b")),
      shop({ id: "broken" }, of("b")),
    ];
    const keys = movedKeys(NO_ROWS, rowPlaces(null, before, null), before, null);
    const now = movedKeys(keys, rowPlaces(before, after, null), after, before);
    const drawn = keys.inside[scenariosIn("base")];
    expect(drawn).toHaveLength(2);
    expect(now.inside[scenariosIn("base")]).toEqual([drawn?.[1]]);
  });

  it("follows a list of 20,000 rows in time", () => {
    const long = Array.from({ length: 20_000 }, (_, capacity) => ({ capacity }));
    const begun = performance.now();
    expect(
      matched(
        long,
        long.map(({ capacity }) => ({ capacity: capacity + 0.5 })),
      )[9],
    ).toBe(9);
    expect(performance.now() - begun).toBeLessThan(1000); // It took some seconds.
  });

  it("follows a name through a change of what the row holds, and a rename in its place", () => {
    const named = (...ids: string[]) => ids.map((id, at) => ({ id, at }));
    expect(matched(named("a", "b", "c"), named("c", "a", "b"))).toEqual([1, 2, 0]);
    expect(matched(["a", "b", "c"], ["a", "x", "c"])).toEqual([0, 1, 2]);
  });
});
