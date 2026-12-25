/** The layered placement of items without a place (issue 585). */
import { describe, expect, it } from "vitest";
import { type Item, type Line, placesOf } from "./layout";

const item = (id: string, at?: { x: number; y: number }): Item => ({
  id,
  width: 100,
  height: 40,
  ...(at ? { at } : {}),
});

function overlapping(items: readonly Item[], lines: readonly Line[]): string[] {
  const places = placesOf(items, lines);
  const pairs: string[] = [];
  items.forEach((one, index) => {
    for (const other of items.slice(index + 1)) {
      if (one.at && other.at) continue; // both where the model has them
      const a = places.get(one.id);
      const b = places.get(other.id);
      if (!a || !b) throw new Error("not placed");
      const apart =
        a.x + one.width <= b.x ||
        b.x + other.width <= a.x ||
        a.y + one.height <= b.y ||
        b.y + other.height <= a.y;
      if (!apart) pairs.push(`${one.id} ${other.id}`);
    }
  });
  return pairs;
}

describe("placesOf", () => {
  it("puts each item after those that lead to it", () => {
    const places = placesOf(
      ["c", "a", "b"].map((id) => item(id)),
      [
        ["a", "b"],
        ["b", "c"],
        ["a", "c"],
      ],
    );
    expect(places.get("a")?.x).toBeLessThan(places.get("b")?.x ?? 0);
    expect(places.get("b")?.x).toBeLessThan(places.get("c")?.x ?? 0);
  });

  it("puts a source beside what it leads to, not at the far left", () => {
    const places = placesOf(
      ["a", "b", "c", "d"].map((id) => item(id)),
      [
        ["a", "b"],
        ["b", "c"],
        ["d", "c"],
      ],
    );
    expect(places.get("d")?.x).toBe(places.get("b")?.x);
  });

  it("lays out a loop and a line from an item to itself", () => {
    const places = placesOf(
      [item("a"), item("b")],
      [
        ["a", "b"],
        ["b", "a"],
        ["a", "a"],
      ],
    );
    expect(places.get("a")?.x).toBeLessThan(places.get("b")?.x ?? 0);
  });

  it("moves only the item whose place the model now holds", () => {
    const lines: Line[] = [
      ["a", "b"],
      ["b", "c"],
    ];
    const before = placesOf([item("a"), item("b"), item("c")], lines);
    const after = placesOf([item("a"), item("b", { x: 900, y: 900 }), item("c")], lines);
    expect(after.get("b")).toEqual({ x: 900, y: 900 });
    expect(after.get("a")).toEqual(before.get("a"));
    expect(after.get("c")).toEqual(before.get("c"));
  });

  it("lays out a chain of 5,000 items", () => {
    const ids = Array.from({ length: 5000 }, (_, index) => `n${index}`);
    const lines = ids.slice(1).map((id, index): Line => [`n${index}`, id]);
    expect(
      placesOf(
        ids.map((id) => item(id)),
        lines,
      ).size,
    ).toBe(5000);
  });

  it("steps past held places from the top down, once, and keeps the gap", () => {
    const items = [item("a"), item("b", { x: 40, y: 60 }), item("c", { x: 90, y: 30 })];
    expect(placesOf(items, []).get("a")).toEqual({ x: 40, y: 140 });
    // 2,000 free items over 2,000 held ones: the time once grew with the cube (review of 976).
    const many = Array.from({ length: 2000 }, (_, index) => [
      item(`free${index}`),
      item(`held${index}`, { x: 40, y: 40 + 80 * index }),
    ]).flat();
    const started = performance.now();
    expect(placesOf(many, []).size).toBe(4000);
    expect(performance.now() - started).toBeLessThan(2000);
  });

  it("never lets an item it places overlap another, and always gives the same picture", () => {
    // A small repeatable generator (mulberry32's step), so a failure shows the same again.
    let state = 585;
    const below = (limit: number) => {
      state = (state + 0x6d2b79f5) | 0;
      const mixed = Math.imul(state ^ (state >>> 15), 1 | state);
      return ((mixed ^ (mixed >>> 14)) >>> 0) % limit;
    };
    for (let round = 0; round < 500; round += 1) {
      const items = Array.from({ length: 1 + below(12) }, (_, index) =>
        item(`n${index}`, below(2) === 0 ? { x: below(900), y: below(400) } : undefined),
      );
      const lines = Array.from(
        { length: below(30) },
        (): Line => [`n${below(12)}`, `n${below(12)}`],
      );
      expect(overlapping(items, lines)).toEqual([]);
      expect(placesOf(items, lines)).toEqual(placesOf(items, lines));
    }
  });
});
