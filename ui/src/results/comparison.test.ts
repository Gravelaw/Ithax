/** What a comparison's headline leads with (issues 1023 and 887). */
import { describe, expect, it } from "vitest";
import type { Finding, Summary } from "../api/types";
import { comparison } from "./comparison";
import { furtherFindings } from "./report";

type Row = [before: number | null, after: number | null, apart?: boolean, half?: number];

const UNITS: Record<string, string> = {
  mean: "s",
  throughput: "1/s",
  rate: "1/s",
  passed: "1",
  discarded: "1/s",
};

/** Options `base` and `new` with each metric's means, told apart unless said. */
function options(rows: Record<string, Row>): Summary {
  const metrics = (column: 0 | 1) =>
    Object.fromEntries(
      Object.entries(rows).map(([name, row]) => [
        name,
        {
          mean: row[column],
          half_width: 0,
          unit: UNITS[name.split(".").pop() ?? ""] ?? "1",
          n: 30,
        },
      ]),
    );
  return {
    scenarios: { base: { set: {}, metrics: metrics(0) }, new: { set: {}, metrics: metrics(1) } },
    differences: [
      {
        scenario: "new",
        against: "base",
        metrics: Object.fromEntries(
          Object.entries(rows).map(([name, [before, after, apart, half]]) => [
            name,
            {
              mean: before === null || after === null ? null : after - before,
              half_width: half ?? 0,
              unit: UNITS[name.split(".").pop() ?? ""] ?? "1",
              n: 30,
              separated: apart ?? before !== after,
            },
          ]),
        ),
      },
    ],
  };
}

const WELD: Finding = {
  rule: "bottleneck",
  severity: "info",
  component: "weld",
  scenario: "base",
  text: "weld is the bottleneck: busy 90% of the time.",
  evidence: {},
};
const SAME: Row = [480, 480];
const RATE = 1 / 60;

