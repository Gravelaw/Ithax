/**
 * The ECharts chart: an image with a name, drawn as SVG, redrawn with a new option and
 * disposed of when it goes; its colours follow the colour-blind safe setting.
 */
import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import { Component, type ReactNode } from "react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import type { InterfacePreferences } from "../api/types";
import { SettingsProvider } from "../settings/SettingsContext";
import { FakeService, SETTINGS } from "../test/fakes";
import { designTokens } from "../theme/tokens";
import { Chart, useChartLook } from "./Chart";
import { histogramData, histogramOption } from "./histogram";
import { RowLight } from "./RowLight";

/** A histogram whose axis names `column`, so the drawing shows which option it holds. */
function draw(column: string) {
  return histogramOption(
    histogramData(
      { values: 10, histogram: { edges: [0, 1, 2], counts: [6, 4] } },
      { dist: "exponential", mean: 1 },
    ),
    { column, unit: "min", curveName: "Fitted" },
  );
}

const light = new RowLight();

/** The settings a chart reads its colours and motion from; motion off, so it draws at once. */
function wrapped(preferences: Partial<InterfacePreferences>) {
  const initial = { ...SETTINGS, interface: { ...SETTINGS.interface, ...preferences } };
  return ({ children }: { children: ReactNode }) => (
    <SettingsProvider
      client={new FakeService().client()}
      initial={initial}
      root={document.createElement("div")}
    >
      {children}
    </SettingsProvider>
  );
}
const inSettings = { wrapper: wrapped({ motion: "off" }) };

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
  // Read from disk once, outside any test's wait: on a busy machine that alone takes over 1 s.
  beforeAll(async () => {
    await import("./draw");
  });

  it("draws its option as an SVG image with a name, and goes with its screen", async () => {
    const { rerender, unmount } = render(
      <Chart draw={draw("gap")} label="Histogram" light={light} />,
      inSettings,
    );
    // The image and its name are there at once; ECharts draws once it has loaded (issue 267).
    const image = screen.getByRole("img", { name: "Histogram" });
    await waitFor(() => expect(image).toHaveTextContent("gap"));
    expect(image.querySelector("svg")).not.toBeNull();
    rerender(<Chart draw={draw("wait")} label="Histogram" light={light} />);
    expect(image).toHaveTextContent("wait");
    unmount();
    expect(screen.queryByRole("img", { name: "Histogram" })).toBeNull();
  });

  it("draws the latest option given while ECharts loaded", async () => {
    const { rerender } = render(
      <Chart draw={draw("gap")} label="Histogram" light={light} />,
      inSettings,
    );
    rerender(<Chart draw={draw("wait")} label="Histogram" light={light} />);
    const image = screen.getByRole("img", { name: "Histogram" });
    await waitFor(() => expect(image).toHaveTextContent("wait"));
    expect(image).not.toHaveTextContent("gap");
  });

  it("draws nothing for a chart gone before ECharts loaded", async () => {
    const { unmount } = render(
      <Chart draw={draw("gap")} label="Histogram" light={light} />,
      inSettings,
    );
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
        <Chart draw={() => refused} label="Refused" light={light} />
      </Boundary>,
      inSettings,
    );
    expect(await screen.findByText("The chart failed.")).toBeVisible();
    expect(String(caught[0])).toMatch(/xAxis "5" not found/);
  });

  it("uses the colour-blind safe series colours when that setting is on", () => {
    const { light: tokens } = designTokens.themes;
    const look = (colour_blind_charts: boolean) =>
      renderHook(() => useChartLook(), { wrapper: wrapped({ colour_blind_charts }) }).result
        .current;
    expect(look(false).series).toEqual([1, 2, 3, 4].map((index) => tokens[`chart-${index}`]));
    expect(look(true).series).toEqual([1, 2, 3, 4].map((index) => tokens[`chart-cb-${index}`]));
    expect(look(true).muted).toBe(tokens["text-muted"]);
  });
});
