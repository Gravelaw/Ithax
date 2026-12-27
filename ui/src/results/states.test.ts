/** The states of a model that runs in steps, on one chart (issue 595). */
import { describe, expect, it } from "vitest";
import type { ApiClient } from "../api/client";
import type { Component, Model, Summary, TableRow } from "../api/types";
import { coffeeShop, emptyModel } from "../test/fakeModel";
import { statesCharts } from "./reportCharts";
import {
  linePoints,
  readStates,
  type State,
  statesCaption,
  statesOf,
  statesOverTime,
  statesTitle,
} from "./states";
import type { Scenario } from "./summary";

const row = (scenario: string, replication: number, metric: string, value: number): TableRow => {
  return { scenario, replication, metric, time_s: 0, value, unit: "1" };
};

/** Stocks, each called by its id. */
const stocks = (...ids: string[]): State[] =>
  ids.map((name) => ({ measure: `${name}.value`, name }));

/** A summary of `options` with `replications` repeat runs each. */
const summaryOf = (options: number, replications: number) =>
  ({
    replications,
    scenarios: Object.fromEntries(Array.from({ length: options }, (_, n) => [`o${n}`, {}])),
  }) as unknown as Summary;

const modelOf = (domain: string, components: Component[]): Model => {
  return { ...emptyModel(), domain, components };
};

