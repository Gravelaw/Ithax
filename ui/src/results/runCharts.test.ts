/** The charts of the repeat runs (issue 269). */
import { init } from "echarts/core";
import { describe, expect, it } from "vitest";
import type { TableRow } from "../api/types";
import { chartTheme } from "../charts/draw";
import type { Draw } from "../charts/theme";
import { LOOK } from "../test/look";
import { optionsSummary } from "../test/runs";
import { unitsOf } from "./measureUnits";
import {
  clippedText,
  MOST_DOTS,
  narrowingOf,
  narrowingOption,
  narrows,
  stripLines,
  stripOf,
  stripOption,
} from "./runCharts";
import { scenariosOf } from "./summary";

const SUMMARY = optionsSummary();
const SCENARIOS = scenariosOf(SUMMARY);
const UNITS = unitsOf(SUMMARY);
const WAIT = "weld.wait.mean";

function runs(scenario: string, values: (number | null)[], metric = WAIT): TableRow[] {
  return values.map((value, replication) => ({ scenario, replication, metric, value, unit: "s" }));
}

/** A `convergence` table of ± `halves` after 2, 3, … repeat runs. */
function ranges(scenario: string, halves: (number | null)[]): TableRow[] {
  return halves.map((half_width, at) => ({
    scenario,
    metric: WAIT,
    replications: at + 2,
    n: at + 2,
    mean: 900,
    half_width,
    unit: "s",
  }));
}

// biome-ignore lint/suspicious/noExplicitAny: an ECharts option is read as it comes
function drawn(draw: Draw): any {
  return draw(chartTheme(LOOK));
}

describe("the strip of repeat runs", () => {
  const table = [
    ...runs("default", [600, 1200, null]),
    ...runs("faster", [300]),
    ...runs("default", [1, 2], "cut.wait.mean"),
  ];
  const strip = stripOf(table, SCENARIOS, WAIT);

  it("has a dot for each repeat run of the measure, in the unit of the averages", () => {
    const option = drawn(stripOption(strip, UNITS, "1/h"));
    const [dots, averages] = option.series;
    expect(dots.data).toEqual([
      { value: [0, 10, 0, 0], row: 0 },
      { value: [0, 20, 1, 0], row: 0 },
      { value: [1, 5, 0, 1], row: 1 },
    ]);
    const [, low, mean, high] = averages.data[0].value;
    expect([low, mean, high]).toEqual([
      expect.closeTo((941.5 - 125.4) / 60),
      expect.closeTo(941.5 / 60),
      expect.closeTo((941.5 + 125.4) / 60),
    ]);
  });

  it("says of an option its average and how far its repeat runs lie apart", () => {
    const [first] = strip.rows;
    if (first === undefined) throw new Error("no row");
    expect(stripLines(strip, first, UNITS)).toEqual([
      "Average 15.7 min, likely 13.6 min to 17.8 min",
      "3 repeat runs, from 10 min to 20 min",
    ]);
  });

  it("draws some of a great many repeat runs, the first and the last among them", () => {
    const many = Array.from({ length: 20_001 }, (_, at) => at);
    const [row] = stripOf(runs("default", many), SCENARIOS, WAIT).rows;
    expect(row?.runs).toHaveLength(MOST_DOTS);
    expect([row?.runs[0]?.value, row?.runs.at(-1)?.value, row?.count]).toEqual([0, 20_000, 20_001]);
  });

  it("tells the least and the most of all the repeat runs, drawn or not (review)", () => {
    const many = Array.from({ length: 1000 }, (_, at) =>
      at === 501 ? 6000 : at === 503 ? 60 : 600,
    );
    const long = stripOf(runs("default", many), SCENARIOS, WAIT);
    const [row] = long.rows;
    if (row === undefined) throw new Error("no row");
    expect(row.runs.every(({ value }) => value === 600)).toBe(true);
    expect(stripLines(long, row, UNITS)[1]).toBe("1,000 repeat runs, from 1 min to 100 min");
  });

  it("is drawn by ECharts", () => {
    const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 600, height: 200 });
    chart.setOption(drawn(stripOption(strip, UNITS, "1/h")));
    expect(chart.renderToSVGString()).toContain("15.7 min");
    chart.dispose();
  });
});

describe("how the likely range narrows", () => {
  it("has a line for each option, whose end is the key number's range", () => {
    const data = narrowingOf(
      [...ranges("default", [600, 300, 125.4]), ...ranges("faster", [900, null])],
      WAIT,
    );
    const { series, tooltip, xAxis } = drawn(narrowingOption(data, UNITS, "1/h"));
    // biome-ignore lint/suspicious/noExplicitAny: an ECharts option is read as it comes
    expect(series.map((line: any) => line.data)).toEqual([
      [
        { value: [2, 10], row: 0 },
        { value: [3, 5], row: 1 },
        { value: [4, expect.closeTo(2.09)], row: 2 },
      ],
      [{ value: [2, 15], row: 0 }],
    ]);
    expect(xAxis.max).toBe(4);
    const tip = tooltip.formatter({ data: { row: 2 } }) as HTMLElement;
    expect(tip.textContent).toContain("After 4 repeat runs");
    expect(tip.textContent).toContain("default: 15 min ± 2.09 min");
  });

  it("ends its axis at the range after five, where the first few would flatten the rest", () => {
    const halves = [6000, 2000, 900, 540, ...Array.from({ length: 7 }, () => 300)];
    const long = narrowingOf(ranges("default", halves), WAIT);
    expect(drawn(narrowingOption(long, UNITS, "1/h")).yAxis.max).toBe(10);
    expect(clippedText(long)).toMatch(/table has them/);
    // The first two were nearly equal, the third was not (review).
    const late = narrowingOf(ranges("default", [60, 9000, ...halves.slice(2)]), WAIT);
    expect(clippedText(late)).toMatch(/table has them/);
    const short = narrowingOf(ranges("default", halves.slice(0, 5)), WAIT);
    expect(drawn(narrowingOption(short, UNITS, "1/h")).yAxis.max).toBeUndefined();
    expect(clippedText(short)).toBe("");
  });

  it("is not drawn where no range is", () => {
    expect(narrows(narrowingOf(ranges("default", [0, 0, 0]), WAIT))).toBe(false);
    expect(narrows(narrowingOf(ranges("default", [5]), WAIT))).toBe(false);
    expect(narrows(narrowingOf([], WAIT))).toBe(false);
    expect(narrows(narrowingOf(ranges("default", [5, 4]), WAIT))).toBe(true);
  });
});
