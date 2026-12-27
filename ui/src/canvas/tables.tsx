/**
 * The tables in which a model is edited as rows: a plan's decisions and limits
 * (`notations/plan/Table.tsx`), and a routing model's places (`notations/fleet/Tables.tsx`).
 */
import { PlusIcon, TrashIcon } from "@phosphor-icons/react";
import { type CSSProperties, type ReactNode, useEffect, useRef } from "react";
import { lock, useBusy } from "./busy";
import { shown } from "./model";
import { MarkButtons, MarkChip } from "./ReviewParts";
import { type Change, changeKind } from "./review";

export function RemoveButton({
  label,
  onRemove,
  readOnly,
}: {
  label: string;
  onRemove: () => void;
  readOnly: boolean;
}) {
  const busy = useBusy();
  return (
    <button
      type="button"
      className="icon-button"
      aria-label={label}
      title={label}
      {...lock(readOnly, busy)}
      onClick={onRemove}
    >
      <TrashIcon aria-hidden="true" size={16} />
    </button>
  );
}

export function AddButton({
  id,
  label,
  onAdd,
  readOnly,
}: {
  id?: string;
  label: string;
  onAdd: () => void;
  readOnly: boolean;
}) {
  const busy = useBusy();
  return (
    <button type="button" id={id} className="secondary" {...lock(readOnly, busy)} onClick={onAdd}>
      <PlusIcon aria-hidden="true" size={16} />
      {label}
    </button>
  );
}

export function markOf(marks: readonly Change[], key: string, id: string): Change | undefined {
  return marks.find(
    (item) => item.ref.kind === "list" && item.ref.key === key && item.ref.id === id,
  );
}

/** The mark cell of a row: its chip and Accept and Reject, or nothing. */
export function MarkCell({ item, subject }: { item: Change | undefined; subject: string }) {
  if (item === undefined) return <td />;
  return (
    <td className="plan-mark">
      <MarkChip kind={changeKind(item)} />
      <MarkButtons item={item} subject={subject} />
    </td>
  );
}

/** Rows removed by another client, drawn as ghosts until reviewed. */
export function GhostRows({
  marks,
  list,
  noun,
  columns,
}: {
  marks: readonly Change[];
  list: string;
  noun: string;
  columns: number;
}) {
  const removed = marks.filter(
    (item) => item.ref.kind === "list" && item.ref.key === list && item.after === undefined,
  );
  return (
    <>
      {removed.map((item) => {
        const id = item.ref.kind === "list" ? item.ref.id : "";
        return (
          <tr key={item.key} className="plan-row plan-ghost">
            <td colSpan={columns} className="mono">
              {id}
            </td>
            <MarkCell item={item} subject={`${noun} ${id}`} />
          </tr>
        );
      })}
    </>
  );
}

/** A table that scrolls in its own box, its header and names staying; as wide a Name column
 * as the longest name, up to a limit (issue 796). */
export function TableBox({
  rows,
  children,
}: {
  rows: readonly { item: { id?: unknown } }[];
  children: ReactNode;
}) {
  const longest = rows.reduce((most, { item }) => Math.max(most, shown(item.id).length), 0);
  const frame = useRef<HTMLDivElement>(null);
  // The browser scrolls the page no further than the field that takes the focus, which can
  // leave the header out of it, and does not move a field that is half under the names. Not on
  // a press, which must end where it began.
  useEffect(() => {
    const box = frame.current;
    if (box === null) return;
    let pressed = false;
    const onPress = () => {
      pressed = true;
    };
    const onFocus = ({ target }: FocusEvent) => {
      if (!pressed)
        requestAnimationFrame(() => {
          box.scrollIntoView?.({ block: "nearest" });
          if (target instanceof HTMLElement)
            target.scrollIntoView?.({ block: "nearest", inline: "nearest" });
        });
      pressed = false;
    };
    box.addEventListener("pointerdown", onPress);
    // A press in the field that has the focus gives no focus to end it.
    const onKey = () => {
      pressed = false;
    };
    box.addEventListener("focusin", onFocus);
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      box.removeEventListener("pointerdown", onPress);
      box.removeEventListener("focusin", onFocus);
    };
  }, []);
  return (
    <div ref={frame} className="plan-box" style={{ "--name-letters": longest } as CSSProperties}>
      {children}
    </div>
  );
}