describe("the states of a run", () => {
  it("are the stocks, not what is worked out beside them, and every population's states", () => {
    const item = (id: string, type: string, params = {}) => ({ id, type, params });
    const tank = [
      ...[item("rate", "auxiliary"), item("share", "auxiliary"), item("bag", "stock")],
      ...[item("drip", "flow"), item("body", "stock")],
    ];
    expect(statesOf(modelOf("system_dynamics", tank))).toEqual(stocks("bag", "body"));
    // One is no chart of its own.
    expect(statesOf(modelOf("system_dynamics", tank.slice(0, 4)))).toEqual([]);
    const people = item("people", "population", { states: ["ill", "well"] });
    const broken = item("cats", "population", { states: 3 });
    expect(statesOf(modelOf("agent", [people, broken]))).toEqual([
      { measure: "people.ill", name: "ill" },
      { measure: "people.well", name: "well" },
    ]);
    expect(statesOf(coffeeShop())).toEqual([]);
  });

  it("are named by the state alone where the model has one population", () => {
    const of = (id: string, ...states: string[]) => ({
      id,
      type: "population",
      params: { states },
    });
    const named = (...components: Component[]) => statesOf(modelOf("agent", components));
    expect(statesTitle(named(of("people", "susceptible", "infected", "recovered")))).toBe(
      "susceptible, infected and recovered over time",
    );
    const pets = named(of("cats", "ill", "well"), of("dogs", "ill", "well"));
    expect(statesTitle([pets[0], pets[2]] as State[])).toBe("cats ill and dogs ill over time");
    // The first ones drawn are all of one population, and still say whose they are.
    expect(statesTitle(pets.slice(0, 2))).toBe("cats ill and cats well over time");
    expect(statesTitle(stocks("bag", "body"))).toBe("bag and body over time");
  });

  it("keep a line each where a state is called value and another as its population", () => {
    const states = statesOf(
      modelOf("agent", [
        { id: "ill", type: "population", params: { states: ["value", "ill"] } } as Component,
      ]),
    );
    const rows = [row("default", 0, "ill.value", 90), row("default", 0, "ill.ill", 10)];
    expect(statesOverTime(rows, states, "default").lines).toEqual([
      { scenario: "value", values: [90] },
      { scenario: "ill", values: [10] },
    ]);
  });

  it("are averaged over the repeat runs of one option, a line each", () => {
    const rows = [
      row("default", 0, "people.ill", 10),
      row("default", 1, "people.ill", 20),
      row("default", 0, "people.well", 90),
      row("other", 0, "people.ill", 1000),
      row("default", 0, "people.count", 5),
    ];
    const people = ["ill", "well"].map((name) => ({ measure: `people.${name}`, name }));
    const { lines, times } = statesOverTime(rows, people, "default");
    expect(times).toEqual([0]);
    expect(lines).toEqual([
      { scenario: "ill", values: [15] },
      { scenario: "well", values: [90] },
    ]);
  });

  it("has a caption that says what the chart leaves out", () => {
    const states = stocks("a", "b");
    const rows = [row("default", 0, "a.value", -1_000_000), row("default", 0, "b.value", 9)];
    const data = statesOverTime(rows, states, "default");
    expect(statesCaption(data, 400, states)).toBe(
      "The value at each recorded time, averaged over the repeat runs; the settling-in time is " +
        'included. Beside the others b looks flat; "Over time" shows it alone.',
    );
    const both = [...rows, row("default", 0, "c.value", 8)];
    const three = stocks("a", "b", "c");
    expect(statesCaption(statesOverTime(both, three, "default"), 400, three)).toMatch(
      / Beside the others b, c look flat; "Over time" shows each alone\.$/,
    );
    const more = stocks("a", "b", "c", "d", "e");
    expect(statesCaption(data, 0, more)).toMatch(
      /^The value at 1 of the recorded times.* These are the first 4 of 5; "Over time" has each\.$/,
    );
  });

  it("asks for fewer points of each when a chart has several", () => {
    const runs = Array.from({ length: 2500 }, (_, replication) =>
      row("default", replication, "a", 1),
    );
    const summary = summaryOf(1, 2500);
    expect([linePoints(summary, runs), linePoints(summary, runs, 4)]).toEqual([400, 100]);
    // Where the repeat runs are refused, as many as were asked for.
    expect(linePoints(summary, null, 4)).toBe(100);
    expect(linePoints(summaryOf(2, 2500), null, 4)).toBe(50);
    expect(linePoints(summaryOf(1, 1), null, 4)).toBe(400);
  });

  it("are drawn in the report for the first eight options, and says how many are left", () => {
    const options = Array.from({ length: 10 }, (_, n) => ({ id: `o${n}`, set: {}, metrics: [] }));
    const states = stocks("a", "b");
    const rows = options
      .slice(1)
      .flatMap(({ id }) => states.map(({ measure }) => row(id, 0, measure, 1)));
    const charts = statesCharts(rows, states, 400, options as unknown as Scenario[]);
    expect(charts.map(({ title }) => title)).toEqual(
      [1, 2, 3, 4, 5, 6, 7].map((n) => `a and b over time, option o${n}`),
    );
    expect(charts.at(-1)?.note).toMatch(/ 2 more options are not drawn here\.$/);
    expect(charts[0]?.note).not.toMatch(/more options/);
    const nine = statesCharts(rows, states, 400, options.slice(0, 9) as unknown as Scenario[]);
    expect(nine.at(-1)?.note).toMatch(/ 1 more option is not drawn here\.$/);
    // The report has no chart of each value, so it names the page that has.
    const five = stocks("a", "b", "c", "d", "e");
    expect(statesCharts(rows, five, 400, options as unknown as Scenario[])[0]?.note).toMatch(
      / These are the first 4 of 5; "Over time" on the Results page has each\.$/,
    );
  });

  it("are not read further once nobody waits, or after a refusal", async () => {
    const asked: string[] = [];
    let kind = "ok";
    const getTable = (_rid: string, _table: string, { metric }: { metric: string }) => {
      asked.push(metric);
      return Promise.resolve({ kind, status: 200, data: [] });
    };
    const client = { getTable } as unknown as ApiClient;
    const states = stocks("a", "b");
    await readStates(client, "r", states, 2, () => asked.length === 0);
    expect(asked).toEqual(["a.value"]);
    kind = "refused";
    await readStates(client, "r", states, 2);
    expect(asked).toEqual(["a.value", "a.value"]);
  });
});
