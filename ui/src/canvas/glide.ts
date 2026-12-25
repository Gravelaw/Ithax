/**
 * Moving the canvas's view (docs/design/design-system.md "Motion"). While the view glides,
 * React Flow answers with the view it has reached, so a second click would zoom from there
 * and end short of two steps. Every move here starts from the view being glided to.
 */
import {
  getViewportForBounds,
  useReactFlow,
  useReactFlowStoreApi,
  type Viewport,
} from "@xyflow/react";
import { useMemo, useRef } from "react";
import { duration } from "../theme/motion";

export const MIN_ZOOM = 0.2;
export const MAX_ZOOM = 2;
/** What "Zoom in" and "Zoom out" multiply and divide by. */
const STEP = 1.2;

export type Glide = ReturnType<typeof useGlide>;

export function useGlide() {
  const flow = useReactFlow();
  const { viewportStore: store } = useReactFlowStoreApi();
  const goal = useRef<Viewport | null>(null);
  return useMemo(() => {
    const view = () => goal.current ?? flow.getViewport();
    const to = (next: Viewport) => {
      goal.current = next;
      // Answered at the glide's end, and when a wheel, a drag or another move breaks it off.
      void flow.setViewport(next, { duration: duration("base") }).then(() => {
        if (goal.current === next) goal.current = null;
      });
    };
    /** To `zoom`, about the middle of the canvas. */
    const zoomTo = (zoom: number) => {
      const { width, height } = store.getState();
      const from = view();
      const held = Math.min(Math.max(zoom, MIN_ZOOM), MAX_ZOOM);
      const about = (middle: number, at: number) => middle - ((middle - at) * held) / from.zoom;
      to({ x: about(width / 2, from.x), y: about(height / 2, from.y), zoom: held });
    };
    return {
      zoomTo,
      zoomIn: () => zoomTo(view().zoom * STEP),
      zoomOut: () => zoomTo(view().zoom / STEP),
      /** By so many pixels of the screen. */
      pan(dx: number, dy: number) {
        const from = view();
        to({ ...from, x: from.x + dx, y: from.y + dy });
      },
      /** The point of the model in the middle, at the zoom there is. */
      centre(x: number, y: number) {
        const { width, height } = store.getState();
        const { zoom } = view();
        to({ x: width / 2 - x * zoom, y: height / 2 - y * zoom, zoom });
      },
      /** The whole model in the canvas, with `padding` around it. */
      fit(padding: `${number}%`) {
        const nodes = flow.getNodes().filter((node) => node.measured !== undefined);
        if (nodes.length === 0) return;
        const { width, height } = store.getState();
        const bounds = flow.getNodesBounds(nodes);
        to(getViewportForBounds(bounds, width, height, MIN_ZOOM, MAX_ZOOM, padding));
      },
    };
  }, [flow, store]);
}
