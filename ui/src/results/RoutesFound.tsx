/** A routing model's plan on Results (issue 627): its totals, the plot, the routes and the stops. */

import { useMemo } from "react";
import { Chart } from "../charts/Chart";
import { useRowLight } from "../charts/RowLight";
import { counted } from "../components/counts";
import { TableBox } from "../components/TableBox";
import { planNumber } from "./display";
import { type PagedColumn, PagedTable } from "./PagedTable";
import {
  clockOf,
  MAP_NOTE,
  planTotals,
  type RoutePlan,
  routesOption,
  timeOut,
  timeText,
  type Visit,
} from "./routes";

interface StopRow extends Visit {
  name: string;
  route: number;
  place: number;
}

export function RoutesFound({ plan }: { plan: RoutePlan }) {
  const hasPlan = plan.cost !== null;
  return (
    <>
      <h2 className="heading">{hasPlan ? "The routes found" : "No plan was found"}</h2>
      {hasPlan ? null : (
        <p>
          Give the vehicles more room, time or number, or a stop a wider window, and run it again.
        </p>
      )}
      <dl className="route-facts">
        {planTotals(plan).map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {hasPlan ? <Plan plan={plan} /> : null}
    </>
  );
}

function Plan({ plan }: { plan: RoutePlan }) {
  const light = useRowLight();
  const { routes } = plan;
  const draw = useMemo(() => routesOption(plan), [plan]);
  const clock = useMemo(() => clockOf(plan.routes), [plan]);
  const isTimed = routes.some(({ leaves }) => leaves !== null);
  return (
    <>
      {draw === null ? (
        <p>The model does not say where every place is, so its routes are not drawn.</p>
      ) : (
        <figure className="result-chart route-map">
          <figcaption className="subheading">The routes on the ground</figcaption>
          <Chart
            draw={draw}
            label="Each route as a line from its depot through its stops. The tables below give the order."
            light={light}
          />
          <p className="chart-caption">{MAP_NOTE}</p>
        </figure>
      )}
      <TableBox className="tall-table" label="The routes">
        <table className="data-table">
          <caption>The routes, one for each vehicle used</caption>
          <thead>
            <tr>
              <th scope="col">Route</th>
              <th scope="col">Vehicle</th>
              <th scope="col">From</th>
              <th scope="col">To</th>
              <th scope="col">Stops</th>
              <th scope="col">Distance</th>
              <th scope="col">Load</th>
              <th scope="col">Cost</th>
              <th scope="col">Leaves</th>
              <th scope="col">Returns</th>
              <th scope="col">Time out</th>
            </tr>
          </thead>
          <tbody {...light.body}>
            {routes.map((route, row) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: a route is known by its number
              <tr key={row} data-row={row}>
                <th scope="row">{row + 1}</th>
                <td className="mono">{route.vehicle}</td>
                <td className="mono">{route.start}</td>
                <td className="mono">{route.end}</td>
                <td>{counted(route.visits.length)}</td>
                <td>{planNumber(route.distance)}</td>
                <td>{planNumber(route.load)}</td>
                <td>{planNumber(route.cost)}</td>
                <td>{clock(route.leaves)}</td>
                <td>{clock(route.returns)}</td>
                <td>{timeText(timeOut(route))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
      <Stops plan={plan} />
      <p className="chart-caption">
        {isTimed
          ? "Times are in hours and minutes (9:05), and seconds in a short plan, from the moment that the model's times count from, such as midnight."
          : "The model says neither how fast the vehicles go nor how long a way takes, so times are not known."}
      </p>
    </>
  );
}

function Stops({ plan }: { plan: RoutePlan }) {
  const rows = useMemo(
    () =>
      plan.routes.flatMap(({ visits }, route) =>
        visits.map((visit, at): StopRow => {
          return { name: visit.stop, ...visit, route: route + 1, place: at + 1 };
        }),
      ),
    [plan],
  );
  const columns = useMemo((): PagedColumn<StopRow>[] => {
    const clock = clockOf(plan.routes);
    const time = (heading: string, value: (row: StopRow) => number | null) => ({
      heading,
      value,
      text: (row: StopRow) => clock(value(row)),
    });
    return [
      { heading: "Route", value: ({ route }) => route, text: ({ route }) => counted(route) },
      { heading: "Place in it", value: ({ place }) => place, text: ({ place }) => counted(place) },
      time("Arrives", ({ arrives }) => arrives),
      time("Service starts", ({ starts }) => starts),
      time("Leaves", ({ leaves }) => leaves),
    ];
  }, [plan]);
  return (
    <PagedTable
      caption="The stops, in the order of each route"
      noun="stop"
      rows={rows}
      columns={columns}
    />
  );
}
