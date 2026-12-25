/**
 * Carrying a block type from the palette to the canvas (`docs/design/canvas-interactions.md`
 * "Adding a block"; issue 715). Pointer events, not the browser's own drag and drop: the
 * canvas then draws the block where it will land, a finger works as a mouse does, and the
 * desktop shell's window has no say in it. The palette's button keeps the pointer from the
 * press to the release; Escape, or a pointer that is taken away, puts the block back.
 */
import {
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
  type PointerEventHandler,
  useRef,
} from "react";
import { dragMove, startsDrag } from "../components/pointer";

/** A block type on its way, and where the pointer is in the window. */
export interface Carried {
  type: string;
  x: number;
  y: number;
}

/** Less than this is a click with an unsteady hand. */
const DRAG_PX = 4;

interface Carrying {
  onPointerDown: PointerEventHandler<HTMLButtonElement>;
  onPointerMove: PointerEventHandler;
  onPointerUp: PointerEventHandler;
  onPointerCancel: PointerEventHandler;
  onLostPointerCapture: PointerEventHandler;
}

export function useCarry(
  onCarry: (carried: Carried | null) => void,
  onDrop: (carried: Carried) => void,
): {
  /** What the button of `type` answers the pointer with. */
  carries: (type: string, locked: boolean) => Carrying;
  /** Puts the block back on Escape; whether it took the key. */
  putBack: (event: KeyboardEvent) => boolean;
  /** Whether a click is only the end of a carry, which places nothing. */
  endsCarry: (event: MouseEvent) => boolean;
} {
  const press = useRef<(Carried & { pointer: number; moved: boolean }) | null>(null);
  const carriedLast = useRef(false);
  const stop = (): boolean => {
    const moved = press.current?.moved === true;
    press.current = null;
    if (moved) onCarry(null);
    return moved;
  };
  const lose = (event: PointerEvent) => {
    if (event.pointerId === press.current?.pointer) stop();
  };
  const move = (held: Carried, event: PointerEvent): Carried => ({
    type: held.type,
    x: event.clientX,
    y: event.clientY,
  });
  return {
    carries: (type, locked) => ({
      onPointerDown: (event) => {
        if (!startsDrag(event, press.current?.pointer ?? null)) return;
        carriedLast.current = false;
        if (locked) return;
        stop();
        press.current = {
          type,
          x: event.clientX,
          y: event.clientY,
          pointer: event.pointerId,
          moved: false,
        };
        // From the press, since the first move of a quick hand is already off the button.
        event.currentTarget.setPointerCapture(event.pointerId);
      },
      onPointerMove: (event) => {
        const held = press.current;
        if (held === null) return;
        const step = dragMove(event, held.pointer);
        if (step === "over") stop();
        if (step !== "held") return;
        if (!held.moved) {
          if (Math.hypot(event.clientX - held.x, event.clientY - held.y) < DRAG_PX) return;
          held.moved = true;
          carriedLast.current = true;
          // So that Escape reaches the button, in every engine.
          (event.currentTarget as HTMLElement).focus({ preventScroll: true });
        }
        onCarry(move(held, event));
      },
      onPointerUp: (event) => {
        const held = press.current;
        if (held?.pointer !== event.pointerId) return;
        if (stop() && event.button === 0) onDrop(move(held, event));
      },
      onPointerCancel: lose,
      onLostPointerCapture: lose,
    }),
    putBack: (event) => {
      if (event.key !== "Escape" || !stop()) return false;
      event.preventDefault();
      event.stopPropagation();
      return true;
    },
    endsCarry: (event) => {
      // A finger's click while the mouse still carries a block places nothing either.
      if (press.current !== null) return event.detail !== 0;
      const ends = carriedLast.current;
      carriedLast.current = false;
      // A click from the keyboard has no press before it.
      return ends && event.detail !== 0;
    },
  };
}
