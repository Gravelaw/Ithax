/** The edits of the actions on a stock-and-flow diagram (issue 585). */
import { describe, expect, it } from "vitest";
import type { Component, Edit, Model } from "../../../api/types";
import {
  addEdits,
  addFlow,
  deleteEdits,
  moveEdits,
  moveEnd,
  placesOf,
  planDelete,
  reverseEdits,
} from "./edits";
import { cloudId, SIZES, stockFlowBoxes } from "./stocks";

type Params = Record<string, unknown>;
const stock = (id: string, x: number, y = 0): Component => ({
  id,
  type: "stock",
  params: { initial: "0" },
  ui: { x, y },
});
const flow = (id: string, params: Params, ui: Params = {}): Component => ({
  id,
  type: "flow",
  params: { rate: "1", ...params },
  ui: { x: 240, y: 0, ...ui },
});
const sd = (...components: Component[]): Model => ({ domain: "system_dynamics", components });

const TWO = sd(stock("bag", 0), stock("body", 480), flow("drip", { from: "bag", to: "body" }));
const AT = { x: 0, y: 0 };
const set = (id: string, end: "from" | "to", value: string | null): Edit => ({
  edit: "set_setting",
  id,
  path: `/${end}`,
  value,
});

describe("adding", () => {
  it("adds a stock with nothing filled in", () => {
    expect(addEdits(sd(), "stock_1", "stock", { at: { x: 16, y: 32 } })).toEqual([
      { edit: "add_component", id: "stock_1", type: "stock", params: {}, ui: { x: 16, y: 32 } },
    ]);
  });

  it("puts a flow halfway between its stocks, clear of what is there", () => {
    const model = sd(stock("bag", 0), stock("body", 960));
    const ends = { from: { item: "bag" }, to: { item: "body" } };
    const [edit] = addFlow(model, "flow_1", "flow", ends, AT);
    if (edit?.edit !== "add_component") throw new Error("no component added");
    expect(edit.params).toEqual({ from: "bag", to: "body" });
    const { x, y } = edit.ui as { x: number; y: number };
    expect(x).toBeGreaterThan(SIZES.stock.width);
    expect(x + SIZES.flow.width).toBeLessThan(960);
    const box = { x, y, ...SIZES.flow };
    for (const other of stockFlowBoxes(model).values()) {
      const apart =
        box.x + box.width <= other.x ||
        other.x + other.width <= box.x ||
        box.y + box.height <= other.y ||
        other.y + other.height <= box.y;
      expect(apart).toBe(true);
    }
  });

  it("keeps the place of a cloud that was chosen, and none of one that was not", () => {
    const from = { at: { x: 160, y: 80 } };
    const [chosen] = addFlow(TWO, "flow_1", "flow", { from, to: { item: "bag" } }, AT);
    expect(chosen).toMatchObject({
      params: { from: null, to: "bag" },
      ui: { from_at: { x: 144, y: 72 } },
    });
    const nowhere = { at: null };
    const [anywhere] = addFlow(TWO, "flow_1", "flow", { from: nowhere, to: nowhere }, AT);
    expect(Object.keys((anywhere as { ui: Params }).ui)).toEqual(["x", "y"]);
  });
});

const editsOf = (moved: ReturnType<typeof moveEnd>) => (moved === "same" ? moved : moved.edits);

