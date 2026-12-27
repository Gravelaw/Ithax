/**
 * The one fit of the graph's canvas (issue 753): the opening view, the "Fit" button and
 * Ctrl+0. The whole model, no larger than 100%, between the strip of block types and the side
 * panel, with no block under what else lies over the drawing (issue 1064): a notice and the zoom
 * controls at the top, the last run and the problems list at the bottom. Room is given up to
 * those only when a block would be under them, so most models keep the whole height.
 *
 * A fit the canvas makes by itself stops where the drawing's text would be too small to read
 * (issue 1030), and then shows where the flow starts.
 */
import { getViewportForBounds, type Rect, type Viewport } from "@xyflow/react";
import { textScale } from "./graph/textScale";
import { leastZoom } from "./zoom";

/** The room around the model on each side, as a share of the canvas. */
const MARGIN = 1 / 22;
/** The least height what lies over leaves: a notice not shown yet gives up its room first. */
const LEAST_PX = 64;
const GAP_PX = 8;
/** The least size of the drawing's text at opening, and its smallest text at 100% zoom, where the
 * notation says no other (`GraphNotation.leastText`). */
const READABLE_PX = 11;
const SMALL_TEXT_PX = 12;

/** Something that lies over the drawing, at its top or its bottom. */
export interface Over {
  edge: "top" | "bottom";
  box: Rect;
}

/** What the canvas has room for, in pixels of the screen from its top left corner. */
export interface Room {
  width: number;
  height: number;
  /** The drawing's smallest text at 100% zoom. */
  leastText?: number;
  /** What the panes at the sides take. */
  left: number;
  right: number;
  /** What lies over the drawing between them, and what is only expected to. */
  over: readonly Over[];
  coming: readonly Over[];
  /** The overview, which a fit of the whole model does not have. */
  overview: Rect | null;
}

/** `block`, in the model's pixels, as it is drawn in `view`. */
export function drawn(block: Rect, view: Viewport): Rect {
  return {
    x: block.x * view.zoom + view.x,
    y: block.y * view.zoom + view.y,
    width: block.width * view.zoom,
    height: block.height * view.zoom,
  };
}

function boundsOf(blocks: readonly Rect[]): Rect {
  const x = Math.min(...blocks.map((block) => block.x));
  const y = Math.min(...blocks.map((block) => block.y));
  return {
    x,
    y,
    width: Math.max(...blocks.map((block) => block.x + block.width)) - x,
    height: Math.max(...blocks.map((block) => block.y + block.height)) - y,
  };
}

const meet = (a: Rect, b: Rect): boolean =>
  a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y;

/** Whether a block lies under a pane at the side or something else over the drawing. */
export function isCovered(blocks: readonly Rect[], view: Viewport, room: Room): boolean {
  return blocks.some((block) => {
    const box = drawn(block, view);
    const isAside = box.x < room.left && box.x + box.width > 0;
    return isAside || room.over.some((over) => meet(box, over.box));
  });
}

/** How many blocks are not wholly in a canvas of this size. */
export function outside(
  blocks: readonly Rect[],
  view: Viewport,
  { width, height }: { width: number; height: number },
): number {
  return blocks.filter((block) => {
    const box = drawn(block, view);
    // A pixel more: a fit's numbers are rounded.
    return (
      box.x < -1 || box.y < -1 || box.x + box.width > width + 1 || box.y + box.height > height + 1
    );
  }).length;
}

/** How far, in pixels of the screen, a block is to move to be in clear view: 0 and 0 when it is. */
export function toClear(block: Rect, view: Viewport, room: Room): { x: number; y: number } {
  const box = drawn(block, view);
  const over: readonly Over[] =
    room.overview === null ? room.over : [...room.over, { edge: "bottom", box: room.overview }];
  // The left and the top come last, so that a block too large for the room shows its start.
  const least = (from: number, size: number, start: number, end: number) => {
    const back = Math.min(from, end - size);
    return Math.max(back, start) - from;
  };
  const x = least(box.x, box.width, room.left, room.width - room.right);
  let y = least(box.y, box.height, 0, room.height);
  for (const { edge, box: other } of over) {
    const at = { ...box, x: box.x + x, y: box.y + y };
    if (!meet(at, other)) continue;
    y +=
      edge === "top"
        ? other.y + other.height + GAP_PX - at.y
        : other.y - GAP_PX - (at.y + at.height);
  }
  return { x, y };
}

/** Whether `block` is wholly in the canvas in `view`, under nothing that lies over it. */
export function inClear(block: Rect, view: Viewport, room: Room): boolean {
  const { x, y } = toClear(block, view, room);
  return x === 0 && y === 0;
}

