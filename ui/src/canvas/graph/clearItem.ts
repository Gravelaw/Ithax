/**
 * No pane hides the item in hand (issue 1064; WCAG 2.2 success criterion 2.4.11): when the side
 * panel opens over the selected item, or the keyboard goes to an item that something lies over,
 * the view moves by just enough. It goes back when the panel closes, unless the user has moved it.
 */
import { type RefObject, useEffect, useRef } from "react";
import type { Glide } from "../glide";

/** Whether a button of the pointer is down: an item that is dragged stays under the pointer. */
function usePressed(): RefObject<boolean> {
  const pressed = useRef(false);
  useEffect(() => {
    const down = () => {
      pressed.current = true;
    };
    const up = () => {
      pressed.current = false;
    };
    window.addEventListener("pointerdown", down, true);
    window.addEventListener("pointerup", up, true);
    window.addEventListener("pointercancel", up, true);
    return () => {
      window.removeEventListener("pointerdown", down, true);
      window.removeEventListener("pointerup", up, true);
      window.removeEventListener("pointercancel", up, true);
    };
  }, []);
  return pressed;
}

export function useClearItem({
  glide,
  canvas,
  item,
  isOpen,
  isReady,
}: {
  glide: Glide;
  canvas: RefObject<HTMLElement | null>;
  /** The selected item, when it is one. */
  item: string | null;
  /** Whether the side panel is open. */
  isOpen: boolean;
  /** Whether the opening view is settled. */
  isReady: boolean;
}): void {
  const pressed = usePressed();
  useEffect(() => {
    if (!isReady) return;
    let frame = 0;
    const act = () => {
      frame = requestAnimationFrame(() => {
        if (!isOpen) {
          glide.backFrom();
          glide.clearOver(canvas.current);
        } else if (item !== null) glide.uncover(canvas.current, item);
      });
    };
    const soon = () => {
      if (pressed.current) window.addEventListener("pointerup", act, { once: true });
      else act();
    };
    soon();
    // A panel made wider may come over the item too, and so may a notice or a problem that comes.
    const size = new ResizeObserver(soon);
    const parts = canvas.current?.parentElement?.querySelectorAll(
      ".side-pane, .canvas-notices, .canvas-low, .problems",
    );
    for (const part of parts ?? []) size.observe(part);
    return () => {
      size.disconnect();
      window.removeEventListener("pointerup", act);
      cancelAnimationFrame(frame);
    };
  }, [glide, canvas, item, isOpen, isReady, pressed]);
  useEffect(() => {
    const area = canvas.current;
    if (area === null || !isReady) return;
    let frame = 0;
    const onFocus = ({ target }: FocusEvent) => {
      if (!(target instanceof Element) || !target.matches(".react-flow__node:focus-visible"))
        return;
      const id = target.getAttribute("data-id");
      // After React Flow, which moves the view to an item outside it.
      if (id !== null) frame = requestAnimationFrame(() => glide.uncover(area, id));
    };
    area.addEventListener("focusin", onFocus);
    return () => {
      area.removeEventListener("focusin", onFocus);
      cancelAnimationFrame(frame);
    };
  }, [glide, canvas, isReady]);
}
