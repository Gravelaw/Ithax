/**
 * The part of Apache ECharts the interface draws with. It is loaded the first time a chart
 * is shown (`Chart.tsx`), so the build puts it, with ECharts and zrender, in a chunk of its
 * own, outside the code every screen loads at start (issue 267). Only the parts the
 * interface uses are imported, so the build leaves the rest of ECharts out; nothing is
 * fetched from outside the app: the chunk is a file of the build, as the rest is.
 */
import { BarChart, CustomChart, LineChart, ScatterChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { type EChartsType, init, use } from "echarts/core";
import { LabelLayout } from "echarts/features";
import { SVGRenderer } from "echarts/renderers";

export { chartTheme } from "./theme";

use([
  BarChart,
  CustomChart,
  LineChart,
  ScatterChart,
  GridComponent,
  LegendComponent,
  TooltipComponent,
  LabelLayout,
  SVGRenderer,
]);

/** A chart drawn as SVG in `element`. */
export function drawIn(element: HTMLElement): EChartsType {
  return init(element, null, { renderer: "svg" });
}
