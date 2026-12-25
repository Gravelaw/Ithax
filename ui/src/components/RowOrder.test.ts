import { describe, expect, it } from "vitest";
import { landing, moved } from "./RowOrder";

describe("the order of rows", () => {
  it("moves one item and keeps the others' order", () => {
    expect(moved(["a", "b", "c", "d"], 0, 2)).toEqual(["b", "c", "a", "d"]);
    expect(moved(["a", "b", "c", "d"], 3, 1)).toEqual(["a", "d", "b", "c"]);
  });

  it("lands a row past those whose middle it passed", () => {
    const middles = [10, 30, 50];
    expect([5, 15, 29, 31, 60].map((y) => landing(middles, 0, y))).toEqual([0, 0, 0, 1, 2]);
    expect([5, 15, 45, 60].map((y) => landing(middles, 2, y))).toEqual([0, 1, 2, 2]);
  });
});
