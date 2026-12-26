/**
 * The sizes a pane may have (docs/design/design-system.md "Panes"), in rem, from the design
 * tokens. The service holds the same limits (`ithax.service.pane_settings`).
 */
import tokens from "../../../docs/design/tokens.json";
import type { PaneName, PaneState } from "../api/types";

export interface Limits {
  standard: number;
  min: number;
  /** `null`: half the height of the column the pane is in. */
  max: number | null;
}

const rem = (text: string): number | null =>
  text.endsWith("rem") ? Number.parseFloat(text) : null;

/** The largest height the service stores. */
export const MAX_HEIGHT = 100;

export function limitsOf(name: PaneName): Limits {
  const { default: standard, min, max } = tokens.panes[name];
  return { standard: rem(standard) ?? 0, min: rem(min) ?? 0, max: rem(max) };
}

export interface Range {
  min: number;
  max: number;
}

/** `size` within `range`, to a hundredth of a rem. */
export function within(size: number, { min, max }: Range): number {
  return Math.round(Math.min(Math.max(size, min), max) * 100) / 100;
}

/**
 * The pane once its edge is dragged to where it would have `size`: past half its smallest
 * size it collapses, and `before` is the size it then comes back to.
 */
export function dragged(
  size: number,
  range: Range,
  collapses: boolean,
  before: PaneState,
): PaneState {
  if (collapses && size < range.min / 2) return { ...before, collapsed: true };
  return { size: within(size, range), collapsed: false };
}

/** The panes that are collapsed until the user opens them: the block types, a strip of icons. */
const STARTS_COLLAPSED: ReadonlySet<PaneName> = new Set<PaneName>(["palette"]);

export function isCollapsed(name: PaneName, state: PaneState): boolean {
  return state.collapsed ?? STARTS_COLLAPSED.has(name);
}

/** What is stored: a pane as it starts holds nothing, so it follows a later change. */
export function stored(name: PaneName, state: PaneState): PaneState {
  const { standard } = limitsOf(name);
  const collapsed = isCollapsed(name, state);
  return {
    ...(state.size !== undefined && state.size !== standard ? { size: state.size } : {}),
    ...(collapsed === isCollapsed(name, {}) ? {} : { collapsed }),
  };
}

export type SizeName = "min" | "standard" | "max";

/** Which of the size menu's three sizes `size` is, or `null` for a size of the user's own. */
export function sizeName(size: number, range: Range, standard: number): SizeName | null {
  if (size === standard) return "standard";
  if (size <= range.min) return "min";
  return size >= range.max ? "max" : null;
}

/** The change that opens a collapsed pane, for `setPane`. */
export function expanded(now: PaneState): PaneState {
  return now.collapsed ? { ...now, collapsed: false } : now;
}
