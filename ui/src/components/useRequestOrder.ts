/**
 * A screen's `RequestOrder` (issue 589): `act` for what changes something, `read` for what is
 * shown. `done` and `apply` are called only while the screen is there, so one that is gone never
 * sets state; a read is asked for again when the screen comes back (StrictMode sets up twice).
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { RequestOrder } from "./requestOrder";

export interface Requests {
  /** Whether an action awaits its answer: the controls that would send another are inert. */
  busy: boolean;
  /** Sends an action, unless one awaits its answer, even before React has drawn that. */
  act<T>(request: () => Promise<T>, done: (answer: T) => void): Promise<void>;
  /** Asks for what is shown, in place of any read before it. */
  read<T>(request: () => Promise<T>, apply: (answer: T) => void): void;
}

export function useRequestOrder(): Requests {
  const [order] = useState(() => new RequestOrder());
  const [busy, setBusy] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      order.drop();
    };
  }, [order]);

  const act = useCallback(
    async <T>(request: () => Promise<T>, done: (answer: T) => void): Promise<void> => {
      if (!order.begin()) return;
      setBusy(true);
      try {
        const answer = await request();
        if (mounted.current) done(answer);
      } finally {
        if (mounted.current) setBusy(false);
        else order.drop();
        order.end();
      }
    },
    [order],
  );
  const read = useCallback(
    <T>(request: () => Promise<T>, apply: (answer: T) => void) => order.read(request, apply),
    [order],
  );
  return useMemo(() => ({ busy, act, read }), [busy, act, read]);
}
