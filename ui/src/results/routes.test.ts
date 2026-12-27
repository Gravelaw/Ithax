/** A routing model's answer in words and on the plot (issue 627). */
import { describe, expect, it } from "vitest";
import { chartTheme } from "../charts/draw";
import { toScale } from "../charts/theme";
import { LOOK } from "../test/look";
import served from "../test/routing-summary.json";
import { dayTime } from "./display";
import { reportBlocks } from "./report";
import { reportCharts } from "./reportCharts";
import { planTotals, routeLines, routePlanOf, routesOption } from "./routes";
import { answerOf } from "./summary";

const visit = (stop: string, at: number | null) => ({
  ...{ stop, arrives_s: at, starts_s: at, leaves_s: at === null ? null : at + 300 },
});
/** One van, out from 8:00 to 9:10, past two stops. */
const day = () => ({
  ...{ status: "feasible", objective: 30.5, distance: 25.5, time_s: 4200, stops: 2, vehicles: 3 },
  ...{ stopped: "patience", steps: 10_000 },
  routes: [
    {
      ...{ vehicle: "van", start: "yard", end: "yard", leaves_s: 28_800, returns_s: 33_000 },
      ...{ distance: 25.5, load: 3, cost: 30.5 },
      visits: [visit("bakery", 29_400), visit("school", 31_200)],
    },
  ],
  places: {
    yard: { type: "depot", x: 0, y: 0 },
    bakery: { type: "stop", x: 3, y: 4 },
    school: { type: "stop", x: -6, y: 8 },
  },
});

const read = (summary: Record<string, unknown>) => {
  const routing = routePlanOf(summary);
  if (routing === null) throw new Error("not a routing summary");
  return routing;
};

describe("the answer of a routing model", () => {
  it("is read from what the service writes", () => {
    const routing = read(served);
    expect(routing.routes.flatMap(({ visits }) => visits)).toHaveLength(served.stops);
    expect(routing.places.size).toBe(served.stops + 2);
    expect(routesOption(routing)).not.toBeNull();
  });

  it.each([
    ["another summary", { objective: 3 }],
    ["routes of another domain", { ...day(), routes: [{ visits: [1] }] }],
    ["a visit without its stop", { ...day(), routes: [{ ...day().routes[0], visits: [{}] }] }],
    ["a route of no stops", { ...day(), routes: [{ ...day().routes[0], visits: [] }] }],
    ["a route without its depot", { ...day(), routes: [{ ...day().routes[0], start: 1 }] }],
    ["a distance that is text", { ...day(), routes: [{ ...day().routes[0], distance: "1" }] }],
    ["an answer that gives no plan status", { ...day(), status: "done", routes: [] }],
    ["a plan without its cost", { ...day(), objective: null }],
    ["no plan with a route", { ...day(), status: "no_plan" }],
    ["a route that is a number", { ...day(), routes: [3] }],
  ])("is not guessed from %s", (_, summary) => {
    expect(routePlanOf(summary)).toBeNull();
  });

  it("is told in a few numbers, and route by route", () => {
    expect(planTotals(read(day()))).toEqual([
      ["Cost", "30.5"],
      ["Distance", "25.5"],
      ["Time out, all vehicles", "1.17 h"],
      ["Stops", "2"],
      ["Vehicles used", "1 of 3"],
      ["Search", "Ended when it found nothing better"],
    ]);
    expect(routeLines(read(day()))).toEqual([
      [
        "Route 1",
        "van: yard 8:00, bakery 8:10, school 8:40, yard 9:10; distance 25.5, load 3, cost 30.5",
      ],
    ]);
  });

  it("tells a route in the same words whatever the others are", () => {
    const [route] = day().routes;
    const short = { ...route, leaves_s: 0, returns_s: 300, visits: [visit("bakery", 60)] };
    const [alone, beside] = [[short], [short, route]].map(
      (routes) => routeLines(read({ ...day(), routes }))[0],
    );
    expect(alone?.[1]).toMatch(/^van: yard 0:00:00, bakery 0:01:00, yard 0:05:00; /);
    expect(beside).toEqual(alone);
  });

  it("says no times that the model does not say", () => {
    const untimed = { ...day(), time_s: null };
    untimed.routes = untimed.routes.map((route) => ({
      ...{ ...route, leaves_s: null, returns_s: null },
      visits: route.visits.map(({ stop }) => visit(stop, null)),
    })) as never;
    expect(Object.fromEntries(planTotals(read(untimed)))["Time out, all vehicles"]).toBe(
      "not known",
    );
    expect(routeLines(read(untimed))[0]?.[1]).toMatch(/^van: yard, bakery, school, yard; /);
  });

  it("says that no plan was found, and why the search ended", () => {
    const none = { ...day(), status: "no_plan", objective: null, distance: null, routes: [] };
    const totals = [
      ["Stops", "2"],
      ["Search", "Ended by its time limit"],
    ];
    expect(planTotals(read({ ...none, stopped: "time_limit" }))).toEqual(totals);
    expect(reportCharts(none, null)).toEqual([]);
  });

  it("is what the comparison and the report show", () => {
    const names = answerOf(day()).map(([name]) => name);
    expect(names).toEqual([...planTotals(read(day())).map(([name]) => name), "Route 1"]);
    const long = answerOf(served, 40).at(-1)?.[1] ?? "";
    expect([long.length, long.endsWith("…")]).toEqual([41, true]);
    const texts = reportBlocks(day(), [], []).flatMap((block) =>
      "text" in block ? block.text : [],
    );
    expect(texts).toContain("Cost: 30.5");
    expect(texts.join(" ")).toContain("Route 1: van: yard 8:00, bakery 8:10");
    expect(reportCharts(day(), null).map(({ title }) => title)).toEqual([
      "The routes on the ground",
    ]);
  });
});

