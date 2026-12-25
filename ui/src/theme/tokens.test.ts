import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { designTokens, installTheme, THEME_STYLE_ID, themeCss } from "./tokens";

describe("design tokens", () => {
  it("defines every token of both themes as a CSS variable", () => {
    const css = themeCss();
    for (const theme of ["light", "dark"] as const) {
      for (const [name, value] of Object.entries(designTokens.themes[theme])) {
        expect(css).toContain(`--color-${name}: ${value};`);
      }
    }
  });

  it("gives both themes the same tokens", () => {
    expect(Object.keys(designTokens.themes.dark).sort()).toEqual(
      Object.keys(designTokens.themes.light).sort(),
    );
  });

  it("follows the system's preference in the system theme", () => {
    const css = themeCss({ themes: { light: { text: "#000" }, dark: { text: "#fff" } } });
    expect(css).toBe(
      [
        ':root, :root[data-theme="light"] { color-scheme: light; --color-text: #000; }',
        ':root[data-theme="dark"] { color-scheme: dark; --color-text: #fff; }',
        '@media (prefers-color-scheme: dark) { :root[data-theme="system"] { color-scheme: dark; --color-text: #fff; } }',
      ].join("\n"),
    );
  });

  it("gives each theme its three elevation levels, with an edge in the dark only", () => {
    const css = themeCss();
    for (const theme of ["light", "dark"] as const) {
      const { scrim, ...shadows } = designTokens.elevation?.[theme] ?? {};
      expect(Object.keys(shadows)).toEqual(["raised", "overlay", "dialog"]);
      const rule = css.split("\n").find((line) => line.includes(`:root[data-theme="${theme}"]`));
      for (const [name, value] of Object.entries(shadows)) {
        expect(rule).toContain(`--shadow-${name}: ${value};`);
      }
      expect(rule).toContain(`--scrim: ${scrim};`);
      expect(rule).toContain(
        `--overlay-border: ${theme === "dark" ? "var(--color-border)" : "transparent"};`,
      );
    }
  });

  it("sets every motion token, and all of them still for Reduced, Off, the keyboard and the system's wish", () => {
    const motion = {
      "duration-base": "200ms",
      "ease-enter": "linear",
      shift: "8px",
      "scale-in": "0.96",
    };
    const css = themeCss({ themes: { light: {}, dark: {} }, motion });
    const still = "--duration-base: 0ms; --ease-enter: linear; --shift: 0px; --scale-in: 1;";
    expect(css.split("\n").slice(3)).toEqual([
      ":root { --duration-base: 200ms; --ease-enter: linear; --shift: 8px; --scale-in: 0.96; }",
      `:root:is([data-motion="off"], [data-motion="reduced"], :not([data-by="pointer"])) { ${still} }`,
      `@media (prefers-reduced-motion: reduce) { :root:is([data-motion="system"], :not([data-motion])) { ${still} } }`,
    ]);
  });

  it("installs the style sheet once", () => {
    installTheme(document);
    installTheme(document);
    expect(document.querySelectorAll(`#${THEME_STYLE_ID}`)).toHaveLength(1);
  });

  it("is the only place colours are written: the code names tokens", () => {
    const sources: string[] = [];
    const walk = (folder: string) => {
      for (const entry of readdirSync(folder, { withFileTypes: true })) {
        const path = join(folder, entry.name);
        if (entry.isDirectory()) walk(path);
        else if (/\.(css|tsx?)$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name)) {
          sources.push(path);
        }
      }
    };
    walk(join(__dirname, ".."));
    const raw = sources.filter((path) => /#[0-9a-fA-F]{3,8}\b/.test(readFileSync(path, "utf8")));
    expect(raw).toEqual([]);
  });
});
