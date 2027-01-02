import { describe, expect, it } from "vitest";
import type { Component, Issue, Model } from "../api/types";
import componentTypes from "../test/component-types.json";
import { coffeeShop, emptyModel } from "../test/fakeModel";
import {
  categoryOf,
  components,
  connections,
  experiments,
  freePlace,
  isRequired,
  isShown,
  issueComponent,
  issueSetting,
  moveEdit,
  nextId,
  offeredTimeUnit,
  parameterNames,
  parameterOf,
  parameters,
  paramOf,
  placeWords,
  pointer,
  portsOf,
  positionOf,
  RATE_UNITS,
  readNumber,
  references,
  settingEdit,
  settingWords,
  shown,
  singular,
  splitEnd,
  splitQuantity,
  TIME_UNITS,
  typedQuantity,
  typeLine,
  typeName,
  unitLabel,
  valueAt,
  words,
} from "./model";
import { settingLabel } from "./plans";

const types = componentTypes as Record<string, import("../api/types").ComponentType>;

function withComponents(...items: Component[]): Model {
  return { ...emptyModel(), components: items };
}

function issue(path: string, component: string | null = null): Issue {
  return { code: "E122", severity: "error", component, path, message: "m", hint: null };
}

describe("reading a model for the canvas", () => {
  it("groups block types as the design system does", () => {
    expect(["source", "server", "resource_pool", "mystery"].map(categoryOf)).toEqual([
      "flow",
      "work",
      "resource",
      "other",
    ]);
  });

  it("generates the next id from the highest number of that form, never reusing one", () => {
    expect(nextId(emptyModel(), "server")).toBe("server_1");
    const model = withComponents(
      { id: "server_1", type: "server", params: {} },
      { id: "server_7", type: "queue", params: {} },
      { id: "server_x", type: "server", params: {} },
      { id: "till", type: "server", params: {} },
    );
    expect(nextId(model, "server")).toBe("server_8");
    expect(nextId(model, "sink")).toBe("sink_1");
  });

  it("places blocks by their ui, else in a grid by order", () => {
    expect(positionOf({ id: "a", type: "sink", params: {}, ui: { x: 8, y: 16 } }, 0)).toEqual({
      x: 8,
      y: 16,
    });
    expect(positionOf({ id: "a", type: "sink", params: {} }, 5)).toEqual({ x: 264, y: 160 });
    expect(positionOf({ id: "a", type: "sink", params: {}, ui: { x: "1" } }, 0)).toEqual({
      x: 40,
      y: 40,
    });
  });

  it("moves a block keeping the other keys of its ui", () => {
    expect(
      moveEdit({ id: "a", type: "sink", params: {}, ui: { x: 0, y: 0, note: 1 } }, { x: 8, y: 16 }),
    ).toEqual({ edit: "set_ui", id: "a", ui: { x: 8, y: 16, note: 1 } });
  });

  it("finds a free place for a block added from the keyboard", () => {
    const size = { width: 176, height: 64 };
    const first = { x: 0, y: 0, ...size };
    expect(freePlace([first], { x: 88, y: 32 }, size)).toEqual({ x: 0, y: 72 });
    expect(freePlace([], { x: 88, y: 32 }, size)).toEqual({ x: 0, y: 0 });
    // A small one beside a tall one: each has its own size.
    const tall = { x: 0, y: 0, width: 40, height: 200 };
    expect(freePlace([tall], { x: 36, y: 32 }, { width: 64, height: 64 })).toEqual({
      x: 8,
      y: 216,
    });
    expect(freePlace([tall], { x: 72, y: 32 }, { width: 64, height: 64 })).toEqual({ x: 40, y: 0 });
  });

  it("splits a connection end at its first dot", () => {
    expect(splitEnd("till.in")).toEqual(["till", "in"]);
    expect(splitEnd("a.b.c")).toEqual(["a", "b.c"]);
    expect(splitEnd("till")).toBeNull();
    expect(splitEnd(".in")).toBeNull();
    expect(splitEnd("till.")).toBeNull();
  });

  it("gives a block its type's ports, a branch its routes", () => {
    const branch = { id: "b", type: "branch", params: { routes: ["left", 3, "right"] } };
    expect(portsOf(branch, types.branch)).toEqual({ inputs: ["in"], outputs: ["left", "right"] });
    expect(portsOf({ ...branch, params: {} }, types.branch).outputs).toEqual([]);
    expect(portsOf({ id: "s", type: "sink", params: {} }, types.sink)).toEqual({
      inputs: ["in"],
      outputs: [],
    });
    expect(portsOf({ id: "s", type: "x", params: {} }, undefined)).toEqual({
      inputs: [],
      outputs: [],
    });
  });

  it("finds the reference lines of pools, schedules and failures whose blocks exist", () => {
    const model = withComponents(
      { id: "staff", type: "resource_pool", params: { capacity: 2 } },
      { id: "pick", type: "server", params: { pool: "staff" } },
      { id: "lost", type: "server", params: { pool: "nobody" } },
      { id: "shifts", type: "schedule", params: { target: "staff" } },
      { id: "breaks", type: "failure", params: { target: "pick" } },
      { id: "odd", type: "queue", params: { pool: "staff", target: "pick" } },
      { id: "day", type: "opening_hours", params: { targets: ["pick", "gone", "staff", "pick"] } },
    );
    expect(references(model)).toEqual([
      { from: "staff", to: "pick", kind: "pool" },
      { from: "shifts", to: "staff", kind: "schedule" },
      { from: "breaks", to: "pick", kind: "failure" },
      { from: "day", to: "pick", kind: "schedule" },
      { from: "day", to: "staff", kind: "schedule" },
    ]);
  });

  it("ties an issue to a block by its path, else by its component", () => {
    const model = coffeeShop();
    expect(issueComponent(issue("/components/1/params/service"), model)).toBe("till");
    expect(issueComponent(issue("/components/9", "ghost"), model)).toBe("ghost");
    expect(issueComponent(issue("/parameters/tills"), model)).toBeNull();
    expect(issueSetting(issue("/components/1/params/service/mean"))).toBe("/service/mean");
    expect(issueSetting(issue("/components/1"))).toBeNull();
  });
});

