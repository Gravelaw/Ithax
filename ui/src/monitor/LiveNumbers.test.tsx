/** The key numbers and trials of a run that goes on (spec 3 "Run monitor"; issue 116). */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { aRun } from "../test/runs";
import {
  type Live,
  LiveNumbers,
  type Metrics,
  MOST_LISTED,
  NOTHING_YET,
  noNumbersText,
  type Trial,
  withEvent,
} from "./LiveNumbers";

const numbers = (
  scenario: string,
  finished: number,
  mean: number,
  half: number | null,
): Metrics => ({
  type: "metrics",
  scenario,
  values: { "till.wait.mean": { mean, half_width: half, unit: "s", n: finished } },
  measures: 1,
  finished,
  planned: 30,
});

const trial = (candidate: number, scenario: string | null = null): Trial => ({
  type: "candidate",
  scenario,
  candidate,
  values: { tills: { value: candidate + 1, unit: "1" }, pause: { value: 90, unit: "s" } },
  objectives: { "till.wait.mean": { value: candidate === 0 ? null : 120, unit: "s" } },
  feasible: candidate > 0,
});

const live = (...events: (Metrics | Trial)[]): Live => events.reduce(withEvent, NOTHING_YET);

const cells = (row: HTMLElement) =>
  within(row)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);

describe("the key numbers so far", () => {
  it("says from how many repeat runs they are, and the range once there are two", () => {
    const view = render(<LiveNumbers live={live(numbers("default", 1, 240, null))} run={aRun()} />);
    expect(screen.getByRole("table", { name: "So far, from 1 of 30 repeat runs" })).toBeVisible();
    expect(cells(screen.getByRole("row", { name: /^till: average wait/ }))).toEqual(["4 min"]);
    view.rerender(<LiveNumbers live={live(numbers("default", 8, 240, 30))} run={aRun()} />);
    expect(cells(screen.getByRole("row", { name: /^till: average wait/ }))).toEqual([
      "4 min ± 0.5 min",
    ]);
  });

  it("puts the options side by side, each with its own count", () => {
    const both = live(numbers("today", 30, 240, 30), numbers("more", 2, 60, 6));
    render(<LiveNumbers live={both} run={aRun()} />);
    expect(screen.getByRole("columnheader", { name: "Option more, from 2 of 30 repeat runs" }));
    expect(cells(screen.getByRole("row", { name: /^till: average wait/ }))).toEqual([
      "4 min ± 0.5 min",
      "1 min ± 0.1 min",
    ]);
  });

  it("holds the numbers still while updates are paused, and then shows the latest", async () => {
    const user = userEvent.setup();
    const view = render(<LiveNumbers live={live(numbers("default", 2, 240, 30))} run={aRun()} />);
    const pause = screen.getByRole("button", { name: "Pause updates" });
    await user.click(pause);
    expect(pause).toHaveAttribute("aria-pressed", "true");
    view.rerender(<LiveNumbers live={live(numbers("default", 9, 60, 6))} run={aRun()} />);
    expect(screen.getByRole("table", { name: "So far, from 2 of 30 repeat runs" })).toBeVisible();
    await user.click(pause);
    expect(screen.getByRole("table", { name: "So far, from 9 of 30 repeat runs" })).toBeVisible();
  });

  it("lists the first measures, the rest on request, and says when not all were sent", async () => {
    const one = numbers("default", 2, 240, 30);
    const estimate = one.values["till.wait.mean"] as Metrics["values"][string];
    const names = Array.from({ length: MOST_LISTED + 3 }, (_, at) => `b${at}.wait.mean`);
    const large = {
      ...one,
      measures: 4000,
      values: Object.fromEntries(names.map((name) => [name, estimate])),
    };
    render(<LiveNumbers live={live(large)} run={aRun()} />);
    expect(screen.getAllByRole("rowheader")).toHaveLength(MOST_LISTED);
    expect(screen.getByText(/The first 15 of 4,000 measures are shown/)).toBeVisible();
    await userEvent.setup().click(screen.getByRole("button", { name: "Show all 15" }));
    expect(screen.getAllByRole("rowheader")).toHaveLength(15);
  });
});

describe("a search's trials so far", () => {
  it("lists each once, in order, with its settings, its goal and whether it meets the limits", () => {
    render(<LiveNumbers live={live(trial(0), trial(1), trial(1))} run={aRun()} />);
    expect(screen.getByRole("table", { name: "Trials so far, in the order tried" })).toBeVisible();
    const [, first, second] = screen.getAllByRole("row") as [unknown, HTMLElement, HTMLElement];
    expect(within(first).getByRole("rowheader")).toHaveTextContent("0 (starting values)");
    expect(cells(first)).toEqual(["1", "1.5 min", "not defined", "no"]);
    expect(cells(second)).toEqual(["2", "1.5 min", "2 min", "yes"]);
  });

  it("names the option of a search made in each, and lists the last ones", () => {
    const many = Array.from({ length: MOST_LISTED + 1 }, (_, at) => trial(at, "busy"));
    render(<LiveNumbers live={live(...many)} run={aRun()} />);
    expect(
      screen.getByRole("table", {
        name: "Trials so far, in the order tried (the last 12 of 13)",
      }),
    ).toBeVisible();
    expect(screen.getAllByRole("rowheader")[0]).toHaveTextContent(/^1$/);
    expect(screen.getAllByRole("cell", { name: "busy" })).toHaveLength(MOST_LISTED);
  });
});

it("says why there are no numbers, by the kind of run", () => {
  expect(noNumbersText(aRun({ experiment_id: null }))).toMatch(/until it is solved/);
  expect(noNumbersText(aRun({ chain: { members: [] } }))).toMatch(/Each model of the chain/);
  expect(noNumbersText(aRun({ engine: { name: "mesa", version: "3" } }))).toMatch(/only when/);
  // Before the run is read nothing is known of its kind (review of pull request 1045).
  expect(noNumbersText(null)).toBe("No numbers yet.");
});
