/**
 * An option whose values its search replaced is named so wherever its numbers are shown
 * (issue 824).
 */
import { describe, expect, it } from "vitest";
import { comparison } from "../results/comparison";
import { replacedText, searchesOf } from "../results/summary";
import type { ApiClient } from "./client";
import { replacedIn, withNamedRows, withOptionNames } from "./optionNames";
import type { SummaryBody } from "./types";

const search = (start: number, best: number) => ({
  status: "feasible",
  best: { set: { doctors: best } },
  objective: { metric: "room.wait.mean" },
  candidates: [
    { set: { doctors: start }, metrics: {}, feasible: true, confirmed: true },
    { set: { doctors: best }, metrics: {}, feasible: true, confirmed: true },
  ],
});
const result = { set: { doctors: 4 }, metrics: {} };

function clinic(searches?: Record<string, unknown>): SummaryBody {
  return {
    summary: {
      scenarios: { two: result, four: result },
      differences: [{ scenario: "four", against: "two", metrics: {} }],
      ...(searches === undefined ? {} : { searches }),
    },
    findings: [
      {
        rule: "optimization_result",
        severity: "info",
        component: null,
        scenario: "two",
        text: "Best found: doctors = 4.",
        evidence: {},
      },
    ],
    issues: [],
  };
}

const searched = () => withOptionNames(clinic({ two: search(2, 4), four: search(4, 4) }));

describe("the options of a search", () => {
  it("say which show the best found, in the numbers, the differences and the findings", () => {
    const { summary, findings } = searched();
    expect(Object.keys(summary.scenarios as object)).toEqual(["two (best found)", "four"]);
    expect(Object.keys(summary.searches as object)).toEqual(["two (best found)", "four"]);
    expect(summary.differences).toEqual([
      { scenario: "four", against: "two (best found)", metrics: {} },
    ]);
    expect(findings.map(({ scenario }) => scenario)).toEqual(["two (best found)"]);
    expect(replacedText(summary)).toBe(
      'The search replaced values, so an option marked "(best found)" shows the best setting found from it, not the option as it was written: in two, doctors 2 became 4.',
    );
  });

  it("are the same however often they are read", () => {
    const body = searched();
    expect(replacedIn(body.summary)).toEqual([
      { option: "two", values: [{ name: "doctors", from: 2, to: 4 }] },
    ]);
  });

  it("keep the option's own name where the search is told of", () => {
    const { summary, findings } = searched();
    expect(searchesOf(summary).map(({ scenario }) => scenario)).toEqual(["two", "four"]);
    expect(comparison(summary, findings)).toContain("The searches in option four and option two");
  });

  it("are left alone where no value was replaced, or nothing was searched", () => {
    for (const body of [clinic(), clinic({ two: search(4, 4) }), clinic({ two: "broken" })]) {
      expect(withOptionNames(body)).toBe(body);
      expect(replacedText(body.summary)).toBeNull();
    }
  });

  it("have the same names in the rows of the run's tables", async () => {
    const rows = [
      { scenario: "two", value: 1 },
      { scenario: "four", value: 2 },
    ];
    const client = {
      getTable: () => Promise.resolve({ kind: "ok", status: 200, data: rows }),
    } as unknown as ApiClient;
    const { summary } = searched();
    const read = await withNamedRows(client, summary).getTable("r", "replications");
    expect(read.kind === "ok" && read.data.map(({ scenario }) => scenario)).toEqual([
      "two (best found)",
      "four",
    ]);
    expect(withNamedRows(client, clinic().summary)).toBe(client);
  });
});