describe("building setting edits", () => {
  const till = coffeeShop().components?.[1] as Component;

  it("writes JSON Pointers", () => {
    expect(pointer(["service", "mean"])).toBe("/service/mean");
    expect(pointer(["a/b", "c~d", 0])).toBe("/a~1b/c~0d/0");
    expect(valueAt({ a: [{ b: 1 }] }, ["a", 0, "b"])).toBe(1);
    expect(valueAt({ a: 1 }, ["a", "b"])).toBeUndefined();
  });

  it("sends set_setting where the path exists, holding the rest", () => {
    expect(settingEdit(till, ["service", "mean"], "2 min")).toEqual({
      edit: "set_setting",
      id: "till",
      path: "/service/mean",
      value: "2 min",
    });
    expect(settingEdit(till, ["queue_capacity"], 3)).toEqual({
      edit: "set_setting",
      id: "till",
      path: "/queue_capacity",
      value: 3,
    });
    expect(settingEdit({ ...till, params: {} }, ["service", "mean"], "2 min")).toEqual({
      edit: "set_setting",
      id: "till",
      path: "/service",
      value: { mean: "2 min" },
    });
    expect(settingEdit({ ...till, params: {} }, ["shifts", 0, "start"], "0 h")).toEqual({
      edit: "set_setting",
      id: "till",
      path: "/shifts",
      value: [{ start: "0 h" }],
    });
  });

  it("reads numbers by spec 1's grammar and sends other text as typed", () => {
    expect(readNumber("2")).toBe(2);
    expect(readNumber(" -1.5e2 ")).toBe(-150);
    expect(readNumber("two")).toBe("two");
    expect(readNumber(".5")).toBe(".5");
    expect(readNumber("1e400")).toBe("1e400");
    // A whole number is sent as text only where the browser would round it (issue 873).
    expect(readNumber("9007199254740993")).toBe("9007199254740993");
    expect(readNumber("9007199254740992")).toBe(9007199254740992);
    expect(readNumber("10000000000000000")).toBe(1e16);
    expect(readNumber("1000000000000000000000")).toBe(1e21);
    expect(readNumber("-0")).toBe(-0);
    expect(readNumber("9".repeat(400))).toBe("9".repeat(400));
  });

  it("splits a time quantity into number and unit", () => {
    expect(splitQuantity("1.5 min")).toEqual({ number: "1.5", unit: "min" });
    expect(splitQuantity("2min")).toBeNull();
    expect(splitQuantity("2 m")).toBeNull();
    expect(splitQuantity(2)).toBeNull();
    // A rate's units, when asked for (issue 424).
    expect(splitQuantity("75 1/h", RATE_UNITS)).toEqual({ number: "75", unit: "1/h" });
    expect(splitQuantity("75 1/h")).toBeNull();
    expect(splitQuantity("75 1/h 2", RATE_UNITS)).toBeNull();
    expect(unitLabel("1/min")).toBe("per minute");
    expect(unitLabel("h")).toBe("h");
  });

  it.each([
    ["3", "3 min"],
    [" 3 min ", "3 min"],
    ["3min", "3 min"],
    ["1.5 Minutes", "1.5 min"],
    ["2 hrs", "2 h"],
    ["1e3s", "1e3 s"],
    ["1e3", "1e3 min"],
    ["2.5e-1", "2.5e-1 min"],
    // What cannot be read is sent as it was typed, so the service says what is wrong.
    ["3 fortnights", "3 fortnights"],
    ["30/h", "30/h"],
    ["abc", "abc min"],
    ["1,5", "1,5 min"],
  ])("reads the unit typed with a time: %j (issue 597)", (text, written) => {
    expect(typedQuantity(text, "min", TIME_UNITS)).toBe(written);
  });

  it.each([
    ["30", "30 1/h"],
    ["1e3", "1e3 1/h"],
    ["30/min", "30 1/min"],
    ["30 1/d", "30 1/d"],
    ["30 per hour", "30 1/h"],
    ["30 / hr", "30 1/h"],
    ["30 min", "30 min"],
  ])("reads the unit typed with a rate: %j (issue 597)", (text, written) => {
    expect(typedQuantity(text, "1/h", RATE_UNITS)).toBe(written);
  });

  it("offers the unit of the last time in the model, or minutes (issue 597)", () => {
    const block = (id: string, params: Record<string, unknown>) => ({ id, type: "server", params });
    const model = coffeeShop();
    model.components = [];
    expect(offeredTimeUnit(null)).toBe("min");
    expect(offeredTimeUnit(model)).toBe("min");
    model.components = [
      block("a", { service: { dist: "constant", value: "2 h" } }),
      block("b", { service: { dist: "uniform", min: "1 d", max: "3 s" }, capacity: 2 }),
      block("c", { note: "lane d" }),
    ];
    expect(offeredTimeUnit(model)).toBe("s");
    expect(offeredTimeUnit(model)).toBe("s");
  });

  it("shows values and parameters as text", () => {
    expect(paramOf({ $param: "tills" })).toBe("tills");
    expect(paramOf({ $param: "tills", x: 1 })).toBeNull();
    expect(paramOf([1])).toBeNull();
    expect(shown({ $param: "tills" })).toBe("tills");
    expect(shown(undefined)).toBe("");
    expect(shown([1, 2])).toBe("[1,2]");
    expect(words("queue_capacity")).toBe("Queue capacity");
  });

  it("writes the type line with one key setting", () => {
    const [arrivals, till, exit] = coffeeShop().components as Component[];
    expect(typeLine(arrivals as Component)).toBe("Source · every 2 min");
    expect(typeLine(till as Component)).toBe("Server · capacity = tills");
    expect(typeLine(exit as Component)).toBe("Sink");
    expect(typeLine({ id: "q", type: "queue", params: { capacity: 4 } })).toBe(
      "Queue · capacity 4",
    );
    expect(typeLine({ id: "d", type: "delay", params: { time: { dist: "uniform" } } })).toBe(
      "Delay · uniform",
    );
    expect(
      typeLine({ id: "s", type: "source", params: { interarrival: { dist: "uniform" } } }),
    ).toBe("Source · uniform");
    const hours = (targets: unknown) => ({ id: "h", type: "opening_hours", params: { targets } });
    expect(typeLine(hours(["till", "arrivals"]))).toBe("Opening hours · 2 blocks");
    expect(typeLine(hours(["till"]))).toBe("Opening hours · 1 block");
    expect(typeLine(hours("till"))).toBe("Opening hours");
  });

  it("names a block type in words (#91)", () => {
    expect(typeName("resource_pool")).toBe("Resource pool");
    expect(typeName("server")).toBe("Server");
  });

  it("knows when a setting is required", () => {
    const weights = types.branch?.settings.find((item) => item.name === "weights");
    expect(weights && isRequired(weights, { rule: "probability" })).toBe(true);
    expect(weights && isRequired(weights, { rule: "shortest_queue" })).toBe(false);
  });

  it("shows a rule's settings only under that rule, unless they hold a value (issue 427)", () => {
    const setting = (name: string) => {
      const found = types.branch?.settings.find((item) => item.name === name);
      if (!found) throw new Error(`the branch has ${name}`);
      return found;
    };
    expect(isShown(setting("weights"), { rule: "attribute" })).toBe(false);
    expect(isShown(setting("matches"), { rule: "attribute" })).toBe(true);
    expect(isShown(setting("weights"), { rule: "probability" })).toBe(true);
    expect(isShown(setting("matches"), { rule: "probability" })).toBe(false);
    // A value left from another rule stays in view, so it can be seen and cleared.
    expect(isShown(setting("weights"), { rule: "attribute", weights: { a: 1 } })).toBe(true);
    // With no rule chosen yet, every setting is shown.
    expect(isShown(setting("weights"), {})).toBe(true);
    expect(isShown(setting("routes"), { rule: "attribute" })).toBe(true);
  });
});

