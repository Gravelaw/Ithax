/**
 * A chart drawn by Apache ECharts (`docs/design/design-system.md` "Charts": SVG or canvas,
 * never WebGL). ECharts is in `draw.ts`, loaded the first time a chart is shown, so the code
 * every screen loads at start leaves it out (issue 267); it is a file of the build, and
 * nothing is fetched from outside the app.
 *
 * A chart is an image with a name (`role="img"`); every chart has a data table beside it
 * with the same numbers (`accessibility.md`, WCAG 1.1.1 and 1.4.1), which its screen draws,
 * so the numbers are there while the drawing loads. Its tooltip repeats a row of that table
 * for the pointer; the row pointed at in either lights up in both (`RowLight`).
 *
 * It moves at its first draw and when its data change, by the motion tokens; never on a
 * resize or a change of theme, and not at all when motion is reduced or off.
 */
import type { EChartsType } from "echarts/core";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useSettings } from "../settings/SettingsContext";
import { duration } from "../theme/motion";
import { designTokens } from "../theme/tokens";
import type { RowLight } from "./RowLight";
import type { ChartLook, chartTheme, Draw } from "./theme";
import "./charts.css";

/** A token's colour as the page shows it now (the theme in use), else the light theme's. */
function token(name: string): string {
  const shown = variable(`--color-${name}`);
  return shown !== "" ? shown : (designTokens.themes.light[name] ?? "");
}

