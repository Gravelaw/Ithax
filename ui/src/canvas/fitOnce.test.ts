/**
 * The Canvas fits the whole model once (issue 531): a frame cancelled by a change before it
 * runs is asked again. Before the fix, the fit counted as done when it was asked for, so a
 * change within that frame (the blocks measured again, a selection) left the view on React
 * Flow's first fit of one block, and a block outside it was never drawn.
 */
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useFitOnce } from "./fitOnce";

/** Animation frames held until `flush`, so the order of change and frame is the test's. */
let frames: Map<number, FrameRequestCallback>;
let next = 0;

beforeEach(() => {
  frames = new Map();
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback) => {
    next += 1;
    frames.set(next, callback);
    return next;
  });
  vi.spyOn(window, "cancelAnimationFrame").mockImplementation((id) => {
    frames.delete(id);
  });
});

afterEach(() => {
  vi.restoreAllMocks();
});

function flush(): void {
  const due = [...frames.values()];
  frames.clear();
  for (const callback of due) callback(0);
}

describe("fitting the view once", () => {
  it("fits in the frame after the blocks are ready", () => {
    const fit = vi.fn(() => Promise.resolve(true));
    const { rerender } = renderHook(({ ready, change }) => useFitOnce(false, ready, change, fit), {
      initialProps: { ready: false, change: 1 },
    });
    flush();
    expect(fit).not.toHaveBeenCalled();
    rerender({ ready: true, change: 2 });
    flush();
    expect(fit).toHaveBeenCalledTimes(1);
    rerender({ ready: true, change: 3 });
    flush();
    expect(fit).toHaveBeenCalledTimes(1);
  });

  it("asks again when a change cancels the frame before it runs", () => {
    const fit = vi.fn(() => Promise.resolve(true));
    const { rerender } = renderHook(({ ready, change }) => useFitOnce(false, ready, change, fit), {
      initialProps: { ready: true, change: 1 },
    });
    // The blocks change before the frame: the frame is cancelled.
    rerender({ ready: true, change: 2 });
    rerender({ ready: true, change: 3 });
    flush();
    expect(fit).toHaveBeenCalledTimes(1);
  });

  it("says the view is settled once the fit is applied, not when it is asked for (#649)", async () => {
    let apply = (_: boolean) => {};
    const fit = vi.fn(() => new Promise<boolean>((resolve) => (apply = resolve)));
    const { result } = renderHook(() => useFitOnce(false, true, 1, fit));
    expect(result.current).toBe(false);
    // In `act`, so that a state set too early is rendered before it is read.
    act(() => flush());
    expect(fit).toHaveBeenCalledTimes(1);
    expect(result.current).toBe(false);
    await act(async () => apply(true));
    expect(result.current).toBe(true);
  });

  it("does not fit when it is not wanted", () => {
    const fit = vi.fn(() => Promise.resolve(true));
    const { result, rerender } = renderHook(
      ({ ready, change }) => useFitOnce(true, ready, change, fit),
      {
        initialProps: { ready: true, change: 1 },
      },
    );
    rerender({ ready: true, change: 2 });
    flush();
    expect(fit).not.toHaveBeenCalled();
    expect(result.current).toBe(true);
  });
});
