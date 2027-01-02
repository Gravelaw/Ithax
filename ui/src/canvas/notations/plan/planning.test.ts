import { describe, expect, it } from "vitest";
import worded from "../../../../../tests/compat/models/0.23/plan-with-planning-words.json";
import type { Edit, Model } from "../../../api/types";
import { expressionText } from "../../expression";
import { planSets, removeMember, renameMembers } from "./data";
import { readFormula } from "./formula";
import { limitText, renameDecisions } from "./plan";
import {
  addFilter,
  filtersFor,
  keepEdits,
  lagEdits,
  lagText,
  outsideEdits,
  penaltyEdits,
  placesOfTerm,
  planFilters,
  removeFilter,
  whenEdits,
  whenText,
  wordEdits,
  yesNoNames,
} from "./planning";

const model = worded as unknown as Model;
const limits = model.constraints as unknown as { terms: unknown[] }[];
const sets = (path: string, value: unknown): Edit => ({ edit: "set_path", path, value });
const gone = (path: string): Edit => ({ edit: "remove_path", path });

describe("the planning words of a plan (issue 1158)", () => {
  it("reads each limit with its words", () => {
    expect(limits.map((limit) => limitText(limit as never, model))).toEqual([
      "For each months: Σ over plants in working make[plants, months] + stock[months - 1 else opening] + -1 × stock[months] = demand[months]",
      "For each plants × months: when open is no, make[plants, months] ≤ 0",
      "For each months: stock[months] ≤ 10, or overflow_cost for each unit missed",
    ]);
  });

  it("keeps filters out of the sets and lists them on their own", () => {
    expect(planSets(model).map(({ id }) => id)).toEqual(["plants", "months"]);
    const [working] = planFilters(model);
    expect(working?.over).toEqual(["plants", "months"]);
    expect(working?.kept.size).toBe(5);
    expect(filtersFor(model, ["months", "plants"])).toEqual(["working"]);
    expect(filtersFor(model, ["months"])).toEqual([]);
  });

  it("adds a filter of every combination and takes one out, in the order of the sets", () => {
    const [added] = addFilter(model, ["plants"]) ?? [];
    expect(added).toEqual(
      sets("/sets/plants_that_count", { over: ["plants"], members: [["north"], ["south"]] }),
    );
    expect(keepEdits(model, "working", ["south", "jan"], true)).toEqual([
      sets("/sets/working/members", [
        ["north", "jan"],
        ["north", "feb"],
        ["north", "mar"],
        ["south", "jan"],
        ["south", "feb"],
        ["south", "mar"],
      ]),
    ]);
    expect(keepEdits(model, "working", ["south", "jan"], false)).toBeNull();
  });

  it("removes a filter with its name in the terms", () => {
    expect(removeFilter(model, "working")).toEqual([
      gone("/sets/working"),
      gone("/constraints/0/terms/0/where"),
    ]);
  });

  it("sets and takes out the cost of a unit missed", () => {
    expect(penaltyEdits(model, "/constraints/0", "5")).toEqual([
      sets("/constraints/0/soft", { penalty: 5 }),
    ]);
    expect(penaltyEdits(model, "/constraints/0", "overflow_cost")).toEqual([
      sets("/constraints/0/soft", { penalty: { $param: "overflow_cost" } }),
    ]);
    expect(penaltyEdits(model, "/constraints/2", "")).toEqual([gone("/constraints/2/soft")]);
    expect(penaltyEdits(model, "/constraints/0", "")).toBeNull();
  });

  it("offers the yes/no decisions a limit can depend on", () => {
    expect(yesNoNames(model, ["plants", "months"])).toEqual(["open"]);
    expect(yesNoNames(model, ["months"])).toEqual(["open[north]", "open[south]"]);
    expect(whenText(limits[1])).toBe("open is 0");
    expect(whenEdits(model, "/constraints/1", "open is 1")).toEqual([
      sets("/constraints/1/when", { variable: "open", is: 1 }),
    ]);
    expect(whenEdits(model, "/constraints/1", "")).toEqual([gone("/constraints/1/when")]);
  });

  it("reads and changes which member a term reads, with the number before the first", () => {
    const path = "/constraints/0/terms/1";
    expect(placesOfTerm(limits[0]?.terms[1], ["months"])).toEqual([{ set: "months", lag: 1 }]);
    expect(lagEdits(model, path, ["months"], 0, 2)).toEqual([
      sets(`${path}/index`, [{ set: "months", lag: 2 }]),
    ]);
    expect(lagEdits(model, path, ["months"], 0, 0)).toEqual([
      gone(`${path}/index`),
      gone(`${path}/outside`),
    ]);
    expect(lagEdits(model, "/constraints/0/terms/0", ["plants", "months"], 1, -1)).toEqual([
      sets("/constraints/0/terms/0/index", ["plants", { set: "months", lag: -1 }]),
    ]);
    expect(outsideEdits(model, path, "7")).toEqual([sets(`${path}/outside`, 7)]);
    expect(outsideEdits(model, path, "")).toEqual([gone(`${path}/outside`)]);
    expect([0, 1, 2, -1].map(lagText)).toEqual([
      "the same one",
      "the one before",
      "the one 2 before",
      "the one after",
    ]);
  });

  it("changes nothing where the value is there already", () => {
    expect(wordEdits(model, "/variables/0", "or_zero", true)).toBeNull();
    expect(wordEdits(model, "/variables/1", "or_zero", undefined)).toBeNull();
  });

  it("renames and removes a member in the filters too", () => {
    const named = renameMembers(model, "plants", new Map([[1, "west"]])) ?? [];
    const members = named.find((edit) => "path" in edit && edit.path === "/sets/working/members");
    expect(JSON.stringify(members)).toContain('["west","feb"]');
    const left = removeMember(model, "plants", 1) ?? [];
    expect(left).toContainEqual(
      sets("/sets/working/members", [
        ["north", "jan"],
        ["north", "feb"],
        ["north", "mar"],
      ]),
    );
  });

  it("keeps a limit on the yes/no decision of its member when members are renamed or swapped", () => {
    const named = structuredClone(worded) as unknown as Model;
    const limit = (named.constraints as unknown as Record<string, unknown>[])[2];
    Object.assign(limit ?? {}, { when: { variable: "open[north]", is: 0 } });
    const path = "/constraints/2/when/variable";
    const at = (names: [number, string][]) => renameMembers(named, "plants", new Map(names));
    expect(at([[0, "west"]])).toContainEqual(sets(path, "open[west]"));
    const swap: [number, string][] = [
      [0, "south"],
      [1, "north"],
    ];
    expect(at(swap)).toContainEqual(sets(path, "open[south]"));
    const paths = (removeMember(named, "plants", 0) ?? []).map(
      (edit) => "path" in edit && edit.path,
    );
    expect(paths).not.toContain(path);
  });

  it("renames the yes/no decision that a limit depends on", () => {
    const edits = renameDecisions(model, new Map([[2, "is_open"]]));
    expect(edits).toContainEqual(sets("/constraints/1/when/variable", "is_open"));
  });
});

describe("the planning words in a formula (issue 1158)", () => {
  it.each([
    ["stock[months - 1]", { variable: "stock", index: [{ set: "months", lag: 1 }] }],
    ["stock[months + 2]", { variable: "stock", index: [{ set: "months", lag: -2 }] }],
    [
      "stock[months - 1 else opening]",
      {
        variable: "stock",
        index: [{ set: "months", lag: 1 }],
        outside: { $table: "opening" },
      },
    ],
    [
      "sum(plants in working: make[plants, months])",
      { sum_over: { sets: ["plants"], where: "working", of: { variable: "make" } } },
    ],
  ])("reads %s and writes it so again", (text, tree) => {
    expect(readFormula(model, text, ["months"])).toEqual({ expression: tree });
    expect(expressionText(tree, model)).toBe(text);
  });
});
