/**
 * Choosing the ends of an item that runs from one to another (`Between` in `types.ts`;
 * `docs/design/canvas-interactions.md` "System dynamics"): with its type chosen in the palette,
 * a click at each end, or a drag from one to the other; and a drag of an end it has.
 */
import { useReactFlow, ViewportPortal } from "@xyflow/react";
import { type PointerEvent, useEffect, useRef, useState } from "react";
import type { Model } from "../../api/types";
import { onCanvas } from "../Landing";
import type { Point } from "../model";
import { placeOf, type Stretch } from "./textScale";
import type { Between, End, Ends } from "./types";

/** Less than this is a click with an unsteady hand. */
const DRAG_PX = 4;

interface Asked {
  between: Between | undefined;
  model: Model;
  /** How far places lie apart in the drawing. */
  stretch: Stretch;
  /** Whether a type of `between` is chosen in the palette. */
  choosing: boolean;
  locked: boolean;
  onAdd: (ends: Ends) => void;
  /** Moves an end, or says why it cannot go there. */
  onMove: (id: string, end: keyof Ends, to: End) => void;
  /** Lets a line from `from` go on an item that is no end; whether that does anything. */
  onOnto: (from: string, id: string) => boolean;
  say: (text: string) => void;
}

/** What the pointer has hold of: the first end of a new item, or an end of one. */
type Held = { from: End } | { id: string; end: keyof Ends };

export function useEnds({
  between,
  model,
  stretch,
  choosing,
  locked,
  onAdd,
  onMove,
  onOnto,
  say,
}: Asked) {
  const flow = useReactFlow();
  const [held, setHeld] = useState<Held | null>(null);
  // Where the line shown starts, and where the pointer is, in the canvas's own units.
  const [line, setLine] = useState<{ start: Point; at: Point } | null>(null);
  const press = useRef<{ x: number; y: number; isFirst: boolean } | null>(null);
  const drop = () => {
    setHeld(null);
    setLine(null);
    press.current = null;
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: another choice begins again
  useEffect(drop, [choosing, model]);
  // Escape lets go of an end being dragged, and does nothing else.
  const isDragging = held !== null && "id" in held;
  // biome-ignore lint/correctness/useExhaustiveDependencies: drop only sets state
  useEffect(() => {
    if (!isDragging) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      drop();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [isDragging]);

  const point = (x: number, y: number) => flow.screenToFlowPosition({ x, y });

  const itemAt = (x: number, y: number) =>
    document.elementFromPoint(x, y)?.closest<HTMLElement>(".react-flow__node")?.dataset.id;
  /** The end under the pointer; `null` where nothing can be one. */
  const endAt = (x: number, y: number, other: End | null): End | null => {
    const id = itemAt(x, y);
    if (id !== undefined && between?.takes(model, id, other)) return { item: id };
    if (id !== undefined || !between?.outside || !onCanvas(x, y)) return null;
    return { at: placeOf(point(x, y), stretch) };
  };

  const begin = (event: PointerEvent, next: Held, isFirst: boolean) => {
    const { clientX: x, clientY: y } = event;
    event.stopPropagation();
    // The pointer stays with the canvas until it is let go, wherever it goes.
    event.currentTarget.setPointerCapture?.(event.pointerId);
    press.current = { x, y, isFirst };
    setHeld(next);
    if (isFirst) setLine({ start: point(x, y), at: point(x, y) });
  };

  const onPointerDownCapture = (event: PointerEvent) => {
    if (between === undefined || locked || event.button !== 0) return;
    const grip = (event.target as Element).closest<SVGElement>("[data-end-of]");
    // With a type chosen in the palette, a press begins a new item, whatever is selected.
    if (grip !== null && !choosing) {
      const { endOf: id = "", end } = grip.dataset;
      begin(event, { id, end: end === "from" ? "from" : "to" }, true);
      return;
    }
    // An item's own grip starts a line from it, whatever the palette has chosen.
    const { startOf } =
      (event.target as Element).closest<HTMLElement>("[data-start-of]")?.dataset ?? {};
    if (startOf !== undefined && held === null) {
      begin(event, { from: { item: startOf } }, true);
      return;
    }
    if (!choosing || (event.target as Element).closest(".react-flow__panel") !== null) return;
    if (held !== null) {
      begin(event, held, false);
      return;
    }
    const from = endAt(event.clientX, event.clientY, null);
    if (from !== null) begin(event, { from }, true);
    else {
      event.stopPropagation();
      if (between !== undefined) say(between.refusal);
    }
  };

  const onPointerMove = ({ clientX, clientY }: PointerEvent) => {
    if (line !== null) setLine({ ...line, at: point(clientX, clientY) });
  };

  const onPointerUp = ({ clientX: x, clientY: y }: PointerEvent) => {
    const from = press.current;
    press.current = null;
    if (from === null || held === null || between === undefined) return;
    const isClick = Math.hypot(x - from.x, y - from.y) <= DRAG_PX;
    // A click chooses the first end and waits for the second; an end that is held is dragged.
    if (isClick && from.isFirst) {
      if ("id" in held || !choosing) drop();
      return;
    }
    const to = endAt(x, y, "from" in held ? held.from : null);
    const id = itemAt(x, y);
    if (to === null && id !== undefined && "from" in held && "item" in held.from) {
      if (onOnto(held.from.item, id)) {
        drop();
        return;
      }
    }
    if (to === null) {
      say(between.refusal);
      if ("id" in held || from.isFirst) drop();
      return;
    }
    if ("from" in held && "item" in to && "item" in held.from && to.item === held.from.item) {
      // The start stays chosen, so that a double click on it is no mistake.
      say(between.same);
      if (from.isFirst) drop();
      return;
    }
    drop();
    if ("id" in held) onMove(held.id, held.end, to);
    else onAdd({ from: held.from, to });
  };

  /** While an end is being chosen the pointer neither drags an item nor pans the view. */
  const onMouseDownCapture = (event: { stopPropagation: () => void }) => {
    if (press.current !== null || choosing) event.stopPropagation();
  };

  return {
    hasStart: held !== null && "from" in held,
    handlers: {
      onPointerDownCapture,
      onPointerMove,
      onPointerUp,
      onPointerCancel: drop,
      onMouseDownCapture,
    },
    line:
      line === null ? null : (
        <ViewportPortal>
          <svg className="ends-line" aria-hidden="true">
            <line x1={line.start.x} y1={line.start.y} x2={line.at.x} y2={line.at.y} />
          </svg>
        </ViewportPortal>
      ),
  };
}
