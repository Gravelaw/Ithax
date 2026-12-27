/** The PDF report's content (AKS-138). */
import { describe, expect, it } from "vitest";
import type { Finding, Summary } from "../api/types";
import {
  frontSummary,
  LINE_FINDINGS,
  lineSummary,
  networkSummary,
  optionsSummary,
  PLAN_FINDINGS,
  paretoSummary,
  planSummary,
  SEARCH_FINDINGS,
  STEP_WARNING,
  searchSummary,
} from "../test/runs";
import { metricPhrase } from "./display";
import type { Block } from "./pdf";
import {
  findingText,
  headline,
  keyMeasure,
  NO_ANSWER,
  NO_FINDINGS_YET,
  reportBlocks,
  ruleName,
  SOLVED,
  STEP_TOO_LONG,
} from "./report";

const texts = (blocks: readonly Block[]) =>
  blocks.flatMap((block) => ("text" in block ? [block.text] : []));

describe("the report", () => {
  it("leads with the headline and the findings, then the key numbers", () => {
    const issue = {
      code: "W220",
      severity: "warning" as const,
      component: null,
      path: "/finding_thresholds/x",
      message: "The threshold 'x' is not one of the five.",
      hint: null,
    };
    const lines = texts(reportBlocks(lineSummary(), LINE_FINDINGS, [issue]));
    expect(lines[0]).toBe("Results: Three-machine line");
    expect(lines[1]).toBe(LINE_FINDINGS[0]?.text);
    expect(lines.indexOf("Findings")).toBeLessThan(lines.indexOf("Key numbers: default"));
    // The headline is not said again, and a caveat has a heading of its own (issue 595).
    expect(lines.slice(2, 7)).toEqual([
      "What to watch out for",
      `Not enough runs: ${LINE_FINDINGS[1]?.text}`,
      "The threshold 'x' is not one of the five. (W220)",
      "Findings",
      "None besides the answer above.",
    ]);
    expect(lines).toContain(
      "weld: average wait: 15.7 min, likely range ± 2.09 min, 30 repeat runs",
    );
    expect(lines).toContain("whole model: average items in the system: 12.4, 30 repeat runs");
  });

  it("says a warning in the screen's words, or as the service does where they need the model", () => {
    const warning = { severity: "warning", component: "rota", path: "/components/5/params/x" };
    const code = (id: string, message: string) => ({ ...warning, code: id, message, hint: "H." });
    const warnings = [
      code("W206", "One of the 'shifts' of schedule 'rota' asks for 2, but there is 1."),
      code("W203", "The 'target' of failure 'jams' is 'till'."),
    ];
    const lines = texts(reportBlocks({ ...lineSummary(), warnings }, LINE_FINDINGS, []));
    expect(lines.slice(1, 3)).toEqual([
      "Warning: A shift of rota asks for more units than there are. Lower its capacity, or raise that of the block it is for. (W206)",
      "Warning: The 'target' of failure 'jams' is 'till'. H. (W203)",
    ]);
  });

  it("gives the run's warnings first, and no verdict for a step that is too long (#1017)", () => {
    const warned = { ...lineSummary(), warnings: [STEP_WARNING] };
    const lines = texts(reportBlocks(warned, LINE_FINDINGS, []));
    expect(lines[1]).toBe(
      "Warning: The results depend on the step (Euler, step 1/4 d). Divide the experiment's Time step by 40. (W212)",
    );
    expect(lines[2]).toBe(STEP_TOO_LONG);
    expect(lines[lines.indexOf("Findings") + 1]).toBe(NO_FINDINGS_YET);
    expect(lines.some((line) => line.startsWith("Bottleneck"))).toBe(false);
    expect(keyMeasure(warned)).toBeNull();
    const other = { ...lineSummary(), warnings: [{ ...STEP_WARNING, code: "W206", hint: null }] };
    expect(texts(reportBlocks(other, LINE_FINDINGS, [])).slice(1, 3)).toEqual([
      "Warning: The results depend on the step (Euler, step 1/4 d). (W206)",
      LINE_FINDINGS[0]?.text,
    ]);
  });

  it("says when no finding fired, and lists differences", () => {
    const lines = texts(reportBlocks({ ...optionsSummary(), model: 3 }, [], []));
    expect(lines[0]).toBe("Results");
    // Two options: the headline names the change (#94), the findings say none fired.
    expect(lines[1]).toBe("Option faster cuts the average wait at weld from 15.7 min to 10.7 min.");
    expect(lines).toContain("None.");
    expect(lines).toContain("faster against default");
    expect(lines).toContain("weld: average wait: -5 min ± 0.833 min, told apart");
    expect(lines).toContain("weld: busy share: 0 points ± 1 point, not told apart yet");
  });

  it("lists every trial of a search", () => {
    const lines = texts(reportBlocks(searchSummary(), SEARCH_FINDINGS, []));
    expect(lines).toContain("All trials");
    expect(lines).toContain(
      "Selection: No correct-selection guarantee: the search gives no indifference zone.",
    );
    expect(lines).toContain(
      "1 (best): tills 2; till: average wait 0.245 min ± 0.0245 min; meets every limit; checked with all repeat runs",
    );
    expect(lines).toContain(
      "2: tills 3; till: average wait 0.025 min ± 0.0025 min; breaks a limit; not checked",
    );
    const odd = searchSummary();
    const search = odd.search as { candidates: Record<string, unknown>[] };
    search.candidates.push({ set: {}, metrics: {}, feasible: false, confirmed: false });
    expect(texts(reportBlocks(odd, [], []))).toContain(
      "3: tills -; till: average wait not defined; breaks a limit; not checked",
    );
  });

  it("gives the whole answer of a model solved once that is no plan (issue 604)", () => {
    const route = "stop ".repeat(100);
    const lines = texts(reportBlocks({ status: "feasible", objective: 120, route }, [], []));
    expect(lines).toEqual(
      expect.arrayContaining([
        "The answer",
        "Status: feasible",
        "objective: 120",
        `route: ${route}`,
      ]),
    );
    expect(lines).not.toContain("Limits");
  });

  it("gives an optimization's plan and limits", () => {
    const lines = texts(reportBlocks(planSummary(), [], []));
    expect(lines).toEqual(
      expect.arrayContaining([
        "The best plan",
        "Status: optimal",
        "Goal: 2,200",
        "chairs: 24",
        "wood: fully used, slack 0, goal change per unit more, at best 1",
        "labour: fully used, slack 0, goal change per unit more, at best 4",
      ]),
    );
    const bare = texts(reportBlocks({ constraints: { a: { tight: false, slack: null } } }, [], []));
    expect(bare).toEqual(
      expect.arrayContaining([
        "a: not fully used, slack not defined, goal change per unit more, at best not given",
      ]),
    );
  });

  it("says of a run with no plan that there is none, and gives a goal in words (review)", () => {
    const none = texts(reportBlocks({ status: "infeasible", objective: null }, [], []));
    expect(none).toContain("There is no plan");
    expect(none.filter((line) => line.startsWith("Goal"))).toEqual([]);
    const [finding] = PLAN_FINDINGS;
    const told = { ...finding, evidence: { goal: "the most 45 chairs" } } as Finding;
    expect(texts(reportBlocks(planSummary(), [told], []))).toContain(
      "Goal: the most 45 chairs, 2,200",
    );
  });

  it("leads a long plan with one sentence, and lists only the decisions not at 0 (issue 693)", () => {
    const lines = texts(reportBlocks(networkSummary(), PLAN_FINDINGS, []));
    expect(lines).toContain(
      "The best plan reaches a goal of 1,040,444.375; no other plan within these limits does better, for the rules as entered.",
    );
    expect(lines).toContain(
      "Optimization result: 67 of 816 decisions are not at 0, and 26 of 66 limits are fully used.",
    );
    expect(lines).toContain("Goal: 1,040,444.375");
    expect(lines.filter((line) => /^(open|ship)\[/.test(line))).toHaveLength(67);
    expect(lines).toContain("749 decisions at 0");
    expect(lines.join("\n")).not.toContain("0.00000000000437");
  });

  it("keeps a small plan's decisions, prices and goal (review of issue 693)", () => {
    const small = {
      ...planSummary(),
      objective: 4.8e-7,
      variables: { x: 1e-7, y: 0 },
      constraints: { need: { tight: true, slack: -7e-9, dual: 8e-7 } },
    };
    const lines = texts(reportBlocks(small, [], []));
    expect(lines).toContain("Goal: 0.00000048");
    expect(lines).toContain("x: 0.0000001");
    expect(lines).toContain("1 decision at 0");
    expect(lines).toContain(
      "need: fully used, slack 0, goal change per unit more, at best 0.0000008",
    );
  });

  it("keeps a finding whole when it is one sentence, or a search's", () => {
    const [plan] = PLAN_FINDINGS;
    if (plan === undefined) throw new Error("the fixture has a finding");
    const none = "No values meet every constraint: the problem is infeasible.";
    const infeasible = { ...plan, text: none };
    expect([headline([infeasible]), findingText(infeasible)]).toEqual([none, none]);
    const answer = { ...plan, rule: "answer", text: "The plan earns £2,200." };
    expect(findingText(plan, [answer, plan])).toBe(plan.text);
    const search = { ...plan, scenario: "default" };
    expect([headline([search]), findingText(search)]).toEqual([plan.text, plan.text]);
  });

  it("names the rules in plain words", () => {
    expect(ruleName("idle_capacity")).toBe("Idle capacity");
    expect(ruleName("unstable")).toBe("Cannot keep up");
    expect(ruleName("something_new")).toBe("something_new");
    expect(ruleName("constructor")).toBe("constructor");
    expect(headline([])).toBe(NO_ANSWER);
  });

  it("leads with what the run answers and why, and never with a caveat (issue 595)", () => {
    const [bottleneck, caveat] = LINE_FINDINGS;
    if (bottleneck === undefined || caveat === undefined) throw new Error("two findings");
    const answer = { ...bottleneck, rule: "answer", component: "exit", text: "Parts take 24 min." };
    const pool = (share: number, idle: Record<string, number> = {}) => ({
      ...bottleneck,
      rule: "pool_use",
      component: "crew",
      text: "crew.",
      evidence: { "crew.utilization": share, ...idle },
    });
    const said = (...others: Finding[]) => headline([caveat, answer, ...others]);
    expect(said()).toBe("Parts take 24 min.");
    expect(said(bottleneck)).toBe(`Parts take 24 min. ${bottleneck.text}`);
    expect(said({ ...bottleneck, scenario: "other" })).toBe("Parts take 24 min.");
    expect(said(pool(0.55, { "crew.idle": 0.45 }))).toBe("Parts take 24 min.");
    expect(said(pool(0.45))).toBe("Parts take 24 min. crew.");
    for (const rule of ["lost_items", "below_zero", "unfinished"]) {
      const doubt: Finding = { ...bottleneck, rule, severity: "warning", text: "Look out." };
      expect(said(doubt, bottleneck)).toBe("Parts take 24 min. Look out.");
    }
    const left: Finding = { ...bottleneck, rule: "unfinished", severity: "info" };
    expect(said(left)).toBe("Parts take 24 min.");
    expect(said(pool(0.9), bottleneck)).toBe("Parts take 24 min. crew.");
    expect(headline([caveat])).toBe(NO_ANSWER);
    expect(headline([], { engine: "x", total: 3 })).toBe(SOLVED);
  });

  it.each([
    [
      "The best plan found visits 2 stops in 1 route, at a cost of 25.5.",
      "It is not proven the best.",
    ],
    ["No plan was found that visits every stop within the limits.", "There may still be one."],
  ])("leads a model solved once with what its engine found: %s (issue 627)", (first, rest) => {
    const found: Finding = {
      rule: "optimization_result",
      severity: "info",
      scenario: null,
      component: null,
      text: `${first} ${rest}`,
      evidence: {},
    };
    expect(headline([found], { engine: "pyvrp", stops: 2 })).toBe(first);
    expect(findingText(found, [found])).toBe(rest);
  });
});

describe('the comparison headline (#94; canvas-interactions.md "Results say why")', () => {
  it("names the change between the options and the cause the findings point to", () => {
    expect(headline(LINE_FINDINGS, optionsSummary())).toBe(
      "Option faster cuts the average wait at weld from 15.7 min to 10.7 min, because weld " +
        "is the bottleneck: busy 90% of the time, with an average wait of 15.7 min.",
    );
  });

  it("names each finding's option in the report when the run compares options", () => {
    const lines = texts(reportBlocks(optionsSummary(), LINE_FINDINGS, []));
    expect(lines).toContain(`Not enough runs (option default): ${LINE_FINDINGS[1]?.text}`);
    // The headline ends with the cause, which Findings does not say again (issue 595).
    expect(lines.filter((line) => line.startsWith("Bottleneck"))).toEqual([]);
  });

  it("gives the change only when no finding names a cause in the first option", () => {
    expect(headline([], optionsSummary())).toBe(
      "Option faster cuts the average wait at weld from 15.7 min to 10.7 min.",
    );
  });

  it("says when the options cannot be told apart yet", () => {
    const summary = optionsSummary();
    const [difference] = summary.differences as {
      metrics: Record<string, { separated: boolean }>;
    }[];
    for (const value of Object.values(difference?.metrics ?? {})) value.separated = false;
    expect(headline(LINE_FINDINGS, summary)).toBe(
      "Option faster and option default cannot be told apart yet on any measure; more " +
        "repeat runs would tell.",
    );
  });

  it("says when the options' searches picked the same setting (issue 420)", () => {
    const one = searchSummary();
    const { search, ...rest } = one;
    const summary: Summary = {
      ...rest,
      scenarios: {
        one: (rest.scenarios as Record<string, unknown>).default,
        three: (rest.scenarios as Record<string, unknown>).default,
      },
      searches: { one: structuredClone(search), three: structuredClone(search) },
      differences: [
        {
          scenario: "three",
          against: "one",
          metrics: {
            "till.wait.mean": { mean: 0, half_width: 0, unit: "s", n: 30, separated: false },
          },
        },
      ],
    };
    expect(headline([], summary)).toBe(
      "The searches in option three and option one picked the same setting, tills 2, so the " +
        "two cannot be told apart on any measure.",
    );
    // Review of pull request 471: the same best setting in scenarios that differ in other
    // parameters (a demand scenario's arrival rate) is not the same scenario.
    const demand = structuredClone(summary);
    for (const { metrics } of demand.differences as {
      metrics: Record<string, { half_width: number }>;
    }[]) {
      for (const estimate of Object.values(metrics)) estimate.half_width = 1;
    }
    const sets = demand.scenarios as Record<string, { set: Record<string, unknown> }>;
    sets.one = { ...structuredClone(sets.one), set: { tills: 2, arrival_rate: "20 1/h" } };
    sets.three = { ...structuredClone(sets.three), set: { tills: 2, arrival_rate: "30 1/h" } };
    expect(headline([], demand)).toBe(
      "Option three and option one cannot be told apart yet on any measure; more repeat runs " +
        "would tell.",
    );
    // Different settings, nothing told apart: more repeat runs may tell.
    const other = structuredClone(demand);
    const searches = other.searches as Record<string, { best: { set: unknown } }>;
    if (searches.one) searches.one.best = { set: { tills: 3 } };
    expect(headline([], other)).toBe(
      "Option three and option one cannot be told apart yet on any measure; more repeat runs " +
        "would tell.",
    );
  });

  it("reads exact counts in full, as their key numbers do (review of pull request 450)", () => {
    const summary = optionsSummary();
    const scenarios = summary.scenarios as Record<string, { metrics: Record<string, unknown> }>;
    const count = (mean: number) => ({ mean, half_width: 0, unit: "1", n: 30 });
    scenarios.default = { ...scenarios.default, metrics: { "exit.count": count(5249) } };
    scenarios.faster = { ...scenarios.faster, metrics: { "exit.count": count(5248) } };
    summary.differences = [
      {
        scenario: "faster",
        against: "default",
        metrics: { "exit.count": { mean: -1, half_width: 0, unit: "1", n: 30, separated: true } },
      },
    ];
    expect(headline([], summary)).toMatch(/from 5,249 to 5,248\.$/);
    // The whole report, for the class: no exact count is rounded anywhere.
    const text = texts(reportBlocks(summary, [], [])).join("\n");
    expect(text).toContain("5,249");
    expect(text).toContain("5,248");
    expect(text).not.toContain("5,250");
  });

  it("keeps the first finding for a run of one option", () => {
    expect(headline(LINE_FINDINGS, lineSummary())).toBe(LINE_FINDINGS[0]?.text);
  });

  it("reads the option's own mean, not the baseline plus the paired difference (review of pull request 199)", () => {
    // Baseline repeats [100, 100, 1000] s, the option's [50, 50, NaN]: the option's mean is
    // 50 s; the paired difference over the two defined pairs is -50 s, so 400 + -50 = 350
    // would be wrong.
    const summary = optionsSummary();
    const scenarios = summary.scenarios as Record<string, { metrics: Record<string, unknown> }>;
    const at = (mean: number, n: number) => ({ mean, half_width: 5, unit: "s", n });
    scenarios.default = { ...scenarios.default, metrics: { "weld.wait.mean": at(400, 3) } };
    scenarios.faster = { ...scenarios.faster, metrics: { "weld.wait.mean": at(50, 2) } };
    summary.differences = [
      {
        scenario: "faster",
        against: "default",
        metrics: {
          "weld.wait.mean": { mean: -50, half_width: 1, unit: "s", n: 2, separated: true },
        },
      },
    ];
    const expected = "Option faster cuts the average wait at weld from 6.67 min to 0.833 min.";
    expect(headline([], summary)).toBe(expected);
    expect(texts(reportBlocks(summary, [], []))[1]).toBe(expected);
  });

  it("puts a metric in a sentence", () => {
    expect(metricPhrase("weld.wait.mean")).toBe("the average wait at weld");
    expect(metricPhrase("model.wip.mean")).toBe("the average items in the system");
    expect(metricPhrase("plain")).toBe("plain");
  });
});

describe("the trade-off in the report (issue 351)", () => {
  it("lists each plan of the front with every goal", () => {
    const text = texts(reportBlocks(frontSummary(), [], []));
    expect(text).toContain("Trade-off");
    expect(text).toContain("Plan 2: main goal 1.5, y_goal 0.5");
  });

  it("marks a plan that a limit stopped before it was proven (issue 814)", () => {
    const summary = frontSummary();
    Object.assign(summary.trade_off as object, { proven: [true, false, true], stopped: 0 });
    const text = texts(reportBlocks(summary, [], []));
    expect(text).toContain("Plan 2: main goal 1.5, y_goal 0.5 (not proven the best)");
    expect(text.join(" ")).toContain("1 of these plans came from a solve that ended");
  });
});

describe("a trade-off without a plan, in the report (review)", () => {
  it("says why, unless the model has no plan at all", () => {
    const summary = frontSummary();
    Object.assign(summary.trade_off as object, { front: [], proven: [], stopped: 0 });
    const text = texts(reportBlocks(summary, [], []));
    expect(text).toContain("The best plan for the main goal");
    expect(text.join(" ")).toContain(
      "No plan of the trade-off was found. This can happen when nothing",
    );
    const none = { ...summary, status: "infeasible", objective: null, variables: {} };
    expect(texts(reportBlocks(none, [], []))).not.toContain("Trade-off");
  });
});

describe("a search's front in the report (issue 400)", () => {
  it("lists each setting of the front with its means, half-widths and the basis", () => {
    const text = texts(reportBlocks(paretoSummary(), SEARCH_FINDINGS, []));
    expect(text).toContain("Trade-off");
    const joined = text.join(" ");
    expect(joined).toContain(
      "tills 2: till: average wait 0.245 min ± 0.0245 min, till: busy share 37.5% ± 1%",
    );
    expect(joined).toContain("Non-dominated on confirmed means of 30 replications each");
    expect(texts(reportBlocks(searchSummary(), SEARCH_FINDINGS, []))).not.toContain("Trade-off");
  });
});
