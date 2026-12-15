/**
 * State the Data screen keeps for one file between two of its actions: an offer to read a
 * refused file again with the choice that was sent, the unit change Undo would send back, or
 * (`useFileDraftMap`, one per file) what this window's own import of the file gave.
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

/**
 * State the Data screen keeps for each of several files, with the same lifetime as one
 * `useFileDraft`: what this window's own import of a file gave (the file picked, its first
 * rows, a workbook's worksheets) stays only while the listing still shows that import
 * (the third finding of this class, review of pull request 534).
 */
export interface FileDraftMap<T> {
  /** The value kept for `file`, if any. */
  get: (file: string) => T | undefined;
  /** Keeps `value` for `file`, in place of any earlier one for it. */
  keep: (file: string, value: T) => void;
  /** `file` was listed anew, or removed, by another action: its value goes. */
  listed: (file: string) => void;
  /** Each value stays only while `holds` says its file's new listing still bears it out. */
  relisted: (holds: (file: string, value: T) => boolean) => void;
}

export function useFileDraftMap<T>(): FileDraftMap<T> {
  const [drafts, setDrafts] = useState<ReadonlyMap<string, T>>(() => new Map());
  const get = useCallback((file: string) => drafts.get(file), [drafts]);
  const keep = useCallback(
    (file: string, value: T) => setDrafts((before) => new Map(before).set(file, value)),
    [],
  );
  const listed = useCallback(
    (file: string) =>
      setDrafts((before) => {
        if (!before.has(file)) return before;
        const after = new Map(before);
        after.delete(file);
        return after;
      }),
    [],
  );
  const relisted = useCallback(
    (holds: (file: string, value: T) => boolean) =>
      setDrafts((before) => {
        const kept = [...before].filter(([file, value]) => holds(file, value));
        return kept.length === before.size ? before : new Map(kept);
      }),
    [],
  );
  return { get, keep, listed, relisted };
}