describe("a setting in plain words (issue 264)", () => {
  it("names the parts from the innermost out, ending in the block", () => {
    expect(settingWords({ id: "nurses", params: { capacity: 2 } }, ["capacity"])).toBe(
      "capacity of nurses",
    );
    const breakdown = { id: "breakdown", params: { time_to_repair: { mean: "1 min" } } };
    expect(settingWords(breakdown, ["time_to_repair", "mean"])).toBe(
      "mean of time to repair of breakdown",
    );
  });

  it("names a list's entry by its place, from the value the block holds", () => {
    const rota = { id: "rota", params: { shifts: [{ capacity: 1 }, { capacity: 2 }] } };
    expect(settingWords(rota, ["shifts", 1, "capacity"])).toBe("capacity of shift 2 of rota");
    expect(settingWords(rota, ["shifts", "0"])).toBe("shift 1 of rota");
    const classes = { id: "q", params: { classes: [{}], probabilities: [0.5] } };
    expect(settingWords(classes, ["classes", 0])).toBe("class 1 of q");
    expect(settingWords(classes, ["probabilities", 0])).toBe("probability 1 of q");
  });

  it("names a place in the item types by the type (issue 1164)", () => {
    const at = (...segments: string[]) => settingWords({ id: "oven" }, ["types", ...segments]);
    expect(at("attribute")).toBe("attribute of the item types of oven");
    expect(at("setup", "mean")).toBe("mean of set-up time of the item types of oven");
    expect(at("each")).toBe("list of item types of oven");
    expect(at("each", "cake")).toBe("item type cake of oven");
    expect(at("each", "cake", "equals")).toBe("number of cake of oven");
    expect(at("each", "cake", "service", "mean")).toBe("mean of service time of cake of oven");
    expect(at("each", "cake", "colour")).toBe("colour of cake of oven");
    expect(at("each", "cake", "setup_after")).toBe(
      "set-up time of cake after another type of oven",
    );
    expect(at("each", "cake", "setup_after", "bread", "value")).toBe(
      "value of set-up time of cake after bread of oven",
    );
    expect(settingWords({ id: "oven" }, ["types"])).toBe("types of oven");
  });

  it("keeps a key a user named as written, digits and underscores too", () => {
    const assemble = { id: "assemble_1", params: { parts: { "2": 1, widget_a: 3 } } };
    expect(settingWords(assemble, ["parts", "2"])).toBe("2 of parts of assemble_1");
    expect(settingWords(assemble, ["parts", "widget_a"])).toBe("widget_a of parts of assemble_1");
    // Nothing held to read (the block renamed or removed): a number is a place, 1-based.
    expect(settingWords({ id: "rota" }, ["shifts", "0", "capacity"])).toBe(
      "capacity of shift 1 of rota",
    );
    expect(placeWords({ weights: { fast_lane: 1 } }, ["weights", "fast_lane"])).toBe(
      "fast_lane of weights",
    );
  });

  it("puts a list's name in the singular", () => {
    expect(
      ["pieces", "classes", "probabilities", "boxes", "matches", "weights", "s"].map(singular),
    ).toEqual(["piece", "class", "probability", "box", "match", "weight", "s"]);
    expect(["hours", "Hours"].map(singular)).toEqual(["opening", "Opening"]);
    expect(["cases", "sizes", "series", "species", "class"].map(singular)).toEqual([
      "case",
      "size",
      "series",
      "species",
      "class",
    ]);
  });

  it("names a setting's Undo step in words, the pointer kept for whoever needs it", () => {
    const till = { id: "till", params: { service: { mean: "1 min" } } };
    expect(settingLabel(till, ["service", "mean"])).toBe("set mean of service of till");
    expect(pointer(["service", "mean"])).toBe("/service/mean");
  });
});

