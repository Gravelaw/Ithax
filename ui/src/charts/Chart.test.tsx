/**
 * The ECharts chart: an image with a name, drawn as SVG, redrawn with a new option and
 * disposed of when it goes; its colours follow the colour-blind safe setting.
 */
import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import { Component, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { SettingsProvider } from "../settings/SettingsContext";
import { FakeService, SETTINGS } from "../test/fakes";
import { designTokens } from "../theme/tokens";
import { Chart, useChartColours, useSeriesColours } from "./Chart";
import { histogramData, histogramOption } from "./histogram";

const colours = { bars: "#000000", curve: "#000000", text: "#000000", grid: "#000000" };

/** A histogram whose axis names `column`, so the drawing shows which option it holds. */
function option(column: string) {
  return histogramOption(
    histogramData(
      { values: 10, histogram: { edges: [0, 1, 2], counts: [6, 4] } },
      { dist: "exponential", mean: 1 },
    ),
    { column, unit: "min", curveName: "Fitted" },
    colours,
  );
}

/** Shows that a child failed, and hands the error to `onCatch`. */
class Boundary extends Component<
  { children: ReactNode; onCatch: (error: unknown) => void },
  { failed: boolean }
> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override componentDidCatch(error: unknown) {
    this.props.onCatch(error);
  }
  override render() {
    return this.state.failed ? <p>The chart failed.</p> : this.props.children;
  }
}

describe("the chart", () => {
  it("draws its option as an SVG image with a name, and goes with its screen", async () => {
    const { rerender, unmount } = render(<Chart option={option("gap")} label="Histogram" />);
    // The image and its name are there at once; ECharts draws once it has loaded (issue 267).
    const image = screen.getByRole("img", { name: "Histogram" });
    await waitFor(() => expect(image).toHaveTextContent("gap (minutes)"));
    expect(image.querySelector("svg")).not.toBeNull();
    rerender(<Chart option={option("wait")} label="Histogram" />);
    expect(image).toHaveTextContent("wait (minutes)");
    unmount();
    expect(screen.queryByRole("img", { name: "Histogram" })).toBeNull();
  });

  it("draws the latest option given while ECharts loaded", async () => {
    const { rerender } = render(<Chart option={option("gap")} label="Histogram" />);
    rerender(<Chart option={option("wait")} label="Histogram" />);
    const image = screen.getByRole("img", { name: "Histogram" });
    await waitFor(() => expect(image).toHaveTextContent("wait (minutes)"));
    expect(image).not.toHaveTextContent("gap (minutes)");
  });

  it("draws nothing for a chart gone before ECharts loaded", async () => {
    const { unmount } = render(<Chart option={option("gap")} label="Histogram" />);
    const image = screen.getByRole("img", { name: "Histogram" });
    unmount();
    // The load finishes after the chart went: it is not drawn into the detached element.
    // The chart's own load was asked for first, so its `then` has run once this one resolves.
    await act(async () => {
      await import("./draw");
    });
    expect(image.querySelector("svg")).toBeNull();
  });

  it("lets a drawing ECharts refuses reach React, not a blank chart (review of PR 533)", async () => {
    const caught: unknown[] = [];
    // React reports the caught error on the console as well; it is expected here.
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const refused = { xAxis: {}, yAxis: {}, series: [{ type: "bar", xAxisIndex: 5, data: [1] }] };
    render(
      <Boundary onCatch={(error) => caught.push(error)}>
        <Chart option={refused} label="Refused" />
      </Boundary>,
    );
    expect(await screen.findByText("The chart failed.")).toBeVisible();
    expect(String(caught[0])).toMatch(/xAxis "5" not found/);
  });

  it("uses the colour-blind safe series colours when that setting is on", () => {
    const wrapper =
      (safe: boolean) =>
      ({ children }: { children: ReactNode }) => (
        <SettingsProvider
          client={new FakeService().client()}
          initial={{ ...SETTINGS, interface: { ...SETTINGS.interface, colour_blind_charts: safe } }}
          root={document.createElement("div")}
        >
          {children}
        </SettingsProvider>
      );
    const light = designTokens.themes.light;
    const standard = renderHook(() => useChartColours(), { wrapper: wrapper(false) }).result
      .current;
    expect(standard.bars).toBe(light["chart-1"]);
    expect(standard.curve).toBe(light["chart-2"]);
    const safe = renderHook(() => useChartColours(), { wrapper: wrapper(true) }).result.current;
    expect(safe.bars).toBe(light["chart-cb-1"]);
    expect(safe.curve).toBe(light["chart-cb-2"]);
    const series = renderHook(() => useSeriesColours(), { wrapper: wrapper(false) }).result.current;
    expect(series.series).toEqual(
      ["chart-1", "chart-2", "chart-3", "chart-4"].map((name) => light[name]),
    );
    const safeSeries = renderHook(() => useSeriesColours(), { wrapper: wrapper(true) }).result
      .current;
    expect(safeSeries.series).toEqual(
      ["chart-cb-1", "chart-cb-2", "chart-cb-3", "chart-cb-4"].map((name) => light[name]),
    );
    expect(safeSeries.text).toBe(light["text-muted"]);
  });
});
