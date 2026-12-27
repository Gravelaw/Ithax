/** What the PDF says was modelled, and its inputs (issue 270). */

import { describe, expect, it } from "vitest";
import { withOptionNames } from "../api/optionNames";
import type { Model, Summary } from "../api/types";
import { lineSummary, optionsSummary, planSummary } from "../test/runs";
import type { Block } from "./pdf";
import { inputBlocks, inputText, modelledRows, type Ran } from "./reportInputs";

const MODEL: Model = {
  format_version: "0.23",
  meta: { name: "Line", description: "One welder, from the May study." },
  domain: "process",
  parameters: {
    weld_time: {
      ...{ value: "1.8 min", type: "quantity", min: "1 min", max: "3 min" },
      description: "Stopwatch study of 40 welds",
    },
    crews: { value: 2, type: "integer", min: 1 },
  },
  components: [
    {
      id: "weld",
      type: "server",
      params: { capacity: 1, service: { dist: "exponential", mean: { $param: "weld_time" } } },
      ui: { x: 3 },
    },
    { id: "exit", type: "sink", params: {} },
  ],
  experiments: [
    { id: "other", scenarios: [{ id: "faster", set: { weld_time: "9 min" } }] },
    {
      ...{ id: "base", length: "8 h", replications: 30 },
      scenarios: [{ id: "faster", set: { weld_time: "1.5 min" } }],
    },
  ],
  connections: [{ from: "weld", to: "exit" }],
  time_unit: "h",
  constraints: [{ id: "short", metric: "weld.wait.mean", op: "<=", value: "5 min" }],
};

const ran = (summary: Summary, model: Model | null = MODEL): Ran => ({
  ...{ summary, model, experiment: "base" },
});
const texts = (blocks: readonly Block[]) =>
  blocks.flatMap((block) => {
    if ("text" in block) return [block.text];
    if ("rows" in block)
      return [...(block.head ? [block.head] : []), ...block.rows].map((row) => row.join(" | "));
    return [];
  });

describe("a value of the model in words", () => {
  it("reads as the model writes it", () => {
    expect(inputText("2 min")).toBe("2 min");
    expect(inputText(0.25)).toBe("0.25");
    expect(inputText(true)).toBe("true");
    expect(inputText(null)).toBe("none");
    expect(inputText([])).toBe("none");
    expect(inputText({ dist: "exponential", mean: { $param: "weld_time" } })).toBe(
      "exponential, mean weld_time",
    );
    expect(inputText({ dist: "empirical", data: { file: "a.csv", column: "min" } })).toBe(
      "empirical, data (file a.csv, column min)",
    );
    expect(
      inputText([
        { start: "0 h", capacity: 2 },
        { start: "8 h", capacity: 1 },
      ]),
    ).toBe("(start 0 h, capacity 2), (start 8 h, capacity 1)");
    expect(inputText({ coefficient: { $table: "cost" } })).toBe("coefficient table cost");
    expect(inputText({ linear: { x: 3 }, op: "<=" })).toBe("linear x 3, op <=");
  });

  it("is cut when it is long", () => {
    const text = inputText(Array.from({ length: 5000 }, (_, at) => at));
    expect(text.length).toBeLessThan(300);
    expect(text).toContain("… (the model has the rest)");
  });
});

