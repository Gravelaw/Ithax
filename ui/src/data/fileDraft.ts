/**
 * State the Data screen keeps for one file between two of its actions: an offer to read a
 * refused file again with the choice that was sent, or the unit change Undo would send back.
 * It belongs to the listing it was made from: a new listing of the file that the state's
 * own change did not cause (an import, a re-read, a removal) clears it, so no later action
 * sends a value read from an older listing (reviews of pull requests 488 and 490).
 */
import { useCallback, useState } from "react";

/** A value kept for the file `file`. */
export interface FileDraft<T> {
  readonly file: string;
  readonly value: T;
}

export interface FileDrafts<T> {
  draft: FileDraft<T> | null;
  /** Keeps `value` for `file`, in place of any earlier draft. */
  keep: (file: string, value: T) => void;
  /** `file` was listed anew, or removed, by another action: its draft goes. */
  listed: (file: string) => void;
  /** Whatever file it is for, the draft goes (another action made it moot). */
  drop: () => void;
  /** The draft stays only while `holds` says its file's new listing still bears it out:
   * a listing read again after an outside change (issue 266). */
  relisted: (holds: (file: string, value: T) => boolean) => void;
}

export function useFileDraft<T>(): FileDrafts<T> {
  const [draft, setDraft] = useState<FileDraft<T> | null>(null);
  const keep = useCallback((file: string, value: T) => setDraft({ file, value }), []);
  const listed = useCallback(
    (file: string) => setDraft((before) => (before?.file === file ? null : before)),
    [],
  );
  const drop = useCallback(() => setDraft(null), []);
  const relisted = useCallback(
    (holds: (file: string, value: T) => boolean) =>
      setDraft((before) => (before === null || holds(before.file, before.value) ? before : null)),
    [],
  );
  return { draft, keep, listed, drop, relisted };
}
