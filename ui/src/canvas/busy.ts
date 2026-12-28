/**
 * Whether the canvas is waiting for a write's answer (`CanvasSession` `busy`), and the
 * revision of the model shown. While it is busy, every control that changes the model is
 * unavailable but keeps the focus (`aria-disabled` rather than `disabled`), and the session
 * takes no change. A text box's draft never outlives a change of the model shown: when the
 * revision changes it shows the saved value again (review of PR #45), except in a field whose
 * change waits its turn (`waiting.ts`; issue 795).
 */
import { createContext, useCallback, useContext, useState } from "react";
import { NO_ROWS, type RowKeys } from "./rows";
import type { FieldName } from "./waiting";

export const BusyContext = createContext(false);
export const RevisionContext = createContext(0);

/** For the fields whose change waits its turn: how many times another client's change was
 * shown, and what tells that a value typed was not saved. */
export interface Keeping {
  outside: number;
  /** The same count now, which a field no longer drawn has not been shown. */
  now(): number;
  /** Tells a value typed for the model before another client's change. */
  lose(field: FieldName, typed: string): void;
  /** Tells that the model holds what was typed again in a field: a notice of it is answered. */
  settle(field: FieldName, typed: string): void;
}
export const KeepingContext = createContext<Keeping>({
  outside: 0,
  now: () => 0,
  lose: () => undefined,
  settle: () => undefined,
});

/** The key of each row shown (`rows.ts`), for the lists inside a block or an experiment. */
export const RowKeysContext = createContext<RowKeys>(NO_ROWS);

export function useBusy(): boolean {
  return useContext(BusyContext);
}

export function useRevision(): number {
  return useContext(RevisionContext);
}

/** `disabled` while read-only; `aria-disabled` while busy, so the focus stays. */
export function lock(
  readOnly: boolean,
  busy: boolean,
): {
  disabled: boolean;
  "aria-disabled"?: true;
} {
  return busy ? { disabled: readOnly, "aria-disabled": true } : { disabled: readOnly };
}

/**
 * A draft that never outlives a change to the model shown: it is `initial` again whenever
 * the revision changes (an answer, a reload, another client's write).
 */
export function useDraft<T>(initial: T): [T, (value: T) => void] {
  const revision = useRevision();
  const [draft, setDraft] = useState({ revision, value: initial });
  const value = draft.revision === revision ? draft.value : initial;
  const set = useCallback((next: T) => setDraft({ revision, value: next }), [revision]);
  return [value, set];
}

/** A choice as picked until its write is answered, then as saved. */
export function usePicked(saved: string): [string, (value: string) => void] {
  const busy = useBusy();
  const [picked, setPicked] = useState<string | null>(null);
  if (picked !== null && !busy) setPicked(null);
  return [picked ?? saved, setPicked];
}