describe("what was modelled", () => {
  it("gives the run's setup and what each option changes, as the run's experiment has it", () => {
    const summary = { ...optionsSummary(), length: 756_000, warmup: 36_000, confidence: 0.95 };
    const rows = Object.fromEntries(modelledRows(ran(summary)).map(([name, text]) => [name, text]));
    expect(rows).toMatchObject({
      "Run length": "8.75 d, of which the first 10 h settle in and are not counted",
      "Repeat runs": "30, likely ranges at 95%",
      Model: "2 blocks",
      "Option default": "the model as it is",
      "Option faster": "weld_time 1.5 min (the model has 1.8 min)",
    });
  });

  it("names no option of a run with one, and does without the model", () => {
    const names = modelledRows(ran(lineSummary(), null)).map(([name]) => name);
    expect(names).not.toContain("Model");
    expect(names.some((name) => name?.startsWith("Option"))).toBe(false);
    const options = modelledRows(ran({ ...optionsSummary() }, null));
    expect(options.map(([name]) => name)).toContain("Option faster");
  });

  it("gives a plan's size", () => {
    const rows = modelledRows(ran(planSummary(), null));
    expect(rows).toContainEqual([
      "Plan",
      expect.stringMatching(/^\d+ decisions? and \d+ limits?$/),
    ]);
  });

  it("counts the options that the first page has no room for, and lists them later", () => {
    const [scenario] = Object.values(lineSummary().scenarios as Record<string, object>);
    const ids = Array.from({ length: 11 }, (_, at) => `o${at}`);
    const scenarios = Object.fromEntries(
      ids.map((id) => [id, { ...scenario, set: { weld_time: 60 } }]),
    );
    const many = ran({ ...lineSummary(), scenarios });
    expect(modelledRows(many).at(-1)).toEqual(["Other options", "3 more, under Inputs"]);
    const lines = texts(inputBlocks(many, false));
    expect(lines).toContain("o8 | weld_time 60 in SI units (the model has 1.8 min)");
    expect(lines.some((line) => line.startsWith("o7 |"))).toBe(false);
  });

  it("keeps what was typed of an option whose other values its search changed (issue 824)", () => {
    const summary = optionsSummary();
    const search = { best: { set: { tills: 4 } }, candidates: [{ set: { tills: 2 } }] };
    const { summary: named } = withOptionNames({
      summary: { ...summary, searches: { faster: search } },
      findings: [],
      issues: [],
    });
    expect(Object.fromEntries(modelledRows(ran(named)))).toMatchObject({
      "Option faster (best found)":
        "weld_time 1.5 min (the model has 1.8 min), tills 4 in SI units",
    });
  });
});

describe("the inputs", () => {
  it("say that a blank description gives no source (review)", () => {
    const held = ran(lineSummary());
    const blank = { crews: { type: "integer", value: 2, description: "  " } };
    const model = { ...held.model, parameters: blank } as typeof held.model;
    const lines = texts(inputBlocks({ ...held, model }, false));
    expect(lines).toContain("crews | 2 | any | not given");
  });

  it("lists what the model holds, with where each named input comes from", () => {
    const lines = texts(inputBlocks(ran(lineSummary()), false));
    expect(lines).toContain("One welder, from the May study.");
    expect(lines).toContain("weld_time | 1.8 min | 1 min to 3 min | Stopwatch study of 40 welds");
    expect(lines).toContain("crews | 2 | 1 or more | not given");
    expect(lines).toContain("weld | Server | Capacity | 1");
    expect(lines).toContain(" |  | Service | exponential, mean weld_time");
    expect(lines).toContain("exit | Sink |  | ");
    expect(lines).toContain("short | metric weld.wait.mean, op <=, value 5 min");
    expect(lines).toContain("Time unit | h");
    expect(lines).toContain("weld | exit");
    expect(lines).toContain("Length | 8 h");
    expect(lines).toContain("Replications | 30");
    expect(lines.join()).not.toMatch(/format_version|0\.23|changed since/);
  });

  it("says when the model has changed since, or cannot be read", () => {
    expect(texts(inputBlocks(ran(lineSummary()), true))).toContain(
      "The model of the project has changed since.",
    );
    expect(texts(inputBlocks(ran(lineSummary(), null), false))[1]).toMatch(/could not be read/);
  });

  it("cuts a long list, and says how many are left", () => {
    const components = Array.from({ length: 305 }, (_, at) => ({
      ...{ id: `b${at}`, type: "sink", params: {} },
    }));
    const lines = texts(inputBlocks(ran(lineSummary(), { ...MODEL, components }), false));
    expect(lines).toContain("5 rows more: the model file has them all.");
    expect(lines.some((line) => line.startsWith("b300 |"))).toBe(false);
  });
});
