/**
 * The Results screen's charts as pictures for the PDF report (issue 270; research note
 * `docs/research/m21-pdf-report.md`): each chart the screen shows, an SVG drawn by ECharts,
 * is drawn onto a canvas at twice its size on white and taken as a JPEG, which the PDF
 * holds as it is. A chart is named by its accessible name, the caption it gets in the PDF.
 */
import type { Picture } from "./pdf";

/** How much larger than on screen a chart is drawn, so it stays sharp in print. */
const SCALE = 2;

export interface ChartPicture {
  label: string;
  /** `null` when this browser could not draw it. */
  picture: Picture | null;
}

/** A data URL's bytes. */
function bytesOf(url: string): Uint8Array {
  const text = atob(url.slice(url.indexOf(",") + 1));
  const bytes = new Uint8Array(text.length);
  for (let index = 0; index < text.length; index += 1) bytes[index] = text.charCodeAt(index);
  return bytes;
}

/** Loads `svg` as an image; `null` when it cannot be (no layout, as in the tests). */
function loaded(
  svg: SVGSVGElement,
  width: number,
  height: number,
): Promise<HTMLImageElement | null> {
  const copy = svg.cloneNode(true) as SVGSVGElement;
  copy.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copy.setAttribute("width", String(width));
  copy.setAttribute("height", String(height));
  const text = new XMLSerializer().serializeToString(copy);
  const image = new Image();
  return new Promise((resolve) => {
    image.onload = () => resolve(image);
    image.onerror = () => resolve(null);
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(text)}`;
  });
}

/** One chart drawn as a JPEG, or `null` when the browser cannot draw it. */
async function pictureOf(svg: SVGSVGElement): Promise<Picture | null> {
  const box = svg.getBoundingClientRect();
  if (box.width === 0 || box.height === 0) return null;
  const image = await loaded(svg, box.width, box.height);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(box.width * SCALE);
  canvas.height = Math.round(box.height * SCALE);
  const context = canvas.getContext("2d");
  if (image === null || context === null) return null;
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  const url = canvas.toDataURL("image/jpeg", 0.92);
  if (!url.startsWith("data:image/jpeg")) return null;
  return { jpeg: bytesOf(url), width: canvas.width, height: canvas.height };
}

/** Each chart inside `root`, in the order the screen shows them, with its picture. */
export async function chartPictures(root: ParentNode): Promise<ChartPicture[]> {
  const charts = [...root.querySelectorAll<HTMLElement>('[role="img"][aria-label]')];
  return Promise.all(
    charts.map(async (chart) => {
      const svg = chart.querySelector("svg");
      return {
        label: chart.getAttribute("aria-label") ?? "",
        picture: svg === null ? null : await pictureOf(svg),
      };
    }),
  );
}
