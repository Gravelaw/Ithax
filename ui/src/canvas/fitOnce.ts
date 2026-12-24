/**
 * Fitting the view to the whole model once, when it is first drawn (issue 531).
 */
import { useEffect, useRef, useState } from "react";

/**
 * Calls `fit` once, in the frame after `ready` first holds. A change that comes before that
 * frame (`change`, such as the drawn blocks) cancels the frame, and the next render asks
 * again, so the fit is not lost: it counts as done only when it runs. `done` says it is not
 * wanted at all, as for a model with no blocks when the Canvas opens.
 *
 * Returns whether the opening view is settled: not wanted, or `fit`'s promise has resolved.
 * React Flow applies a fit a frame or more after it is asked for, and until then a zoom is
 * undone by it and a block placed by the old view can fall outside the new one (issue 649).
 */
export function useFitOnce(
  done: boolean,
  ready: boolean,
  change: unknown,
  fit: () => Promise<unknown>,
): boolean {
  const [settled, setSettled] = useState(done);
  const fitted = useRef(done);
  const latest = useRef(fit);
  latest.current = fit;
  useEffect(() => {
    void change;
    if (fitted.current || !ready) return;
    const frame = requestAnimationFrame(() => {
      fitted.current = true;
      void latest.current().then(() => setSettled(true));
    });
    return () => cancelAnimationFrame(frame);
  }, [ready, change]);
  return settled;
}
