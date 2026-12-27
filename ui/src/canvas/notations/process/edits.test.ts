import { expect, it } from "vitest";
import type { Model } from "../../../api/types";
import { addEdits } from "./edits";

const added = (type: string) =>
  addEdits(
    {} as Model,
    `${type}_1`,
    type,
    { at: { x: 8, y: 16 }, joins: null, moves: new Map() },
    null,
  );

it("gives a new branch the rule that counts items in service, and other blocks nothing", () => {
  const ui = { x: 8, y: 16 };
  expect(added("branch")).toEqual([
    {
      edit: "add_component",
      id: "branch_1",
      type: "branch",
      params: { rule: "least_busy" },
      ui,
    },
  ]);
  expect(added("server")).toEqual([
    { edit: "add_component", id: "server_1", type: "server", params: {}, ui },
  ]);
});
