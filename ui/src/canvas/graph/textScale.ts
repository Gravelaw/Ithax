/**
 * How large the drawing is for the text-size setting. The places a model holds are for 100% text
 * and an item's size is in rem, so a drawing grows as a whole with its text: a place is drawn at
 * its number times the stretch, which is the text size times the notation's spread, and a point of
 * the drawing is a place once divided by it.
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

/**
 * How far places lie apart in the drawing: a notation whose items are larger than the places of
 * its models were made for spreads them (`GraphNotation.spread`), times the text size.
 */
export type Stretch = Point;

/** The stretch of a notation at a text size. */
export const stretchOf = (scale: number, spread: Point = { x: 1, y: 1 }): Stretch => ({
  x: scale * spread.x,
  y: scale * spread.y,
});

/** Where a place is drawn. */
export const drawnAt = ({ x, y }: Point, by: Stretch): Point => ({ x: x * by.x, y: y * by.y });

/** The place that is drawn at a point. */
export const placeOf = ({ x, y }: Point, by: Stretch): Point => ({ x: x / by.x, y: y / by.y });
