/** The review's marks sorted by what a drawing shows them on (spec 3, External edits). */
import type { Change } from "../review";
import type { GraphMarks } from "./types";

/** The marks on items, by the item's id now; the removed items; and the same of connections. */
export function graphMarks(marks: readonly Change[]): GraphMarks {
  const live = new Map<string, Change>();
  const removed: Change[] = [];
  const linked = new Map<string, Change>();
  const gone: Change[] = [];
  for (const item of marks) {
    const { ref } = item;
    if (ref.kind === "list" && ref.key === "components") {
      if (item.after === undefined) removed.push(item);
      else live.set(ref.id, item);
    } else if (ref.kind === "list" && ref.key === "connections") {
      if (item.after === undefined) gone.push(item);
      else linked.set(ref.id, item);
    }
  }
  return { live, removed, connections: linked, gone };
}
