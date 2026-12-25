import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { duration, holdStill, SETTLE_LIMIT_MS, watchPointer, whenSettled } from "./motion";

const root = document.documentElement;

describe("watchPointer", () => {
  it("lets things move after the pointer, and not after a key or a change of theme", () => {
    const media = new EventTarget();
    vi.stubGlobal("matchMedia", () => media);
    watchPointer(window);
    vi.unstubAllGlobals();
    expect(root.dataset.by).toBeUndefined();
    const press = () => document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    const key = (name: string) =>
      document.body.dispatchEvent(new KeyboardEvent("keydown", { key: name, bubbles: true }));
    press();
    expect(root.dataset.by).toBe("pointer");
    key("Control");
    expect(root.dataset.by).toBe("pointer");
    key("z");
    expect(root.dataset.by).toBeUndefined();
    press();
    media.dispatchEvent(new Event("change"));
    expect(root.dataset.by).toBeUndefined();
    press();
    holdStill(root);
    expect(root.dataset.by).toBeUndefined();
  });
});

describe("a pointer that moves", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  it("lets things move before its press, but not just after a change of theme, nor after a key", () => {
    vi.stubGlobal("matchMedia", () => new EventTarget());
    watchPointer(window);
    vi.unstubAllGlobals();
    const move = () => document.body.dispatchEvent(new Event("pointermove", { bubbles: true }));
    holdStill(root);
    move();
    expect(root.dataset.by).toBeUndefined();
    vi.advanceTimersByTime(SETTLE_LIMIT_MS);
    move();
    expect(root.dataset.by).toBe("pointer");
    document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "z", bubbles: true }));
    vi.advanceTimersByTime(SETTLE_LIMIT_MS * 10);
    move();
    expect(root.dataset.by).toBeUndefined();
    document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    expect(root.dataset.by).toBe("pointer");
  });
});

describe("duration", () => {
  it("reads the token as it is now, and 0 without one", () => {
    expect(duration("base")).toBe(0);
    root.style.setProperty("--duration-base", "200ms");
    expect(duration("base")).toBe(200);
    root.style.removeProperty("--duration-base");
  });
});

describe("whenSettled", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  function moving(finished: Promise<unknown>): Element {
    const element = document.createElement("div");
    element.getAnimations = () => [{ finished } as unknown as Animation];
    return element;
  }

  it("answers at once when nothing moves", () => {
    const done = vi.fn();
    whenSettled(document.createElement("div"), done);
    whenSettled(null, done);
    expect(done).toHaveBeenCalledTimes(2);
  });

  it("waits for the end, a cancelled animation's too, and answers once", async () => {
    const done = vi.fn();
    whenSettled(moving(Promise.reject(new Error("cancelled"))), done);
    expect(done).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(SETTLE_LIMIT_MS * 2);
    expect(done).toHaveBeenCalledOnce();
  });

  it("does not wait past the limit, nor answer when called off", async () => {
    const done = vi.fn();
    const off = vi.fn();
    whenSettled(moving(new Promise(() => {})), done);
    whenSettled(moving(new Promise(() => {})), off)();
    await vi.advanceTimersByTimeAsync(SETTLE_LIMIT_MS - 1);
    expect(done).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(done).toHaveBeenCalledOnce();
    expect(off).not.toHaveBeenCalled();
  });
});
