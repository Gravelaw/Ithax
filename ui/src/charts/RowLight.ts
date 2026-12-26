/**
 * The link between a chart and its table (`docs/design/design-system.md` "Chart theme",
 * Highlight): the row pointed at in one is lit in the other. A table's rows carry
 * `data-row`, a chart's data carry `row`, and the lit row is marked `data-lit` on its
 * element, not through React, so that moving the pointer draws no table again.
 */
import { type FocusEvent, type PointerEvent, useState } from "react";

type Listener = (row: number | null) => void;

function rowOf(target: EventTarget): number | null {
  const row = target instanceof Element ? target.closest<HTMLElement>("tr[data-row]") : null;
  return row === null ? null : Number(row.dataset.row);
}

export class RowLight {
  private row: number | null = null;
  /** What the pointer is at, and the side that said so. */
  private pointed: number | null = null;
  private side: "chart" | "table" | null = null;
  private table: HTMLElement | null = null;
  private readonly listeners = new Set<Listener>();

  /**
   * The pointer is at `row`, or at none, in the table or the chart. The side the pointer has
   * left says so after the other has it (pointer events come before the mouse's), so only the
   * side that lit a row puts it out. Then the row that holds the focus is lit again.
   */
  readonly set = (row: number | null, side: "chart" | "table"): void => {
    if (row === null && side !== this.side) return;
    this.side = side;
    this.pointed = row;
    this.show(row ?? this.focused());
  };

  /** The row that the pointer is at in the chart, if any. */
  atChart(): number | null {
    return this.side === "chart" ? this.pointed : null;
  }

  private show(row: number | null): void {
    if (row === this.row) return;
    this.row = row;
    this.mark();
    for (const listener of this.listeners) listener(row);
  }

  private focused(): number | null {
    const active = document.activeElement;
    return active !== null && this.table?.contains(active) ? rowOf(active) : null;
  }

  /** Calls `listener` at each change, until the function returned is called. */
  listen(listener: Listener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  /** For the table's `tbody`; the focus on a control in a row lights it as the pointer does. */
  readonly body = {
    ref: (element: HTMLTableSectionElement | null) => {
      this.table = element;
    },
    onPointerOver: (event: PointerEvent) => this.set(rowOf(event.target), "table"),
    onPointerLeave: () => this.set(null, "table"),
    onFocus: (event: FocusEvent) => this.show(rowOf(event.target)),
    onBlur: () => this.show(this.pointed),
  };

  private mark(): void {
    this.table?.querySelector("[data-lit]")?.removeAttribute("data-lit");
    if (this.row === null) return;
    this.table?.querySelector(`tr[data-row="${this.row}"]`)?.setAttribute("data-lit", "true");
  }
}

/** One link, for a chart and the table beside it. */
export function useRowLight(): RowLight {
  const [light] = useState(() => new RowLight());
  return light;
}
