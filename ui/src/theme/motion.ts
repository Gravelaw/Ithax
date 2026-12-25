/**
 * What the motion tokens need from the page (docs/design/design-system.md "Motion").
 *
 * Only an answer to the pointer moves. While `data-by` on the root is not `pointer`, every
 * duration is 0 (`tokens.ts`): from a key press until the next press of the pointer, before
 * its first use, and when the theme or another preference changes.
 *
 * The tokens are inherited, so a change of `data-by` restyles the whole page. A mouse that
 * moves is about to press: unless a key came since the last press, the change is made then, and
 * the press does not wait for it (issue 890). After a key only a press will do: what the key
 * started may still be on its way.
 */

const MODIFIERS = ["Alt", "Control", "Meta", "Shift"];

/** Past this, an animation that has not ended is not waited for. */
export const SETTLE_LIMIT_MS = 500;

/** When the tokens were last held still, on the clock of an event's time stamp. */
let heldAt = 0;

/** Makes every motion token still until the pointer is used again. */
export function holdStill(root: HTMLElement): void {
  heldAt = performance.now();
  delete root.dataset.by;
}

/** Follows whether the last act was the pointer's. */
export function watchPointer(window: Window): void {
  const root = window.document.documentElement;
  let keyed = false;
  const follow = () => {
    if (root.dataset.by !== "pointer") root.dataset.by = "pointer";
  };
  window.addEventListener(
    "pointerdown",
    () => {
      keyed = false;
      follow();
    },
    { capture: true, passive: true },
  );
  window.addEventListener(
    "pointermove",
    () => {
      // Not while a change of theme could still be made to move.
      if (!keyed && performance.now() - heldAt >= SETTLE_LIMIT_MS) follow();
    },
    { capture: true, passive: true },
  );
  window.addEventListener(
    "keydown",
    (event) => {
      if (MODIFIERS.includes(event.key)) return;
      keyed = true;
      holdStill(root);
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
