/**
 * Moving the canvas's view (docs/design/design-system.md "Motion"). While the view glides,
 * React Flow answers with the view it has reached, so a second click would zoom from there
 * and end short of two steps. Every move here starts from the view being glided to.
 */
import {
  type Node,
  type Rect,
  useReactFlow,
  useReactFlowStoreApi,
  type Viewport,
} from "@xyflow/react";
import { useMemo, useRef } from "react";
import { duration } from "../theme/motion";
import { fitView, inClear, roomOf, underNotice } from "./fit";
import { textScale } from "./graph/textScale";
import { leastZoom, MAX_ZOOM } from "./zoom";

/** What "Zoom in" and "Zoom out" multiply and divide by. */
const STEP = 1.2;

export type Glide = ReturnType<typeof useGlide>;

export function useGlide() {
  const flow = useReactFlow();
  const { viewportStore: store } = useReactFlowStoreApi();
  const goal = useRef<Viewport | null>(null);
  // The view the last fit gave.
  const fitted = useRef<Viewport | null>(null);
  return useMemo(() => {
    const view = () => goal.current ?? flow.getViewport();
    const to = async (next: Viewport, ms = duration("base")) => {
      goal.current = next;
      // Answered at the glide's end, and when a wheel, a drag or another move breaks it off.
      await flow.setViewport(next, ms > 0 ? { duration: ms } : undefined);
      if (goal.current === next) goal.current = null;
    };
    // An item inside another has its place from the other's corner.
    const placeOf = ({ id, parentId, position }: Node) =>
      parentId === undefined
        ? position
        : (flow.getInternalNode(id)?.internals.positionAbsolute ?? position);
    const blocks = (): (Rect & { id: string })[] =>
      flow.getNodes().flatMap((node) => {
        const { id, measured } = node;
        if (measured?.width === undefined || measured.height === undefined) return [];
        return [{ id, ...placeOf(node), width: measured.width, height: measured.height }];
      });
    /** Whether the view is still the one the last fit gave. */
    const isFitted = () => {
      const was = fitted.current;
      const now = view();
      return (
        was !== null &&
        Math.abs(was.x - now.x) < 1 &&
        Math.abs(was.y - now.y) < 1 &&
        Math.abs(was.zoom - now.zoom) < 0.001
      );
    };
    /** The whole model in `canvas`, clear of what lies over it (`fit.ts`). */
    const fitAll = async (canvas: HTMLElement | null, how: { list?: number; ms?: number } = {}) => {
      const drawn = blocks();
      if (canvas === null || drawn.length === 0) return;
      const next = fitView(drawn, roomOf(canvas, how.list));
      fitted.current = next;
      await to(next, how.ms);
    };
    /** To `zoom`, about the middle of the canvas. */
    const zoomTo = (zoom: number) => {
      const { width, height } = store.getState();
      const from = view();
      const held = Math.min(Math.max(zoom, leastZoom(textScale())), MAX_ZOOM);
      const about = (middle: number, at: number) => middle - ((middle - at) * held) / from.zoom;
      void to({ x: about(width / 2, from.x), y: about(height / 2, from.y), zoom: held });
    };
    return {
      zoomTo,
      zoomIn: () => zoomTo(view().zoom * STEP),
      zoomOut: () => zoomTo(view().zoom / STEP),
      /** By so many pixels of the screen. */
      pan(dx: number, dy: number) {
        const from = view();
        void to({ ...from, x: from.x + dx, y: from.y + dy });
      },
      /** The middle of an item in the middle of the canvas, at the zoom there is. */
      centre(id: string) {
        const item = blocks().find((each) => each.id === id);
        if (item === undefined) return;
        const { x, y } = { x: item.x + item.width / 2, y: item.y + item.height / 2 };
        const { width, height } = store.getState();
        const { zoom } = view();
        void to({ x: width / 2 - x * zoom, y: height / 2 - y * zoom, zoom });
      },
      fit: fitAll,
      isFitted,
      /** Whether block `id` is wholly in the canvas, under nothing that lies over it. */
      shows(canvas: HTMLElement | null, id: string) {
        const block = blocks().find((each) => each.id === id);
        return canvas !== null && block !== undefined && inClear(block, view(), roomOf(canvas));
      },
      /** Fits again when a notice has come over a block, unless the user has moved the view. */
      clearNotices(canvas: HTMLElement | null) {
        if (canvas === null || !isFitted()) return;
        if (underNotice(blocks(), view(), roomOf(canvas).notices)) void fitAll(canvas);
      },
    };
  }, [flow, store]);
}
