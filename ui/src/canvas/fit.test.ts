/** The one fit of the canvas (issue 753): what it leaves free, and when. */
import type { Rect, Viewport } from "@xyflow/react";
import { describe, expect, it } from "vitest";
import { fitView, inClear, type Room, underNotice } from "./fit";

const WIDTH = 676;
const HEIGHT = 588;
const CONTROLS = { x: 15, y: HEIGHT - 55, width: 172, height: 40 };
const MINIMAP = { x: WIDTH - 175, y: HEIGHT - 111, width: 160, height: 96 };
const ROOM: Room = {
  width: WIDTH,
  height: HEIGHT,
  notices: 0,
  coming: 72,
  corners: [CONTROLS, MINIMAP],
};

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

  it("takes the whole canvas when no block would be under anything", () => {
    const boxes = grid(3, 1).map((block) => on(block, fitView(grid(3, 1), ROOM)));
    expect(boxes[0]?.left).toBeCloseTo(WIDTH / 22, 0);
    expect(boxes[2]?.right).toBeCloseTo(WIDTH - WIDTH / 22, -1);
  });

  it.each([
    [1, 9],
    [2, 6],
    [3, 5],
    [4, 6],
    [3, 14],
  ])("leaves no block of %i by %i under a notice, the controls or the minimap", (columns, rows) => {
    const blocks = grid(columns, rows);
    for (const notices of [0, 58, 140]) {
      const view = fitView(blocks, { ...ROOM, notices });
      const notice = { x: 0, y: 0, width: WIDTH, height: Math.max(72, notices) };
      for (const block of blocks) {
        const box = on(block, view);
        for (const over of [CONTROLS, MINIMAP, notice]) expect(meets(box, over)).toBe(false);
        expect(box.bottom).toBeLessThanOrEqual(HEIGHT);
      }
    }
  });

  it("in a very low canvas keeps clear of the controls before a notice that may come", () => {
    const low = { ...ROOM, height: 176, coming: 144, corners: [{ ...CONTROLS, y: 81 }] };
    const view = fitView(grid(3, 1), low);
    expect(view.zoom).toBeGreaterThan(0.5);
    for (const block of grid(3, 1)) expect(on(block, view).bottom).toBeLessThanOrEqual(81);
  });

  it("knows a block that a notice lies over", () => {
    const view = { x: 0, y: 0, zoom: 1 };
    expect(underNotice(grid(1, 1), view, 0)).toBe(false);
    expect(underNotice(grid(1, 1), view, 40)).toBe(false);
    expect(underNotice(grid(1, 1), view, 41)).toBe(true);
    // Above the canvas it is hidden already.
    expect(underNotice(grid(1, 1), { x: 0, y: -200, zoom: 1 }, 41)).toBe(false);
  });

  it("knows a block in clear view", () => {
    const block = grid(1, 1)[0] as Rect;
    const at = (x: number, y: number, room = ROOM) => inClear(block, { x, y, zoom: 1 }, room);
    expect(at(0, 0)).toBe(true);
    expect(at(0, 0, { ...ROOM, notices: 58 })).toBe(false);
    expect(at(-41, 0)).toBe(false);
    expect(at(WIDTH - 215, 0)).toBe(false);
    expect(at(0, HEIGHT - 103)).toBe(false);
    // Under the minimap, and clear of the controls.
    expect(at(WIDTH - 230, HEIGHT - 110)).toBe(false);
    expect(at(0, HEIGHT - 160)).toBe(true);
  });
});