describe("the headline of a comparison", () => {
  it("says that a machine away from the bottleneck gains nothing overall", () => {
    const summary = options({
      "cut.wait.mean": [243, 7.32],
      "weld.wait.mean": [128, 363],
      "exit.throughput": [RATE, RATE],
      "exit.cycle_time.mean": SAME,
    });
    expect(comparison(summary, [WELD])).toBe(
      "Option new gains nothing overall: the time in the system and the items finished are the " +
        "same. It cuts the average wait at cut from 4.05 min to 0.122 min.",
    );
  });

  it("says that nothing is gained yet when the whole cannot be told apart", () => {
    const rows = { "exit.cycle_time.mean": [480, 470, false, 20] as Row };
    const none = "Option new shows no gain overall yet: the time in the system and the items ";
    expect(comparison(options({ ...rows, "cut.utilization": [0.8, 0.4] }), [])).toBe(
      `${none}finished cannot be told apart.`,
    );
    expect(comparison(options({ ...rows, "cut.wait.mean": [60, 30] }), [])).toContain(
      "cannot be told apart. It cuts the average wait at cut",
    );
  });

  it("leads with fewer finished, or more lost, before any shorter wait", () => {
    const rows = {
      "till.wait.mean": [599, 60] as Row,
      "exit.cycle_time.mean": [719, 180] as Row,
      "arrivals.discarded": [0.0001, 0.0021] as Row,
    };
    const fewer = options({ ...rows, "exit.throughput": [5226 / 720_000, 3816 / 720_000] });
    expect(comparison(fewer, [])).toMatch(
      /^Option new cuts the .* at exit from 26\.1 per hour to 19\.1 per hour\.$/,
    );
    expect(comparison(options({ ...rows, "exit.throughput": [RATE, RATE] }), [])).toMatch(
      /^Option new raises the .* at arrivals from 0\.36 per hour to 7\.56 per hour\.$/,
    );
    // A fall of one in a thousand does not hide that the time in the system is a quarter.
    const small = options({
      ...rows,
      "arrivals.discarded": [0, 0],
      "exit.throughput": [RATE, RATE * 0.999],
    });
    expect(comparison(small, [])).toMatch(
      /^Option new cuts the .* at exit from 12 min to 3 min\.$/,
    );
  });

  it("counts an item type's part once, and names it where it alone is told apart (issue 1164)", () => {
    const even: Record<string, Row> = {
      "exit.throughput": [RATE, RATE, false],
      "exit.bread.throughput": [RATE / 2, RATE / 4],
      "exit.cake.throughput": [RATE / 2, (3 * RATE) / 4],
      "exit.cycle_time.mean": [480, 480, false],
    };
    expect(comparison(options(even), [])).not.toMatch(/fewer|finishes/);
    const waits = {
      "till.wait.mean": [60, 60, false] as Row,
      "till.bread.wait.mean": [60, 30] as Row,
    };
    expect(comparison(options({ ...even, ...waits }), [])).toMatch(
      /cuts the average wait \(bread\) at till/,
    );
  });

  it("gives a cause only for the station it names", () => {
    const cause = ", because weld is the bottleneck: busy 90% of the time.";
    expect(comparison(options({ "weld.wait.mean": [900, 600] }), [WELD])).toContain(cause);
    expect(comparison(options({ "cut.wait.mean": [900, 600] }), [WELD])).not.toContain("because");
    const pool: Finding = { ...WELD, component: null };
    expect(comparison(options({ "weld.wait.mean": [900, 600] }), [pool])).not.toContain("because");
  });

  it("never leads with a share of time", () => {
    expect(comparison(options({ "oven.utilization": [0.8, 0.4] }), [])).toBe(
      "Option new changes only how busy the stations are: no other measure can be told apart.",
    );
    expect(
      comparison(options({ "oven.utilization": [0.8, 0.4], "exit.count": [10, 12] }), []),
    ).toContain("at exit from 10 to 12.");
  });

  it("says that a change with no effect has none, not that more repeats would tell", () => {
    const summary = options({ "till.wait.mean": [268, 268], "till.scrap": [null, null] });
    expect(comparison(summary, [])).toBe(
      "Option new and option base gave the same numbers in every repeat run, so what was changed " +
        "made no difference in these runs.",
    );
  });

  it("does not call options the same when no repeat run of both has finished", () => {
    const summary = options({ "till.wait.mean": [268, 100, false] });
    const [difference] = summary.differences as { metrics: Record<string, object> }[];
    const none = { mean: null, half_width: null, unit: "s", n: 0, separated: false };
    if (difference) difference.metrics = { "till.wait.mean": none };
    expect(comparison(summary, [])).toBe(
      "Option new and option base cannot be compared: no measure has a value in the same repeat " +
        "run of both.",
    );
  });

  it("counts what passes a measure as no exit (issue 1172)", () => {
    const hour = 3600;
    const rows = { "exit.throughput": [60 / hour, 59 / hour] as Row };
    const seen = { "one.rate": [60 / hour, 60 / hour] as Row, "two.passed": [60, 60] as Row };
    expect(comparison(options({ ...rows, ...seen }), [])).toBe(comparison(options(rows), []));
    expect(comparison(options(rows), [])).toMatch(/^Option new cuts the throughput at exit/);
  });

  it("judges the items finished and lost over all exits and queues together", () => {
    const hour = 3600;
    // Fewer are lost in all, though more at the second queue.
    const swap = options({
      "x.throughput": [49.5 / hour, 51.4 / hour],
      "q1.discarded": [9.13 / hour, 4.11 / hour],
      "q2.discarded": [1.17 / hour, 4.29 / hour],
    });
    expect(comparison(swap, [])).toMatch(
      /^Option new raises the .* at x from 49\.5 per hour to 51\.4 per hour\.$/,
    );
    // As many are finished, and fewer of them as scrap.
    const better = options({
      "scrap.throughput": [1.22 / hour, 0.31 / hour],
      "good.throughput": [4.78 / hour, 5.69 / hour],
    });
    expect(comparison(better, [])).toMatch(
      /^Option new finishes as many items overall, at other exits\. It raises the .* at good from 4\.78 per hour to 5\.69 per hour\.$/,
    );
    const worse = options({
      "one.throughput": [3 / hour, 2 / hour],
      "two.throughput": [3 / hour, 3.5 / hour],
    });
    expect(comparison(worse, [])).toMatch(/^Option new cuts the .* at one /);
  });

  it("does not name a tiny change at one exit for a large one that is not told apart", () => {
    const hour = 3600;
    const rows = {
      "good.throughput": [100 / hour, 97 / hour, false] as Row,
      "b.throughput": [20 / hour, 19.9 / hour] as Row,
      "exit.cycle_time.mean": [600, 300] as Row,
    };
    expect(comparison(options(rows), [])).toMatch(/from 10 min to 5 min\.$/);
    const gain = options({ ...rows, "good.throughput": [100 / hour, 104 / hour, false] });
    expect(comparison(gain, [])).toMatch(/from 10 min to 5 min\.$/);
  });

  it("does not say the items finished differ by less than 1% when they differ by more", () => {
    const summary = options({
      "good.throughput": [100 / 3600, 90 / 3600, false],
      "scrap.throughput": [2 / 3600, 5 / 3600],
      "s.wait.mean": [300, 250],
    });
    expect(comparison(summary, [])).toMatch(
      /^Option new shows no gain overall that can be told yet\. It cuts /,
    );
  });

  it("says what more items lost brought", () => {
    const summary = options({
      "exit.throughput": [100 / 3600, 120 / 3600],
      "s.reneged": [1 / 3600, 2.5 / 3600],
    });
    expect(comparison(summary, [])).toMatch(
      /^Option new raises the items that gave up waiting at s from .* It also raises the .* at exit /,
    );
    // The cause is then in the middle, and Findings does not say it again either (issue 595).
    const cause: Finding = {
      ...{ rule: "bottleneck", severity: "info", component: "s", scenario: "base" },
      ...{ text: "s is the bottleneck: busy 90% of the time.", evidence: {} },
    };
    expect(comparison(summary, [cause])).toMatch(/, because s is the bottleneck.* It also /);
    expect(furtherFindings(summary, [cause])).toEqual([]);
  });

  it("says what more items finished cost in time, and what they gain", () => {
    const longer = options({
      "exit.cycle_time.mean": [180, 719],
      "exit.throughput": [19.1 / 3600, 26.1 / 3600],
    });
    expect(comparison(longer, [])).toMatch(
      /^Option new raises the .* from 3 min to 12 min\. It also raises the .* from 19\.1 per hour to 26\.1 per hour\.$/,
    );
  });

  it("does not lead with a difference that the numbers shown do not have", () => {
    const small = { "exit.throughput": [29.9 / 3600, 29.901 / 3600] as Row };
    expect(comparison(options(small), [])).toBe(
      "Option new and option base differ by too little to matter: the numbers shown are the same.",
    );
    const wait = comparison(options({ ...small, "till.wait.mean": [60, 30] }), []);
    expect(wait).toMatch(/^Option new changes little overall: .* less than 1%\. It cuts /);
  });

  it("leaves the headline to the findings when an option's own mean is not known", () => {
    const summary = options({ "till.wait.mean": [268, 100] });
    const scenarios = summary.scenarios as Record<string, { metrics: unknown }>;
    scenarios.new = { metrics: {} };
    expect(comparison(summary, [])).toBeNull();
    scenarios.base = { metrics: {} };
    expect(comparison(summary, [])).toBeNull();
    expect(comparison({}, [])).toBeNull();
  });
});

