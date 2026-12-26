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
import { fitView, inClear, isCovered, isPanelOpen, outside, roomOf, toClear } from "./fit";
import { textScale } from "./graph/textScale";
import { leastZoom, MAX_ZOOM } from "./zoom";

/** What "Zoom in" and "Zoom out" multiply and divide by. */
const STEP = 1.2;

export type Glide = ReturnType<typeof useGlide>;

export function useGlide() {
  const flow = useReactFlow();
  const { viewportStore: store, optionsStore: options } = useReactFlowStoreApi();
  const goal = useRef<Viewport | null>(null);
  // The view the last fit gave, and whether it was asked to show the whole model.
  const fitted = useRef<{ view: Viewport; isWhole: boolean } | null>(null);
  // Where the view was before it was moved for the side panel, and where it was moved to.
  const aside = useRef<{ from: Viewport; to: Viewport } | null>(null);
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
    const isAt = (was: Viewport | undefined) => {
      const now = view();
      return (
        was !== undefined &&
        Math.abs(was.x - now.x) < 1 &&
        Math.abs(was.y - now.y) < 1 &&
        Math.abs(was.zoom - now.zoom) < 0.001
      );
    };
    const isFitted = () => isAt(fitted.current?.view);
    /**
     * The model in `canvas`, clear of what lies over it (`fit.ts`): as much as can be read, or
     * the whole when the user asks for it.
     */
    const fitAll = async (
      canvas: HTMLElement | null,
      how: { list?: number; ms?: number; isWhole?: boolean } = {},
    ) => {
      const drawn = blocks();
      if (canvas === null || drawn.length === 0) return;
      const isWhole = how.isWhole ?? false;
      const next = fitView(drawn, roomOf(canvas, how.list), isWhole);
      fitted.current = { view: next, isWhole };
      aside.current = null;
      await to(next, how.ms);
    };
    /** Fits again as the last fit did, unless the user has moved the view since. */
    const fitAgain = (canvas: HTMLElement | null, ms?: number) => {
      if (!isFitted()) return Promise.resolve();
      const isWhole = fitted.current?.isWhole ?? false;
      return fitAll(canvas, { isWhole, ...(ms === undefined ? {} : { ms }) });
    };
    /** The middle of `canvas` between its panes; `isSelecting` counts the side panel as open. */
    const middleOf = (canvas: HTMLElement, isSelecting = false) => {
      const { width, height, left, right } = roomOf(canvas, 0, isSelecting);
      return { x: (left + width - right) / 2, y: height / 2 };
    };
    /** To `zoom`, about the middle of the canvas. */
    const zoomTo = (zoom: number) => {
      const canvas = options.getState().domNode?.parentElement;
      if (!canvas) return;
      const middle = middleOf(canvas);
      const from = view();
      const held = Math.min(Math.max(zoom, leastZoom(textScale())), MAX_ZOOM);
      const about = (middle: number, at: number) => middle - ((middle - at) * held) / from.zoom;
      void to({ x: about(middle.x, from.x), y: about(middle.y, from.y), zoom: held });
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
      /** The item just selected, in the middle of the canvas between its panes, at the zoom there is. */
      centre(canvas: HTMLElement | null, id: string) {
        const item = blocks().find((each) => each.id === id);
        if (item === undefined || canvas === null) return;
        const { x, y } = middleOf(canvas, true);
        const { zoom } = view();
        void to({
          x: x - (item.x + item.width / 2) * zoom,
          y: y - (item.y + item.height / 2) * zoom,
          zoom,
        });
      },
      fit: fitAll,
      isFitted,
      fitAgain,
      /** Whether block `id` is wholly in the canvas, under nothing that lies over it. */
      shows(canvas: HTMLElement | null, id: string) {
        const block = blocks().find((each) => each.id === id);
        return canvas !== null && block !== undefined && inClear(block, view(), roomOf(canvas));
      },
      /**
       * Fits again when something has come over a block, unless the user has moved the view or the
       * side panel is open: it narrows what else lies over the drawing, and never zooms.
       */
      clearOver(canvas: HTMLElement | null) {
        if (canvas === null || isPanelOpen(canvas) || !isFitted()) return;
        if (isCovered(blocks(), view(), roomOf(canvas))) void fitAgain(canvas);
      },
      /** Moves the view by just enough to have block `id` clear of what lies over the drawing. */
      uncover(canvas: HTMLElement | null, id: string) {
        const block = blocks().find((each) => each.id === id);
        if (canvas === null || block === undefined) return;
        const from = view();
        const by = toClear(block, from, roomOf(canvas));
        if (Math.abs(by.x) < 1 && Math.abs(by.y) < 1) return;
        const next = { ...from, x: from.x + by.x, y: from.y + by.y };
        const was = isAt(aside.current?.to) ? aside.current : null;
        aside.current = { from: was?.from ?? from, to: next };
        void to(next);
      },
      /** The view as it was before `uncover`, unless the user has moved it since. */
      backFrom() {
        const was = aside.current;
        aside.current = null;
        if (was !== null && isAt(was.to)) void to(was.from);
      },
      /** How many items are not wholly in the canvas. */
      outside: (at: Viewport) => outside(blocks(), at, store.getState()),
    };
  }, [flow, store, options]);
}
