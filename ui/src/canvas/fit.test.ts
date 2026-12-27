/** The one fit of the canvas (issue 753): what it leaves free, and when. */
import type { Rect, Viewport } from "@xyflow/react";
import { describe, expect, it } from "vitest";
import { fitView, inClear, isCovered, outside, type Room, toClear } from "./fit";

const WIDTH = 676;
const HEIGHT = 588;
const CONTROLS = { x: WIDTH - 187, y: 16, width: 172, height: 40 };
const LAST_RUN = { x: 90, y: HEIGHT - 60, width: WIDTH - 106, height: 44 };
const COMING = { x: 0, y: 0, width: WIDTH, height: 72 };
const LEFT = 68;
const ROOM: Room = {
  width: WIDTH,
  height: HEIGHT,
  left: LEFT,
  right: 0,
  over: [
    { edge: "top", box: CONTROLS },
    { edge: "bottom", box: LAST_RUN },
  ],
  coming: [{ edge: "top", box: COMING }],
  overview: null,
};
const notice = (height: number) => ({
  edge: "top" as const,
  box: { x: 90, y: 0, width: 400, height },
});

const grid = (columns: number, rows: number): Rect[] =>
  Array.from({ length: columns * rows }, (_, at) => ({
    x: 40 + (at % columns) * 224,
    y: 40 + Math.floor(at / columns) * 120,
    width: 176,
    height: 64,
  }));

const on = (block: Rect, view: Viewport) => ({
  left: block.x * view.zoom + view.x,
  right: (block.x + block.width) * view.zoom + view.x,
  top: block.y * view.zoom + view.y,
  bottom: (block.y + block.height) * view.zoom + view.y,
});

const meets = (box: ReturnType<typeof on>, over: Rect) =>
  box.left < over.x + over.width &&
  box.right > over.x &&
  box.top < over.y + over.height &&
  box.bottom > over.y;

describe("the one fit", () => {
  it("shows a large model whole at 200% text too, its drawing twice the size", () => {
    const blocks = grid(12, 2);
    document.documentElement.style.fontSize = "16px";
    const { zoom } = fitView(blocks, ROOM);
    document.documentElement.style.fontSize = "32px";
    const double = blocks.map(({ x, y, width, height }) => ({
      x: x * 2,
      y: y * 2,
      width: width * 2,
      height: height * 2,
    }));
    const large = fitView(double, ROOM);
    document.documentElement.style.fontSize = "";
    expect(large.zoom).toBeCloseTo(zoom / 2);
  });

  it("shows a model no larger than 100%, in the middle", () => {
    const view = fitView(grid(1, 1), ROOM);
    expect(view.zoom).toBe(1);
    const box = on(grid(1, 1)[0] as Rect, view);
    expect((box.left + box.right) / 2).toBeCloseTo(WIDTH / 2, 0);
    expect((box.top + box.bottom) / 2).toBeCloseTo(HEIGHT / 2, 0);
  });

  it("takes the room beside the strip when no block would be under anything", () => {
    const boxes = grid(3, 1).map((block) => on(block, fitView(grid(3, 1), ROOM)));
    expect(boxes[0]?.left).toBeCloseTo(LEFT + 16, -1);
    expect(boxes[2]?.right).toBeCloseTo(WIDTH - WIDTH / 22, -1);
  });

  it.each([
    [1, 9],
    [2, 6],
    [3, 5],
    [4, 6],
    [3, 14],
  ])(
    "leaves no block of %i by %i under a notice, the controls or the last run",
    (columns, rows) => {
      const blocks = grid(columns, rows);
      for (const height of [0, 58, 140]) {
        const over = [notice(height), ...ROOM.over];
        const view = fitView(blocks, { ...ROOM, over });
        for (const block of blocks) {
          const box = on(block, view);
          for (const part of [...over.map((one) => one.box), COMING])
            expect(meets(box, part)).toBe(false);
          expect(box.bottom).toBeLessThanOrEqual(HEIGHT);
          expect(box.left).toBeGreaterThan(LEFT);
        }
      }
    },
  );

  it("in a very low canvas keeps clear of what is there before a notice that may come", () => {
    const run = { ...LAST_RUN, y: 116 };
    const low: Room = {
      ...ROOM,
      height: 176,
      over: [{ edge: "bottom", box: run }],
      coming: [{ edge: "top", box: { ...COMING, height: 144 } }],
    };
    const view = fitView(grid(3, 1), low);
    expect(view.zoom).toBeGreaterThan(0.5);
    for (const block of grid(3, 1)) expect(on(block, view).bottom).toBeLessThanOrEqual(run.y);
  });

  it("by itself stops where the text is 11 px, on the start of the flow", () => {
    const blocks = grid(9, 1);
    expect(fitView(blocks, ROOM).zoom).toBeLessThan(0.4);
    const view = fitView(blocks, ROOM, false);
    expect(12 * view.zoom).toBeCloseTo(11);
    const first = on(blocks[0] as Rect, view);
    expect(first.left).toBeCloseTo(LEFT + 16, 0);
    expect((first.top + first.bottom) / 2).toBeCloseTo(HEIGHT / 2, 0);
    expect(outside(blocks, view, ROOM)).toBe(6);
    // One that can be read whole is shown whole.
    expect(fitView(grid(2, 2), ROOM, false)).toEqual(fitView(grid(2, 2), ROOM));
    expect(outside(grid(2, 2), fitView(grid(2, 2), ROOM), ROOM)).toBe(0);
  });

  it("knows a block that something lies over", () => {
    const at = (x: number, y: number, room = ROOM) =>
      isCovered(grid(1, 1), { x, y, zoom: 1 }, room);
    expect(at(40, 100)).toBe(false);
    // The strip, the last run and a notice; what may come covers nothing yet.
    expect(at(20, 100)).toBe(true);
    expect(at(40, HEIGHT - 160)).toBe(true);
    expect(at(40, 0)).toBe(false);
    expect(at(60, 0, { ...ROOM, over: [notice(41)] })).toBe(true);
    // Above the canvas it is hidden already.
    expect(at(60, -200, { ...ROOM, over: [notice(41)] })).toBe(false);
  });

  it("says how far a block is from clear view, and shows its start when it is too large", () => {
    const block = grid(1, 1)[0] as Rect;
    const by = (x: number, y: number, room = ROOM) => toClear(block, { x, y, zoom: 1 }, room);
    expect(by(40, 100)).toEqual({ x: 0, y: 0 });
    expect(inClear(block, { x: 40, y: 100, zoom: 1 }, ROOM)).toBe(true);
    expect(by(0, 100)).toEqual({ x: LEFT - 40, y: 0 });
    expect(by(400, 100, { ...ROOM, right: 200 }).x).toBe(WIDTH - 200 - 616);
    // Up from the last run, and from the overview in the corner.
    expect(by(40, 450).y).toBe(LAST_RUN.y - 8 - (450 + 104));
    const overview = { x: WIDTH - 176, y: 300, width: 160, height: 96 };
    expect(by(400, 270, { ...ROOM, overview }).y).toBe(300 - 8 - (270 + 104));
    const wide = { ...block, width: 900 };
    expect(toClear(wide, { x: 40, y: 100, zoom: 1 }, ROOM).x).toBe(LEFT - 80);
  });
});
