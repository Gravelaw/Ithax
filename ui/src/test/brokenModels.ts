/**
 * Model files broken by hand, for the tests that every screen which reads the model opens on
 * them (issues 751 and 758).
 *
 * Each case is a good model with one place removed or set to a value of another kind, as
 * `tests/properties/documents.py` breaks files for the service: any place of the document, so
 * that a part a screen comes to read is broken here too. An ordinary run draws some cases by a
 * fixed seed; `ITHAX_BROKEN_CASES=all` runs every one.
 */
import drug from "../../../templates/drug_infusion/model.json";
import epidemic from "../../../templates/epidemic_agents/model.json";
import mix from "../../../templates/product_mix/model.json";
import transport from "../../../templates/transport_plan/model.json";
import type { Component, Issue, Model } from "../api/types";
import { emptyModel } from "./fakeModel";

export const ALL = process.env.ITHAX_BROKEN_CASES === "all";
/** The cases an ordinary run draws of each model. */
export const DRAWN = 8;

/** The service's issue with such a file. */
export const E100: Issue = {
  code: "E100",
  severity: "error",
  component: null,
  path: "/components/1",
  message: "The file does not match the schema.",
  hint: null,
};

function block(id: string, type: string, params: Record<string, unknown>, at: number): Component {
  return { id, type, params, label: `The ${id}`, ui: { x: (at % 4) * 240, y: at * 40 } };
}

/** A process model with a block of every type and a connection of every kind of port. */
export function plant(): Model {
  const service = { dist: "triangular", min: "1 min", mode: "2 min", max: "4 min" };
  const blocks: [string, string, Record<string, unknown>][] = [
    ["goods", "source", { interarrival: { dist: "exponential", mean: "2 min" }, attributes: {} }],
    ["till", "server", { capacity: { $param: "tills" }, service, pool: "staff", units: 1 }],
    ["wait", "delay", { time: "3 min" }],
    ["split", "branch", { rule: "probability", routes: ["left", "right"], weights: [0.5, 0.5] }],
    ["line", "queue", { capacity: 5, discipline: "fifo" }],
    ["pack", "batch", { size: 4 }],
    ["open", "unbatch", { size: 4 }],
    ["join", "assemble", { parts: { body: 1, lid: 2 } }],
    ["shelf", "store", { initial: 3, capacity: 10 }],
    ["staff", "resource_pool", { capacity: 2 }],
    ["hours", "schedule", { target: "till", shifts: [{ start: "0 h", capacity: 1 }] }],
    ["breaks", "failure", { target: "till", time_to_failure: service, time_to_repair: service }],
    ["exit", "sink", {}],
  ];
  return {
    ...emptyModel(),
    parameters: { tills: { value: 1, type: "integer", min: 1, max: 5, description: "Tills" } },
    components: blocks.map(([id, type, params], at) => block(id, type, params, at)),
    connections: [
      { from: "goods.out", to: "till.in" },
      { from: "till.out", to: "split.in" },
      { from: "split.left", to: "join.body" },
      { from: "split.right", to: "exit.in" },
    ],
    objectives: [{ id: "speed", metric: "till.wait.mean", sense: "minimize" }],
    constraints: [{ id: "limit", metric: "till.queue.mean", op: "<=", value: 3 }],
    experiments: [
      {
        id: "base",
        length: "8 h",
        warmup: "0 s",
        replications: 30,
        scenarios: [{ id: "more", set: { tills: 2 } }],
      },
    ],
  };
}

export const MODELS: readonly [string, Model][] = [
  ["process", plant()],
  ["plan", mix as unknown as Model],
  ["plan over sets", transport as unknown as Model],
  ["system dynamics", drug as unknown as Model],
  ["agents", epidemic as unknown as Model],
];

type Place = readonly (string | number)[];
const REMOVED = Symbol("removed");
/** A value of each JSON kind, and those that a check of one kind lets through. */
const VALUES: readonly unknown[] = [
  REMOVED,
  null,
  true,
  -1.5,
  "",
  "x.y",
  "constructor",
  [],
  [null],
  [[]],
  ["a", 1],
  {},
  { id: 7 },
  { $param: null },
  { dist: 3 },
  { from: "till.out" },
];

/** Every place in `value` but the whole, a list's or an object's own place before its parts. */
function places(value: unknown, at: Place = []): Place[] {
  if (typeof value !== "object" || value === null) return [];
  const keys = Array.isArray(value) ? value.map((_, index) => index) : Object.keys(value);
  return keys.flatMap((key) => [
    [...at, key],
    ...places((value as Record<string | number, unknown>)[key], [...at, key]),
  ]);
}

/** A copy of `model` with `value` at `place`, or without it. */
export function broken(model: Model, place: Place, value: unknown): Model {
  const copy = structuredClone(model);
  let holder = copy as unknown as Record<string | number, unknown>;
  for (const key of place.slice(0, -1)) holder = holder[key] as Record<string | number, unknown>;
  const last = place.at(-1) as string | number;
  if (value !== REMOVED) holder[last] = structuredClone(value);
  else if (Array.isArray(holder)) holder.splice(last as number, 1);
  else delete holder[last];
  return copy;
}

export interface Case {
  name: string;
  /** The number of the block the broken place is in, or `null`. */
  block: number | null;
  file: Model;
}

export function cases(good: Model, drawn: number): Case[] {
  const every = places(good).flatMap((place) => VALUES.map((value) => ({ place, value }) as const));
  let state = 751;
  const chosen = ALL
    ? every
    : Array.from({ length: drawn }, () => {
        state = (state * 48_271) % 2_147_483_647; // Lehmer's generator, so each run is the same
        return every[state % every.length] as (typeof every)[number];
      });
  return chosen.map(({ place, value }) => ({
    name: `/${place.join("/")} ${value === REMOVED ? "removed" : JSON.stringify(value)}`,
    block: place[0] === "components" && typeof place[1] === "number" ? place[1] : null,
    file: broken(good, place, value),
  }));
}
