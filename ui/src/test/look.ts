/** What the chart theme reads of the page, for tests: the light theme and no motion. */
import type { ChartLook } from "../charts/theme";
import { designTokens } from "../theme/tokens";

const named = (name: string) => designTokens.themes.light[name] ?? "";

export const LOOK: ChartLook = {
  series: [1, 2, 3, 4].map((index) => named(`chart-${index}`)),
  surface: named("surface"),
  overlay: named("surface-overlay"),
  border: named("border"),
  pointer: named("border-strong"),
  hairline: named("hairline"),
  text: named("text"),
  muted: named("text-muted"),
  font: "sans-serif",
  scale: 1,
  first: 0,
  update: 0,
  fade: 0,
};
