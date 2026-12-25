/** What the stock-and-flow diagram draws of a model (issue 585). */
import { describe, expect, it } from "vitest";
import type { Component, Model } from "../../../api/types";
import { stockFlowGraph as graph } from "./graph";

const part = (id: string, type: string, params: Record<string, unknown>): Component => ({
  id,
  type,
  params,
});
const MODEL: Model = {
  domain: "system_dynamics",
  parameters: { k: { type: "float", value: 0.1 } },
  components: [
    part("bag", "stock", { initial: "level" }),
    part("level", "auxiliary", { equation: "5" }),
    part("out", "flow", { from: "bag", to: null, rate: "$k * bag" }),
    part("lost", "flow", { from: "gone", to: "bag", rate: "1" }),
  ],
};
const NONE = { live: new Map(), removed: [], connections: new Map(), gone: [] };
const nodes = (locked = false) =>
  graph.nodes(MODEL, {}, [], [], null, locked, {}, NONE, null, null);

describe("the stock-and-flow diagram", () => {
  it("draws every item and the cloud of an end outside the model, each named in words", () => {
    const drawn = nodes();
    expect(drawn.map(({ type }) => type)).toEqual(["stock", "auxiliary", "flow", "flow", "cloud"]);
    expect(drawn[4]?.ariaLabel).toBe("Outside the model, where out ends");
    expect(drawn[2]?.ariaLabel).toContain("from bag to outside the model");
    expect(drawn[3]?.data).toMatchObject({
      broken: { from: "Goes from gone, which is no stock" },
    });
  });

  it("holds nothing that moves while the canvas is locked", () => {
    expect(nodes(true).filter(({ draggable }) => draggable !== false)).toEqual([]);
  });

  it("draws a pipe to each end it knows, and links that nobody can change", () => {
    const edges = graph.edges(MODEL, {}, [], false, NONE, null);
    expect(edges.map(({ id }) => id)).toEqual([
      "pipe:out:from",
      "pipe:out:to",
      "pipe:lost:to",
      "link:level>bag",
      "link:bag>out",
    ]);
    expect(edges.filter(({ deletable, selectable }) => deletable || selectable)).toEqual([]);
    expect(edges.find(({ id }) => id === "link:level>bag")?.data).toEqual({ starts: true });
  });

  it("says in words what each item leads to", () => {
    const leads = (id: string) => graph.leadsTo(MODEL, part(id, "", {}), {});
    expect(leads("bag")).toEqual(["out"]);
    expect(leads("out")).toEqual(["outside the model"]);
    expect(leads("level")).toEqual(["bag"]);
  });

  it("takes a stock alone as the end of a flow", () => {
    const takes = (id: string) => graph.between?.takes(MODEL, id, null);
    expect(["bag", "level", "out", "gone"].map(takes)).toEqual([true, false, false, false]);
  });
});
