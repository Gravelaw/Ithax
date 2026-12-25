/**
 * Rows whose order means something, and can be changed (issue 715): each row has a handle to
 * drag it by, and "Move up" and "Move down" buttons that do the same without dragging, for the
 * keyboard and for one press of a pointer (WCAG 2.5.7). While a row is dragged a line shows
 * where it will land; Escape puts it back, and so does a change of the rows by another program.
 * A list whose order changes nothing gets none of this.
 */
import { CaretDownIcon, CaretUpIcon, DotsSixVerticalIcon } from "@phosphor-icons/react";
import { type PointerEvent, type ReactNode, useEffect, useId, useRef, useState } from "react";
import { counted } from "./counts";
import { dragMove, startsDrag } from "./pointer";

/** `list` with its item `from` moved to be item `to`. */
export function moved<T>(list: readonly T[], from: number, to: number): T[] {
  const next = [...list];
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}

/** Where row `from` goes when it is let go at `y`, by the middles of all rows. */
export function landing(middles: readonly number[], from: number, y: number): number {
  const above = middles.filter((middle) => middle < y).length;
  return above > from ? above - 1 : above;
}

const sameNames = (one: readonly string[], other: readonly string[]) =>
  one.length === other.length && one.every((name, index) => name === other[index]);

interface RowProps {
  "data-order-row": true;
  "data-held"?: true;
  "data-lands"?: "before" | "after";
}

export function useRowOrder({
  names,
  off,
  onMove,
}: {
  /** What each row is called, in order. */
  names: readonly string[];
  /** No row can be moved now; the buttons keep the focus. */
  off: boolean;
  onMove: (from: number, to: number) => void;
}): {
  /** Spread on the element of each row. */
  row: (index: number) => RowProps;
  /** Each row's handle and buttons. */
  controls: (index: number) => ReactNode;
  /** Says where a row went; put it once beside the list. */
  said: ReactNode;
} {
  const id = useId();
  // The row held and where it would land, among the rows as they were at the press.
  const [held, setDrag] = useState<{
    from: number;
    to: number;
    names: readonly string[];
    pointer: number;
  } | null>(null);
  // Other rows, from another program or an undo: the numbers no longer name the same rows.
  const stale = held !== null && !sameNames(held.names, names);
  if (stale) setDrag(null);
  const drag = stale ? null : held;
  // The row just moved: until it is drawn in its new place, then the words that say so.
  const pending = useRef<{ name: string; to: number; button: string | null } | null>(null);
  const [words, setWords] = useState("");
  const move = (from: number, to: number, button: string | null = null) => {
    if (off || from === to || to < 0 || to >= names.length) return;
    pending.current = { name: names[from] ?? "", to, button };
    onMove(from, to);
  };
  useEffect(() => {
    const last = pending.current;
    if (last === null || names[last.to] !== last.name) return;
    pending.current = null;
    setWords(`${last.name} is now ${counted(last.to + 1)} of ${counted(names.length)}.`);
    // The focus goes with the row, so that it can be moved on.
    if (last.button) document.getElementById(`${id}-${last.to}-${last.button}`)?.focus();
  }, [names, id]);
  const dragging = drag !== null;
  useEffect(() => {
    if (!dragging) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      setDrag(null);
    };
    window.addEventListener("keydown", onKey, { capture: true });
    return () => window.removeEventListener("keydown", onKey, { capture: true });
  }, [dragging]);
  const over = (event: PointerEvent) => {
    if (drag === null) return;
    const step = dragMove(event, drag.pointer);
    if (step === "over") setDrag(null);
    if (step !== "held") return;
    const rows = event.currentTarget.closest("[data-order-row]")?.parentElement?.children ?? [];
    const middles = [...rows]
      .filter((each) => each.matches("[data-order-row]"))
      .map((each) => each.getBoundingClientRect())
      .map((box) => box.top + box.height / 2);
    const to = landing(middles, drag.from, event.clientY);
    if (to !== drag.to) setDrag({ ...drag, to });
  };
  const button = (index: number, step: -1 | 1) => {
    const word = step < 0 ? "up" : "down";
    const Caret = step < 0 ? CaretUpIcon : CaretDownIcon;
    const stuck = index + step < 0 || index + step >= names.length;
    return (
      <button
        type="button"
        id={`${id}-${index}-${word}`}
        className="icon-button"
        aria-label={`Move ${names[index]} ${word}`}
        title={`Move ${word}`}
        aria-disabled={off || stuck || undefined}
        onClick={() => move(index, index + step, word)}
      >
        <Caret aria-hidden="true" size={14} />
      </button>
    );
  };
  return {
    row: (index) => ({
      "data-order-row": true,
      ...(drag?.from === index ? { "data-held": true } : {}),
      ...(drag !== null && drag.to === index && drag.to !== drag.from
        ? { "data-lands": drag.to < drag.from ? "before" : "after" }
        : {}),
    }),
    controls: (index) => (
      <span className="row-order">
        <span
          className="row-handle"
          aria-hidden="true"
          title="Drag to change the order"
          onPointerDown={(event) => {
            if (!startsDrag(event, drag?.pointer ?? null) || off) return;
            event.preventDefault();
            event.currentTarget.setPointerCapture(event.pointerId);
            setDrag({ from: index, to: index, names, pointer: event.pointerId });
          }}
          onPointerMove={over}
          onPointerUp={(event) => {
            if (event.pointerId !== drag?.pointer) return;
            setDrag(null);
            if (event.button === 0) move(drag.from, drag.to);
          }}
          onLostPointerCapture={(event) => {
            if (event.pointerId === drag?.pointer) setDrag(null);
          }}
        >
          <DotsSixVerticalIcon size={16} weight="bold" />
        </span>
        {button(index, -1)}
        {button(index, 1)}
      </span>
    ),
    said: (
      <p className="visually-hidden" role="status">
        {words}
      </p>
    ),
  };
}
