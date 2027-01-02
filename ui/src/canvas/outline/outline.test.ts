/** A model in words (issue 581), over the templates and the chain of the two undrawn kinds. */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { ComponentType, Model } from "../../api/types";
import { allRows, namedBy, type Outline, outlineOf, type Row, rowAt } from "./outline";

const REPOSITORY = join(__dirname, "..", "..", "..", "..");
const read = (...path: string[]): Model =>
  JSON.parse(readFileSync(join(REPOSITORY, ...path), "utf-8")) as Model;

const infusion = read("templates", "drug_infusion", "model.json");
const epidemic = read("templates", "epidemic_agents", "model.json");
const chain = read("tests", "fixtures", "chain_training_shop.json");
const crewChain = read("tests", "compat", "models", "0.23", "chain-with-a-plan.json");

const names = (type: string, ...settings: string[]): ComponentType =>
  ({
    type,
    settings: settings.map((name) => ({ name, kind: "identifier", refers_to: ["any"] })),
  }) as unknown as ComponentType;
/** The settings that name a component, then the others. */
const plain = (type: ComponentType, ...settings: string[]): ComponentType => ({
  ...type,
  settings: [...type.settings, ...settings.map((name) => ({ name }) as never)],
});
const TYPES = {
  flow: plain(names("flow", "from", "to"), "rate"),
  population: plain(names("population"), "count", "states", "initial"),
  transition: plain(names("transition", "population"), "from", "to", "rate", "contact"),
};

const lines = ({ facts }: Row | Outline) =>
  facts.map(({ name, value }) => `${name}: ${value.map(({ text }) => text).join("")}`);
const row = (outline: Outline, path: string): Row => {
  const found = allRows(outline).find((item) => item.path === path);
  if (found === undefined) throw new Error(`no row at ${path}`);
  return found;
};
const links = (item: Row) => item.facts.flatMap(({ value }) => value.flatMap(({ to }) => to ?? []));

