import { describe, expect, it } from "vitest";
import type { Summary, SummaryBody, Template } from "../api/types";
import { answerOf, changeText } from "./measure";

/** What the two functions read of a template and a summary. */
const template = (metric: string, words: string) =>
  ({ key_measure: { metric, words } }) as Template;
const body = (summary: object): SummaryBody => ({
  summary: summary as Summary,
  findings: [],
  issues: [],
});
const waits = (mean: number | null) =>
  body({
    status: "done",
    scenarios: {
      baseline: { metrics: { "till.wait.mean": { mean, half_width: 3, unit: "s", n: 30 } } },
    },
  });
const plan = (objective: number | null, variables = {}) =>
  body({ status: "done", solver_status: "optimal", objective, variables });

const WAIT = template("till.wait.mean", "Customers wait … on average.");
const PROFIT = template("objective", "The plan earns £… a week.");

describe("the key measure of a lesson's runs (issue 598)", () => {
  it("is said in the template's words, with a unit people use", () => {
    expect(answerOf(WAIT, waits(268))).toBe("Customers wait 4.47 min on average.");
    expect(answerOf(WAIT, waits(14.6))).toBe("Customers wait 14.6 s on average.");
    expect(answerOf(PROFIT, plan(2200))).toBe("The plan earns £2,200 a week.");
    expect(answerOf(template("variables.x", "Make … tables."), plan(5, { x: 7 }))).toBe(
      "Make 7 tables.",
    );
  });

  it("gives how much more it is after than before, with its sign", () => {
    expect(changeText(WAIT, waits(268), waits(14.6))).toBe("-4.22 min");
    expect(changeText(PROFIT, plan(2200), plan(2400))).toBe("+£200");
    expect(changeText(PROFIT, plan(2400), plan(2200))).toBe("-£200");
    expect(changeText(PROFIT, plan(2200), plan(2200))).toBe("£0");
  });

  it("gives no difference where a run has no value of it", () => {
    expect(changeText(WAIT, waits(268), waits(null))).toBeNull();
    expect(changeText(WAIT, body({ status: "done", scenarios: {} }), waits(14.6))).toBeNull();
    expect(changeText(PROFIT, plan(null), plan(2200))).toBeNull();
  });

  it("answers with the headline where the run has no value of it", () => {
    const answer = answerOf(PROFIT, plan(null));
    expect(answer).not.toContain("…");
    expect(answer).not.toBe("");
  });
});
