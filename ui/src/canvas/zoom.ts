/** The zoom's limits (docs/design/canvas-interactions.md "Zoom and pan"). */
const MIN_ZOOM = 0.2;
/** The least zoom at a text size (`textScale`): the drawing grows with its text, so it is let
 * shrink as much further for as much of it to fit. */
export const leastZoom = (scale: number): number => MIN_ZOOM / scale;
export const MAX_ZOOM = 2;