it.each([
  [0, false, "0:00"],
  [28_830, false, "8:01"],
  [59 * 60 + 40, false, "1:00"],
  [90_000, false, "25:00"],
  [-600, false, "-0:10"],
  [-1, false, "0:00"],
  [75, true, "0:01:15"],
  [null, true, "not known"],
])("tells %s s as a time of day (%s)", (seconds, isFine, text) => {
  expect(dayTime(seconds, isFine)).toBe(text);
});

type Mark = { type: string; shape?: Record<string, unknown>; style?: Record<string, unknown> };
interface Series {
  id: string;
  data: { row?: number; route?: number }[];
  renderItem(frame: unknown): { children: Mark[] } | null;
}
const BOX = { x: 0, y: 0, width: 448, height: 268 };

describe("the plot of the routes", () => {
  const seriesOf = (summary: Record<string, unknown>) => {
    const draw = routesOption(read(summary));
    if (draw === null) throw new Error("not drawn");
    return (draw(chartTheme(LOOK)) as { series: Series[] }).series;
  };
  const marks = (series: Series | undefined, dataIndex = 0) =>
    series?.renderItem({ coordSys: BOX, dataIndex })?.children ?? [];

  it("joins the stops in their order, with the route's number at the furthest", () => {
    const [routes, depots, stops] = seriesOf(day());
    const [line, near, ring, number] = marks(routes);
    // 8 units up in 172 px between the edges of 48: 21.5 px each.
    const points = [
      [256.25, 220],
      [320.75, 134],
      [127.25, 48],
      [256.25, 220],
    ];
    expect(line?.shape?.points).toEqual(points);
    expect(near?.shape).toMatchObject({ cx: 320.75, cy: 134 });
    expect(ring?.shape).toMatchObject({ cx: 127.25, cy: 48 });
    expect(number?.style?.text).toBe("1");
    expect(marks(depots).map(({ type }) => type)).toEqual(["rect", "text"]);
    expect(marks(stops, 1)[1]?.style?.text).toBe("school");
    expect(stops?.data.map(({ row, route }) => [row, route])).toEqual([
      [undefined, 0],
      [undefined, 0],
    ]);
    expect([routes, depots, stops].map((series) => marks(series, 9))).toEqual([[], [], []]);
  });

  it("leaves out the names of many stops, and is not drawn without every place", () => {
    const summary = day();
    const [route] = summary.routes;
    if (route === undefined) throw new Error("no route");
    route.visits = Array.from({ length: 26 }, () => visit("bakery", 1));
    expect(marks(seriesOf(summary)[2])).toHaveLength(1);
    expect(routesOption(read({ ...day(), places: {} }))).toBeNull();
  });

  it("is to one scale both ways, and holds places on a line or at one point", () => {
    const across = toScale([[0, 5], [10, 5]], BOX, 24); // biome-ignore format: two points
    expect([across([0, 5]), across([10, 5])]).toEqual([
      [24, 134],
      [424, 134],
    ]);
    expect(toScale([[3, 3]], BOX, 24)([3, 3])).toEqual([224, 134]);
  });
});
