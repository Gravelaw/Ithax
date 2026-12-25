/** The Diagram view's coefficients lie on their lines and never one over another (issue 796). */
import { describe, expect, it } from "vitest";
import type { Model } from "../../../api/types";
import { diagramLayout } from "./plan";
import { CARD_WIDTH, LABEL_HEIGHT, type Label, placeLabels } from "./planLabels";

/** A plan in which every decision is in the goal and in every limit. */
function dense(decisions: number, limits: number, coefficient: (at: number) => number): Model {
  const linear = (from: number) =>
    Object.fromEntries(
      Array.from({ length: decisions }, (_, at) => [`d_${at}`, coefficient(from + at)]),
    );
  return {
    domain: "optimization",
    variables: Array.from({ length: decisions }, (_, at) => ({ id: `d_${at}`, type: "integer" })),
    objective: { sense: "minimize", linear: linear(0) },
    constraints: Array.from({ length: limits }, (_, at) => ({
      id: `l_${at}`,
      linear: linear(at + 1),
      op: "<=",
      rhs: 1,
    })),
  } as unknown as Model;
}

const over = (a: Label, b: Label) =>
  Math.abs(a.x - b.x) < (a.width + b.width) / 2 && Math.abs(a.y - b.y) < LABEL_HEIGHT;

function pairsOver(labels: readonly (Label | null)[]): string[] {
  const drawn = labels.filter((label) => label !== null);
  return drawn.flatMap((label, at) =>
    drawn
      .slice(at + 1)
      .flatMap((other) => (over(label, other) ? [`${label.text} ${other.text}`] : [])),
  );
}

describe("the coefficients of the Diagram view", () => {
  it.each([
    [2, 2, (at: number) => at + 1],
    [8, 3, (at: number) => 1750 - at],
    [8, 7, (at: number) => (at + 1) / 100],
    [3, 8, (at: number) => at + 0.5],
  ])("are all written, apart, with %i decisions and %i limits", (decisions, limits, value) => {
    const layout = diagramLayout(dense(decisions, limits, value));
    const labels = placeLabels(layout);
    expect(labels).toHaveLength(decisions * (limits + 1));
    expect(labels).not.toContain(null);
    expect(pairsOver(labels)).toEqual([]);
    for (const label of labels) {
      expect((label?.x ?? 0) - (label?.width ?? 0) / 2).toBeGreaterThan(CARD_WIDTH);
      expect((label?.x ?? 0) + (label?.width ?? 0) / 2).toBeLessThan(CARD_WIDTH + layout.gap);
    }
  });

  it("are left out where there is no room, and never one over another", () => {
    const labels = placeLabels(diagramLayout(dense(30, 40, (at) => at * 1000)));
    expect(labels).toContain(null);
    expect(labels.filter((label) => label !== null).length).toBeGreaterThan(100);
    expect(pairsOver(labels)).toEqual([]);
  });

  it("are cut when long", () => {
    const model = dense(1, 1, () => 1);
    (model.objective as { terms?: unknown }).terms = [
      { variable: "d_0", coefficient: { $table: "cost_of_each_ton_by_road" } },
    ];
    expect(placeLabels(diagramLayout(model))[0]?.text).toBe("1 + cost_of_eac…");
  });
});