describe("the parts of a file broken by hand (issue 751)", () => {
  const model = (change: object) => ({ ...coffeeShop(), ...change }) as unknown as Model;

  it("gives a list in order as it is, and the same objects for another each time", () => {
    const good = coffeeShop();
    expect(components(good)).toBe(good.components);
    const broken = model({ components: [{ id: "till", type: "server" }] });
    expect(components(broken)[0]).toBe(components(broken)[0]);
  });

  it("leaves out what it cannot name, and reads a field of another kind as absent", () => {
    const broken = model({
      components: [null, { type: "sink" }, { id: "x", type: 3, params: [], label: {}, ui: 1 }],
      connections: [{ from: "till.out" }, { from: "a.out", to: "b.in" }, 4],
      experiments: [{ id: 7 }, { id: "base" }],
      parameters: { a: null, b: { value: 1 } },
    });
    expect(components(broken)).toEqual([{ id: "x", type: "unknown", params: {} }]);
    expect(connections(broken)).toEqual([{ from: "a.out", to: "b.in" }]);
    expect(experiments(broken)).toEqual([{ id: "base" }]);
    expect(parameters(broken)).toEqual([["b", { value: 1 }]]);
    expect(parameterOf(broken, "a")).toBeUndefined();
    expect(parameterOf(broken, "b")).toEqual({ value: 1 });
    expect(parameterOf(broken, "constructor")).toBeUndefined();
    expect(parameterNames(broken)).toEqual(["a", "b"]); // "a" is not free for a new one.
    expect(parameterNames({ ...broken, parameters: "text" as never })).toEqual([]);
    // A list that is not one has no parts.
    const none = model({ components: {}, connections: "x", experiments: 1, parameters: [] });
    for (const read of [components, connections, experiments, parameters]) {
      expect(read(none)).toEqual([]);
    }
    expect(components(null)).toEqual([]);
    // A `null` entry is not one in order.
    const nulls = model({ components: [null], connections: [null], experiments: [null] });
    for (const read of [components, connections, experiments]) expect(read(nulls)).toEqual([]);
  });

  it("finds an issue's block by its place in the file, which counts what is left out", () => {
    const broken = model({ components: [null, { id: "till", type: "server", params: {} }] });
    const at = (path: string) => issueComponent(issue(path), broken);
    expect(at("/components/1/params")).toBe("till");
    expect(at("/components/0")).toBeNull();
  });
});
