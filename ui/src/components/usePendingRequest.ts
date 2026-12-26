/**
 * One request at a time from a form, such as a dialog's Create or Open (review of PR #44).
 *
 * `run(request, done)` starts `request` unless one is already pending; a second press is
 * ignored even before React re-renders, since the guard is a ref (each `POST /v1/projects`
 * makes a new project). `busy` is true while it is pending, for disabling the submit and
 * the dismiss controls. `done` receives the result only while the component is still
 * mounted, so a dialog that is gone never navigates or sets state.
 */
import { useRequestOrder } from "./useRequestOrder";

export interface PendingRequest {
  busy: boolean;
  run<T>(request: () => Promise<T>, done: (result: T) => void): Promise<void>;
}

/** The actions of a `useRequestOrder`, for a form that reads nothing (issue 589). */
export function usePendingRequest(): PendingRequest {
  const { busy, act } = useRequestOrder();
  return { busy, run: act };
}
