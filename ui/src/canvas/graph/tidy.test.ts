/** Tidy: the places the layout gives, for what is not there yet (issue 817). */
import { describe, expect, it } from "vitest";
import type { Component, Model } from "../../api/types";
import { agentsGraph } from "../notations/agents/graph";
import { processGraph } from "../notations/process/graph";
import { tidied } from "./tidy";

const server = (id: string, ui?: Component["ui"]): Component => ({
  id,
  type: "server",
  params: {},
  ...(ui === undefined ? {} : { ui }),
});
const line = (...parts: Component[]): Model => ({
  components: parts,
  connections: [{ from: "a.out", to: "b.in" }],
});

describe("tidied", () => {
  it("gives the new place of what the layout would put elsewhere, and of nothing else", () => {
    const laid = processGraph.places(line(server("a"), server("b")));
    const { x, y } = laid.get("a") ?? { x: 0, y: 0 };
    const moved = tidied(processGraph, line(server("a", { x, y }), server("b", { x: 900, y: 7 })));
    expect([...moved.keys()]).toEqual(["b"]);
    expect(moved.get("b")).toMatchObject({ x: laid.get("b")?.x, y: laid.get("b")?.y });
  });

  it("has nothing to do where every item is in its place, held or not", () => {
    expect(tidied(processGraph, line(server("a"), server("b"))).size).toBe(0);
  });

  it("keeps a size the user gave, and lays the states out inside it", () => {
    const people: Component = {
      id: "people",
      type: "population",
      params: { count: 10, states: ["well", "ill"], initial: {} },
      ui: { x: 700, y: 300, width: 900, height: 500, states: { ill: { x: 30, y: 400 } } },
    };
    const model: Model = { domain: "agent", components: [people] };
    const moved = tidied(agentsGraph, model);
    expect(moved.size).toBe(2);
    const [edit] = agentsGraph.moves(model, moved);
    expect(edit).toMatchObject({ edit: "set_ui", ui: { width: 900, height: 500 } });
  });
});
