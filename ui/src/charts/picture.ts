/**
 * A chart as a picture, for the PDF (issue 270): the same chart as on the screen, drawn without
 * motion in the light theme, since it is for paper, whatever the page shows.
 */
import { designTokens } from "../theme/tokens";
import type { ChartLook, Draw } from "./theme";

/** Pixels for each CSS pixel: 768 wide on paper 483 points wide is 230 to the inch. */
const DENSITY = 2;
/** The drawing's width in CSS pixels, at which its 14 px text is 9 pt on the page. */
const WIDTH = 768;

export interface Pixels {
  /** Red, green and blue of each pixel, from the top left. */
  pixels: Uint8Array;
  columns: number;
  lines: number;
}

/** The look on paper: the light theme on white, in the series colours that the user chose. */
export function paperLook(isColourBlindSafe: boolean): ChartLook {
  const colours = designTokens.themes.light;
  const token = (name: string) => colours[name] ?? "";
  const prefix = isColourBlindSafe ? "chart-cb-" : "chart-";
  return {
    series: [1, 2, 3, 4].map((index) => token(`${prefix}${index}`)),
    surface: "white",
    overlay: "white",
    border: token("border"),
    pointer: token("border-strong"),
    hairline: token("hairline"),
    text: token("text"),
    muted: token("text-muted"),
    font: getComputedStyle(document.documentElement).getPropertyValue("--font-sans").trim(),
    scale: 1,
    first: 0,
    update: 0,
    fade: 0,
  };
}

/** `draw` as a picture `rem` high. */
export async function pictureOf(
  draw: Draw,
  rem: number,
  isColourBlindSafe: boolean,
): Promise<Pixels> {
  const { startIn, chartTheme } = await import("./draw");
  const element = document.createElement("div");
  const chart = startIn(element, { width: WIDTH, height: rem * 16, density: DENSITY });
  try {
    chart.setOption(draw(chartTheme(paperLook(isColourBlindSafe))));
    const canvas = chart.renderToCanvas({ pixelRatio: DENSITY, backgroundColor: "white" });
    const { width: columns, height: lines } = canvas;
    const context = canvas.getContext("2d");
    if (context === null) throw new Error("The browser gave no canvas to draw a chart on.");
    const { data } = context.getImageData(0, 0, columns, lines);
    const pixels = new Uint8Array(columns * lines * 3);
    for (let from = 0, to = 0; from < data.length; from += 4, to += 3) {
      pixels.set(data.subarray(from, from + 3), to);
    }
    return { pixels, columns, lines };
  } finally {
    chart.dispose();
  }
}
