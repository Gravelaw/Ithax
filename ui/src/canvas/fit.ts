/**
 * The one fit of the graph's canvas (issue 753): the opening view, the "Fit" button and
 * Ctrl+0. The whole model, no larger than 100%, with no block under what lies over the canvas:
 * a notice at the top, the zoom controls and the minimap at the bottom. A strip is given up to
 * them only when a block would be under them, so most models keep the whole canvas.
 */
import { getViewportForBounds, type Rect, type Viewport } from "@xyflow/react";
import { textScale } from "./graph/textScale";
import { leastZoom } from "./zoom";

/** The room around the model on each side, as a share of the canvas. */
const MARGIN = 1 / 22;
/** The least height the strips leave: a notice not shown yet gives up its strip first. */
const LEAST_PX = 64;
const GAP_PX = 8;

/** What the canvas has room for, in pixels of the screen from its top left corner. */
export interface Room {
  width: number;
  /** Without what the problems list is about to take. */
  height: number;
  /** Where the notices end, and where the room for one that may come ends. */
  notices: number;
  coming: number;
  /** The zoom controls and the minimap. */
  corners: readonly Rect[];
}

/** `block`, in the model's pixels, as it is drawn in `view`. */
function drawn(block: Rect, view: Viewport): Rect {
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

/** Whether a notice that is shown lies over a block. */
export function underNotice(blocks: readonly Rect[], view: Viewport, notices: number): boolean {
  return blocks.some((block) => {
    const { y, height } = drawn(block, view);
    return y < notices && y + height > 0;
  });
}

function inCorner(box: Rect, corners: readonly Rect[]): boolean {
  return corners.some(
    (corner) =>
      box.x < corner.x + corner.width &&
      box.x + box.width > corner.x &&
      box.y < corner.y + corner.height &&
      box.y + box.height > corner.y,
  );
}

/** Whether `block` is wholly in the canvas in `view`, under nothing that lies over it. */
export function inClear(block: Rect, view: Viewport, room: Room): boolean {
  const box = drawn(block, view);
  return (
    box.x >= 0 &&
    box.x + box.width <= room.width &&
    box.y >= room.notices &&
    box.y + box.height <= room.height &&
    !inCorner(box, room.corners)
  );
}

/** The view of `blocks` (at least one) in `room`. */
export function fitView(blocks: readonly Rect[], room: Room): Viewport {
  const { width, height, corners } = room;
  const edge = height * MARGIN;
  const bounds = boundsOf(blocks);
  const least = leastZoom(textScale());
  const view = (top: number, bottom: number) =>
    getViewportForBounds(bounds, width, height, least, 1, {
      x: `${100 * MARGIN}%`,
      top: `${Math.round(top)}px`,
      bottom: `${Math.round(bottom)}px`,
    });
  const strip = Math.max(edge, height - Math.min(height, ...corners.map(({ y }) => y)) + GAP_PX);
  const cornered = (at: Viewport) => blocks.some((block) => inCorner(drawn(block, at), corners));
  let top = edge;
  let bottom = edge;
  // Room given at one end can push a block into the other, so each is looked at twice.
  for (let look = 0; look < 2; look += 1) {
    if (bottom < strip && height - top - strip >= LEAST_PX && cornered(view(top, bottom))) {
      bottom = strip;
    }
    for (const notice of [room.notices, room.coming]) {
      const needed = notice + GAP_PX;
      if (notice === 0 || needed <= top || height - needed - bottom < LEAST_PX) continue;
      if (underNotice(blocks, view(top, bottom), notice)) top = needed;
    }
  }
  return view(top, bottom);
}

/** Where a notice ends that takes two lines of the canvas, in rem. */
const NOTICE_REM = 4.5;

/**
 * Measures the canvas (`.canvas-flow`) and what lies over it. `list` is the height in rem the
 * problems list is about to take, at most half of the centre column (`panes.css`): React Flow
 * learns of a new height only after the list has opened, so nothing is read from its store.
 */
export function roomOf(canvas: HTMLElement, list = 0): Room {
  const rem = Number.parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
  const { offsetWidth: width, offsetHeight, parentElement: centre } = canvas;
  const column = centre?.offsetHeight ?? offsetHeight;
  const height = Math.min(offsetHeight, column - Math.min(list * rem, column / 2));
  const whole = canvas.getBoundingClientRect();
  const notices = centre?.querySelector(".canvas-notices")?.children ?? [];
  const ends = [...notices].map((notice) => notice.getBoundingClientRect().bottom - whole.top);
  const corners = [...canvas.querySelectorAll(".zoom-controls, .react-flow__minimap")]
    .map((corner) => corner.getBoundingClientRect())
    .filter((box) => box.width > 0)
    .map((box) => ({
      x: box.left - whole.left,
      // They stand on the bottom edge, and move up with it.
      y: box.top - whole.top - (offsetHeight - height),
      width: box.width,
      height: box.height,
    }));
  return { width, height, notices: Math.max(0, ...ends), coming: NOTICE_REM * rem, corners };
}
