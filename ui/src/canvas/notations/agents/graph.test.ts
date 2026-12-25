/** What is drawn of an agent model, and where (issue 586). */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { Component, Model } from "../../../api/types";
import { agentsGraph as graph } from "./graph";
import { agentPlaces, drawingOf } from "./populations";

const ROOT = join(__dirname, "../../../../..");
/** Every agent model of the templates, the benchmarks and the examples, by its path. */
const fixtures = ["templates", "benchmarks", "examples"].flatMap((folder) =>
  readdirSync(join(ROOT, folder), { recursive: true, encoding: "utf8" })
    .filter((path) => path.endsWith("model.json"))
    .map((path): [string, Model] => [
      `${folder}/${path}`,
      JSON.parse(readFileSync(join(ROOT, folder, path), "utf8")),
    ])
    .filter(([, model]) => model.domain === "agent"),
);
const NONE = { live: new Map(), removed: [], connections: new Map(), gone: [] };
const nodes = (model: Model, locked = false) =>
  graph.nodes(model, {}, [], [], null, locked, {}, NONE, null, null);
const edges = (model: Model) => graph.edges(model, {}, [], false, NONE, null);
const population = (id: string, states: unknown): Component => ({
  id,
  type: "population",
  params: { count: 2, states },
});
const transition = (id: string, params: Record<string, unknown>): Component => ({
  id,
  type: "transition",
  params,
});

describe("the drawing of an agent model", () => {
  it("has a fixture", () => expect(fixtures.length).toBeGreaterThan(0));

  it.each(fixtures)("draws all of %s, with no two items over each other", (_path, model) => {
    const { populations, transitions, others } = drawingOf(model);
    expect(others).toEqual([]);
    const drawn = nodes(model);
    const states = populations.flatMap((one) => one.states);
    expect(drawn).toHaveLength(populations.length + states.length + transitions.length);
    expect(edges(model).filter(({ type }) => type === "arrow")).toHaveLength(transitions.length);
    const { boxes } = agentPlaces(model);
    for (const one of drawn) {
      const box = boxes.get(one.id);
      if (box === undefined) throw new Error(`${one.id} has no place`);
      const parent = one.parentId === undefined ? undefined : boxes.get(one.parentId);
      if (parent !== undefined) {
        expect(box.x).toBeGreaterThanOrEqual(0);
        expect(box.x + box.width).toBeLessThanOrEqual(parent.width);
        expect(box.y).toBeGreaterThanOrEqual(40);
        expect(box.y + box.height).toBeLessThanOrEqual(parent.height);
      }
      for (const other of drawn) {
        const by = boxes.get(other.id);
        if (other.id === one.id || other.parentId !== one.parentId || by === undefined) continue;
        const isApart =
          box.x + box.width <= by.x ||
          by.x + by.width <= box.x ||
          box.y + box.height <= by.y ||
          by.y + by.height <= box.y;
        expect(isApart, `${one.id} is over ${other.id}`).toBe(true);
      }
    }
  });

  it("names a transition's states in words, and what is not one of them", () => {
    const model: Model = {
      domain: "agent",
      components: [
        population("people", ["well", "ill"]),
        transition("caught", { population: "people", from: "well", to: "sick", contact: "ill" }),
        transition("lost", {}),
      ],
    };
    const words = (id: string) => nodes(model).find((node) => node.id === id)?.ariaLabel;
    expect(words("caught")).toBe(
      "caught, transition, from well to sick, which is no state of people, by contact with ill",
    );
    expect(words("lost")).toBe("lost, transition, from nowhere yet to nowhere yet");
    expect(edges(model).map(({ id }) => id)).toEqual(["contact:caught"]);
    // Its card stands with its arrow: only one of no population is moved by itself.
    const isFree = (id: string) => nodes(model).find((node) => node.id === id)?.draggable;
    expect([isFree("caught"), isFree("lost")]).toEqual([false, true]);
    expect(nodes(model, true).filter(({ draggable }) => draggable !== false)).toEqual([]);
  });

  it("bends the way back, a second way and a way past another state apart", () => {
    const params = (from: string, to: string) => ({ population: "p", from, to });
    const model: Model = {
      domain: "agent",
      components: [
        population("p", ["a", "b", "c"]),
        transition("on", params("a", "b")),
        transition("next", params("b", "c")),
        transition("back", params("b", "a")),
        transition("again", params("b", "c")),
        transition("past", params("a", "c")),
      ],
    };
    const { bends } = agentPlaces(model);
    const bow = (id: string) => bends.get(id)?.bow ?? 0;
    expect(bow("next")).toBe(0);
    for (const id of ["on", "back", "again", "past"]) expect(bow(id), id).toBeGreaterThan(0);
    expect(bends.get("on")?.side.y).toBeLessThan(0);
    expect(bends.get("back")?.side.y).toBeGreaterThan(0);
  });

  it("lists each state with the transitions it leads to", () => {
    const [, model] = fixtures[0] ?? ["", {}];
    const [people] = drawingOf(model).populations;
    if (people === undefined) throw new Error("no population");
    expect(graph.parts?.of(model, people.component).length).toBe(people.states.length);
    expect(graph.leadsTo(model, people.component, {})).toBeNull();
  });

  it("reads states that are no list, no text or given twice", () => {
    const of = (states: unknown) =>
      drawingOf({ domain: "agent", components: [population("p", states)] }).populations[0]?.states;
    expect(of("well")).toEqual([]);
    expect(of([1, "well", "well", null])?.map(({ name, index }) => [name, index])).toEqual([
      ["well", 1],
    ]);
  });
});
