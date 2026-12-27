/** The states of a model that runs in steps, on one chart (issue 595). */
import { describe, expect, it } from "vitest";
import type { ApiClient } from "../api/client";
import type { Component, Model, TableRow } from "../api/types";
import { coffeeShop, emptyModel } from "../test/fakeModel";
import { statesCharts } from "./reportCharts";
import {
  linePoints,
  readStates,
  statesCaption,
  statesOf,
  statesOverTime,
  statesTitle,
} from "./states";
import type { Scenario } from "./summary";

const row = (scenario: string, replication: number, metric: string, value: number): TableRow => {
  return { scenario, replication, metric, time_s: 0, value, unit: "1" };
};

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
    expect(statesOf(modelOf("system_dynamics", tank))).toEqual(["bag.value", "body.value"]);
    // One is no chart of its own.
    expect(statesOf(modelOf("system_dynamics", tank.slice(0, 4)))).toEqual([]);
    const people = item("people", "population", { states: ["ill", "well"] });
    const broken = item("cats", "population", { states: 3 });
    expect(statesOf(modelOf("agent", [people, broken]))).toEqual(["people.ill", "people.well"]);
    expect(statesOf(coffeeShop())).toEqual([]);
  });

  it("are named by the state alone where all are of one population", () => {
    expect(statesTitle(["people.susceptible", "people.infected", "people.recovered"])).toBe(
      "susceptible, infected and recovered over time",
    );
    expect(statesTitle(["cats.ill", "dogs.ill"])).toBe("cats ill and dogs ill over time");
    expect(statesTitle(["bag.value", "body.value"])).toBe("bag and body over time");
  });

  it("are averaged over the repeat runs of one option, a line each", () => {
    const rows = [
      row("default", 0, "people.ill", 10),
      row("default", 1, "people.ill", 20),
      row("default", 0, "people.well", 90),
      row("other", 0, "people.ill", 1000),
      row("default", 0, "people.count", 5),
    ];
    const { lines, times } = statesOverTime(rows, ["people.ill", "people.well"], "default");
    expect(times).toEqual([0]);
    expect(lines).toEqual([
      { scenario: "ill", values: [15] },
      { scenario: "well", values: [90] },
    ]);
  });

  it("has a caption that says what the chart leaves out", () => {
    const states = ["a.value", "b.value"];
    const rows = [row("default", 0, "a.value", -1_000_000), row("default", 0, "b.value", 9)];
    const data = statesOverTime(rows, states, "default");
    expect(statesCaption(data, 400, states)).toBe(
      "The value at each recorded time, averaged over the repeat runs; the settling-in time is " +
        'included. Beside the others b looks flat; "Over time" shows it alone.',
    );
    const both = [...rows, row("default", 0, "c.value", 8)];
    const three = [...states, "c.value"];
    expect(statesCaption(statesOverTime(both, three, "default"), 400, three)).toMatch(
      / Beside the others b, c look flat; "Over time" shows each alone\.$/,
    );
    const more = [...states, "c.value", "d.value", "e.value"];
    expect(statesCaption(data, 0, more)).toMatch(
      /^The value at 1 of the recorded times.* These are the first 4 of 5; "Over time" has each\.$/,
    );
  });

  it("asks for fewer points of each when a chart has several", () => {
    const runs = Array.from({ length: 2500 }, (_, replication) =>
      row("default", replication, "a", 1),
    );
    expect([linePoints(runs), linePoints(runs, 4), linePoints(null, 4)]).toEqual([400, 100, 400]);
  });

  it("are drawn in the report for the first eight options, and says how many are left", () => {
    const options = Array.from({ length: 10 }, (_, n) => ({ id: `o${n}`, set: {}, metrics: [] }));
    const states = ["a.value", "b.value"];
    const rows = options.slice(1).flatMap(({ id }) => states.map((state) => row(id, 0, state, 1)));
    const charts = statesCharts(rows, states, 400, options as unknown as Scenario[]);
    expect(charts.map(({ title }) => title)).toEqual(
      [1, 2, 3, 4, 5, 6, 7].map((n) => `a and b over time, option o${n}`),
    );
    expect(charts.at(-1)?.note).toMatch(/ 2 more options are not drawn here\.$/);
    expect(charts[0]?.note).not.toMatch(/more options/);
    const nine = statesCharts(rows, states, 400, options.slice(0, 9) as unknown as Scenario[]);
    expect(nine.at(-1)?.note).toMatch(/ 1 more option is not drawn here\.$/);
    // The report has no chart of each value, so it names the page that has.
    const five = [...states, "c.value", "d.value", "e.value"];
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
    const states = ["a.value", "b.value"];
    await readStates(client, "r", states, 2, () => asked.length === 0);
    expect(asked).toEqual(["a.value"]);
    kind = "refused";
    await readStates(client, "r", states, 2);
    expect(asked).toEqual(["a.value", "a.value"]);
  });
});
