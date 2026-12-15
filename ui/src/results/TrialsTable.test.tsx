/** The trials table's order, filter and "Use" (issue 268; review of pull request 523). */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Model } from "../api/types";
import { searchSummary } from "../test/runs";
import { type Search, searchesOf, type Trial } from "./summary";
import {
  columnsOf,
  parameterValue,
  shownTrials,
  TrialsTable,
  trialEdits,
  trialSettingsText,
  trialValueText,
} from "./TrialsTable";

const [found] = searchesOf(searchSummary());
if (found === undefined) throw new Error("no search");
const { search } = found;

function trial(index: number, set: Record<string, number>, mean: number | null): Trial {
  return {
    index,
    set,
    objective: mean === null ? null : { mean, half_width: 0, unit: "1", n: 30 },
    feasible: index !== 2,
    confirmed: true,
    best: index === 4,
  };
}

/** Means 9 and 10 (text order differs from number order), a tie, and a missing one. */
const MIXED: Search = {
  ...search,
  metric: "exit.count",
  variables: ["a", "b"],
  trials: [
    trial(0, { a: 9, b: 1 }, 9),
    trial(1, { a: 10, b: 2 }, 10),
    trial(2, { a: 2, b: 3 }, null),
    trial(3, { a: 11, b: 4 }, 10),
    trial(4, { a: 1, b: 5 }, 5249),
  ],
};

const order = (of: Search, key: string, ascending: boolean, filter = "") =>
  shownTrials(of, columnsOf(of), filter, { key, ascending }).map((item) => item.index);

describe("the trials table's order and filter", () => {
  it("sorts by any column, either way, ties in the order tried", () => {
    expect(order(search, "trial", true)).toEqual([0, 1, 2]);
    expect(order(search, "trial", false)).toEqual([2, 1, 0]);
    // The average wait: 270 s, 14.7 s and 1.5 s, compared as numbers.
    expect(order(search, "objective", true)).toEqual([2, 1, 0]);
    expect(order(search, "objective", false)).toEqual([0, 1, 2]);
    expect(order(search, "set:tills", false)).toEqual([2, 1, 0]);
    expect(order(search, "feasible", true)).toEqual([2, 0, 1]);
  });

  it("compares numbers as numbers, keeps a missing value last and ties in the order tried", () => {
    expect(order(MIXED, "set:a", true)).toEqual([4, 2, 0, 1, 3]);
    expect(order(MIXED, "objective", true)).toEqual([0, 1, 3, 4, 2]);
    expect(order(MIXED, "objective", false)).toEqual([4, 1, 3, 0, 2]);
  });

  it("filters by the text shown in any cell", () => {
    expect(order(search, "trial", true, "best")).toEqual([1]);
    expect(order(search, "trial", true, "  no ")).toEqual([2]);
    expect(order(search, "trial", true, "nothing like it")).toEqual([]);
  });

  it("shows an exact whole count as it is (issue 418)", () => {
    const [count] = columnsOf(MIXED).filter((column) => column.key === "objective");
    expect(count?.text(MIXED.trials[4] as Trial)).toBe("5,249");
  });
});