/** The view of `blocks` (at least one) in `room`; `isWhole` shows them all, however small. */
export function fitView(blocks: readonly Rect[], room: Room, isWhole = true): Viewport {
  const { width, height } = room;
  const scale = textScale();
  const bounds = boundsOf(blocks);
  const left = Math.max(width * MARGIN, room.left + GAP_PX * 2);
  const right = Math.max(width * MARGIN, room.right + GAP_PX * 2);
  const readable = READABLE_PX / ((room.leastText ?? SMALL_TEXT_PX) * scale);
  let top = height * MARGIN;
  let bottom = top;
  const view = (): Viewport => {
    const whole = getViewportForBounds(bounds, width, height, leastZoom(scale), 1, {
      left: `${Math.round(left)}px`,
      right: `${Math.round(right)}px`,
      top: `${Math.round(top)}px`,
      bottom: `${Math.round(bottom)}px`,
    });
    // To a tenth of a pixel of text, so that a hair too small does not cut the model off.
    if (isWhole || Math.round((whole.zoom / readable) * READABLE_PX * 10) >= READABLE_PX * 10)
      return whole;
    // The start of the flow, or the middle where the model fits that way.
    const start = (from: number, room: number, at: number, size: number) =>
      from + Math.max(0, (room - size * readable) / 2) - at * readable;
    return {
      x: start(left, width - left - right, bounds.x, bounds.width),
      y: start(top, height - top - bottom, bounds.y, bounds.height),
      zoom: readable,
    };
  };
  // Room given at one end can push a block into the other, so each is looked at twice.
  for (let look = 0; look < 2; look += 1) {
    for (const { edge, box } of [...room.over, ...room.coming]) {
      if (!blocks.some((block) => meet(drawn(block, view()), box))) continue;
      const needed = (edge === "top" ? box.y + box.height : height - box.y) + GAP_PX;
      if (height - needed - (edge === "top" ? bottom : top) < LEAST_PX) continue;
      if (edge === "top") top = Math.max(top, needed);
      else bottom = Math.max(bottom, needed);
    }
  }
  return view();
}

/** Whether the side panel lies over `canvas`. */
export const isPanelOpen = (canvas: HTMLElement): boolean =>
  canvas.parentElement?.querySelector(".side-sheet:not(.closed)") != null;

/** Where a notice ends that takes two lines of the canvas, in rem. */
const NOTICE_REM = 4.5;

/**
 * Measures the canvas (`.canvas-flow`) and what lies over it on its screen. `list` is the height
 * in rem that the problems list is about to take, at most half of the canvas (`panes.css`);
 * `isSelecting` says that the side panel is about to open.
 */
export function roomOf(canvas: HTMLElement, list = 0, isSelecting = false): Room {
  const rem = Number.parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
  const { offsetWidth: width, offsetHeight: height, parentElement: screen } = canvas;
  const whole = canvas.getBoundingClientRect();
  const boxes = (selector: string): Rect[] =>
    [...(screen?.querySelectorAll(selector) ?? [])]
      .map((part) => part.getBoundingClientRect())
      .filter((box) => box.width > 1 && box.height > 1)
      .map((box) => ({
        x: box.left - whole.left,
        y: box.top - whole.top,
        width: box.width,
        height: box.height,
      }));
  // Where the panes stand, not where a panel that slides in has got to.
  const strip = screen?.querySelector<HTMLElement>(".palette");
  const panel = screen?.querySelector<HTMLElement>(
    isSelecting ? ".side-sheet" : ".side-sheet:not(.closed)",
  );
  const left = strip ? strip.offsetLeft + strip.offsetWidth : 0;
  const right = panel?.offsetWidth ? width - panel.offsetLeft : 0;
  const [overview = null] = boxes(".react-flow__minimap");
  const row = (y: number, tall: number): Rect => ({ x: 0, y, width, height: tall });
  const taken = Math.min(list * rem, height / 2);
  return {
    width,
    height,
    leastText: Number(canvas.dataset.leastText) || SMALL_TEXT_PX,
    left,
    // Where the panel leaves too little beside it, the drawing goes on under it.
    right: width - left - right < width / 4 ? 0 : right,
    over: [
      ...boxes(".zoom-controls, .canvas-notices > *").map((box) => ({ edge: "top", box }) as const),
      ...boxes(".answer-card, .problems:not(.problems-none)").map(
        (box) => ({ edge: "bottom", box }) as const,
      ),
    ],
    coming: [
      ...(taken === 0 ? [] : [{ edge: "bottom", box: row(height - taken, taken) } as const]),
      { edge: "top", box: row(0, NOTICE_REM * rem) },
    ],
    overview,
  };
}
