/** What a comparison's headline leads with (issues 1023 and 887). */
import { describe, expect, it } from "vitest";
import type { Finding, Summary } from "../api/types";
import { comparison } from "./comparison";
import { furtherFindings } from "./report";

type Row = [before: number | null, after: number | null, apart?: boolean, half?: number];

const UNITS: Record<string, string> = { mean: "s", throughput: "1/s", discarded: "1/s" };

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
