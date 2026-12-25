/**
 * A chart drawn by Apache ECharts (`docs/design/design-system.md` "Charts": SVG or canvas,
 * never WebGL). ECharts is in `draw.ts`, loaded the first time a chart is shown, so the code
 * every screen loads at start leaves it out (issue 267); it is a file of the build, and
 * nothing is fetched from outside the app.
 *
 * A chart is an image with a name (`role="img"`); every chart has a data table beside it
 * with the same numbers (`accessibility.md`, WCAG 1.1.1 and 1.4.1), which its screen draws,
 * so the numbers are there while the drawing loads.
 */
import type { EChartsType } from "echarts/core";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSettings } from "../settings/SettingsContext";
import { designTokens } from "../theme/tokens";
import type { ChartColours } from "./histogram";

/** A token's colour as the page shows it now (the theme in use), else the light theme's. */
function token(name: string): string {
  const shown =
    typeof document === "undefined"
      ? ""
      : getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
  return shown !== "" ? shown : (designTokens.themes.light[name] ?? "");
}

/**
 * The colours of the first two series and of the axes: `chart-1` and `chart-2`, or
 * `chart-cb-1` and `chart-cb-2` when "Colour-blind safe charts" is on (owner review).
 */
export function useChartColours(): ChartColours {
  const { settings } = useSettings();
  const safe = settings.interface.colour_blind_charts;
  // Read again at each drawing, so a change of theme is followed; the same colours give
  // the same object.
  const bars = token(safe ? "chart-cb-1" : "chart-1");
  const curve = token(safe ? "chart-cb-2" : "chart-2");
  const text = token("text-muted");
  const grid = token("border-strong");
  return useMemo(() => ({ bars, curve, text, grid }), [bars, curve, text, grid]);
}

/** The colours of up to four series, of the axes and of the page behind (Results, AKS-138). */
export interface SeriesColours {
  series: readonly string[];
  /** What a mark drawn over a series is ringed with, so that it stands out (issue 710). */
  surface: string;
  text: string;
  grid: string;
}

/**
 * `chart-1` to `chart-4`, or `chart-cb-1` to `chart-cb-4` when "Colour-blind safe charts"
 * is on (`design-system.md` "Charts"); beyond four series the colours repeat and the
 * marker shape and the legend tell them apart.
 */
export function useSeriesColours(): SeriesColours {
  const { settings } = useSettings();
  const prefix = settings.interface.colour_blind_charts ? "chart-cb-" : "chart-";
  const first = token(`${prefix}1`);
  const second = token(`${prefix}2`);
  const third = token(`${prefix}3`);
  const fourth = token(`${prefix}4`);
  const surface = token("surface");
  const text = token("text-muted");
  const grid = token("border-strong");
  return useMemo(
    () => ({ series: [first, second, third, fourth], surface, text, grid }),
    [first, second, third, fourth, surface, text, grid],
  );
}

export function Chart({ option, label }: { option: Record<string, unknown>; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | null>(null);
  // The option to draw once ECharts has loaded: the latest one given.
  const latest = useRef(option);
  latest.current = option;
  const [failure, setFailure] = useState<{ error: unknown } | null>(null);
  if (failure !== null) throw failure.error;

  useEffect(() => {
    const element = box.current;
    if (element === null) return;
    let gone = false;
    let made: EChartsType | null = null;
    let observer: ResizeObserver | null = null;
    const loaded = ({ drawIn }: typeof import("./draw")) => {
      if (gone) return;
      try {
        const drawn = drawIn(element);
        made = drawn;
        chart.current = drawn;
        drawn.setOption(latest.current, true);
        observer = new ResizeObserver(() => drawn.resize());
        observer.observe(element);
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
      observer?.disconnect();
      made?.dispose();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    chart.current?.setOption(option, true);
  }, [option]);

  return <div ref={box} className="chart" role="img" aria-label={label} />;
}
