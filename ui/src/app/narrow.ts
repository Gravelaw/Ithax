/**
 * Whether the window is narrow (#93; docs/design/design-system.md "Spacing and layout",
 * accessibility.md WCAG 1.4.10): below 1,024 px at 100% text, the side panel becomes an
 * overlay. The width is counted in the root's rem, so the text-size setting narrows the
 * window as a smaller one would: 1,280 px at 200% text is 40 rem, as 640 px is at 100%.
 * A media query cannot say this, since its rem is the browser's, not the root's.
 * A screen that only stacks its columns uses the frame's container query instead (`window` in
 * `theme/global.css`), whose rem is the root's too (issue 710).
 */
import { useEffect, useState } from "react";

/** The designed minimum, 1,024 px at 16 px to the rem. */
export const NARROW_REM = 64;

/** Below this the drawing has less room than the panels round it: 768 px at 100% text. */
export const CRAMPED_REM = 48;

export function isNarrow(width: number, remPx: number, least = NARROW_REM): boolean {
  return remPx > 0 && width / remPx < least;
}

function measure(least: number): boolean {
  const rem = Number.parseFloat(getComputedStyle(document.documentElement).fontSize);
  return isNarrow(window.innerWidth, Number.isFinite(rem) ? rem : 16, least);
}

/** Follows the window's width and the root's text size (`applyPreferences` sets its style). */
export function useNarrow(least = NARROW_REM): boolean {
  const [narrow, setNarrow] = useState(() => measure(least));
  useEffect(() => {
    const update = () => setNarrow(measure(least));
    window.addEventListener("resize", update);
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["style"] });
    update();
    return () => {
      window.removeEventListener("resize", update);
      observer.disconnect();
    };
  }, [least]);
  return narrow;
}
