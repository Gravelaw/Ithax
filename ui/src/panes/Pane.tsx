/**
 * A pane beside the main view that the user can resize and collapse
 * (docs/design/design-system.md "Panes"; issue 714). It knows nothing of the canvas: any screen
 * puts it at an edge of a flex box, where it takes its size and the main view the rest.
 *
 * Its bar holds the pane's heading, a size menu and the collapse button; its divider lies on
 * the edge that meets the main view, and follows the ARIA window splitter pattern. The size
 * and the collapse are the user's (`setPane`), written when a drag ends, not while it moves.
 * A drag ends when the button is let go, seen or not, or when the divider goes away; it listens
 * only to the pointer that pressed (`pointer.ts`).
 * A drag draws only the pane: what it holds is not drawn again. A collapsed pane keeps its
 * content, so a draft in it is not lost, and leaves its bar with the button that opens it.
 */
import {
  ArrowsHorizontalIcon,
  ArrowsVerticalIcon,
  CaretDownIcon,
  CaretLeftIcon,
  CaretRightIcon,
  CaretUpIcon,
  XIcon,
} from "@phosphor-icons/react";
import {
  type CSSProperties,
  forwardRef,
  type HTMLAttributes,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
  useEffect,
  useId,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { flushSync } from "react-dom";
import type { PaneName, PaneState } from "../api/types";
import { dragMove, startsDrag } from "../components/pointer";
import { useSettings } from "../settings/SettingsContext";
import {
  dragged,
  isCollapsed,
  limitsOf,
  MAX_HEIGHT,
  type Range,
  type SizeName,
  sizeName,
  stored,
  within,
} from "./sizes";
import "./panes.css";

/** Which edge of the main view the pane is at. */
export type Side = "left" | "right" | "bottom";

/** Which way the button's caret points: to where the pane goes, or comes from. */
const CARETS = {
  left: [CaretLeftIcon, CaretRightIcon],
  right: [CaretRightIcon, CaretLeftIcon],
  bottom: [CaretDownIcon, CaretUpIcon],
} as const;

/** The arrow keys that move each side's divider: the one that grows its pane first. */
const ARROWS = {
  left: ["ArrowRight", "ArrowLeft"],
  right: ["ArrowLeft", "ArrowRight"],
  bottom: ["ArrowUp", "ArrowDown"],
} as const;

const remPx = () => Number.parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;

interface PaneProps extends Omit<HTMLAttributes<HTMLElement>, "title"> {
  name: PaneName;
  side: Side;
  /** What the pane is called in its controls' names: "the palette". */
  called: string;
  /** Its heading, in its bar. */
  title: ReactNode;
  collapses?: boolean;
  /** Nothing to show: only the bar is drawn, whatever the user chose. */
  empty?: boolean;
  /** Where the window is narrow, its size is not the user's. */
  over?: boolean;
  /** It is closed, not collapsed: what its X does. */
  onClose?: () => void;
  /** What it shows in place of its content while it is collapsed. */
  strip?: ReactNode;
  /** It is collapsed for now, whatever was stored: what its button does then. */
  onReopen?: (() => void) | undefined;
  /** What its button says to expand and to collapse it, in place of those words. */
  toggles?: readonly [expand: string, collapse: string];
  as?: "aside" | "section" | "div";
}

export const Pane = forwardRef<HTMLElement, PaneProps>(function Pane(
  {
    name,
    side,
    called,
    title,
    collapses = true,
    empty = false,
    over = false,
    onClose,
    strip,
    onReopen,
    toggles = [`Expand ${called}`, `Collapse ${called}`],
    as: Root = "div",
    className = "",
    children,
    ...rest
  },
  ref,
) {
  const { settings, setPane } = useSettings();
  const { standard, ...limits } = limitsOf(name);
  const root = useRef<HTMLElement>(null);
  useImperativeHandle(ref, () => root.current as HTMLElement);
  const drag = useRef<{
    pointer: number;
    from: number;
    size: number;
    now: PaneState | null;
  } | null>(null);
  const [moving, setMoving] = useState<PaneState | null>(null);
  const kept = settings.panes?.[name] ?? {};
  const now = moving ?? kept;
  const collapsed = empty || (collapses && (onReopen !== undefined || isCollapsed(name, now)));
  const size = now.size ?? standard;
  const upright = side !== "bottom";

  const range = (): Range => {
    const half = (root.current?.parentElement?.clientHeight ?? 0) / 2 / remPx();
    const max = limits.max ?? within(half, { min: limits.min, max: MAX_HEIGHT });
    return { min: limits.min, max };
  };
  /** The size drawn, which is less than the size asked for where there is no room. */
  const drawn = (): number | null => {
    const box = root.current?.getBoundingClientRect();
    return ((upright ? box?.width : box?.height) || 0) / remPx() || null;
  };
  /** The size drawn, `by` rem larger, within the limits. */
  const grown = (by: number): PaneState => ({
    size: within((drawn() ?? size) + by, range()),
    collapsed: false,
  });

  // What the divider says to a screen reader, and the size menu shows, follows the room.
  const [seen, setSeen] = useState<{ size: number | null; max: number }>({
    size: null,
    max: limits.max ?? MAX_HEIGHT,
  });
  const look = useRef(() => {});
  look.current = () => {
    const at = drawn();
    const next = { size: at === null ? null : within(at, range()), max: range().max };
    setSeen((last) => (last.size === next.size && last.max === next.max ? last : next));
  };
  useEffect(() => {
    const observer = new ResizeObserver(() => look.current());
    if (root.current !== null) observer.observe(root.current);
    if (root.current?.parentElement) observer.observe(root.current.parentElement);
    return () => observer.disconnect();
  }, []);

  // What a pane opened by hand holds fades in; what comes by itself is there at once.
  const [byHand, setByHand] = useState(false);
  useEffect(() => {
    if (empty) setByHand(false);
  }, [empty]);

  const keep = (next: PaneState) => setPane(name, () => stored(name, next));
  const toggle = () => {
    setByHand(true);
    if (onReopen !== undefined) onReopen();
    else keep({ ...kept, collapsed: !collapsed });
  };

  const at = (event: PointerEvent) => (upright ? event.clientX : event.clientY);
  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (!startsDrag(event, drag.current?.pointer ?? null)) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    // So that Escape reaches the divider while it is dragged, in every engine.
    event.currentTarget.focus({ preventScroll: true });
    drag.current = {
      pointer: event.pointerId,
      from: at(event),
      size: drawn() ?? size,
      now: null,
    };
  };
  /** Draws the pane at the size the drag's pointer asks for. */
  const follow = (event: PointerEvent) => {
    const held = drag.current;
    if (held === null) return;
    const by = (at(event) - held.from) / remPx();
    held.now = dragged(held.size + (side === "left" ? by : -by), range(), collapses, kept);
    setMoving(held.now);
  };
  const onPointerMove = (event: PointerEvent) => {
    if (drag.current === null) return;
    const step = dragMove(event, drag.current.pointer);
    // Over: the button was let go where the divider did not hear of it.
    if (step === "over") endDrag(true);
    else if (step === "held") follow(event);
  };
  const onPointerUp = (event: PointerEvent) => {
    const held = drag.current;
    if (held === null || event.pointerId !== held.pointer) return;
    // It may be let go past the last move, but a press alone asks for no size.
    if (event.button === 0 && (held.now !== null || at(event) !== held.from)) follow(event);
    endDrag(true);
  };
  const endDrag = (take: boolean) => {
    const last = drag.current?.now ?? null;
    drag.current = null;
    if (take && last !== null) {
      // The last move is drawn before it is measured: where there was no more room, the size
      // kept is the one the user saw.
      if (!last.collapsed) flushSync(() => setMoving(last));
      keep(
        last.collapsed
          ? last
          : { size: within(drawn() ?? last.size ?? size, range()), collapsed: false },
      );
    }
    setMoving(null);
  };
  // Its divider goes away with a drag on it, and hears no more of the pointer.
  const undivided = empty || over;
  useEffect(() => {
    if (!undivided) return;
    drag.current = null;
    setMoving(null);
  }, [undivided]);

  const onKeyDown = (event: KeyboardEvent) => {
    const step = event.shiftKey ? 4 : 1;
    const [grow, shrink] = ARROWS[side];
    if (event.key === "Escape" && drag.current !== null) endDrag(false);
    else if (event.key === "Enter" && collapses) toggle();
    else if (event.key === "Home") keep({ size: limits.min, collapsed: false });
    else if (event.key === "End") keep({ size: range().max, collapsed: false });
    else if (event.key === grow) keep(collapsed ? { size, collapsed: false } : grown(step));
    else if (event.key === shrink) {
      if (!collapsed) keep(grown(-step));
    } else return;
    event.preventDefault();
    event.stopPropagation();
  };

  const body = useId();
  const Caret = CARETS[side][collapsed ? 1 : 0];
  const Sizes = upright ? ArrowsHorizontalIcon : ArrowsVerticalIcon;
  const words: Record<SizeName, string> = upright
    ? { min: "Narrow", standard: "Standard", max: "Wide" }
    : { min: "Short", standard: "Standard", max: "Tall" };
  const chosen = sizeName(size, { min: limits.min, max: seen.max }, standard);
  const style = { "--pane-size": `${size}rem`, "--pane-min": `${limits.min}rem` } as CSSProperties;

  return (
    <Root
      {...rest}
      ref={root as never}
      className={`pane pane-${side}${collapsed ? " pane-collapsed" : ""} ${className}`}
      style={style}
    >
      <div className="pane-bar">
        {title}
        {empty ? null : (
          <div className="pane-controls">
            {collapsed || over ? null : (
              <span className="icon-button pane-sizes" title="Size">
                <Sizes aria-hidden="true" size={16} />
                <select
                  aria-label={`Size of ${called}`}
                  value={chosen ?? ""}
                  onChange={(event) => {
                    const to = event.target.value as SizeName;
                    keep({ size: to === "standard" ? standard : range()[to], collapsed: false });
                  }}
                >
                  {chosen === null ? <option value="">Your own size</option> : null}
                  {Object.entries(words).map(([value, word]) => (
                    <option key={value} value={value}>
                      {word}
                    </option>
                  ))}
                </select>
              </span>
            )}
            {collapses ? (
              <button
                type="button"
                className="icon-button"
                aria-expanded={!collapsed}
                aria-controls={body}
                title={toggles[collapsed ? 0 : 1]}
                onClick={toggle}
              >
                <Caret aria-hidden="true" size={16} />
                <span className="visually-hidden">{toggles[collapsed ? 0 : 1]}</span>
              </button>
            ) : null}
            {onClose === undefined ? null : (
              <button
                type="button"
                className="icon-button"
                aria-label={`Close ${called}`}
                title="Close"
                onClick={onClose}
              >
                <XIcon aria-hidden="true" size={16} />
              </button>
            )}
          </div>
        )}
      </div>
      {collapsed ? strip : null}
      <div
        id={body}
        className={`pane-body${byHand ? " opened" : ""}`}
        hidden={collapsed}
        inert={collapsed}
      >
        {children}
      </div>
      {undivided ? null : (
        // biome-ignore lint/a11y/useSemanticElements: an <hr> cannot be moved
        <div
          className={`pane-divider${moving !== null ? " dragging" : ""}`}
          role="separator"
          tabIndex={0}
          aria-label={`Resize ${called}`}
          aria-orientation={upright ? "vertical" : "horizontal"}
          aria-controls={body}
          aria-valuemin={limits.min}
          aria-valuemax={seen.max}
          aria-valuenow={collapsed ? limits.min : (seen.size ?? size)}
          aria-valuetext={collapsed ? "Collapsed" : undefined}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onLostPointerCapture={(event) => {
            if (event.pointerId === drag.current?.pointer) endDrag(false);
          }}
          onDoubleClick={() => keep({ collapsed: false })}
          onKeyDown={onKeyDown}
        />
      )}
    </Root>
  );
});