describe("the outline of a model", () => {
  it("lists its parts in the file's order, components by type", () => {
    const outline = outlineOf(infusion, TYPES);
    expect(outline.name).toBe("Drug infusion");
    expect(outline.description).toContain("runs from an infusion bag");
    expect(lines(outline)).toEqual([
      "Format version: 0.18",
      "Domain: system dynamics",
      "Time unit: h",
      "Run: target local, fidelity standard",
    ]);
    expect(outline.sections.map(({ title, rows }) => [title, rows.map(({ id }) => id)])).toEqual([
      ["Parameters", ["infusion_rate", "elimination"]],
      ["Components: stock", ["bag", "body", "eliminated"]],
      ["Components: flow", ["infusion", "elimination_flow"]],
      ["Experiments", ["base"]],
    ]);
  });

  it("says each setting in words, and links one that names a component", () => {
    const outline = outlineOf(infusion, TYPES);
    const flow = row(outline, "/components/4");
    expect(lines(flow)).toEqual(["From: body", "To: eliminated", "Rate: $elimination * body"]);
    expect(links(flow)).toEqual(["/components/1", "/components/2"]);
    const people = outlineOf(epidemic, TYPES);
    expect(lines(row(people, "/components/0"))).toEqual([
      "Count: 1000",
      "States: susceptible, infected, recovered",
      "Initial: susceptible 990, infected 10",
    ]);
    // The population names a component and the rate a parameter; a state is no row.
    expect(lines(row(people, "/components/1"))).toContain("Rate: $beta");
    expect(links(row(people, "/components/1"))).toEqual(["/components/0", "/parameters/beta"]);
  });

  it("lists a chain's models with what is inside each, and its links by name", () => {
    const outline = outlineOf(chain, TYPES);
    expect(outline.sections.map(({ title }) => title)).toEqual(["Models", "Links"]);
    const training = row(outline, "/models/0");
    expect(lines(training)).toEqual(["Experiment: base", "Model: system dynamics, 4 components"]);
    expect(lines(row(outline, "/models/0/model/components/2"))).toContain(
      "Rate: $learning * untrained",
    );
    expect(links(row(outline, "/models/0/model/components/2"))).toEqual([
      "/models/0/model/components/0",
      "/models/0/model/components/1",
    ]);
    const link = row(outline, "/links/0");
    expect(link.id).toBe("Link 1");
    expect(lines(link)).toEqual([
      "From: model training, metric service_minutes.value.final",
      "To: model shop, parameter service",
      "Unit: min",
    ]);
    expect(links(link)).toEqual(["/models/0", "/models/1"]);
    expect(namedBy(allRows(outline), "/models/1")).toEqual([link]);
  });

  it("counts the decisions and the limits of a plan in a chain (issue 1159)", () => {
    const outline = outlineOf(crewChain, TYPES);
    const crew = row(outline, "/models/1");
    expect(lines(crew)).toEqual(["Model: optimization, 1 decision and 1 limit"]);
    const broken: Model = {
      ...crewChain,
      models: [{ id: "a", model: { domain: "optimization" } }],
    };
    expect(lines(row(outlineOf(broken, TYPES), "/models/0"))).toEqual([
      "Model: optimization, 0 decisions and 0 limits",
    ]);
    const link = row(outline, "/links/0");
    expect(lines(link)[0]).toBe("From: model crew, variable clerks");
    expect(links(link)).toContain("/models/1");
  });

  it("finds the innermost row a problem's place is in", () => {
    const rows = allRows(outlineOf(chain, TYPES));
    expect(rowAt(rows, "/models/0/model/components/2/params/rate")?.id).toBe("practice");
    expect(rowAt(rows, "/models/0/experiment")?.id).toBe("training");
    expect(rowAt(rows, "/domain")).toBeUndefined();
  });

  it("links a connection's ends to their components", () => {
    const outline = outlineOf(
      {
        components: [{ id: "till", type: "server", params: { capacity: 1 } }],
        connections: [{ from: "till.out", to: "gone.in" }],
      },
      TYPES,
    );
    expect(links(row(outline, "/connections/0"))).toEqual(["/components/0"]);
  });

  it("shows what a file broken by hand holds, and throws at nothing", () => {
    const outline = outlineOf(
      {
        domain: 4,
        meta: "x",
        // An own `__proto__`, as a file can hold.
        parameters: JSON.parse('{"__proto__": {"value": 1}, "constructor": 3}'),
        components: [null, 7, { id: "a", type: "constructor", params: { x: null, y: [] } }],
        things: [["a", true], { id: 5, deep: { list: [{ p: 1 }] } }],
        links: "none",
      } as unknown as Model,
      {},
    );
    const rows = allRows(outline);
    expect(rows.map(({ path }) => path)).toEqual([
      "/parameters/__proto__",
      "/parameters/constructor",
      "/components/0",
      "/components/1",
      "/components/2",
      "/things/0",
      "/things/1",
    ]);
    expect(lines(row(outline, "/components/2"))).toEqual(["x: none", "y: none"]);
    expect(lines(row(outline, "/things/0"))).toEqual(["Value: a, yes"]);
    expect(lines(row(outline, "/things/1"))).toEqual(["Id: 5", "Deep: list (p 1)"]);
  });

  it("shows a key a user named as written", () => {
    const type = { type: "source", settings: [{ name: "extra_time" }] } as unknown as ComponentType;
    const params = { extra_time: { my_part: 1 }, my_own: 2 };
    const outline = outlineOf(
      {
        components: [{ id: "a", type: "source", params }],
        objective: { sense: "max", linear: { oak_chairs: 45 } },
        experiments: [{ id: "base", time_step: "1 d" }],
      },
      { source: type },
    );
    expect(lines(row(outline, "/components/0"))).toEqual(["Extra time: my_part 1", "my_own: 2"]);
    expect(lines(row(outline, "/objective/linear"))).toEqual(["oak_chairs: 45"]);
    expect(lines(row(outline, "/experiments/0"))).toEqual(["Time step: 1 d"]);
  });

  it("links each name in an expression, and a goal's metric", () => {
    const rate = { name: "rate", kind: "expression" };
    const outline = outlineOf(
      {
        parameters: { k: { type: "number", value: 1 } },
        components: [
          { id: "body", type: "stock", params: {} },
          { id: "out", type: "flow", params: { rate: "$k * body + gone" } },
          { id: "bad", type: "flow", params: { rate: "$k * (body" } },
        ],
        objectives: [{ id: "least", metric: "body.value.max", sense: "minimize" }],
      },
      { flow: { type: "flow", settings: [rate] } as unknown as ComponentType },
    );
    expect(row(outline, "/components/1").facts[0]?.value).toEqual([
      { text: "$k", to: "/parameters/k" },
      { text: " * " },
      { text: "body", to: "/components/0" },
      { text: " + gone" },
    ]);
    expect(row(outline, "/components/2").facts[0]?.value).toEqual([{ text: "$k * (body" }]);
    expect(links(row(outline, "/objectives/0"))).toEqual(["/components/0"]);
  });

  it("links each parameter in a condition on an item", () => {
    const outline = outlineOf(
      {
        parameters: { k: { type: "number", value: 1 } },
        components: [{ id: "b", type: "branch", params: { when: "size > $k and $k > 0" } }],
      },
      {
        branch: {
          type: "branch",
          settings: [{ name: "when", kind: "condition" }],
        } as unknown as ComponentType,
      },
    );
    expect(row(outline, "/components/0").facts[0]?.value).toEqual([
      { text: "size > " },
      { text: "$k", to: "/parameters/k" },
      { text: " and " },
      { text: "$k", to: "/parameters/k" },
      { text: " > 0" },
    ]);
  });

  it("links the parameters a scenario sets and a search varies, and no other key", () => {
    const outline = outlineOf(
      {
        parameters: { dose: { type: "number", value: 1 } },
        experiments: [
          { id: "try", scenarios: [{ id: "high", set: { dose: 2 } }], tags: { dose: "x" } },
          { id: "best", search: { variables: ["dose"], objective: "dose" } },
        ],
      } as unknown as Model,
      {},
    );
    expect(links(row(outline, "/experiments/0"))).toEqual(["/parameters/dose"]);
    expect(lines(row(outline, "/experiments/0"))).toContain("Scenarios: (id high, set (dose 2))");
    expect(links(row(outline, "/experiments/1"))).toEqual(["/parameters/dose"]);
  });

  it("says what names a row past the entries written out", () => {
    const ids = Array.from({ length: 150 }, (_, index) => `p${index}`);
    const parameters = Object.fromEntries(ids.map((id) => [id, { type: "number", value: 1 }]));
    const outline = outlineOf(
      { parameters, experiments: [{ id: "all", search: { variables: ids } }] } as unknown as Model,
      {},
    );
    expect(namedBy(allRows(outline), "/parameters/p120").map(({ id }) => id)).toEqual(["all"]);
  });

  it("says a distribution by its name, and keeps a key a user named dist", () => {
    const settings = [
      { name: "time", kind: "distribution" },
      { name: "initial", kind: "object", values: { name: "count", kind: "number" } },
    ];
    const params = { time: { dist: "constant", value: "2 min" }, initial: { dist: 990, ill: 10 } };
    const outline = outlineOf(
      { components: [{ id: "a", type: "t", params }] },
      { t: { type: "t", settings } as unknown as ComponentType },
    );
    expect(lines(row(outline, "/components/0"))).toEqual([
      "Time: constant, value 2 min",
      "Initial: dist 990, ill 10",
    ]);
  });

  it("keeps a row's key while the rows before it change, and tells apart types and ids", () => {
    const part = (id: string, type = "fooBar") => ({ id, type, params: {} });
    const before = outlineOf({ components: [part("a"), part("b"), part("b", "foobar")] }, {});
    const after = outlineOf({ components: [part("b")] }, {});
    const keys = allRows(before).map(({ key }) => key);
    expect(new Set(keys).size).toBe(3);
    expect(keys[1]).toBe(allRows(after)[0]?.key);
    expect(new Set(before.sections.map(({ key, kind }) => `${key} ${kind}`)).size).toBe(2);
  });

  it("writes out the first hundred entries of a long value and counts the rest", () => {
    const outline = outlineOf(
      { components: [{ id: "a", type: "t", params: { data: Array(2000).fill(1) } }] },
      {},
    );
    expect(lines(row(outline, "/components/0"))[0]).toMatch(/^data: 1, .*, 1,900 more$/);
  });
});