describe("the trials table on screen", () => {
  it("marks one sorted column, visibly and for assistive technology", async () => {
    render(<TrialsTable search={MIXED} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "a" }));
    const sorted = screen
      .getAllByRole("columnheader")
      .filter((cell) => cell.hasAttribute("aria-sort"));
    expect(sorted.map((cell) => [cell.textContent, cell.getAttribute("aria-sort")])).toEqual([
      ["a ▲", "ascending"],
    ]);
    expect(screen.getByRole("status")).toHaveTextContent("5 trials, sorted by a, least first");
  });

  it("gives each table's filter its own name", () => {
    render(
      <>
        <TrialsTable search={MIXED} />
        <TrialsTable search={MIXED} />
      </>,
    );
    const boxes = screen.getAllByRole("searchbox", { name: "Filter trials" });
    expect(boxes).toHaveLength(2);
    expect(boxes[0]?.id).not.toBe(boxes[1]?.id);
  });

  it("does not use a trial while a write awaits its answer", async () => {
    const onUse = vi.fn();
    const { rerender } = render(<TrialsTable search={MIXED} onUse={onUse} using={true} />);
    const user = userEvent.setup();
    const button = screen.getByRole("button", { name: "Use trial 1" });
    expect(button).toHaveAttribute("aria-disabled", "true");
    await user.click(button);
    expect(onUse).not.toHaveBeenCalled();
    rerender(<TrialsTable search={MIXED} onUse={onUse} using={false} />);
    await user.click(
      within(screen.getByRole("table")).getByRole("button", { name: "Use trial 1" }),
    );
    expect(onUse).toHaveBeenCalledWith(MIXED.trials[1]);
  });
});

describe("a trial's settings as edits", () => {
  it("writes every variable, each in its parameter's own form", () => {
    const model = {
      parameters: {
        a: { value: 1, type: "integer" },
        service: { value: "1 min", type: "quantity" },
        rate: { value: "30 1/h", type: "quantity", unit: "1/h" },
        share: { value: 0.5, type: "number" },
      },
    } as unknown as Model;
    const edits = trialEdits(model, trial(1, { a: 3, service: 90, rate: 0.01, share: 0.25 }, 1));
    expect(edits).toEqual([
      { edit: "set_parameter", id: "a", value: 3 },
      { edit: "set_parameter", id: "service", value: "90 s" },
      { edit: "set_parameter", id: "rate", value: "0.01 1/s" },
      { edit: "set_parameter", id: "share", value: 0.25 },
    ]);
    expect(parameterValue(undefined, 2)).toBe(2);
  });
});

describe("a trial's settings for people (review of pull request 523)", () => {
  const parameters = {
    tills: { value: 1, type: "integer" },
    service: { value: "1 min", type: "quantity" },
    rate: { value: "30 1/h", type: "quantity", unit: "1/h" },
  };

  it("shows a time in its unit, a rate per hour and a number as itself", () => {
    expect(trialValueText(parameters.service, 90)).toBe("1.5 min");
    expect(trialValueText(parameters.rate, 30 / 3600)).toBe("30 per hour");
    expect(trialValueText(parameters.tills, 2)).toBe("2");
    expect(trialValueText(undefined, 90)).toBe("90");
    // A whole number in full, as the edit writes it; another to four figures.
    expect(trialValueText(parameters.tills, 12345)).toBe("12,345");
    expect(trialValueText({ value: 1, type: "number" }, 12345)).toBe("12,345");
    expect(trialValueText(undefined, 1234.56)).toBe("1,235");
    expect(
      trialSettingsText(parameters, trial(1, { tills: 2, service: 90, rate: 30 / 3600 }, 1)),
    ).toBe("tills 2, service 1.5 min, rate 30 per hour");
  });

  it("shows the table's variable cells so, and filters on what it shows", async () => {
    const quantities: Search = {
      ...search,
      variables: ["service", "rate"],
      trials: [
        trial(0, { service: 90, rate: 30 / 3600 }, 1),
        trial(1, { service: 60, rate: 1 / 3600 }, 2),
      ],
    };
    render(<TrialsTable search={quantities} parameters={parameters} />);
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("1.5 min30 per hour");
    await userEvent.setup().type(screen.getByRole("searchbox", { name: "Filter trials" }), "1 min");
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
  });

  it("shows a whole number in full in a cell and filters on it", async () => {
    const counts: Search = {
      ...search,
      variables: ["tills"],
      trials: [trial(0, { tills: 12345 }, 1), trial(1, { tills: 12350 }, 2)],
    };
    render(<TrialsTable search={counts} parameters={parameters} />);
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("12,345");
    await userEvent
      .setup()
      .type(screen.getByRole("searchbox", { name: "Filter trials" }), "12,345");
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
  });
});
