/**
 * What every notation that draws a graph keeps over every model of its domain that the
 * repository holds (spec 3 "Canvas behaviour", Notations): each component is drawn once, each
 * reference is a line or is marked as broken, and each item and line is named in words.
 * The other rules of the registry are in `contract.test.ts`.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Edge, Node } from "@xyflow/react";
import { describe, expect, it } from "vitest";
import type { Component, ComponentType, Model } from "../../api/types";
import componentTypes from "../../test/component-types.json";
import { GRAPHS } from "../CanvasScreen";
import type { GraphNotation } from "../graph/types";
import { diagramLayout } from "./plan/plan";
import { NOTATIONS, notationOf } from "./registry";

const ROOT = join(__dirname, "../../../..");
const TYPES = componentTypes as unknown as Record<string, ComponentType>;
const NO_MARKS = { live: new Map(), removed: [], connections: new Map(), gone: [] };

/** Every model file of the templates, the benchmarks and the formats still read, by its path. */
const MODELS = ["templates", "benchmarks", "tests/compat/models"].flatMap((folder) =>
  readdirSync(join(ROOT, folder), { recursive: true, encoding: "utf8" })
    .filter((path) => (folder.startsWith("tests") ? /\.json$/ : /model\.json$/).test(path))
    .map((path): [string, Model] => [
      `${folder}/${path}`,
      JSON.parse(readFileSync(join(ROOT, folder, path), "utf8")),
    ]),
);

interface Drawn {
  nodes: Node[];
  edges: Edge[];
}

function drawn(graph: GraphNotation, model: Model): Drawn {
  return {
    nodes: graph.nodes(model, TYPES, [], [], null, false, {}, NO_MARKS, null, null),
    edges: graph.edges(model, TYPES, [], false, NO_MARKS, null),
  };
}

/** The ids a component's settings refer to other components by. */
function referred({ type, params }: Component): string[] {
  return (TYPES[type]?.settings ?? [])
    .filter(({ refers_to }) => (refers_to ?? []).length > 0)
    .map(({ name }) => params?.[name])
    .filter((value): value is string => typeof value === "string");
}

/** The references of `component` that neither a line, its place nor its name shows, nor a mark. */
function lost(component: Component, { nodes, edges }: Drawn): string[] {
  const { id } = component;
  const node = nodes.find((one) => one.id === id);
  const marked = JSON.stringify(node?.data.broken ?? {});
  return referred(component).filter((other) => {
    const joined = edges.some(
      ({ source, target }) =>
        (source === id && target === other) || (source === other && target === id),
    );
    const isNamed = `${node?.ariaLabel} `.includes(` ${other} `);
    return !joined && node?.parentId !== other && !marked.includes(other) && !isNamed;
  });
}

/** The lines that neither have a name nor join an item whose own name tells of the other end. */
function nameless({ nodes, edges }: Drawn): string[] {
  const names = new Map(nodes.map((node) => [node.id, node.ariaLabel ?? ""]));
  const tells = (id: string, other: string) => {
    // A state is called by its name, without its population.
    const short = other.split(":").at(-1) ?? other;
    const cloud = nodes.find((node) => node.id === other)?.type === "cloud";
    return names.get(id)?.includes(cloud ? "outside the model" : short) === true;
  };
  return edges
    .filter(({ ariaLabel }) => (ariaLabel ?? "") === "")
    .filter(({ id, source, target }) => {
      const item = /^(?:arrow|contact):(.*)$/.exec(id)?.[1];
      if (item !== undefined)
        return !tells(item, source) || (id.startsWith("arrow") && !tells(item, target));
      return !tells(source, target) && !tells(target, source);
    })
    .map(({ id }) => id);
}

describe.each(
  NOTATIONS.flatMap(({ domain, canvas }) =>
    canvas in GRAPHS ? [[domain, GRAPHS[canvas as keyof typeof GRAPHS]] as const] : [],
  ),
)("the drawing of every %s model", (domain, graph) => {
  const models = MODELS.filter(([, model]) => notationOf(model.domain).domain === domain);

  it("has models of each place that holds one", () => expect(models.length).toBeGreaterThan(1));

  it.each(models)("%s", (_path, model) => {
    const all = drawn(graph, model);
    const ids = all.nodes.map(({ id }) => id);
    expect(new Set(ids).size).toBe(ids.length);
    const components = model.components ?? [];
    expect(components.filter(({ id }) => !ids.includes(id))).toEqual([]);
    expect(components.flatMap((component) => lost(component, all))).toEqual([]);
    expect(all.nodes.filter(({ ariaLabel }) => (ariaLabel ?? "") === "")).toEqual([]);
    expect(nameless(all)).toEqual([]);
  });
});

describe("the Diagram of every plan", () => {
  const plans = MODELS.filter(([, model]) => notationOf(model.domain).canvas === "plan");

  const entries = (value: unknown) => (value ?? []) as { id: string }[];

  it("has models", () => expect(plans.length).toBeGreaterThan(1));

  it.each(plans)("%s", (_path, model) => {
    const { decisions, targets, lines } = diagramLayout(model);
    expect(decisions.map(({ id }) => id)).toEqual(entries(model.variables).map(({ id }) => id));
    const cards = targets.map(({ key }) => key);
    expect(new Set(cards).size).toBe(cards.length);
    expect(cards).toHaveLength(entries(model.constraints).length + 1);
    // A goal and limits written as expressions alone are read as text, not drawn as lines.
    const isDrawnAsLines = /"(linear|terms)"/.test(JSON.stringify(model));
    expect(lines.length > 0).toBe(isDrawnAsLines);
    expect(lines.filter(({ label }) => label === "")).toEqual([]);
  });
});
