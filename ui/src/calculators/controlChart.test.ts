/** The drawing of a control chart (issue 951): what it holds, and what it leaves out. */
import { describe, expect, it } from "vitest";
import type { CalculatedTable } from "../api/types";
import { type ChartLook, chartTheme } from "../charts/theme";
import { controlChart } from "./controlChart";

const LOOK: ChartLook = {
  series: ["one", "two"],
  surface: "surface",
  overlay: "overlay",
  border: "border",
  pointer: "pointer",
  hairline: "hairline",
  text: "text",
  muted: "muted",
  font: "sans-serif",
  scale: 1,
  first: 0,
  update: 0,
  fade: 0,
};

const table = (rows: CalculatedTable["rows"]): CalculatedTable => ({
  name: "points",
  title: "The chart",
  columns: [
    { name: "at", title: "Unit", unit: "1" },
    { name: "value", title: "Defects", unit: "1" },
    { name: "lower", title: "Lower limit", unit: "1" },
    { name: "centre", title: "Centre line", unit: "1" },
    { name: "upper", title: "Upper limit", unit: "1" },
    { name: "signal", title: "Signal", unit: null },
  ],
  rows,
  chart: "control",
});

type Series = { name: string; data: { value: unknown[]; row: number }[] };

const drawn = (rows: CalculatedTable["rows"]) =>
  controlChart(table(rows))(chartTheme(LOOK)) as { series: Series[]; legend?: unknown };

describe("The drawing of a control chart", () => {
  it("marks the points that signal, and leaves out a limit there is not", () => {
    const { series, legend } = drawn([
      [1, 2, null, 3, 8, null],
      [2, 9, null, 3, 8, "above the upper limit"],
    ]);
    expect(series.map(({ name }) => name)).toEqual([
      "Defects",
      "Upper limit",
      "Centre line",
      "Signals",
    ]);
    expect(series.at(-1)?.data).toEqual([{ value: [2, 9], row: 1 }]);
    expect(legend).toBeDefined();
  });

  it("tells ticks that lie close together apart, and drops dots that would run together", () => {
    const near = drawn([
      [1, 1000000.1, 1000000, 1000000.2, 1000000.4, null],
      [2, 1000000.3, 1000000, 1000000.2, 1000000.4, null],
    ]) as unknown as { yAxis: { axisLabel: { formatter(tick: number): string } } };
    expect(near.yAxis.axisLabel.formatter(1000000.15)).toBe("1,000,000.15");
    const many = Array.from({ length: 5000 }, (_, at) => [at + 1, at % 7, 0, 3, 9, null]);
    expect(drawn(many).series[0]).toMatchObject({ showSymbol: false });
    expect(drawn(many.slice(0, 30)).series[0]).toMatchObject({ showSymbol: true });
  });

  it("puts the word of a limit at the end only where the limit reaches it", () => {
    const words = (last: number | null) => {
      const { series } = drawn([
        [1, 2, 1, 3, 8, null],
        [2, 4, last, 3, 8, null],
      ]);
      const lower = series.find(({ name }) => name === "Lower limit");
      return (lower as unknown as { endLabel: { show: boolean } }).endLabel.show;
    };
    expect([words(1), words(null)]).toEqual([true, false]);
  });

  it("has no legend where nothing signals, and a gap where one point has no limit", () => {
    const { series, legend } = drawn([
      [1, 2, null, 3, 8, null],
      [2, 3, 0.5, 3, 7, null],
    ]);
    expect(legend).toBeUndefined();
    expect(series.find(({ name }) => name === "Lower limit")?.data).toEqual([
      { value: [1, null], row: 0 },
      { value: [2, 0.5], row: 1 },
    ]);
  });
});