/** Options by name in the order they were added, each with its means; two are told apart when
 * their means differ by more than `chance`. */
function many(rows: Record<string, Record<string, number>>, chance = 0): Summary {
  const estimate = (name: string, mean: number) => ({
    ...{ mean, half_width: chance, n: 30 },
    unit: UNITS[name.split(".").pop() ?? ""] ?? "1",
  });
  const ids = Object.keys(rows);
  return {
    scenarios: Object.fromEntries(
      Object.entries(rows).map(([id, means]) => {
        const metrics = Object.entries(means).map(([name, mean]) => [name, estimate(name, mean)]);
        return [id, { set: {}, metrics: Object.fromEntries(metrics) }];
      }),
    ),
    differences: ids.flatMap((against, at) =>
      ids.slice(at + 1).map((scenario) => ({
        scenario,
        against,
        metrics: Object.fromEntries(
          Object.entries(rows[scenario] ?? {}).map(([name, mean]) => {
            const change = mean - (rows[against]?.[name] ?? 0);
            return [name, { ...estimate(name, change), separated: Math.abs(change) > chance }];
          }),
        ),
      })),
    ),
  };
}

describe("the best of three options or more (issue 1136)", () => {
  const time = (seconds: number, rate = RATE) => ({
    "exit.cycle_time.mean": seconds,
    "exit.throughput": rate,
  });
  const base = time(600);
  const three = time(120);
  const five = time(60);

  it("is judged on a block's own measures, not on an item type's (issue 1164)", () => {
    const option = (all: number, bread: number, cake: number, rate = RATE) => ({
      ...time(all, rate),
      "exit.bread.cycle_time.mean": bread,
      "exit.cake.cycle_time.mean": cake,
      "exit.bread.throughput": rate / 2,
      "exit.cake.throughput": rate / 2,
    });
    const quick = {
      base: option(480, 480, 480),
      b: option(400, 300, 490),
      c: option(440, 200, 479),
    };
    expect(comparison(many(quick), [])).toMatch(
      /^Option b is the best of the 3 options on the average time in the system at exit\. (?!.*slower)/,
    );
    const more = {
      base: option(480, 480, 480),
      b: option(480, 480, 480, 2 * RATE),
      c: option(480, 480, 480, 1.5 * RATE),
    };
    expect(comparison(many(more), [])).toMatch(
      /^Option b is the best of the 3 options on the throughput at exit\./,
    );
    const worse = {
      base: option(480, 480, 480),
      b: option(490, 400, 580),
      c: option(500, 400, 600),
    };
    expect(comparison(many(worse), [])).toMatch(
      /^No other option does better than option base on the average time in the system at exit,/,
    );
  });

  it("is named whatever the order the options were added in", () => {
    const text =
      "Option five is the best of the 3 options on the average time in the system at exit. Against option base, it cuts the average time in the system at exit from 10 min to 1 min.";
    expect(comparison(many({ base, three, five }), [])).toBe(text);
    expect(comparison(many({ base, five, three }), [])).toBe(text);
  });

  it("says which options cannot be told apart from it", () => {
    expect(comparison(many({ base, three, five, six: time(59) }, 70), [])).toMatch(
      /from 10 min to 0\.983 min\. Options three and five cannot be told apart from it on that yet\.$/,
    );
  });

  it("is the first option where no other does better", () => {
    expect(comparison(many({ base: five, three, base2: base }), [])).toBe(
      "No other option does better than option base on the average time in the system at exit, 1 min.",
    );
  });

  it("is not one that is fast because it turns work away", () => {
    const shut = { ...time(10, RATE / 2) };
    expect(comparison(many({ base, shut, three }), [])).toMatch(
      /^Option three is the best of .* Option shut finishes fewer items or loses more, so it is not counted\.$/,
    );
    expect(comparison(many({ base, shut, less: time(5, RATE / 3) }), [])).toBe(
      "No other option is known to do better than option base on the whole. Options shut and less finish fewer items or lose more, so they are not counted.",
    );
  });

  it("is found by the items finished where only a worse option differs on the time", () => {
    const slow = time(700);
    const more = time(600, RATE * 1.5);
    expect(comparison(many({ base, slow, more }), [])).toMatch(
      /^Option more is the best of the 3 options on the throughput at exit\. Against option base, it raises the throughput at exit from /,
    );
  });

  it("is not named for a gain that the numbers shown do not have", () => {
    expect(comparison(many({ base, slow: time(700), same: time(599.99) }), [])).toBe(
      "No other option does better than option base on the average time in the system at exit, 10 min.",
    );
  });

  it("is not one that is slower at another exit, and says so", () => {
    const at = (left: number, right: number) => ({
      "a.cycle_time.mean": left,
      "b.cycle_time.mean": right,
    });
    const rows = { base: at(600, 600), shift: at(60, 900), both: at(300, 500) };
    expect(comparison(many(rows), [])).toMatch(
      /^Option both is the best of .* at a from 10 min to 5 min\. Option shift is slower elsewhere, so it is not counted\.$/,
    );
    for (const none of [
      { base: rows.base, same: rows.base, shift: rows.shift },
      { base: rows.base, shift: rows.shift, same: rows.base },
    ]) {
      expect(comparison(many(none), [])).toBe(
        "No other option is known to do better than option base on the whole. Option shift is slower elsewhere, so it is not counted.",
      );
    }
  });

  it("counts the items finished at all the exits together", () => {
    const at = (left: number, right: number) => ({ "a.throughput": left, "b.throughput": right });
    const rows = { base: at(RATE, RATE), moved: at(RATE * 2, 0), more: at(RATE * 1.4, RATE) };
    expect(comparison(many(rows), [])).toMatch(
      /^Option more is the best of the 3 options on the items finished at all exits together\. /,
    );
  });

  it("is no better than one that finishes as many in all", () => {
    const at = (left: number, right: number) => ({ "a.throughput": left, "b.throughput": right });
    const rows = { base: at(0.005, 0.005), left: at(0.007, 0.005), right: at(0.005, 0.007) };
    expect(comparison(many(rows), [])).toMatch(
      /^Option left is the best .* Option right cannot be told apart from it on that yet\.$/,
    );
  });

  it("names an option that only loses more, or only moves items, whatever the order", () => {
    const at = (left: number, right: number, lost = 0) => ({
      "a.throughput": left,
      "b.throughput": right,
      "till.discarded": lost,
    });
    const [base, same] = [at(0.005, 0.005), at(0.005, 0.005)];
    const loses = at(0.005, 0.005, 0.005);
    const moves = at(0.007, 0.003);
    for (const rows of [
      { base, same, loses },
      { base, loses, same },
    ]) {
      expect(comparison(many(rows), [])).toBe(
        "No other option is known to do better than option base on the whole. Option loses finishes fewer items or loses more, so it is not counted.",
      );
    }
    for (const rows of [
      { base, same, moves },
      { base, moves, same },
    ]) {
      expect(comparison(many(rows), [])).toMatch(
        /^Option moves finishes as many items overall, at other exits\./,
      );
    }
  });

  it("does not compare two later options as if one were the first", () => {
    const rows = { base, less: time(585), longer: time(615) };
    expect(comparison(many(rows, 20), [])).toMatch(/^Option less and option base cannot be told/);
  });

  it("falls back to the first pair where nothing is told apart", () => {
    expect(comparison(many({ base, three, five }, 1000), [])).toBe(
      "Option three and option base cannot be told apart yet on any measure; more repeat runs would tell.",
    );
  });
});
