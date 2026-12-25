/**
 * How large the drawing is for the text-size setting. The places a model holds are for 100% text
 * and an item's size is in rem, so a drawing grows as a whole with its text: a place is drawn at
 * its number times this, and a point of the drawing is a place once divided by it.
 */
import { useEffect, useState } from "react";
import type { Point } from "../model";

/** The root's text size as a part of 100%, which is 16 px. */
export function textScale(): number {
  return Number.parseFloat(getComputedStyle(document.documentElement).fontSize) / 16 || 1;
}

/** Follows the root's text size (`applyPreferences` sets its style). */
export function useTextScale(): number {
  const [scale, setScale] = useState(textScale);
  useEffect(() => {
    const update = () => setScale(textScale());
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["style"] });
    update();
    return () => observer.disconnect();
  }, []);
  return scale;
}

/** Where a place is drawn. */
export const drawnAt = ({ x, y }: Point, scale: number): Point => ({ x: x * scale, y: y * scale });

/** The place that is drawn at a point. */
export const placeOf = ({ x, y }: Point, scale: number): Point => ({ x: x / scale, y: y / scale });
