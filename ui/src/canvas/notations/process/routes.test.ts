/** How the lines of a process drawing go round its blocks (issue 817). */
import { describe, expect, it } from "vitest";
import type { Component, Model } from "../../../api/types";
import type { GraphMarks } from "../../graph/types";
import { processGraph } from "./graph";
import { processBoxes } from "./places";
import { roundOf, turnsOf } from "./routes";

const middle = () => 32;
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
const turns = (of: Model) => [...turnsOf(of, processBoxes(of), middle)];

describe("turnsOf", () => {
  const row = ["a", "b", "c"].map((id) => block(id));

  it("leaves a line whose way is free to turn halfway", () => {
    expect(turns(model(row, ["a>b", "b>c"]))).toEqual([]);
  });

  it("takes a line that leads back under or over the blocks it passes, two of them apart", () => {
    const loops = model(row, ["a>b", "b>c", "c>a", "c>b"]);
    expect(turns(loops)).toEqual([
      [2, { y: 40 + 64 + 18, stub: 20 }],
      [3, { y: 40 - 18, stub: 20 }],
    ]);
  });

  it("falls beside a block that stands halfway", () => {
    const at = (x: number, y: number) => ({ x, y });
    const placed = model(
      [
        block("a", "server", {}, at(0, 0)),
        block("b", "server", {}, at(260, 100)),
        block("c", "server", {}, at(600, 200)),
      ],
      ["a>c"],
    );
    expect(turns(placed)).toEqual([[0, { x: 176 + 32 }]]);
  });

  it("runs along a free row where neither one fall nor the middle is free", () => {
    const at = (x: number, y: number) => ({ x, y });
    const three = model(
      [
        block("a", "server", {}, at(0, -20)),
        block("over", "server", {}, at(240, -40)),
        block("x", "server", {}, at(240, 80)),
        block("c", "server", {}, at(480, 80)),
      ],
      ["a>c"],
    );
    expect(turns(three)).toEqual([[0, { y: 62, stub: 32 }]]);
  });

  it("goes the usual way when no way is free", () => {
    const at = (x: number, y: number) => ({ x, y });
    const wall = Array.from({ length: 9 }, (_, index) =>
      block(`w${index}`, "server", {}, at(182, index * 60 - 200)),
    );
    const shut = model(
      [block("a", "server", {}, at(0, 0)), ...wall, block("c", "server", {}, at(600, 0))],
      ["a>c"],
    );
    expect(turns(shut)).toEqual([]);
  });

  it("finds the ways of 1,000 lines back to the first block within a second", () => {
    const ids = Array.from({ length: 1000 }, (_, index) => `n${index}`);
    const back = model(
      ids.map((id) => block(id)),
      ids.slice(1).flatMap((id, index) => [`n${index}>${id}`, `${id}>n0`]),
    );
    const boxes = processBoxes(back);
    const began = performance.now();
    expect(turnsOf(back, boxes, middle).size).toBe(999);
    expect(performance.now() - began).toBeLessThan(1000);
  });

  it("finds the ways of 1,000 loops within a second", () => {
    const ids = Array.from({ length: 1000 }, (_, index) => `n${index}`);
    const long = model(
      ids.map((id) => block(id)),
      ids.slice(1).flatMap((id, index) => [`n${index}>${id}`, `${id}>n${index}`]),
    );
    const began = performance.now();
    expect(turns(long)).toHaveLength(999);
    expect(performance.now() - began).toBeLessThan(1000);
  });
});

describe("roundOf", () => {
  it("goes round where another block of the column stands between", () => {
    const pool = { pool: "staff" };
    const three = model(
      [
        block("sort", "branch"),
        ...["r1", "r2", "r3"].map((id) => block(id, "server", pool)),
        block("staff", "resource_pool"),
        block("out", "sink"),
      ],
      ["r1", "r2", "r3"].flatMap((id) => [`sort>${id}`, `${id}>out`]),
    );
    expect([...roundOf(three, processBoxes(three))]).toEqual(["staff>r1"]);
  });
});

describe("a change under review", () => {
  it("keeps the blocks where they stood, and a removed one where it was", () => {
    const names = ["a", "b", "c", "d"];
    const parts = names.map((id) => block(id));
    const before = model(parts, ["a>b", "b>c", "c>d"]);
    // Its neighbours are joined again, as a deletion on the canvas can do.
    const after = model(
      parts.filter(({ id }) => id !== "b"),
      ["a>c", "c>d"],
    );
    const removed = { before: block("b"), index: 1 };
    const gone = [{ before: before.connections?.[1] }];
    const marks = {
      live: new Map(),
      connections: new Map([["a.out", { before: before.connections?.[0] }]]),
      removed: [removed],
      gone,
    } as unknown as GraphMarks;
    const nodes = processGraph.nodes(after, {}, [], [], null, true, {}, marks, null, null);
    const at = new Map(nodes.map(({ id, position }) => [id, position]));
    const stood = processBoxes(before);
    for (const id of ["a", "c", "d"]) expect(at.get(id)).toMatchObject(place(stood.get(id)));
    expect(at.get("ghost:b")).toMatchObject(place(stood.get("b")));
    // A key or a field moves a block from where it is drawn.
    expect(processGraph.places(after, marks)).toEqual(stood);
  });
  const place = (box: { x: number; y: number } | undefined) => ({ x: box?.x, y: box?.y });
});
