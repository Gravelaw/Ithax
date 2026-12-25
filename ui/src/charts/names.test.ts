import { describe, expect, it } from "vitest";
import { nameLines, rowsHeight, rowsThatFit } from "./names";

describe("a category's name", () => {
  it("stays on one line when it fits, else breaks where its words do", () => {
    expect(nameLines("till")).toBe("till");
    expect(nameLines("robotic_welding_cell_north")).toBe("robotic_welding_cell_\nnorth");
    expect(nameLines("robotic welding cell of the north")).toBe(
      "robotic welding cell of\nthe north",
    );
    expect(nameLines("x".repeat(30))).toBe(`${"x".repeat(24)}\n${"x".repeat(6)}`);
  });

  it("loses its middle, not its end, past two lines", () => {
    const lines = nameLines("bookcase_five_shelves_flat_packed_walnut_veneer_2").split("\n");
    expect(lines).toHaveLength(2);
    expect(lines[1]).toMatch(/^flat_packed….*veneer_2$/);
    expect(lines.every((line) => line.length <= 24)).toBe(true);
  });

  it("gives its row more room when it wraps and has no other row beside it", () => {
    const long = "robotic_welding_cell_north";
    expect(rowsHeight(["a", "b"])).toBe("5.75rem");
    expect(rowsHeight(["a", long])).toBe("7rem");
    expect(rowsHeight(["a", long], 2)).toBe("9.5rem");
  });

  it("has as many rows as fit a height, fewer when a name among them wraps (issue 693)", () => {
    const short = Array.from({ length: 40 }, (_, at) => `d${at}`);
    expect(rowsThatFit(short, 32)).toBe(16);
    expect(rowsThatFit(short.slice(0, 3), 32)).toBe(3);
    const long = "robotic_welding_cell_north";
    expect(rowsThatFit([long, ...short], 32)).toBe(12);
    expect(rowsThatFit([...short, long], 32)).toBe(16);
    expect(Number.parseFloat(rowsHeight([long, ...short].slice(0, 12)))).toBeLessThanOrEqual(32);
  });
});
