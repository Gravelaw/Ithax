/**
 * The one look of every chart (`docs/design/design-system.md` "Chart theme"). `chartTheme`
 * turns the design tokens into the parts a chart is made of; a chart's option names its data
 * and these parts, and sets no colour, size or duration of its own (`theme.test.ts` checks
 * that). It is in ECharts' chunk (`draw.ts`), so the interface's start does not load it.
 */
import { figures } from "../results/display";
import { nameLines } from "./names";

/** What a chart reads of the page: colours, type, the text size and the durations. */
export interface ChartLook {
  /** `chart-1` to `chart-4`, or the colour-blind safe four. */
  series: readonly string[];
  surface: string;
  overlay: string;
  border: string;
  pointer: string;
  hairline: string;
  text: string;
  muted: string;
  font: string;
  /** The text size against 16 px. */
  scale: number;
  /** Milliseconds of the first draw and of a change of data; 0 when motion is reduced or off. */
  first: number;
  update: number;
  /** Milliseconds of a mark's fading while another is pointed at. */
  fade: number;
}

/** An ECharts option, or a part of one. */
export type Part = Record<string, unknown>;

/** Draws a chart's option with the theme. */
export type Draw = (theme: ChartTheme) => Part;

/** A line of a tooltip, with the mark of its series when there are several. */
export interface TipLine {
  text: string;
  series?: number;
}

/** What a tooltip says about a row of the chart's table. */
export interface Tip {
  title?: string;
  lines: readonly TipLine[];
}

/** A data item that belongs to a row of the chart's table. */
export interface Item {
  value: number | null | readonly (number | null)[];
  row: number;
}

/** A route on a map: its places in order, from where it leaves to where it ends. */
export interface MapRoute {
  row: number;
  path: readonly (readonly [x: number, y: number])[];
  tip: Tip;
}

/** A place on a map, with the row of its route; `null` for a depot. */
export interface MapMark {
  row: number | null;
  at: readonly [x: number, y: number];
  name: string;
  tip: Tip;
}

interface ValueAxis {
  /** Written flat above or below the chart; without one the ticks' unit says enough. */
  name?: string;
  /** `%` or a time unit, written on every tick. */
  unit?: string;
  min?: number;
  max?: number;
  /** Not started at zero (`scale`), or in whole steps (`whole`). */
  scale?: boolean;
  whole?: boolean;
  /** The step between two ticks, where round ones would not reach the end. */
  interval?: number;
  /** The figures of a tick, 6 unless ticks that lie close together need more. */
  digits?: number;
  /** `false` when the ends of the axis are not round numbers: they get no tick. */
  ends?: boolean;
  /** The last label ends with the axis, clear of the lines' names, which can stand beside it. */
  endInside?: boolean;
  /** `false` where the marks alone show what is pointed at, without a line through them. */
  line?: boolean;
}

/** Marker shapes, one per series, so no series is told apart by colour alone. */
export const SHAPES = ["circle", "rect", "triangle", "diamond"] as const;
const GLYPHS = ["●", "■", "▲", "◆"] as const;

/** How much of a mark that is not pointed at is left. */
const FADED = 0.35;
const BAND = 0.3;
const GOLDEN = 0.618034;

/** Where a map's places are drawn: to one scale both ways, in the middle of the box. */
export function toScale(
  points: readonly (readonly [number, number])[],
  box: { x: number; y: number; width: number; height: number },
  edge: number,
): (point: readonly [number, number]) => [number, number] {
  const ends = (axis: 0 | 1) => {
    let [least, most] = [Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY];
    for (const point of points) {
      least = Math.min(least, point[axis]);
      most = Math.max(most, point[axis]);
    }
    return [(least + most) / 2, most - least] as const;
  };
  const [[midX, wide], [midY, high]] = [ends(0), ends(1)];
  const room = (length: number) => Math.max(length - 2 * edge, 1);
  const scale = Math.min(
    wide > 0 ? room(box.width) / wide : Number.POSITIVE_INFINITY,
    high > 0 ? room(box.height) / high : Number.POSITIVE_INFINITY,
  );
  const step = Number.isFinite(scale) ? scale : 0; // every place is the same one
  return ([x, y]) => [
    box.x + box.width / 2 + (x - midX) * step,
    box.y + box.height / 2 - (y - midY) * step,
  ];
}

type Place = {
  value(dimension: number): number;
  coord(point: number[]): number[];
};