function variable(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function useMedia(query: string): boolean {
  // jsdom has no `matchMedia`; there the answer is no.
  const [list] = useState(() => window.matchMedia?.(query) ?? null);
  return useSyncExternalStore(
    (changed) => {
      list?.addEventListener("change", changed);
      return () => list?.removeEventListener("change", changed);
    },
    () => list?.matches ?? false,
  );
}

/** The look without the durations, which are read at each drawing (`Drawing.draw`). */
type StillLook = Omit<ChartLook, "first" | "update" | "fade">;

/**
 * What the theme reads of the page and the settings: `chart-1` to `chart-4`, or `chart-cb-1`
 * to `chart-cb-4` when "Colour-blind safe charts" is on (owner review).
 */
export function useChartLook(): StillLook {
  const { colour_blind_charts } = useSettings().settings.interface;
  // The system's theme may change under the page: drawn again, the tokens are read anew.
  useMedia("(prefers-color-scheme: dark)");
  const size = Number.parseFloat(getComputedStyle(document.documentElement).fontSize);
  const prefix = colour_blind_charts ? "chart-cb-" : "chart-";
  const look: StillLook = {
    series: [1, 2, 3, 4].map((index) => token(`${prefix}${index}`)),
    surface: token("surface"),
    overlay: token("surface-overlay"),
    border: token("border"),
    pointer: token("border-strong"),
    hairline: token("hairline"),
    text: token("text"),
    muted: token("text-muted"),
    font: variable("--font-sans") || "sans-serif",
    scale: Number.isFinite(size) ? size / 16 : 1,
  };
  // Read again at each drawing, so a change of theme is followed; the same look gives the
  // same object.
  const key = JSON.stringify(look);
  return useMemo(() => JSON.parse(key) as StillLook, [key]);
}

/** Draws in `element` and keeps the drawing in step; what `Chart` holds once ECharts loads. */
class Drawing {
  private option: { series?: { data?: readonly unknown[] }[] } = {};
  private drawn: { draw: Draw; look: StillLook } | null = null;
  private lit: { seriesIndex: number; dataIndex: number }[] = [];
  private readonly observer: ResizeObserver;

  constructor(
    private readonly chart: EChartsType,
    private readonly theme: typeof chartTheme,
    element: HTMLElement,
    light: RowLight,
    onPick: (row: number) => void,
  ) {
    // The first call comes with nothing resized: a resize would end the first draw's motion.
    this.observer = new ResizeObserver(() => {
      if (chart.getWidth() !== element.clientWidth || chart.getHeight() !== element.clientHeight) {
        chart.resize();
      }
    });
    this.observer.observe(element);
    // The row the tooltip says: the nearest along the axis, and not the mark under the pointer,
    // which may be another where marks are close.
    chart.on("updateAxisPointer", (event) => {
      const { seriesIndex, dataIndex } = event as { seriesIndex?: number; dataIndex?: number };
      const item = this.option.series?.[seriesIndex ?? -1]?.data?.[dataIndex ?? -1];
      light.set((item as { row?: number } | undefined)?.row ?? null, "chart");
    });
    // On a map a mark is what is under the pointer, and says the row of its route.
    chart.on("mouseover", ({ data }) => {
      const route = (data as { route?: number } | undefined)?.route;
      if (route !== undefined) light.set(route, "chart");
    });
    chart.on("mouseout", ({ data }) => {
      if ((data as { route?: number } | undefined)?.route !== undefined) light.set(null, "chart");
    });
    chart.on("globalout", () => light.set(null, "chart"));
    chart.getZr().on("click", () => {
      const row = light.atChart();
      if (row !== null) onPick(row);
    });
  }

  draw(draw: Draw, look: StillLook): void {
    const before = this.drawn;
    if (before !== null && before.draw === draw && before.look === look) return;
    // 0 where nothing may move: motion reduced or off, or the keyboard's answer (`motion.ts`).
    const update = before?.draw === draw ? 0 : duration("base");
    const first = before === null ? duration("slow") : update;
    this.drawn = { draw, look };
    this.option = draw(this.theme({ ...look, first, update, fade: duration("fast") }));
    this.lit = [];
    this.chart.setOption(this.option as Record<string, unknown>, true);
  }

  /** Marks what belongs to `row` and lets the rest fade; `null` brings everything back. */
  light(row: number | null): void {
    if (this.lit.length > 0) this.chart.dispatchAction({ type: "downplay", batch: this.lit });
    this.lit = (this.option.series ?? []).flatMap(({ data }, seriesIndex) =>
      (data ?? []).flatMap((item, dataIndex) =>
        row !== null && (item as { row?: number } | null)?.row === row
          ? [{ seriesIndex, dataIndex }]
          : [],
      ),
    );
    // Every line has a point in a row of time: then none fades.
    const notBlur = this.lit.length > 1;
    if (this.lit.length > 0) {
      this.chart.dispatchAction({ type: "highlight", notBlur, batch: this.lit });
    }
  }

  end(): void {
    this.observer.disconnect();
    this.chart.dispose();
  }
}

export function Chart({
  draw,
  label,
  light,
  height,
  onPick,
}: {
  /** The chart's option by the theme; the same function while its data are the same. */
  draw: Draw;
  label: string;
  /** The link to the table with the same numbers: every chart has one. */
  light: RowLight;
  /** For a chart of rows (`rowsHeight`); else the screen's. */
  height?: string;
  /** A press on the chart, with the row that it points at; the table offers the same by keyboard. */
  onPick?: (row: number) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const drawing = useRef<Drawing | null>(null);
  const look = useChartLook();
  // The option to draw once ECharts has loaded: the latest one given.
  const latest = useRef({ draw, look, onPick });
  latest.current = { draw, look, onPick };
  const [failure, setFailure] = useState<{ error: unknown } | null>(null);
  if (failure !== null) throw failure.error;

  useEffect(() => {
    const element = box.current;
    if (element === null) return;
    let gone = false;
    let made: Drawing | null = null;
    const stop = light.listen((row) => made?.light(row));
    const loaded = ({ drawIn, chartTheme }: typeof import("./draw")) => {
      if (gone) return;
      try {
        made = new Drawing(drawIn(element), chartTheme, element, light, (row) =>
          latest.current.onPick?.(row),
        );
        drawing.current = made;
        made.draw(latest.current.draw, latest.current.look);
      } catch (error) {
        // A drawing that fails (ECharts refuses an option) reaches React, as it would from
        // an effect, rather than leaving the chart blank unseen (review of PR 533).
        setFailure({ error });
      }
    };
    // Only a failed load is let go: it leaves the image empty, and the data table beside it
    // has the numbers.
    void import("./draw").then(loaded, () => undefined);
    return () => {
      gone = true;
      stop();
      made?.end();
      drawing.current = null;
    };
  }, [light]);

  useEffect(() => {
    drawing.current?.draw(draw, look);
  }, [draw, look]);

  return <div ref={box} className="chart" role="img" aria-label={label} style={{ height }} />;
}
