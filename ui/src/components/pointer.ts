/**
 * Which pointer a drag listens to (issue 715): the one that pressed, for as long as its main
 * button is down. A second finger or the right button does nothing to a drag, and a release that
 * the page was never told of ends it at the next move, so that no later click finishes it.
 */
import type { PointerEvent } from "react";

const MAIN = 1;

/** Whether this press can start a drag. */
export const startsDrag = (event: PointerEvent): boolean => event.button === 0 && event.isPrimary;

/** What a move of the pointer is to the drag that `pointer` started. */
export function dragMove(event: PointerEvent, pointer: number): "other" | "held" | "over" {
  if (event.pointerId !== pointer) return "other";
  return (event.buttons & MAIN) === 0 ? "over" : "held";
}