/** `text` with its unit: "90%", "2 min", "3 per hour". */
export function withUnit(text: string, unit: string): string {
  if (unit === "") return text;
  return unit === "%" ? `${text}%` : `${text} ${unit}`;
}

/** The row of the table that a tooltip's or an event's item belongs to. */
export function itemRow(params: unknown): number | null {
  const first = Array.isArray(params) ? params[0] : params;
  const row = (first as { data?: { row?: unknown } } | undefined)?.data?.row;
  return typeof row === "number" ? row : null;
}

export type ChartTheme = ReturnType<typeof chartTheme>;

export function chartTheme(look: ChartLook) {
  const px = (size: number) => size * look.scale;
  const colour = (index: number) => look.series[index % look.series.length] ?? look.text;
  const type = (size: number, ink: string) => ({
    color: ink,
    fontSize: px(size),
    fontFamily: look.font,
  });
  const fades = { opacity: FADED };

  /** A drawn mark: it moves with its data, keeps its colours when pointed at, and fades else. */
  const marked = (style: Part): Part => ({
    transition: ["shape"],
    style,
    emphasis: { style },
    blur: { style: fades },
  });

  /** A tooltip's text as elements: names a person typed are never read as HTML. */
  const tipElement = ({ title, lines }: Tip): HTMLElement => {
    const box = document.createElement("div");
    const add = (text: string, series?: number) => {
      const line = document.createElement("div");
      if (series !== undefined) {
        const mark = document.createElement("span");
        mark.textContent = `${GLYPHS[series % GLYPHS.length]} `;
        mark.style.color = colour(series);
        line.append(mark);
      }
      line.append(text);
      box.append(line);
      return line;
    };
    if (title !== undefined) add(title).style.fontWeight = "700";
    for (const line of lines) add(line.text, line.series);
    return box;
  };

  /** An axis `pointed` at finds the row pointed at: each chart has one, or no tooltip. */
  const value = (
    {
      name,
      unit = "",
      digits = 6,
      scale,
      whole,
      ends = true,
      line = true,
      endInside,
      ...range
    }: ValueAxis,
    pointed: boolean,
  ): Part => ({
    type: "value",
    splitNumber: 4,
    axisPointer: {
      show: pointed,
      type: line ? "line" : "none",
      z: 0,
      lineStyle: { color: look.pointer, width: 1, type: "solid" },
    },
    ...range,
    ...(scale ? { scale } : {}),
    ...(whole ? { minInterval: 1 } : {}),
    ...(name === undefined ? {} : { name }),
    nameTextStyle: type(12, look.muted),
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: {
      ...type(12, look.muted),
      margin: px(8),
      hideOverlap: true,
      ...(ends ? {} : { showMinLabel: false, showMaxLabel: false }),
      ...(endInside ? { alignMaxLabel: "right" } : {}),
      formatter: (tick: number) => withUnit(figures(tick, digits), unit),
    },
    splitLine: { lineStyle: { color: look.hairline, width: 1 } },
  });

  /** A column of words beside the rows; only the first `yAxis` holds the chart's marks. */
  const column = (words: readonly string[], ink: string, part: Part): Part => ({
    type: "category",
    inverse: true,
    data: words,
    axisLine: { show: false },
    axisTick: { show: false },
    axisPointer: { show: false, triggerTooltip: false },
    ...part,
    axisLabel: { ...type(13, ink), interval: 0, margin: px(12), ...(part.axisLabel as Part) },
  });

  // A mark of a row is `silent`: it does not answer the pointer itself, since the mark under it
  // can be another than the nearest along the axis, which the tooltip says and `RowLight` lights.
  return {
    colour,

    /** A chart: its axes and series in the theme's frame, with a tooltip for each row. */
    chart({
      tip,
      right = 16,
      ...parts
    }: {
      tip: (row: number) => Tip | null;
      right?: number;
      xAxis: Part;
      yAxis: Part | Part[];
      series: Part[];
      legend?: Part;
    }): Part {
      return {
        animation: look.first > 0 || look.update > 0,
        animationDuration: look.first,
        animationEasing: "cubicOut",
        animationDurationUpdate: look.update,
        animationEasingUpdate: "cubicOut",
        stateAnimation: { duration: look.fade, easing: "cubicOut" },
        textStyle: { fontFamily: look.font },
        grid: {
          left: 4,
          right: px(right),
          top: px(parts.legend === undefined ? 8 : 28),
          bottom: 4,
          outerBoundsMode: "same",
          outerBoundsContain: "all",
        },
        // `RowLight` marks what is pointed at; the pointer's own marks would undo its fading.
        axisPointer: { triggerEmphasis: false, label: { show: false } },
        tooltip: {
          trigger: "axis",
          confine: true,
          transitionDuration: 0,
          backgroundColor: look.overlay,
          borderColor: look.border,
          borderWidth: 1,
          padding: [px(8), px(12)],
          textStyle: type(13, look.text),
          extraCssText:
            "border-radius: 8px; box-shadow: var(--shadow-overlay); max-width: 28rem; white-space: normal;",
          axisPointer: { type: "none" },
          formatter: (params: unknown) => {
            const row = itemRow(params);
            const found = row === null ? null : tip(row);
            return found === null ? "" : tipElement(found);
          },
        },
        ...parts,
      };
    },

    /** The value axis up the side: its gridlines are the chart's only ones. */
    up(axis: ValueAxis = {}): Part {
      const words = { ...type(12, look.muted), align: "left" };
      return {
        ...value(axis, false),
        nameLocation: "end",
        nameGap: px(14),
        nameTextStyle: words,
      };
    },

    /** The value axis along the bottom, without lines, for a chart that also has one `up`. */
    along(axis: ValueAxis = {}): Part {
      return {
        ...value(axis, true),
        nameLocation: "middle",
        nameGap: px(28),
        splitLine: { show: false },
      };
    },

    /** The value axis along the bottom of rows. */
    values(axis: ValueAxis = {}): Part {
      return value(axis, false);
    },

    /**
     * The axes of a chart with a row per name: the names on the left, on the first row of
     * their group, the options between them and the marks, and each row's value on the right.
     */
    rows(rows: readonly { name: string; option?: string; value: string }[]): Part[] {
      const names = rows.map(({ name }, at) =>
        rows[at - 1]?.name === name ? "" : nameLines(name),
      );
      const options = rows.map(({ option }) => nameLines(option ?? "", 20));
      const several = rows.some(({ option }) => option !== undefined);
      // About the widest option: ECharts lays each column out by its own words alone.
      const longest = Math.max(
        ...options.flatMap((text) => text.split("\n").map((line) => [...line].length)),
        0,
      );
      const shade = { color: look.hairline, opacity: 0.5 };
      const main = column(several ? options : names, several ? look.muted : look.text, {
        axisPointer: {
          show: true,
          type: "shadow",
          triggerTooltip: true,
          shadowStyle: shade,
          z: 0,
        },
        // A line between two groups of options. On an inverted axis ECharts draws a row's
        // line under it, not above (`theme.test.ts` holds where they come out).
        splitLine: {
          show: several,
          showMinLine: false,
          showMaxLine: false,
          interval: (at: number) => (names[at + 1] ?? "") !== "",
          lineStyle: { color: look.hairline, width: 1 },
        },
      });
      const beside = column(names, look.text, { position: "left", offset: px(longest * 7 + 16) });
      const values = column(
        rows.map((row) => row.value),
        look.text,
        { position: "right" },
      );
      return several ? [main, beside, values] : [main, values];
    },

    /** A series' line: never smoothed, its name and marker at its end. */
    line(index: number, name: string, data: readonly Item[], labelled = true): Part {
      const mark = SHAPES[index % SHAPES.length];
      return {
        id: `line ${index}`,
        name,
        type: "line",
        data,
        symbol: mark,
        symbolSize: px(9),
        showSymbol: false,
        lineStyle: { color: colour(index), width: 2.5 },
        itemStyle: { color: colour(index), borderColor: look.surface, borderWidth: 2, opacity: 1 },
        emphasis: { focus: "series", lineStyle: { width: 2.5, color: colour(index) } },
        blur: { lineStyle: fades, itemStyle: fades, endLabel: fades },
        endLabel: {
          show: labelled,
          ...type(12, look.text),
          lineHeight: px(16),
          distance: px(8),
          formatter: `{mark|${GLYPHS[index % GLYPHS.length]}} ${nameLines(name, 20).replace("\n", "\n    ")}`,
          rich: { mark: { color: colour(index), fontSize: px(12) } },
        },
        labelLayout: { moveOverlap: "shiftY" },
      };
    },

    /** Dots joined in their order; `dots` false for so many that they would run together. */
    joined(index: number, name: string, data: readonly Item[], dots = true): Part {
      return {
        id: "joined",
        name,
        type: "line",
        data,
        symbol: "circle",
        symbolSize: px(11),
        showSymbol: dots,
        showAllSymbol: true,
        silent: true,
        lineStyle: { color: colour(index), width: dots ? 2.5 : 1 },
        itemStyle: { color: colour(index), borderColor: look.surface, borderWidth: 1 },
        emphasis: { scale: 1.3 },
      };
    },

    /** Dots, filled, or hollow with a ring of the series colour. */
    dots(index: number, name: string, data: readonly Item[], hollow = false): Part {
      return {
        id: `dots ${name}`,
        name,
        type: "scatter",
        data,
        symbol: "circle",
        symbolSize: px(hollow ? 9 : 11),
        silent: true,
        itemStyle: {
          color: hollow ? look.surface : colour(index),
          borderColor: hollow ? colour(index) : look.surface,
          borderWidth: hollow ? 2 : 1,
          opacity: 1,
        },
        emphasis: { focus: "self", scale: 1.3 },
        blur: { itemStyle: fades },
      };
    },

    /** Solid bars along the rows, round at the value's end. */
    bars(index: number, name: string, data: readonly { value: number; row: number }[]): Part {
      return {
        id: `bars ${index}`,
        silent: true,
        name,
        type: "bar",
        barMaxWidth: px(18),
        barCategoryGap: "35%",
        itemStyle: { color: colour(index) },
        emphasis: { focus: "self", itemStyle: { color: colour(index) } },
        blur: { itemStyle: fades },
        data: data.map((item) => ({
          ...item,
          itemStyle: { borderRadius: item.value < 0 ? [4, 0, 0, 4] : [0, 4, 4, 0] },
        })),
      };
    },

    /**
     * An average with its likely range, a row each: a rounded bar of the series colour at
     * 30% with a full edge, and a dot ringed with `surface`, so that it stands out on the bar.
     * Each value is `[place, low, average, high, series]`; without a range, a dot alone.
     * It stands `drop` pixels under the middle of its row.
     */
    ranges(name: string, data: readonly Item[], drop = 0): Part {
      const half = 5;
      return {
        id: "ranges",
        silent: true,
        name,
        type: "custom",
        data,
        encode: { y: 0, x: [1, 2, 3] },
        renderItem: (_params: unknown, api: Place) => {
          const [row, ink] = [api.value(0), colour(api.value(4))];
          const at = (dimension: number) => api.coord([api.value(dimension), row]);
          const [middle = 0, top = 0] = at(2);
          const y = top + px(drop);
          const [low = middle, high = middle] = [at(1)[0], at(3)[0]];
          const bar = {
            type: "rect",
            shape: { x: low, y: y - half, width: high - low, height: 2 * half, r: half },
            ...marked({ fill: ink, fillOpacity: BAND, stroke: ink, lineWidth: 1 }),
          };
          const dot = {
            type: "circle",
            shape: { cx: middle, cy: y, r: half + 1 },
            ...marked({ fill: ink, stroke: look.surface, lineWidth: 2 }),
          };
          return {
            type: "group",
            focus: "self",
            children: Number.isFinite(api.value(1)) && high > low ? [bar, dot] : [dot],
          };
        },
      };
    },

    /**
     * A small dot for each of a row's many values, apart enough to be counted: over the middle of
     * the row, each at another height. Each value is `[place, value, which one, series]`.
     */
    strip(name: string, data: readonly Item[]): Part {
      return {
        id: "strip",
        silent: true,
        name,
        type: "custom",
        data,
        encode: { y: 0, x: 1 },
        renderItem: (_params: unknown, api: Place) => {
          const [x = 0, y = 0] = api.coord([api.value(1), api.value(0)]);
          // The golden ratio's steps: neighbours far apart, and the same at each drawing.
          const lift = ((api.value(2) + 1) * GOLDEN) % 1;
          return {
            type: "circle",
            focus: "self",
            shape: { cx: x, cy: y + px(4) - px(22) * lift, r: px(3.5) },
            ...marked({
              fill: colour(api.value(3)),
              fillOpacity: 0.55,
              stroke: colour(api.value(3)),
              lineWidth: 1,
            }),
          };
        },
      };
    },

    /** A histogram's bars. Each value is `[middle, from, to, count]`; `least` is the least width. */
    columns(name: string, data: readonly Item[], least: number): Part {
      return {
        id: "columns",
        silent: true,
        name,
        type: "custom",
        data,
        encode: { x: [0, 1, 2], y: 3 },
        renderItem: (_params: unknown, api: Place) => {
          const wide = Math.max(api.value(2) - api.value(1), least) / 2;
          const [left = 0, top = 0] = api.coord([api.value(0) - wide, api.value(3)]);
          const [right = 0, base = 0] = api.coord([api.value(0) + wide, 0]);
          const shape = { x: left + 1, width: Math.max(right - left - 2, 1), r: [4, 4, 0, 0] };
          return {
            type: "rect",
            focus: "self",
            blurScope: "series",
            enterFrom: { shape: { y: base, height: 0 } },
            shape: { ...shape, y: top, height: base - top },
            ...marked({ fill: colour(0) }),
          };
        },
      };
    },

    /** A curve over bars, ringed with `surface`, so that it stands out from them. */
    curve(name: string, data: readonly (readonly (number | null)[])[]): Part[] {
      const line = (id: string, ink: string, width: number, part: Part) => ({
        id,
        type: "line",
        data,
        showSymbol: false,
        silent: true,
        tooltip: { show: false },
        lineStyle: { color: ink, width },
        itemStyle: { color: ink },
        ...part,
      });
      return [line("curve ring", look.surface, 6.5, {}), line("curve", colour(1), 2.5, { name })];
    },

    /** A limit that may change from point to point: a dashed step at each. */
    limit(name: string, data: readonly Item[], words: string): Part {
      const last = data.at(-1)?.value;
      // The words stand past the end; a limit that stops before it would have them on the values.
      const show = !Array.isArray(last) || last[1] != null;
      return {
        id: `limit ${name}`,
        name,
        type: "line",
        z: 3, // over the values, which many points make a band
        step: "middle",
        data,
        showSymbol: false,
        silent: true,
        lineStyle: { color: look.muted, type: "dashed", width: 1 },
        itemStyle: { color: look.muted },
        emphasis: { disabled: true },
        blur: { lineStyle: { opacity: 1 }, endLabel: { opacity: 1 } },
        endLabel: { show, ...type(12, look.text), distance: px(6), formatter: () => words },
        labelLayout: { moveOverlap: "shiftY" }, // limits may lie close beside a point far out
      };
    },

    /** Marks of their own shape and size over the points of a line that need a look. */
    flags(index: number, name: string, data: readonly Item[]): Part {
      return {
        id: "flags",
        name,
        type: "scatter",
        data,
        symbol: "diamond",
        symbolSize: px(15),
        z: 4,
        silent: true,
        itemStyle: {
          color: colour(index),
          borderColor: look.surface,
          borderWidth: 1,
          opacity: 1,
        },
        emphasis: { scale: 1.3 },
        blur: { itemStyle: fades },
      };
    },

    /** A dashed line across the chart, with its words on it. */
    reference(name: string, data: readonly (readonly number[])[], words: string): Part {
      return {
        id: "reference",
        name,
        type: "line",
        data,
        showSymbol: false,
        silent: true,
        tooltip: { show: false },
        lineStyle: { color: look.muted, type: "dashed", width: 1 },
        itemStyle: { color: look.muted },
        blur: { lineStyle: { opacity: 1 }, endLabel: { opacity: 1 } },
        endLabel: {
          show: true,
          ...type(12, look.text),
          formatter: () => words,
          align: "right",
          verticalAlign: "bottom",
          distance: 0,
          offset: [0, px(-4)],
          textBorderColor: look.surface,
          textBorderWidth: 3,
        },
      };
    },

    /**
     * Routes on a plane, to scale: a line each through its stops, with its number in a ring at
     * the stop furthest from its start, and the depots as squares. A route is one mark, so that
     * it lights up whole; clear circles over the stops say what each one is.
     */
    map({
      routes,
      stops,
      depots,
      isNamed,
    }: {
      routes: readonly MapRoute[];
      stops: readonly MapMark[];
      depots: readonly MapMark[];
      /** Whether each stop's name stands beside it. */
      isNamed: boolean;
    }): Part {
      const all = [...routes.flatMap(({ path }) => path), ...depots.map(({ at }) => at)];
      type Frame = { coordSys: Parameters<typeof toScale>[1]; dataIndex: number };
      const place = ({ coordSys }: Frame) => toScale(all, coordSys, px(isNamed ? 48 : 20));
      const words = (text: string, x: number, y: number, size: number, part: Part = {}): Part => ({
        type: "text",
        silent: true,
        ...marked({
          text,
          x,
          y,
          fill: look.text,
          font: `${px(size)}px ${look.font}`,
          stroke: look.surface,
          lineWidth: 3,
          verticalAlign: "middle",
          ...part,
        }),
      });
      const dot = (cx: number, cy: number, r: number, style: Part): Part => ({
        type: "circle",
        shape: { cx, cy, r: px(r) },
        ...marked(style),
      });
      const route = ({ row, path }: MapRoute, frame: Frame): Part => {
        const [ink, points] = [colour(row), path.map(place(frame))];
        const [fromX, fromY] = points[0] ?? [0, 0];
        const ways = points.map(([x, y]) => Math.hypot(x - fromX, y - fromY)).slice(0, -1);
        const furthest = Math.max(1, ways.indexOf(Math.max(...ways)));
        const [x, y] = points[furthest] ?? [0, 0];
        return {
          type: "group",
          focus: "self",
          blurScope: "series",
          children: [
            {
              type: "polyline",
              shape: { points },
              ...marked({ stroke: ink, lineWidth: 2.5, fill: "none", lineJoin: "round" }),
            },
            ...points.flatMap(([cx, cy], at) =>
              at === 0 || at === points.length - 1 || at === furthest
                ? []
                : [dot(cx, cy, 5, { fill: ink, stroke: look.surface, lineWidth: 1 })],
            ),
            dot(x, y, 10, { fill: look.surface, stroke: ink, lineWidth: 2 }),
            words(String(row + 1), x, y, 11, { align: "center", lineWidth: 0 }),
          ],
        };
      };
      /** The name beside a mark, on its left near the right edge, where it would be cut. */
      const named = ({ name }: MapMark, x: number, y: number, { coordSys }: Frame) => {
        const text = nameLines(name, 20);
        const wide = Math.max(...text.split("\n").map((line) => [...line].length)) * px(7);
        const [left, right] = [x - coordSys.x, coordSys.x + coordSys.width - x];
        const isLeft = right < wide + px(13) && left > right;
        const align = isLeft ? "right" : "left";
        return words(text, x + px(isLeft ? -13 : 13), y, 12, { align });
      };
      /** Marks of single places, which stay as they are while a route is pointed at. */
      const places = (
        id: string,
        marks: readonly MapMark[],
        draw: (mark: MapMark, x: number, y: number, frame: Frame) => Part[],
      ): Part => ({
        id,
        type: "custom",
        data: marks.map(({ row, tip }) => ({
          value: [0, 0],
          tip,
          ...(row === null ? {} : { route: row }),
        })),
        renderItem: (frame: Frame) => {
          const mark = marks[frame.dataIndex];
          if (mark === undefined) return null;
          const [x, y] = place(frame)(mark.at);
          return { type: "group", children: draw(mark, x, y, frame) };
        },
      });
      const hidden = { type: "value", show: false, min: 0, max: 1 };
      const chart = this.chart({ tip: () => null, xAxis: hidden, yAxis: hidden, series: [] });
      return {
        ...chart,
        // Its axes say nothing of the pointer: that would put out the route that a mark lights.
        axisPointer: { ...(chart.axisPointer as Part), triggerOn: "none" },
        tooltip: {
          ...(chart.tooltip as Part),
          trigger: "item",
          formatter: (params: { data?: { tip?: Tip } }) =>
            params.data?.tip === undefined ? "" : tipElement(params.data.tip),
        },
        series: [
          {
            id: "routes",
            type: "custom",
            data: routes.map(({ row, tip }) => ({ value: [0, 0], row, route: row, tip })),
            renderItem: (frame: Frame) => {
              const found = routes[frame.dataIndex];
              return found === undefined ? null : route(found, frame);
            },
          },
          places("depots", depots, (mark, x, y, frame) => [
            {
              type: "rect",
              shape: { x: x - px(7), y: y - px(7), width: px(14), height: px(14), r: 2 },
              ...marked({ fill: look.text, stroke: look.surface, lineWidth: 2 }),
            },
            named(mark, x, y, frame),
          ]),
          places("stops", stops, (mark, x, y, frame) => [
            dot(x, y, 11, { fill: "transparent" }),
            // On a narrow page they would lie over each other.
            ...(isNamed && frame.coordSys.width >= px(440) ? [named(mark, x, y, frame)] : []),
          ]),
        ],
      };
    },

    /** The names of marks that differ in shape. */
    legend(names: readonly string[]): Part {
      return {
        data: names,
        top: 0,
        right: 0,
        selectedMode: false,
        itemWidth: px(12),
        itemHeight: px(10),
        itemGap: px(16),
        textStyle: type(12, look.text),
      };
    },
  };
}
