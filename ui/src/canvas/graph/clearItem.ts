/**
 * No pane hides the item in hand (issue 1064; WCAG 2.2 success criterion 2.4.11): when the side
 * panel opens over the selected item, or the keyboard goes to an item that something lies over,
 * the view moves by just enough. It goes back when the panel closes, unless the user has moved it.
 */
import { type RefObject, useCallback, useEffect, useRef } from "react";
import type { Glide } from "../glide";

/** Does something once no button of the pointer is down; returns what calls it off. */
export type WhenUp = (act: () => void) => () => void;

/**
 * An item that is dragged stays under the pointer: the view moves by itself only once the pointer
 * is up, and in the frame after, when the item is let go.
 */
export function useWhenUp(): WhenUp {
  const isDown = useRef(false);
  const waiting = useRef(new Set<() => void>());
  useEffect(() => {
    const down = () => {
      isDown.current = true;
    };
    const up = () => {
      isDown.current = false;
      const acts = [...waiting.current];
      requestAnimationFrame(() => {
        for (const act of acts) if (waiting.current.delete(act)) act();
      });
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
  return useCallback((act) => {
    if (isDown.current) waiting.current.add(act);
    else act();
    return () => {
      waiting.current.delete(act);
    };
  }, []);
}

export function useClearItem({
  glide,
  canvas,
  item,
  place,
  isOpen,
  isReady,
  whenUp,
}: {
  glide: Glide;
  canvas: RefObject<HTMLElement | null>;
  /** The selected block or line, when it is one. */
  item: string | null;
  /** Where it is, so that one that moves is looked at again. */
  place: string;
  /** Whether the side panel is open. */
  isOpen: boolean;
  /** Whether the opening view is settled. */
  isReady: boolean;
  whenUp: WhenUp;
}): void {
  // biome-ignore lint/correctness/useExhaustiveDependencies: an item that moves is looked at again
  useEffect(() => {
    glide.hold(item);
    if (!isReady) return;
    let frame = 0;
    const act = () => {
      frame = requestAnimationFrame(() => {
        if (!isOpen) {
          glide.backFrom(canvas.current);
          glide.clearOver(canvas.current);
        } else if (item !== null) glide.uncover(canvas.current);
      });
    };
    let callOff = () => {};
    const soon = () => {
      callOff = whenUp(act);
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
      callOff();
      cancelAnimationFrame(frame);
    };
  }, [glide, canvas, item, place, isOpen, isReady, whenUp]);
  useEffect(() => {
    const area = canvas.current;
    if (area === null || !isReady) return;
    let frame = 0;
    const onFocus = ({ target }: FocusEvent) => {
      const items = ":is(.react-flow__node, .react-flow__edge):focus-visible";
      if (!(target instanceof Element) || !target.matches(items)) return;
      // After React Flow, which moves the view to an item outside it.
      frame = requestAnimationFrame(() => glide.uncover(area));
    };
    area.addEventListener("focusin", onFocus);
    return () => {
      area.removeEventListener("focusin", onFocus);
      cancelAnimationFrame(frame);
    };
  }, [glide, canvas, isReady]);
}
