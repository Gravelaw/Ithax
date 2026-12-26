/** A trade-off front in the names and units Key numbers use (issue 419). */
import { describe, expect, it } from "vitest";
import { frontSummary, paretoSummary } from "../test/runs";
import { frontAxis, frontCell, frontName, unprovenText } from "./front";
import { searchOf, tradeOffOf } from "./summary";

function searchFront() {
  const front = searchOf(paretoSummary())?.front;
  if (!front) throw new Error("the fixture has a front");
  return front;
}

function planFront() {
  const front = tradeOffOf(frontSummary());
  if (!front) throw new Error("the fixture has a front");
  return front;
}

describe("a search's front", () => {
  it("names each objective as Key numbers do", () => {
    const front = searchFront();
    expect(frontName(front, 0)).toBe("till: average wait");
    expect(frontName(front, 1)).toBe("till: busy share");
  });

  it("gives each value and its range in its column's display unit", () => {
    const front = searchFront();
    // Waits of 270 s, 14.7 s and 1.5 s: the column is in minutes, as 270 s reaches.
    const [one, two] = front.points;
    if (!one || !two) throw new Error("the fixture has three points");
    expect(frontCell(front, one, 0)).toBe("4.5 min ± 0.45 min");
    expect(frontCell(front, two, 0)).toBe("0.245 min ± 0.0245 min");
    expect(frontCell(front, two, 1)).toBe("37.5% ± 1%");
  });

  it("draws its axes in those units", () => {
    const front = searchFront();
    const wait = frontAxis(front, 0);
    expect(wait).toMatchObject({ name: "till: average wait", unit: "min" });
    expect(wait.shown(270)).toBeCloseTo(4.5);
    const busy = frontAxis(front, 1);
    expect(busy).toMatchObject({ name: "till: busy share", unit: "%" });
    expect(busy.shown(0.375)).toBeCloseTo(37.5);
  });
});

describe("a plan's front", () => {
  it("calls the objective the main goal and keeps each goal's id", () => {
    const front = planFront();
    expect(frontName(front, 0)).toBe("main goal");
    expect(frontName(front, 1)).toBe("y_goal");
  });

  it("gives values to four figures, and draws them as they are", () => {
    const front = planFront();
    const point = front.points[1];
    if (!point) throw new Error("the fixture has three points");
    expect(frontCell(front, point, 0)).toBe("1.5");
    expect(frontAxis(front, 1)).toEqual(expect.objectContaining({ name: "y_goal" }));
    expect(frontAxis(front, 1).shown(0.5)).toBe(0.5);
  });
});

describe("an exact count on a front (issue 418)", () => {
  it("is shown in full, as Key numbers show it", () => {
    const front = searchFront();
    const counts = {
      ...front,
      objectives: ["exit.count", front.objectives[1] ?? ""],
      units: ["1", front.units[1] ?? null],
      points: front.points.map((point, index) => ({
        ...point,
        values: [5249 - index, point.values[1] ?? 0],
        halfWidths: [0, point.halfWidths[1] ?? null],
      })),
    };
    const [first, second] = counts.points;
    if (!first || !second) throw new Error("the fixture has three points");
    expect(frontCell(counts, first, 0)).toBe("5,249 ± 0");
    expect(frontCell(counts, second, 0)).toBe("5,248 ± 0");
  });
});

describe("a front with plans that are not proven (issue 814)", () => {
  function partly(proven: boolean[], stopped: number) {
    const summary = frontSummary();
    Object.assign(summary.trade_off as object, { proven, stopped });
    const front = tradeOffOf(summary);
    if (!front) throw new Error("the fixture has a front");
    return front;
  }

  it("says how many came from a solve that ended early, and how many are missing", () => {
    expect(partly([true, false, false], 0).points.map((point) => point.proven)).toEqual([
      true,
      false,
      false,
    ]);
    expect(unprovenText(partly([true, false, false], 0))).toBe(
      "2 of these plans came from a solve that ended before it proved its plan the best, so a better plan may exist.",
    );
    expect(unprovenText(partly([true, true, true], 1))).toBe(
      "1 solve ended too early to be used, so the trade-off may miss plans.",
    );
    expect(unprovenText(partly([false, true, true], 2))).toBe(
      "1 of these plans came from a solve that ended before it proved its plan the best, so a better plan may exist. " +
        "2 solves ended too early to be used, so the trade-off may miss plans.",
    );
  });

  it("says nothing of a front that is proven, or from before issue 814", () => {
    expect(unprovenText(partly([true, true, true], 0))).toBeNull();
    expect(unprovenText(planFront())).toBeNull();
  });
});
