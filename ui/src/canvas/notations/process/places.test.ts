/** Where the blocks of a process model stand when it holds no places (issue 817). */
import { describe, expect, it } from "vitest";
import type { Component, Model } from "../../../api/types";
import { processBoxes } from "./places";

const block = (id: string, type = "server", params = {}, ui?: Component["ui"]): Component => ({
  id,
  type,
  params,
  ...(ui === undefined ? {} : { ui }),
});
const model = (parts: Component[], lines: string[]): Model => ({
  components: parts,
  connections: lines.map((line) => {
    const [from = "", to = ""] = line.split(">");
    return { from: `${from}.out`, to: `${to}.in` };
  }),
});
const at = (of: Model, id: string) => {
  const box = processBoxes(of).get(id);
  if (box === undefined) throw new Error(`${id} is not placed`);
  return box;
};

function overlapping(of: Model): string[] {
  const boxes = [...processBoxes(of)];
  return boxes.flatMap(([one, a], index) =>
    boxes
      .slice(index + 1)
      .filter(
        ([, b]) =>
          a.x < b.x + b.width &&
          b.x < a.x + a.width &&
          a.y < b.y + b.height &&
          b.y < a.y + a.height,
      )
      .map(([other]) => `${one} ${other}`),
  );
}

describe("processBoxes", () => {
  it("runs a line from left to right on one row, whatever the file's order", () => {
    const line = model([block("exit"), block("till"), block("door")], ["door>till", "till>exit"]);
    expect(["door", "till", "exit"].map((id) => at(line, id))).toMatchObject([
      { x: 40, y: 40 },
      { x: 280, y: 40 },
      { x: 520, y: 40 },
    ]);
  });

  it("puts a pool between the two servers it staffs, and the ways in and out beside them", () => {
    const clinic = model(
      [
        block("in", "source"),
        block("sort", "branch"),
        block("exam", "server", { pool: "nurses" }),
        block("treat", "server", { pool: "nurses" }),
        block("nurses", "resource_pool"),
        block("home", "sink"),
      ],
      ["in>sort", "sort>exam", "sort>treat", "exam>home", "treat>home"],
    );
    expect(new Set(["exam", "nurses", "treat"].map((id) => at(clinic, id).x)).size).toBe(1);
    expect(at(clinic, "exam").y).toBeLessThan(at(clinic, "nurses").y);
    expect(at(clinic, "nurses").y).toBeLessThan(at(clinic, "treat").y);
    expect(new Set(["in", "sort", "nurses", "home"].map((id) => at(clinic, id).y)).size).toBe(1);
  });

  it("puts what serves one block under it, over it and beside those, and a pool's own shift too", () => {
    const line = model(
      [
        block("in", "source"),
        block("till", "server", { pool: "staff" }),
        block("out", "sink"),
        block("staff", "resource_pool"),
        block("faults", "failure", { target: "till" }),
        block("hours", "schedule", { target: "till" }),
        block("shifts", "schedule", { target: "staff" }),
      ],
      ["in>till", "till>out"],
    );
    const till = at(line, "till");
    expect(at(line, "staff").x).toBe(till.x);
    expect(at(line, "staff").y).toBeGreaterThan(till.y);
    expect(at(line, "faults").x).toBe(till.x);
    expect(at(line, "faults").y).toBeLessThan(till.y);
    expect(at(line, "in").y).toBe(till.y);
    expect(at(line, "out").y).toBe(till.y);
    expect(at(line, "shifts").y).toBeGreaterThan(at(line, "staff").y);
    expect(overlapping(line)).toEqual([]);
  });

  it("gives a line that skips a rank its own row, past the block between", () => {
    const by = model(
      [block("a"), block("b"), block("c"), block("d")],
      ["a>b", "b>c", "c>d", "a>d"],
    );
    const row = at(by, "a").y + 32;
    for (const id of ["b", "c"]) {
      const { y, height } = at(by, id);
      expect(row <= y || row >= y + height).toBe(true);
    }
    expect(at(by, "d").y).toBe(at(by, "a").y);
  });

  it("goes on under the start when a line is too long to be read in one row", () => {
    const names = ["a", "b", "c", "d", "e", "f", "g"];
    const long = model(
      [...names.map((id) => block(id)), block("hours", "schedule", { target: "b" })],
      names.slice(1).map((id, index) => `${names[index]}>${id}`),
    );
    expect(["a", "b", "c", "d"].map((id) => at(long, id).y)).toEqual([40, 40, 40, 40]);
    // The schedule is one row down, and the line from d to e goes back under it.
    expect(at(long, "hours")).toMatchObject({ x: 280, y: 160 });
    expect(["e", "f", "g"].map((id) => at(long, id))).toMatchObject([
      { x: 40, y: 400 },
      { x: 280, y: 400 },
      { x: 520, y: 400 },
    ]);
    // Two ways side by side are not cut.
    const two = model(long.components ?? [], [
      ...names.slice(1).map((id, index) => `${names[index]}>${id}`),
      "a>g",
    ]);
    expect(new Set(names.map((id) => at(two, id).x)).size).toBe(7);
  });

  it("lays blocks that nothing joins in rows of four, under the ones that are joined", () => {
    const loose = model(
      Array.from({ length: 6 }, (_, index) => block(`n${index}`)),
      [],
    );
    expect(at(loose, "n3")).toMatchObject({ x: 760, y: 40 });
    expect(at(loose, "n4")).toMatchObject({ x: 40, y: 160 });
    const mixed = model([block("alone"), block("a"), block("b")], ["a>b"]);
    expect(at(mixed, "alone").y).toBeGreaterThan(at(mixed, "a").y);
  });

  it("keeps the places the model holds, and lays the others clear of them", () => {
    const held = model([block("a"), block("b", "sink", {}, { x: 48, y: 48 })], ["a>b"]);
    expect(at(held, "b")).toMatchObject({ x: 48, y: 48 });
    expect(overlapping(held)).toEqual([]);
  });

  it("never lets two blocks overlap, with loops, twice the same line and broken settings", () => {
    let state = 817;
    const below = (limit: number) => {
      state = (state + 0x6d2b79f5) | 0;
      const mixed = Math.imul(state ^ (state >>> 15), 1 | state);
      return ((mixed ^ (mixed >>> 14)) >>> 0) % limit;
    };
    const kinds = ["server", "resource_pool", "schedule", "failure", "sink"];
    for (let round = 0; round < 500; round += 1) {
      const count = 1 + below(14);
      const parts = Array.from({ length: count }, (_, index) =>
        block(`n${index}`, kinds[below(kinds.length)], {
          pool: `n${below(16)}`,
          target: `n${below(16)}`,
        }),
      );
      const lines = Array.from({ length: below(20) }, () => `n${below(16)}>n${below(16)}`);
      expect(overlapping(model(parts, lines))).toEqual([]);
      expect(processBoxes(model(parts, lines)).size).toBe(count);
    }
  });

  it("lays out a line of 1,000 blocks that each have a way to one scrap within a second", () => {
    const ids = Array.from({ length: 1000 }, (_, index) => `n${index}`);
    const scrap = model(
      [...ids.map((id) => block(id)), block("scrap", "sink")],
      ids.flatMap((id, index) => (index === 0 ? [] : [`n${index - 1}>${id}`, `${id}>scrap`])),
    );
    const began = performance.now();
    expect(processBoxes(scrap).size).toBe(1001);
    expect(performance.now() - began).toBeLessThan(1000);
  });

  it("lays out a line of 3,000 blocks", () => {
    const ids = Array.from({ length: 3000 }, (_, index) => `n${index}`);
    const long = model(
      ids.map((id) => block(id)),
      ids.slice(1).map((id, index) => `n${index}>${id}`),
    );
    expect(processBoxes(long).size).toBe(3000);
  });
});
