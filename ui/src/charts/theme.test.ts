/**
 * The one chart theme (`docs/design/design-system.md` "Chart theme"): every chart's frame,
 * the average with its likely range, tooltips as text, and no look set outside it.
 */
import { init } from "echarts/core";
import { describe, expect, it } from "vitest";
import chartsSource from "../results/charts.ts?raw";
import { contrast } from "../test/contrast";
import { LOOK } from "../test/look";
import { designTokens } from "../theme/tokens";
import { chartTheme } from "./draw";
import histogramSource from "./histogram.ts?raw";
import { type Part, withUnit } from "./theme";

type Drawn = {
  type: string;
  shape: Record<string, number>;
  style: Record<string, string | number>;
};

/** `foreground` at `opacity` over `background`, mixed in sRGB as a browser does. */
function mix(foreground: string, background: string, opacity: number): string {
  const part = (colour: string, at: number) => Number.parseInt(colour.slice(at, at + 2), 16);
  const mixed = [1, 3, 5].map((at) =>
    Math.round(part(foreground, at) * opacity + part(background, at) * (1 - opacity)),
  );
  return `#${mixed.map((value) => value.toString(16).padStart(2, "0")).join("")}`;
}

function range(theme: ReturnType<typeof chartTheme>, values: (number | null)[]): Drawn[] {
  const series = theme.ranges("Busy", []) as {
    renderItem(params: unknown, api: unknown): { children: Drawn[] };
  };
  return series.renderItem(
    {},
    {
      value: (dimension: number) => values[dimension] ?? Number.NaN,
      coord: ([x = 0, y = 0]: number[]) => [x * 10, y * 30 + 15],
    },
  ).children;
}

describe("the likely range of an average", () => {
  it("is a rounded bar with a dot at the average; without a range, a dot alone", () => {
    const [bar, dot] = range(chartTheme(LOOK), [1, 40, 50, 60, 0]);
    expect(bar?.shape).toMatchObject({ x: 400, y: 40, width: 200, height: 10, r: 5 });
    expect(dot?.shape).toMatchObject({ cx: 500, cy: 45 });
    expect(range(chartTheme(LOOK), [1, null, 50, null, 0]).map((mark) => mark.type)).toEqual([
      "circle",
    ]);
  });

  it.each(
    (["light", "dark"] as const).flatMap((theme) =>
      (["chart-", "chart-cb-"] as const).map((prefix) => [theme, prefix] as const),
    ),
  )("has 3:1 at the dot, its ring and the bar's edge (%s, %s; WCAG 1.4.11)", (name, prefix) => {
    const tokens = designTokens.themes[name];
    const surface = tokens.surface ?? "";
    const series = [1, 2, 3, 4].map((index) => tokens[`${prefix}${index}`] ?? "");
    const theme = chartTheme({ ...LOOK, series, surface });
    for (const [index, colour] of series.entries()) {
      const [bar, dot] = range(theme, [0, 40, 50, 60, index]);
      expect(bar?.style).toMatchObject({ fill: colour, stroke: colour });
      expect(contrast(colour, surface)).toBeGreaterThanOrEqual(3);
      // The dot is only ever next to its ring, which is the page's colour, 2 px wide.
      expect(dot?.style).toMatchObject({ fill: colour, stroke: surface, lineWidth: 2 });
      // The bar is a tint: its edge, not its fill, is what must be seen.
      const tint = mix(colour, surface, Number(bar?.style.fillOpacity));
      expect(contrast(tint, surface)).toBeLessThan(3);
    }
  });
});

describe("the frame", () => {
  const theme = chartTheme({ ...LOOK, first: 300, update: 200, fade: 150 });
  const chart = theme.chart({
    tip: (row) => ({ title: "<b>till</b>", lines: [{ text: `row ${row}`, series: 1 }] }),
    xAxis: theme.along({ unit: "min" }),
    yAxis: theme.up(),
    series: [],
  }) as { tooltip: { formatter(params: unknown): HTMLElement | "" } } & Part;

  it("moves by the durations given, and not at all without them", () => {
    expect(chart).toMatchObject({
      animation: true,
      animationDuration: 300,
      animationDurationUpdate: 200,
      stateAnimation: { duration: 150 },
    });
    const still = chartTheme(LOOK);
    expect(still.chart({ tip: () => null, xAxis: {}, yAxis: {}, series: [] })).toMatchObject({
      animation: false,
      stateAnimation: { duration: 0 },
    });
  });

  it("has its gridlines on the value axis only", () => {
    expect(theme.up()).toMatchObject({ splitLine: { lineStyle: { color: LOOK.hairline } } });
    expect(theme.along()).toMatchObject({ splitLine: { show: false }, axisLine: { show: false } });
  });

  it("shows a name typed by a person as text, never as HTML", () => {
    const tip = chart.tooltip.formatter([{ data: { row: 3 } }]);
    if (tip === "") throw new Error("no tooltip");
    expect(tip.querySelector("b")).toBeNull();
    expect([...tip.children].map((line) => line.textContent)).toEqual(["<b>till</b>", "■ row 3"]);
    expect(chart.tooltip.formatter([{ data: {} }])).toBe("");
  });

  it("writes a unit after its number", () => {
    expect([withUnit("90", "%"), withUnit("2", "min"), withUnit("3", "")]).toEqual([
      "90%",
      "2 min",
      "3",
    ]);
  });
});

describe("rows of options", () => {
  it("are parted by a line between two components, and nowhere else", () => {
    const theme = chartTheme(LOOK);
    const rows = ["a", "a", "b", "b", "c", "c"].map((name, at) => ({
      name,
      option: `o${at % 2}`,
      value: "1",
    }));
    const box = document.createElement("div");
    const chart = init(box, null, { renderer: "svg", width: 600, height: 300 });
    chart.setOption(
      theme.chart({
        tip: () => null,
        xAxis: theme.values(),
        yAxis: theme.rows(rows),
        series: [
          theme.ranges(
            "r",
            rows.map((_, row) => ({ value: [row, 1, 2, 3, 0], row })),
          ),
        ],
      }),
    );
    const centre = (row: number) => Number(chart.convertToPixel({ yAxisIndex: 0 }, row));
    const flat = [...box.querySelectorAll("path")].flatMap((path) => {
      const found = /^M([\d.]+) ([\d.]+)L([\d.]+) ([\d.]+)$/.exec(path.getAttribute("d") ?? "");
      return found !== null && found[2] === found[4] ? [Number(found[2])] : [];
    });
    expect(flat).toEqual([
      expect.closeTo((centre(1) + centre(2)) / 2, -0.5),
      expect.closeTo((centre(3) + centre(4)) / 2, -0.5),
    ]);
    chart.dispose();
  });
});

describe("a chart's own code", () => {
  it.each([
    ["results/charts.ts", chartsSource],
    ["charts/histogram.ts", histogramSource],
  ])("sets no look of its own (%s)", (_file, source) => {
    const code = source.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
    expect(code).not.toMatch(
      /\b(color|colour|lineStyle|itemStyle|textStyle|axisLabel|axisLine|splitLine|animation\w*|fontSize|grid|tooltip)\s*:/,
    );
    expect(code).not.toMatch(/#[0-9a-f]{6}\b/i);
  });
});
