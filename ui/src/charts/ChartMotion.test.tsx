/**
 * When a chart moves (`docs/design/design-system.md` "Chart theme", Motion), and how it and
 * its table light a row together. ECharts is a stand-in that records what it is asked.
 */
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SettingsProvider } from "../settings/SettingsContext";
import { FakeService, SETTINGS } from "../test/fakes";
import { designTokens } from "../theme/tokens";
import { Chart } from "./Chart";
import { RowLight } from "./RowLight";
import type { Draw } from "./theme";

const options: { animationDuration: number; animationDurationUpdate: number }[] = [];
const actions: { type: string; notBlur?: boolean; batch: unknown[] }[] = [];
const events = new Map<string, (event: unknown) => void>();
const resize = vi.fn();
vi.mock("./draw", async () => {
  const { chartTheme } = await import("./theme");
  const chart = {
    setOption: (option: (typeof options)[0]) => options.push(option),
    dispatchAction: (action: (typeof actions)[0]) => actions.push(action),
    on: (name: string, listener: (event: unknown) => void) => events.set(name, listener),
    getZr: () => ({ on: () => undefined }),
    getWidth: () => 0,
    getHeight: () => 0,
    resize,
    dispose: () => undefined,
  };
  return { chartTheme, drawIn: () => chart };
});

const drawing =
  (values: number[]): Draw =>
  (theme) =>
    theme.chart({
      tip: () => null,
      xAxis: theme.values(),
      yAxis: theme.rows(values.map(String).map((name) => ({ name, value: name }))),
      series: [
        theme.bars(
          0,
          "Bars",
          values.map((value, row) => ({ value, row })),
        ),
      ],
    });

function shown(draw: Draw, light: RowLight) {
  return (
    <SettingsProvider
      key="settings"
      client={new FakeService().client()}
      initial={SETTINGS}
      root={document.createElement("div")}
    >
      <Chart draw={draw} label="Bars" light={light} height="4rem" />
      <table>
        <tbody {...light.body}>
          <tr data-row={0}>
            <td>zero</td>
          </tr>
          <tr data-row={1}>
            <td>
              <button type="button">one</button>
            </td>
          </tr>
        </tbody>
      </table>
    </SettingsProvider>
  );
}

const durations = () =>
  options.map((option) => [option.animationDuration, option.animationDurationUpdate]);

beforeEach(() => {
  options.length = 0;
  actions.length = 0;
  const { style } = document.documentElement;
  style.cssText = "";
  for (const [name, value] of Object.entries(designTokens.motion)) {
    style.setProperty(`--${name}`, value);
  }
});

describe("a chart's motion", () => {
  it("draws slowly at first, then moves with its data, and is still for a new theme", async () => {
    const light = new RowLight();
    const first = drawing([1, 2]);
    const { rerender } = render(shown(first, light));
    await waitFor(() => expect(durations()).toEqual([[300, 200]]));
    // Nothing was resized: the first draw's motion is not cut short.
    expect(resize).not.toHaveBeenCalled();
    rerender(shown(first, light));
    expect(options).toHaveLength(1);
    const next = drawing([2, 1]);
    rerender(shown(next, light));
    expect(durations().at(-1)).toEqual([200, 200]);
    document.documentElement.style.setProperty("--color-text", "#123456");
    rerender(shown(next, light));
    expect(options).toHaveLength(3);
    expect(durations().at(-1)).toEqual([0, 0]);
    expect(options.at(-1)).toMatchObject({ animation: false });
  });

  it("is still while the tokens are: motion reduced or off, or after a key", async () => {
    // Where they are still is `themeCss`'s (`theme/tokens.test.ts`).
    for (const name of ["press", "fast", "base", "slow"]) {
      document.documentElement.style.setProperty(`--duration-${name}`, "0ms");
    }
    render(shown(drawing([1]), new RowLight()));
    await waitFor(() => expect(durations()).toEqual([[0, 0]]));
    expect(options[0]).toMatchObject({ animation: false, stateAnimation: { duration: 0 } });
  });
});

