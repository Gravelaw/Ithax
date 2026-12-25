import { describe, expect, it } from "vitest";
import { dragged, limitsOf, sizeName, stored, within } from "./sizes";

const RANGE = { min: 11, max: 20 };

describe("a pane's sizes (#714)", () => {
  it("come from the design tokens", () => {
    expect(limitsOf("palette")).toEqual({ standard: 13, min: 11, max: 20 });
    expect(limitsOf("problems")).toEqual({ standard: 10, min: 6, max: null });
  });

  it("stay within the limits, to a hundredth of a rem", () => {
    expect([5, 12.34567, 99].map((size) => within(size, RANGE))).toEqual([11, 12.35, 20]);
  });

  it("collapse past half the smallest, keeping the size to come back to", () => {
    expect(dragged(8, RANGE, true, { size: 15 })).toEqual({ size: 11 });
    expect(dragged(5.4, RANGE, true, { size: 15 })).toEqual({ size: 15, collapsed: true });
    expect(dragged(5.4, RANGE, false, { size: 15 })).toEqual({ size: 11 });
    expect(dragged(14, RANGE, true, { size: 15, collapsed: true })).toEqual({ size: 14 });
  });

  it("are stored only where they differ from the standard", () => {
    expect(stored({ size: 13, collapsed: false }, 13)).toEqual({});
    expect(stored({ size: 14, collapsed: true }, 13)).toEqual({ size: 14, collapsed: true });
  });

  it("have a name at the limits and the standard", () => {
    const names = [11, 13, 16, 20].map((size) => sizeName(size, RANGE, 13));
    expect(names).toEqual(["min", "standard", null, "max"]);
  });
});
