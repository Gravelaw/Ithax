/** Room for a block that joins a line: nothing overlaps, and as little as possible moves. */
import { describe, expect, it } from "vitest";
import { type Box, roomOnLine } from "./room";

const box = (id: string, x: number, y: number, width = 176, height = 64): Box => ({
  id,
  x,
  y,
  width,
  height,
});

/** A row as an unplaced model has it: 48 px between blocks. */
const row = (ids: string, y = 40) => [...ids].map((id, at) => box(id, 40 + at * 224, y));

function join(at: { x: number; y: number }, line: string, boxes: Box[]) {
  const made = roomOnLine(at, line[0] as string, line[1] as string, boxes);
  if (made === null) throw new Error("no room");
  const all = [
    box("new", made.at.x, made.at.y),
    ...boxes.map((each) => ({ ...each, ...made.moves.get(each.id) })),
  ];
  for (const a of all)
    for (const b of all)
      if (a !== b)
        expect(
          a.x < b.x + b.width &&
            b.x < a.x + a.width &&
            a.y < b.y + b.height &&
            b.y < a.y + a.height,
          `${a.id} over ${b.id}`,
        ).toBe(false);
  return { at: made.at, moves: Object.fromEntries(made.moves) };
}

describe("room on a line", () => {
  it("moves nothing where there is room", () => {
    const boxes = [box("a", 0, 40), box("b", 480, 40)];
    expect(join({ x: 232, y: 40 }, "ab", boxes)).toEqual({ at: { x: 232, y: 40 }, moves: {} });
  });

  it("moves the new block alone when that is enough, and into the row", () => {
    const boxes = [box("a", 0, 40), box("b", 480, 40)];
    expect(join({ x: 296, y: 48 }, "ab", boxes)).toEqual({ at: { x: 256, y: 40 }, moves: {} });
    expect(join({ x: 160, y: 32 }, "ab", boxes)).toEqual({ at: { x: 224, y: 40 }, moves: {} });
  });

  it("moves the rest of a full row by one place, and no other row", () => {
    const boxes = [...row("abcd"), ...row("efg", 160)];
    expect(join({ x: 376, y: 40 }, "bc", boxes)).toEqual({
      at: { x: 488, y: 40 },
      moves: { c: { x: 712, y: 40 }, d: { x: 936, y: 40 } },
    });
  });

  it("stops at the first gap that takes the move", () => {
    const boxes = [...row("ab"), box("c", 800, 40), box("d", 1024, 40)];
    const { moves } = join({ x: 152, y: 40 }, "ab", boxes);
    expect(moves).toEqual({ b: { x: 488, y: 40 } });
  });

  it("makes room downwards on a line that turns back to the next row", () => {
    const boxes = [...row("abcd"), ...row("efg", 160)];
    // On the stretch between the rows, under c.
    const { at, moves } = join({ x: 496, y: 100 }, "de", boxes);
    expect(at).toEqual({ x: 496, y: 144 });
    // Only what lies in that column gives way.
    expect(Object.keys(moves)).toEqual(["g"]);
  });

  it("goes after a branch, on a route to a row too far down to meet it", () => {
    const boxes = [box("a", 40, 40), box("b", 264, 40), box("c", 264, 280)];
    // Neither end is beside it there; under `a` its own line would turn back.
    expect(join({ x: 152, y: 160 }, "ac", boxes)).toEqual({ at: { x: 264, y: 160 }, moves: {} });
  });

  it("stays above the end of a line that turns back, let go at the very end of it", () => {
    const boxes = row("abcd").concat(row("efg", 160));
    // On the last stretch, a little lower than the middle of e.
    const { at, moves } = join({ x: 0, y: 168 }, "de", boxes);
    expect(at).toEqual({ x: 0, y: 144 });
    expect(moves).toEqual({ e: { x: 40, y: 248 } });
  });

  it("goes between the ends of a line that runs back up", () => {
    const boxes = [box("a", 40, 40), box("b", 488, 600)];
    expect(join({ x: 264, y: 320 }, "ba", boxes)).toEqual({ at: { x: 264, y: 320 }, moves: {} });
  });

  it("goes round blocks taller and wider than most, on the grid", () => {
    const boxes = [box("a", 0, 40, 200, 83), box("b", 224, 40), box("c", 260, 130, 176, 90)];
    const { at, moves } = join({ x: 120, y: 40 }, "ab", boxes);
    expect(at).toEqual({ x: 248, y: 40 });
    for (const to of [at, ...Object.values(moves)]) expect(to.x % 8).toBe(0);
  });

  it("leaves a line whose end is not drawn alone", () => {
    expect(roomOnLine({ x: 0, y: 0 }, "a", "z", row("ab"))).toBeNull();
  });
});
