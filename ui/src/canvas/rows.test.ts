/** Where a write takes each row (`rows.ts`; issue 795): read from its edits, never guessed. */
import { describe, expect, it } from "vitest";
import type { Edit, Model } from "../api/types";
import { GONE, rowPlaces, UNKNOWN, undone } from "./rows";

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
