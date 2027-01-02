/** The charts that the PDF holds (issue 270). */
import { describe, expect, it } from "vitest";
import type { Summary } from "../api/types";
import {
  frontSummary,
  lineSummary,
  optionsSummary,
  paretoSummary,
  planSummary,
  searchSummary,
} from "../test/runs";
import { chartBlocks } from "./exportPdf";
import { mainMeasures, reportCharts } from "./reportCharts";

const titles = (summary: Summary) => reportCharts(summary, null).map(({ title }) => title);

/** A run of `count` stations, each busier and with a longer wait than the one before. */
function stations(count: number): Summary {
  const metrics = Object.fromEntries(
    Array.from({ length: count }, (_, at) => [
      [`s${at}.utilization`, { mean: at / count, half_width: 0.01, unit: "1", n: 30 }],
      [`s${at}.wait.mean`, { mean: 60 * at, half_width: 1, unit: "s", n: 30 }],
    ]).flat(),
  );
  return { ...lineSummary(), scenarios: { default: { set: {}, metrics } } };
}

describe("the report's charts", () => {
  it("are those of the kind of run", () => {
    expect(titles(lineSummary())[0]).toMatch(/^Busy share by component/);
    expect(titles(planSummary())).toEqual(["Decisions"]);
    expect(titles(frontSummary())[0]).toBe("The trade-off front");
    expect(titles(searchSummary())[0]).toBe("The trials of the search");
    expect(titles(paretoSummary())[0]).toBe("The trade-off front");
  });

  it("have a dot for each repeat run of the measure that says most", () => {
    const [metric = ""] = mainMeasures(optionsSummary());
    const repeats = ["default", "faster"].flatMap((scenario) =>
      [0, 1].map((replication) => ({ scenario, replication, metric, value: 60, unit: "s" })),
    );
    const last = reportCharts(optionsSummary(), repeats).at(-1);
    expect(last?.title).toBe("Each repeat run: weld: average wait");
    // One run has no spread to show.
    const once = reportCharts(
      optionsSummary(),
      repeats.filter((row) => row.replication === 0),
    );
    expect(once.map(({ title }) => title)).not.toContain(last?.title);
  });

  it("draw every component that fits on a page, else the largest", () => {
    const [few] = reportCharts(stations(12), null);
    expect(few?.note).not.toContain("left out");
    const [many] = reportCharts(stations(300), null);
    expect(many?.note).toMatch(/The \d+ smallest are left out\.$/);
    expect(many?.rem).toBeLessThanOrEqual(40);
  });

  it("keep room for a note only where they have one (review)", () => {
    const picture = { pixels: new Uint8Array(3), columns: 1, lines: 1 };
    const chart = { title: "Waits", note: null, draw: () => ({}), rem: 18 };
    expect(chartBlocks(chart, picture, true)).toMatchObject([{}, { keep: false }]);
    const noted = chartBlocks({ ...chart, note: "Dot: the average." }, picture, true);
    expect(noted).toMatchObject([{}, { keep: true }, { text: "Dot: the average." }]);
  });

  it("lead with the longest wait of any option (review)", () => {
    const wait = (mean: number) => ({ mean, half_width: 1, unit: "s", n: 30 });
    const option = (a: number, b: number) => ({
      set: {},
      metrics: { "a.wait.mean": wait(a), "b.wait.mean": wait(b) },
    });
    const scenarios = { before: option(60, 30), after: option(10, 90) };
    expect(mainMeasures({ ...lineSummary(), scenarios })).toEqual(["b.wait.mean"]);
  });

  it("leave an item type's to its block's (issue 1164)", () => {
    const wait = (mean: number) => ({ mean, half_width: 1, unit: "s", n: 30 });
    const metrics = { "a.wait.mean": wait(60), "a.cake.wait.mean": wait(90) };
    const scenarios = { base: { set: {}, metrics } };
    expect(mainMeasures({ ...lineSummary(), scenarios })).toEqual(["a.wait.mean"]);
  });

  it("lead with the longest wait", () => {
    expect(mainMeasures(stations(5))).toEqual(["s4.wait.mean"]);
    expect(mainMeasures({})).toEqual([]);
  });
});
