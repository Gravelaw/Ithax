/** What the canvas says of the last run (issue 269). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ReactFlowProvider } from "@xyflow/react";
import { describe, expect, it, vi } from "vitest";
import { aRun, LINE_FINDINGS, lineSummary, optionsSummary } from "../test/runs";
import { AfterRunBar, ranMarks, ranWords } from "./AfterRun";
import type { LastAnswer } from "./ModelAbout";

function answer(body: Partial<LastAnswer["body"]> = {}): LastAnswer {
  return {
    run: aRun(),
    body: { summary: lineSummary(), findings: LINE_FINDINGS, issues: [], ...body },
  };
}

describe("the marks of the last run", () => {
  it("gives each block its busy share and wait, and the bottleneck its chip", () => {
    const marks = ranMarks(answer(), "default");
    expect([...marks.keys()]).toEqual(["cut", "weld"]);
    expect(marks.get("cut")).toEqual({
      busy: { share: 0.6, text: "60%" },
      wait: "1.8 min",
      items: null,
      isBottleneck: false,
      isOld: false,
    });
    expect(marks.get("weld")).toMatchObject({ wait: "15.7 min", isBottleneck: true });
  });

  it("counts what arrived at a source and went out at a sink, whole but for a few", () => {
    const summary = lineSummary();
    const scenarios = summary.scenarios as Record<string, { metrics: Record<string, unknown> }>;
    if (scenarios.default === undefined) throw new Error("no scenario");
    const mean = (mean: number) => ({ mean, half_width: null, unit: "1", n: 30 });
    scenarios.default.metrics = { "arrivals.created": mean(2879.6), "exit.count": mean(3.24) };
    const marks = ranMarks(answer({ summary }), "default");
    expect(marks.get("arrivals")).toMatchObject({ items: "2,880 arrived", busy: null, wait: null });
    expect(marks.get("exit")?.items).toBe("3.2 went out");
    const mark = marks.get("arrivals");
    expect(mark && ranWords(mark)).toBe("in the last run, 2,880 arrived");
    // Batches of ten: what is inside them, so that no item looks lost (issue 820).
    scenarios.default.metrics = { "exit.count": mean(100), "exit.items": mean(1000) };
    expect(ranMarks(answer({ summary }), "default").get("exit")?.items).toBe("1,000 went out");
  });

  it("shows the option asked for, whose findings are its own", () => {
    const marks = ranMarks(answer({ summary: optionsSummary() }), "faster");
    expect(marks.get("weld")).toMatchObject({ wait: "10.7 min", isBottleneck: false });
    expect(ranMarks(answer(), "gone").size).toBe(0);
  });

  it("says in words what the marks show, and that they are old", () => {
    const words = (body: Partial<LastAnswer["body"]>) => {
      const mark = ranMarks(answer(body), "default").get("weld");
      return mark === undefined ? "" : ranWords(mark);
    };
    expect(words({})).toBe("in the last run, busy 90.1%, average wait 15.7 min, the bottleneck");
    expect(words({ model_changed: true })).toMatch(/^in the last run, before the model changed, /);
  });

  it("skips a measure without a number", () => {
    const summary = lineSummary();
    const scenarios = summary.scenarios as Record<string, { metrics: Record<string, unknown> }>;
    if (scenarios.default === undefined) throw new Error("no scenario");
    scenarios.default.metrics = {
      "cut.utilization": { mean: null, half_width: null, unit: "1", n: 0 },
    };
    expect(ranMarks(answer({ summary }), "default").size).toBe(0);
  });
});

describe("the bar of the last run", () => {
  function bar(options: string[], body = {}) {
    const [onOption, onShow] = [vi.fn(), vi.fn()];
    render(
      <ReactFlowProvider>
        <AfterRunBar
          answer={answer(body)}
          option={options[0] ?? ""}
          isShown
          {...{ options, onOption, onShow }}
        />
      </ReactFlowProvider>,
    );
    return { onOption, onShow };
  }

  it("names the run, asks which option only when there are several, and hides", async () => {
    const { onOption, onShow } = bar(["default", "faster"]);
    expect(screen.getByText(/^Showing the run of 8 Nov 2026/)).toBeVisible();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Option" }), "faster");
    expect(onOption).toHaveBeenCalledWith("faster");
    await userEvent.click(screen.getByRole("button", { name: "Hide the run" }));
    expect(onShow).toHaveBeenCalledWith(false);
  });

  it("keeps the keyboard on the button that hides and shows (review)", async () => {
    const shown = { answer: answer(), options: ["default"], option: "default", onOption: vi.fn() };
    const bars = (isShown: boolean) => (
      <ReactFlowProvider>
        <AfterRunBar {...shown} isShown={isShown} onShow={vi.fn()} />
      </ReactFlowProvider>
    );
    const { rerender } = render(bars(true));
    await userEvent.click(screen.getByRole("button", { name: "Hide the run" }));
    rerender(bars(false));
    expect(screen.getByRole("button", { name: "Show the last run" })).toHaveFocus();
    expect(screen.queryByText(/^Showing the run of/)).toBeNull();
    rerender(bars(true));
    expect(screen.getByRole("button", { name: "Hide the run" })).toHaveFocus();
  });

  it("says that the model has changed since", () => {
    bar(["default"], { model_changed: true });
    expect(screen.getByText(/^The model has changed since the run of/)).toBeVisible();
    expect(screen.queryByRole("combobox")).toBeNull();
  });
});