describe("a chart and its table", () => {
  it("light the same row, from either", async () => {
    render(shown(drawing([1, 2]), new RowLight()));
    await waitFor(() => expect(options).toHaveLength(1));
    const [zero, one] = screen.getAllByRole("row");
    // The table's row lights the chart's mark.
    fireEvent.pointerOver(screen.getByText("zero"));
    expect(zero).toHaveAttribute("data-lit");
    expect(actions.at(-1)).toEqual({
      type: "highlight",
      notBlur: false,
      batch: [{ seriesIndex: 0, dataIndex: 0 }],
    });
    // The keyboard does too, on a control in the row.
    fireEvent.pointerLeave(zero?.parentElement as HTMLElement);
    act(() => screen.getByRole("button", { name: "one" }).focus());
    expect(zero).not.toHaveAttribute("data-lit");
    expect(one).toHaveAttribute("data-lit");
    act(() => screen.getByRole("button", { name: "one" }).blur());
    expect(one).not.toHaveAttribute("data-lit");
    expect(actions.at(-1)?.type).toBe("downplay");
    // The chart's mark lights the table's row, until the pointer leaves.
    events.get("updateAxisPointer")?.({ seriesIndex: 0, dataIndex: 1, axesInfo: [{}] });
    expect(one).toHaveAttribute("data-lit");
    // The pointer goes straight to the row: the chart's farewell, which comes last, is not heard.
    fireEvent.pointerOver(screen.getByRole("button", { name: "one" }));
    events.get("updateAxisPointer")?.({ axesInfo: [] });
    expect(one).toHaveAttribute("data-lit");
    fireEvent.pointerOver(screen.getByText("zero"));
    events.get("updateAxisPointer")?.({ seriesIndex: 0, dataIndex: 1, axesInfo: [{}] });
    events.get("globalout")?.({});
    expect(one).not.toHaveAttribute("data-lit");
    // A mark under the pointer says nothing itself, but on a map, where it says its route.
    events.get("mouseover")?.({ data: { row: 1 } });
    expect(one).not.toHaveAttribute("data-lit");
    events.get("mouseover")?.({ data: { route: 1 } });
    expect(one).toHaveAttribute("data-lit");
    events.get("mouseout")?.({ data: { row: 1 } });
    expect(one).toHaveAttribute("data-lit");
    events.get("mouseout")?.({ data: { route: 1 } });
    expect(one).not.toHaveAttribute("data-lit");
  });

  it("go back to the row that holds the focus when the pointer leaves, and to the pointer's", async () => {
    render(shown(drawing([1, 2]), new RowLight()));
    await waitFor(() => expect(options).toHaveLength(1));
    const [zero, one] = screen.getAllByRole("row");
    const body = zero?.parentElement as HTMLElement;
    const button = screen.getByRole("button", { name: "one" });
    act(() => button.focus());
    // Over the table and away, and then over the chart and away.
    fireEvent.pointerOver(screen.getByText("zero"));
    expect(zero).toHaveAttribute("data-lit");
    fireEvent.pointerLeave(body);
    expect(zero).not.toHaveAttribute("data-lit");
    expect(one).toHaveAttribute("data-lit");
    events.get("updateAxisPointer")?.({ seriesIndex: 0, dataIndex: 0 });
    expect(zero).toHaveAttribute("data-lit");
    events.get("globalout")?.({});
    expect(one).toHaveAttribute("data-lit");
    // The focus goes while the pointer is at a row: that row is lit.
    fireEvent.pointerOver(screen.getByText("zero"));
    act(() => button.blur());
    expect(zero).toHaveAttribute("data-lit");
    fireEvent.pointerLeave(body);
    expect(zero).not.toHaveAttribute("data-lit");
    expect(one).not.toHaveAttribute("data-lit");
  });
});