describe("changing a flow's ends", () => {
  it("moves an end to a stock, and forgets the cloud's place", () => {
    const model = sd(stock("bag", 0), flow("in", { from: null, to: "bag" }, { from_at: AT }));
    const both = { ...model, components: [...(model.components ?? []), stock("cup", 0)] };
    expect(editsOf(moveEnd(both, "in", "from", { item: "cup" }))).toEqual([
      set("in", "from", "cup"),
      { edit: "set_ui", id: "in", ui: { x: 240, y: 0 } },
    ]);
    const three = sd(...(TWO.components ?? []), stock("cup", 0));
    expect(editsOf(moveEnd(three, "drip", "to", { item: "cup" }))).toEqual([
      set("drip", "to", "cup"),
    ]);
  });

  it("moves an end outside the model, to the place it was let go at", () => {
    const moved = moveEnd(TWO, "drip", "to", { at: { x: 496, y: 332 } });
    expect(editsOf(moved)).toEqual([
      set("drip", "to", null),
      { edit: "set_ui", id: "drip", ui: { x: 240, y: 0, to_at: { x: 480, y: 320 } } },
    ]);
  });

  it("sends nothing for a flow that is gone", () => {
    expect(editsOf(moveEnd(sd(), "drip", "to", { item: "bag" }))).toEqual([]);
  });

  it("sends nothing for an end let go where it was, and refuses a flow to itself", () => {
    const model = sd(stock("bag", 0), stock("cup", 0), flow("in", { from: "bag", to: "cup" }));
    expect(editsOf(moveEnd(model, "in", "from", { item: "bag" }))).toEqual([]);
    expect(moveEnd(model, "in", "from", { item: "cup" })).toBe("same");
    expect(moveEnd(model, "in", "to", { item: "bag" })).toBe("same");
  });

  it("reverses both ends and exchanges the clouds' places", () => {
    expect(reverseEdits(flow("in", { from: null, to: "bag" }, { from_at: AT }))).toEqual([
      set("in", "from", "bag"),
      set("in", "to", null),
      { edit: "set_ui", id: "in", ui: { x: 240, y: 0, to_at: AT } },
    ]);
    // An end that is not set yet stays so, for its issue to say.
    expect(reverseEdits(flow("in", { to: "bag" }))).toEqual([
      set("in", "from", "bag"),
      { edit: "remove_setting", id: "in", path: "/to" },
    ]);
    expect(reverseEdits(flow("in", { from: "bag" }))).toEqual([
      { edit: "remove_setting", id: "in", path: "/from" },
      set("in", "to", "bag"),
    ]);
    expect(reverseEdits(flow("in", {}))).toEqual([]);
  });
});

describe("moving", () => {
  it("gives an item and its cloud their places in one edit, and keeps what else `ui` holds", () => {
    const model = sd(flow("in", { from: null, to: null }, { note: "kept" }), stock("bag", 0));
    const moved = new Map([
      ["in", { x: 16, y: 16 }],
      [cloudId("in", "to"), { x: 320, y: 16 }],
    ]);
    expect(moveEdits(model, moved)).toEqual([
      {
        edit: "set_ui",
        id: "in",
        ui: { note: "kept", x: 16, y: 16, to_at: { x: 320, y: 16 } },
      },
    ]);
  });

  it("moves the first of two components with one id, with its own `ui`", () => {
    const second = flow("in", { from: null, to: null }, { to_at: AT });
    const model = sd(flow("in", { from: null, to: null }), second);
    expect(moveEdits(model, new Map([["in", { x: 8, y: 8 }]]))).toEqual([
      { edit: "set_ui", id: "in", ui: { x: 8, y: 8 } },
    ]);
  });

  it("names the place of each cloud a flow has", () => {
    expect(placesOf(stock("bag", 0)).map(({ words }) => words)).toEqual(["Position"]);
    expect(placesOf(flow("in", { from: null, to: "bag" })).map(({ words }) => words)).toEqual([
      "Position",
      "Position of its start, outside the model",
    ]);
  });
});

describe("deleting", () => {
  const all = { blocks: ["bag"], connections: [] } as unknown as Parameters<typeof planDelete>[1];

  it("names the flows a stock leaves, and detaches them first", () => {
    const plan = planDelete(TWO, all);
    if (plan === null) throw new Error("nothing to delete");
    expect(plan.flows).toEqual(["drip"]);
    const gone: Edit = { edit: "remove_component", id: "bag" };
    expect(deleteEdits(TWO, plan, true).edits).toEqual([set("drip", "from", null), gone]);
    expect(deleteEdits(TWO, plan, false).edits).toEqual([gone]);
  });

  it("detaches both ends of a flow from a stock to itself, and none of a flow deleted too", () => {
    const model = sd(stock("bag", 0), flow("round", { from: "bag", to: "bag" }));
    const plan = planDelete(model, all);
    if (plan === null) throw new Error("nothing to delete");
    expect(deleteEdits(model, plan, true).edits.slice(0, 2)).toEqual([
      set("round", "from", null),
      set("round", "to", null),
    ]);
    const both = planDelete(TWO, { ...all, blocks: ["bag", "drip"] });
    expect(both?.flows).toEqual([]);
    expect(both && deleteEdits(TWO, both, true).edits).toHaveLength(2);
  });

  it("has nothing to delete with nothing selected", () => {
    expect(planDelete(TWO, { ...all, blocks: [] })).toBeNull();
  });
});
