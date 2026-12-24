/**
 * The design tokens as CSS custom properties (`docs/design/design-system.md`, "Colour
 * tokens": "Interface code reads token names, never raw colours").
 *
 * `docs/design/tokens.json` is the single source; each token becomes `--color-<name>`, for
 * the light theme on `:root` and `[data-theme="light"]`, for the dark theme on
 * `[data-theme="dark"]`, and on `[data-theme="system"]` when the system prefers dark.
 *
 * The elevation levels follow the theme (`--shadow-raised`, `--shadow-overlay`,
 * `--shadow-dialog`, `--scrim`, and `--overlay-border`, seen in the dark theme only). The
 * motion tokens keep their names (`--duration-press`, `--ease-enter`, `--shift`); this is the
 * one place that sets them still, for Reduced and Off (`STILL`).
 */
import tokens from "../../../docs/design/tokens.json";

export type ThemeName = "light" | "dark";
export type TokenSet = Record<string, string>;

export interface DesignTokens {
  themes: Record<ThemeName, TokenSet>;
  elevation: Record<ThemeName, TokenSet>;
  /** Durations, curves and distances, by their names in the design system's "Motion". */
  motion: TokenSet;
}

export const designTokens: DesignTokens = tokens as DesignTokens;

function declarations(set: TokenSet, prefix = "color-"): string {
  return Object.entries(set)
    .map(([name, value]) => `--${prefix}${name}: ${value};`)
    .join(" ");
}

/** A theme's shadows and scrim; an overlay's edge is drawn only where a shadow barely shows. */
function elevation(set: TokenSet | undefined, theme: ThemeName): string {
  if (set === undefined) return "";
  const { scrim = "transparent", ...shadows } = set;
  const border = theme === "dark" ? "var(--color-border)" : "transparent";
  return ` ${declarations(shadows, "shadow-")} --scrim: ${scrim}; --overlay-border: ${border};`;
}

/** A motion token's value when nothing may move: no time, no travel, full size. */
function still(name: string, value: string): string {
  if (name.startsWith("duration-")) return "0ms";
  if (name.startsWith("scale-")) return "1";
  return name === "shift" ? "0px" : value;
}

/** Where every motion token is still: Reduced, Off, and all but an answer to the pointer (`motion.ts`). */
const STILL = ':root:is([data-motion="off"], [data-motion="reduced"], :not([data-by="pointer"]))';
/** The same where the setting follows the system, or is not read yet. */
const SYSTEM_STILL = ':root:is([data-motion="system"], :not([data-motion]))';

function motionCss(set: TokenSet | undefined): string[] {
  if (set === undefined) return [];
  const off = Object.fromEntries(Object.entries(set).map(([name, at]) => [name, still(name, at)]));
  return [
    `:root { ${declarations(set, "")} }`,
    `${STILL} { ${declarations(off, "")} }`,
    `@media (prefers-reduced-motion: reduce) { ${SYSTEM_STILL} { ${declarations(off, "")} } }`,
  ];
}

/** The style sheet that defines every token in both themes. */
export function themeCss(
  source: Pick<DesignTokens, "themes"> & Partial<DesignTokens> = designTokens,
): string {
  const light = declarations(source.themes.light) + elevation(source.elevation?.light, "light");
  const dark = declarations(source.themes.dark) + elevation(source.elevation?.dark, "dark");
  return [
    `:root, :root[data-theme="light"] { color-scheme: light; ${light} }`,
    `:root[data-theme="dark"] { color-scheme: dark; ${dark} }`,
    `@media (prefers-color-scheme: dark) { :root[data-theme="system"] { color-scheme: dark; ${dark} } }`,
    ...motionCss(source.motion),
  ].join("\n");
}

export const THEME_STYLE_ID = "ithax-tokens";

/** Adds the token style sheet to `document` once. */
export function installTheme(document: Document): void {
  if (document.getElementById(THEME_STYLE_ID) !== null) return;
  const style = document.createElement("style");
  style.id = THEME_STYLE_ID;
  style.textContent = themeCss();
  document.head.append(style);
}
