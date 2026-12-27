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

/** The box round the middle of a line: that much of it is kept in clear view. */
const LINE_PX = 24;

type Item = Rect & { id: string };

export type Glide = ReturnType<typeof useGlide>;

/** The middle of the line `id`, in the model's pixels, as it is drawn; `null` when it is not. */
function lineBox(canvas: HTMLElement, id: string): Item | null {
  const line = canvas.querySelector<SVGPathElement>(
    `.react-flow__edge[data-id="${CSS.escape(id)}"] .react-flow__edge-path`,
  );
  if (line === null) return null;
  const { x, y } = line.getPointAtLength(line.getTotalLength() / 2);
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
  return { id, x: x - LINE_PX / 2, y: y - LINE_PX / 2, width: LINE_PX, height: LINE_PX };
}

export function useGlide() {
  const flow = useReactFlow();
  const { viewportStore: store, optionsStore: options } = useReactFlowStoreApi();
  const goal = useRef<Viewport | null>(null);
  // The view the last fit gave, whether it was asked to show the whole model, and whether it was
  // made beside the side panel, which was open from the start and is open still.
  const fitted = useRef<{ view: Viewport; isWhole: boolean; isBeside: boolean } | null>(null);
  // Where the view was before it was moved for the side panel, and where it was moved to.
  const aside = useRef<{ from: Viewport; to: Viewport } | null>(null);
  // The item the side panel shows.
  const held = useRef<string | null>(null);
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
    const blocks = (): Item[] =>
      flow.getNodes().flatMap((node) => {
        const { id, measured } = node;
        if (measured?.width === undefined || measured.height === undefined) return [];
        return [{ id, ...placeOf(node), width: measured.width, height: measured.height }];
      });
    const isSame = (a: Viewport | undefined, b: Viewport | undefined) =>
      a !== undefined &&
      b !== undefined &&
      Math.abs(a.x - b.x) < 1 &&
      Math.abs(a.y - b.y) < 1 &&
      Math.abs(a.zoom - b.zoom) < 0.001;
    const isAt = (was: Viewport | undefined) => isSame(was, view());
    /**
     * Whether the view is still the one the last fit gave, or that one moved by the canvas itself
     * to keep an item in sight.
     */
    const isFitted = () => {
      const fit = fitted.current?.view;
      return isAt(fit) || (isSame(aside.current?.from, fit) && isAt(aside.current?.to));
    };
    const itemBox = (canvas: HTMLElement, id: string): Item | null =>
      blocks().find((each) => each.id === id) ?? lineBox(canvas, id);
    /** The item no pane may hide: the one with the keyboard, else the one the panel shows. */
    const inHand = (canvas: HTMLElement): Item | null => {
      const focused = canvas
        .querySelector(":is(.react-flow__node, .react-flow__edge):focus-visible")
        ?.getAttribute("data-id");
      const id = focused ?? (isPanelOpen(canvas) ? held.current : null);
      return id === null ? null : itemBox(canvas, id);
    };
    /** `from`, moved by just enough to have `item` clear of what lies over the drawing. */
    const clearOf = (canvas: HTMLElement, item: Item | null, from: Viewport): Viewport => {
      if (item === null) return from;
      const by = toClear(item, from, roomOf(canvas));
      if (Math.abs(by.x) < 1 && Math.abs(by.y) < 1) return from;
      return { ...from, x: from.x + by.x, y: from.y + by.y };
    };
    /** Goes to `from`, or to where it shows the item in hand, and keeps `from` to go back to. */
    const goBeside = (canvas: HTMLElement, from: Viewport, ms?: number) => {
      const next = clearOf(canvas, inHand(canvas), from);
      aside.current = next === from ? null : { from, to: next };
      return to(next, ms);
    };
    const isBeside = (canvas: HTMLElement) =>
      isPanelOpen(canvas) && (fitted.current?.isBeside ?? true);
    /**
     * The model in `canvas`, clear of what lies over it (`fit.ts`): as much as can be read, or
     * the whole when the user asks for it.
     */
    const fitAll = async (canvas: HTMLElement | null) => {
      const drawn = blocks();
      if (canvas === null || drawn.length === 0) return;
      const next = fitView(drawn, roomOf(canvas), true);
      fitted.current = { view: next, isWhole: true, isBeside: isBeside(canvas) };
      aside.current = null;
      await to(next);
    };
    /**
     * The view of a fit the canvas makes by itself: as far as it can be read, unless the whole was
     * asked for last. It is clear of the side panel where that takes no smaller zoom, and at any
     * zoom where the panel was open from the start, as in a lesson: that one never comes over it.
     */
    const ownFit = (canvas: HTMLElement, list = 0): Viewport => {
      const isWhole = fitted.current?.isWhole ?? false;
      const room = roomOf(canvas, list);
      const beside = fitView(blocks(), room, isWhole);
      const under = fitView(blocks(), { ...room, right: 0 }, isWhole);
      return beside.zoom < under.zoom && !isBeside(canvas) ? under : beside;
    };
    /** Goes to that view, or to where it shows the item in hand. */
    const fitItself = async (
      canvas: HTMLElement | null,
      { list = 0, ms }: { list?: number; ms?: number | undefined } = {},
    ) => {
      if (canvas === null || blocks().length === 0) return;
      const next = ownFit(canvas, list);
      const isWhole = fitted.current?.isWhole ?? false;
      fitted.current = { view: next, isWhole, isBeside: isBeside(canvas) };
      await goBeside(canvas, next, ms);
    };
    /** Fits again as the last fit did, unless the user has moved the view since. */
    const fitAgain = (canvas: HTMLElement | null, ms?: number) =>
      isFitted() ? fitItself(canvas, { ms }) : Promise.resolve();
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
      const level = Math.min(Math.max(zoom, leastZoom(textScale())), MAX_ZOOM);
      const about = (middle: number, at: number) => middle - ((middle - at) * level) / from.zoom;
      void to({ x: about(middle.x, from.x), y: about(middle.y, from.y), zoom: level });
    };
    /** The item just selected, in the middle of the canvas between its panes, at the zoom there is. */
    const centre = (canvas: HTMLElement | null, id: string) => {
      const item = blocks().find((each) => each.id === id);
      if (item === undefined || canvas === null) return;
      const { x, y } = middleOf(canvas, true);
      const { zoom } = view();
      void to({
        x: x - (item.x + item.width / 2) * zoom,
        y: y - (item.y + item.height / 2) * zoom,
        zoom,
      });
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
      centre,
      fit: fitAll,
      open: fitItself,
      fitAgain,
      /** Whether block `id` is wholly in the canvas, under nothing that lies over it. */
      shows(canvas: HTMLElement | null, id: string) {
        const block = blocks().find((each) => each.id === id);
        return canvas !== null && block !== undefined && inClear(block, view(), roomOf(canvas));
      },
      /**
       * Fits again when something has come over a block, unless the user has moved the view or the
       * side panel has opened since: it narrows what else lies over the drawing, and never zooms.
       */
      clearOver(canvas: HTMLElement | null) {
        const was = fitted.current;
        if (canvas === null || was === null || !isFitted()) return;
        if (isPanelOpen(canvas) && !was.isBeside) return;
        if (isCovered(blocks(), was.view, roomOf(canvas))) void fitAgain(canvas);
      },
      /** Says which item the side panel shows, `null` for none. */
      hold(id: string | null) {
        held.current = id;
      },
      /** Moves the view by just enough to have the item in hand clear of what lies over it. */
      uncover(canvas: HTMLElement | null) {
        if (canvas === null) return;
        const from = view();
        const next = clearOf(canvas, inHand(canvas), from);
        if (next === from) return;
        const was = isAt(aside.current?.to) ? aside.current : null;
        aside.current = { from: was?.from ?? from, to: next };
        void to(next);
      },
      /**
       * The view as it was before `uncover`, unless the user has moved it since, or where that
       * would hide the item with the keyboard, as near to it as shows the item.
       */
      backFrom(canvas: HTMLElement | null) {
        const was = aside.current;
        if (fitted.current !== null) fitted.current.isBeside = false;
        if (canvas !== null && was !== null && isAt(was.to)) void goBeside(canvas, was.from);
        else aside.current = null;
      },
      /** The view that has block `id` in sight: a fit where that shows it, else its middle. */
      find(canvas: HTMLElement | null, id: string) {
        const block = blocks().find((each) => each.id === id);
        if (canvas === null || block === undefined) return;
        const room = { ...roomOf(canvas), right: 0 };
        if (isFitted() && inClear(block, ownFit(canvas), room)) void fitItself(canvas);
        else centre(canvas, id);
      },
      /** How many items are not wholly in the canvas. */
      outside: (at: Viewport) => outside(blocks(), at, store.getState()),
    };
  }, [flow, store, options]);
}
