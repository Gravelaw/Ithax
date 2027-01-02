/**
 * The order of a branch's routes, where its rule reads it (spec 2 "Branch rules"; issue 715).
 * By probability the order means nothing: each route's share is its weight. So there no order
 * is offered, though the routes can still be typed in any.
 */
import type { Component } from "../api/types";
import { moved, useRowOrder } from "../components/RowOrder";
import { useBusy } from "./busy";
import { settingPlan } from "./plans";
import type { FieldContext } from "./SettingFields";

const MEANINGS: Readonly<Record<string, string>> = {
  least_busy:
    "An item takes the first of these routes where it does not have to wait. If it has to on all, it takes the one with the fewest items for each unit, waiting or in service. Items still in a delay on the way are not seen.",
  shortest_queue:
    "When queues are equally short, an item takes the first of these routes. Only items that wait count, so an item can wait behind one that is served while another route is free.",
  attribute:
    "An item takes the first route whose number it matches, and the last route when it matches none.",
  condition:
    "An item takes the first route whose condition it meets, and the last route when it meets none.",
};

/** What the order of `component`'s routes means, or `null` when it means nothing. */
export function routeOrder(component: Component): { routes: string[]; meaning: string } | null {
  const { rule, routes } = component.params;
  const meaning = typeof rule === "string" && Object.hasOwn(MEANINGS, rule) ? MEANINGS[rule] : null;
  if (component.type !== "branch" || !meaning || !Array.isArray(routes)) return null;
  if (routes.length < 2 || routes.some((route) => typeof route !== "string")) return null;
  return { routes: routes as string[], meaning };
}

export function RouteOrder({
  ctx,
  routes,
  meaning,
}: {
  ctx: FieldContext;
  routes: string[];
  meaning: string;
}) {
  const busy = useBusy();
  const { id } = ctx.component;
  const { row, controls, said } = useRowOrder({
    names: routes,
    off: ctx.readOnly || busy,
    onMove: (from, to) =>
      ctx.actions.edit(
        `move route ${routes[from]} of ${id}`,
        settingPlan(id, ["routes"], (current: unknown) =>
          Array.isArray(current) ? moved(current, from, to) : undefined,
        ),
      ),
  });
  return (
    <fieldset className="group">
      <legend className="field-label">Order of the routes</legend>
      <ol className="ordered-rows">
        {routes.map((route, index) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: two routes may share a name until the service reports it
          <li key={`${route}-${index}`} {...row(index)}>
            <span className="mono">{route}</span>
            {controls(index)}
          </li>
        ))}
      </ol>
      {said}
      <p className="hint">{meaning}</p>
    </fieldset>
  );
}
