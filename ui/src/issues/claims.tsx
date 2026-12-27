/**
 * Which issues a panel's fields show, so that its list says only the others: an issue is shown
 * once beside its field and once under Problems (spec 3 "Shown once"; issue 596). A field says it
 * by showing the issue, so a field added later is not forgotten in a list of paths.
 */
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useLayoutEffect,
  useState,
} from "react";
import type { Issue } from "../api/types";

const keyOf = ({ code, path, message }: Issue) => `${code} ${path} ${message}`;

type Claim = (keys: readonly string[]) => () => void;
const Claims = createContext<Claim | null>(null);

/** The issues of `all` that no field below `Claiming` shows, and what to put the fields in. */
export function useUnclaimed(all: readonly Issue[]): {
  rest: Issue[];
  claiming: (fields: ReactNode) => ReactNode;
} {
  const [shown, setShown] = useState<readonly string[]>([]);
  const claim = useCallback<Claim>((keys) => {
    setShown((now) => [...now, ...keys]);
    return () =>
      setShown((now) => {
        const left = [...now];
        for (const key of keys) left.splice(left.indexOf(key), 1);
        return left;
      });
  }, []);
  return {
    rest: all.filter((issue) => !shown.includes(keyOf(issue))),
    claiming: (fields) => <Claims.Provider value={claim}>{fields}</Claims.Provider>,
  };
}

/** Says that these issues are shown here, for as long as they are. */
export function useClaim(issues: readonly Issue[]): void {
  const claim = useContext(Claims);
  const keys = JSON.stringify(issues.map(keyOf));
  // Before the page is drawn, so that no issue is seen twice for a moment.
  useLayoutEffect(
    () => (keys === "[]" ? undefined : claim?.(JSON.parse(keys) as string[])),
    [claim, keys],
  );
}
