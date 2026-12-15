/**
 * Fitting the view to the whole model once, when it is first drawn (issue 531).
 */
import { useEffect, useRef } from "react";

/**
 * Calls `fit` once, in the frame after `ready` first holds. A change that comes before that
 * frame (`change`, such as the drawn blocks) cancels the frame, and the next render asks
 * again, so the fit is not lost: it counts as done only when it runs. `done` says it is not
 * wanted at all, as for a model with no blocks when the Canvas opens.
 */
export function useFitOnce(done: boolean, ready: boolean, change: unknown, fit: () => void): void {
  const fitted = useRef(done);
  const latest = useRef(fit);
  latest.current = fit;
  useEffect(() => {
    void change;
    if (fitted.current || !ready) return;
    const frame = requestAnimationFrame(() => {
      fitted.current = true;
      latest.current();
    });
    return () => cancelAnimationFrame(frame);
  }, [ready, change]);
}
