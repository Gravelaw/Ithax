/**
 * What the motion tokens need from the page (docs/design/design-system.md "Motion").
 *
 * Only an answer to the pointer moves. While `data-by` on the root is not `pointer`, every
 * duration is 0 (`tokens.ts`): from a key press until the next press of the pointer, before
 * the first one, and when the theme or another preference changes.
 */

const MODIFIERS = ["Alt", "Control", "Meta", "Shift"];

/** Makes every motion token still until the pointer is pressed again. */
export function holdStill(root: HTMLElement): void {
  delete root.dataset.by;
}

/** Follows whether the last act was the pointer's. */
export function watchPointer(window: Window): void {
  const root = window.document.documentElement;
  window.addEventListener(
    "pointerdown",
    () => {
      root.dataset.by = "pointer";
    },
    { capture: true, passive: true },
  );
  window.addEventListener(
    "keydown",
    (event) => {
      if (!MODIFIERS.includes(event.key)) holdStill(root);
    },
    { capture: true },
  );
  window
    .matchMedia("(prefers-color-scheme: dark)")
    .addEventListener("change", () => holdStill(root));
}

/** A duration token as it is now, in milliseconds, for motion that a library draws. */
export function duration(name: "press" | "fast" | "base" | "slow"): number {
  const style = getComputedStyle(document.documentElement);
  return Number.parseFloat(style.getPropertyValue(`--duration-${name}`)) || 0;
}

/** Past this, an animation that has not ended is not waited for. */
export const SETTLE_LIMIT_MS = 500;

/**
 * Calls `done` when everything moving in `element` has ended, or at the limit; at once when
 * nothing moves. Not `transitionend`, which a transition of 0 ms never fires. The answer
 * calls it off.
 */
export function whenSettled(element: Element | null, done: () => void): () => void {
  // jsdom has no `getAnimations`: nothing moves there.
  const moving = element?.getAnimations?.({ subtree: true }) ?? [];
  if (moving.length === 0) {
    done();
    return () => {};
  }
  let waiting = true;
  const finish = () => {
    if (!waiting) return;
    waiting = false;
    clearTimeout(limit);
    done();
  };
  const limit = setTimeout(finish, SETTLE_LIMIT_MS);
  void Promise.allSettled(moving.map((animation) => animation.finished)).then(finish);
  return () => {
    waiting = false;
    clearTimeout(limit);
  };
}
