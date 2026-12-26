/**
 * Pointing at a chart, with ECharts itself (`docs/design/design-system.md` "Chart theme",
 * Highlight): wherever the pointer is among the marks, the tooltip says a row, and the row
 * lit in the table is the one it says.
 */
import { render, waitFor } from "@testing-library/react";
import { getInstanceByDom } from "echarts/core";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import {
  barGroups,
  barsOption,
  decisionsOption,
  drawnDecisions,
  frontOption,
  overTimeOption,
  trialPoints,
  trialsOption,
} from "../results/charts";
import { unitsOf } from "../results/measureUnits";
import { scenariosOf, searchOf, solutionOf, tradeOffOf } from "../results/summary";
import { SettingsProvider } from "../settings/SettingsContext";
import { FakeService, SETTINGS } from "../test/fakes";
import { frontSummary, optionsSummary, planSummary, searchSummary } from "../test/runs";
import { Chart } from "./Chart";
import { histogramData, histogramOption } from "./histogram";
import { RowLight } from "./RowLight";
import { type ChartTheme, type Draw, itemRow, type Part } from "./theme";

const [WIDTH, HEIGHT] = [900, 320];

function given<T>(value: T | null | undefined): T {
  if (value === null || value === undefined) throw new Error("the fixture has none");
  return value;
}

/** 200 trials whose averages jump up and down, so that neighbours in number are far apart. */
function manyTrials(): Draw {
  const search = given(searchOf(searchSummary()));
  const first = given(search.trials[0]);
  const trials = Array.from({ length: 200 }, (_, index) => ({
    ...first,
    index,
    feasible: index % 3 !== 0,
    best: false,
    objective: { ...given(first.objective), mean: 60 + ((index * 37) % 101) },
  }));
  const many = { ...search, trials };
  return trialsOption(many, trialPoints(many));
}

function plan(): Draw {
  const solution = solutionOf(planSummary());
  return decisionsOption(solution, drawnDecisions(solution));
}

const CHARTS: [string, Draw][] = [
  ["trials", manyTrials()],
  [
    "histogram",
    histogramOption(
      histogramData(
        { values: 100, histogram: { edges: [0, 1, 2, 3, 4], counts: [60, 25, 10, 5] } },
        { dist: "exponential", mean: "1 min" },
      ),
      { column: "gap", unit: "min", curveName: "Fitted exponential" },
    ),
  ],
  [
    "average with its range",
    barsOption(given(barGroups(scenariosOf(optionsSummary()), unitsOf(optionsSummary()))[0])),
  ],
  ["decisions", plan()],
  ["trade-off front", frontOption(given(tradeOffOf(frontSummary())))],
  [
    "over time",
    overTimeOption({
      metric: "till.queue",
      unit: "",
      timeSymbol: "h",
      times: [0, 1, 2, 3],
      lines: [
        { scenario: "a", values: [1, 2, 3, 4] },
        { scenario: "b", values: [4, 3, 2, 1] },
      ],
    }),
  ],
];

describe("pointing at a chart", () => {
  beforeAll(async () => {
    await import("./draw");
  });
  beforeEach(() => {
    vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(WIDTH);
    vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(HEIGHT);
  });
  afterEach(() => vi.restoreAllMocks());

  it.each(CHARTS)("says and lights the same row everywhere (%s)", async (_name, draw) => {
    const said: { row: number | null } = { row: null };
    // The chart's own option; its tooltip's row is noted as ECharts asks for its words.
    const noted: Draw = (theme: ChartTheme) => {
      const option = draw(theme) as Part & { tooltip: { formatter: (params: unknown) => unknown } };
      const { formatter } = option.tooltip;
      option.tooltip.formatter = (params) => {
        const words = formatter(params);
        said.row = words === "" ? null : itemRow(params);
        return words;
      };
      return option;
    };
    const light = new RowLight();
    const lit: { row: number | null } = { row: null };
    light.listen((row) => {
      lit.row = row;
    });
    const picked: number[] = [];
    const { getByRole } = render(
      <SettingsProvider
        client={new FakeService().client()}
        initial={SETTINGS}
        root={document.createElement("div")}
      >
        <Chart draw={noted} label="Chart" light={light} onPick={(row) => picked.push(row)} />
      </SettingsProvider>,
    );
    const element = getByRole("img");
    await waitFor(() => expect(element.querySelector("svg")).not.toBeNull());
    const chart = given(getInstanceByDom(element));
    const pointer = chart.getZr().handler as unknown as {
      dispatch(name: string, event: { zrX: number; zrY: number }): void;
    };
    const wrong: string[] = [];
    // A mark that answers the pointer itself may be another row's than the nearest.
    chart.on("mouseover", ({ data }) => {
      const row = (data as { row?: number } | undefined)?.row;
      if (row !== undefined && row !== lit.row) wrong.push(`the mark of ${row} and ${lit.row}`);
    });
    const rows = new Set<number>();
    for (let x = 0; x < WIDTH; x += 13) {
      for (let y = 0; y < HEIGHT; y += 29) {
        if (!chart.containPixel("grid", [x, y])) continue;
        said.row = null;
        pointer.dispatch("mousemove", { zrX: x, zrY: y });
        // ECharts asks for no new words while the row is the one it already says.
        const now = said.row ?? [...rows].at(-1) ?? null;
        if (now === null || now !== lit.row) wrong.push(`${x},${y}: ${now} and ${lit.row}`);
        if (now !== null) {
          rows.delete(now);
          rows.add(now);
        }
      }
    }
    expect(wrong).toEqual([]);
    // A press picks the row that is lit, and one off the chart picks none (issue 1026).
    const press = (zrX: number, zrY: number) => {
      for (const name of ["mousemove", "mousedown", "mouseup", "click"])
        pointer.dispatch(name, { zrX, zrY });
    };
    press(WIDTH / 2, HEIGHT / 2);
    expect(picked).toEqual([lit.row]);
    light.set(null, "chart");
    press(1, 1);
    expect(picked).toHaveLength(1);
    expect(rows.size).toBeGreaterThan(1);
  });
});
