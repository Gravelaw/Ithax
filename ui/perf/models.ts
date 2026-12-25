/**
 * The 200-component models the canvas's performance check opens, one for each canvas that
 * draws a graph (`docs/design/canvas-redesign.md`, Measured per notation; issue 587).
 */
type Model = Record<string, unknown>;

const COMPONENTS = 200;
const COLUMNS = 20;
const upTo = (count: number) => Array.from({ length: count }, (_, index) => index + 1);

/** A source, 198 servers in a line and a sink, placed in a grid of 20 columns, as at M9. */
function line(): Model {
  const servers = upTo(COMPONENTS - 2).map((index) => `s${index}`);
  const names = ["arrivals", ...servers, "exit"];
  const at = (index: number) => ({
    x: (index % COLUMNS) * 224,
    y: Math.floor(index / COLUMNS) * 120,
  });
  const time = (mean: string) => ({ dist: "exponential", mean });
  return {
    format_version: "0.1",
    meta: { name: "200 components" },
    domain: "process",
    parameters: {},
    components: [
      { id: "arrivals", type: "source", params: { interarrival: time("2 min") }, ui: at(0) },
      ...servers.map((id, index) => ({
        id,
        type: "server",
        params: { capacity: 1, service: time("1 min") },
        ui: at(index + 1),
      })),
      { id: "exit", type: "sink", params: {}, ui: at(COMPONENTS - 1) },
    ],
    connections: names
      .slice(1)
      .map((to, index) => ({ from: `${names[index]}.out`, to: `${to}.in` })),
    experiments: [{ id: "base", length: "8 h", warmup: "0 s", replications: 30 }],
    run: { target: "local", fidelity: "standard" },
  };
}

/** 67 stocks in a line, 67 flows, the last to outside the model, and 66 auxiliaries that each
 * read two stocks. Where they stand is the canvas's own layout. */
function tanks(): Model {
  return {
    format_version: "0.18",
    meta: { name: "200 components" },
    domain: "system_dynamics",
    time_unit: "h",
    parameters: {},
    components: [
      ...upTo(67).map((index) => ({
        id: `stock_${index}`,
        type: "stock",
        params: { initial: "10" },
      })),
      ...upTo(67).map((index) => ({
        id: `flow_${index}`,
        type: "flow",
        params: {
          from: `stock_${index}`,
          to: index === 67 ? null : `stock_${index + 1}`,
          rate: `0.1 * stock_${index}`,
        },
      })),
      ...upTo(66).map((index) => ({
        id: `sum_${index}`,
        type: "auxiliary",
        params: { equation: `stock_${index} + stock_${index + 1}` },
      })),
    ],
    experiments: [{ id: "base", length: "8 h", time_step: "0.25 h", record_interval: "1 h" }],
    run: { target: "local", fidelity: "standard" },
  };
}

/** 10 populations of 6 states, with 19 transitions each. */
function crowds(): Model {
  const states = upTo(6).map((index) => `state_${index}`);
  const ends = states
    .flatMap((from) => states.map((to) => ({ from, to })))
    .filter(({ from, to }) => from !== to)
    .slice(0, 19);
  const populations = upTo(10).map((index) => `crowd_${index}`);
  return {
    format_version: "0.18",
    meta: { name: "200 components" },
    domain: "agent",
    parameters: {},
    components: populations.flatMap((population) => [
      {
        id: population,
        type: "population",
        params: { count: 100, states, initial: { state_1: 100 } },
      },
      ...ends.map(({ from, to }, index) => ({
        id: `${population}_move_${index + 1}`,
        type: "transition",
        params: { population, from, to, rate: "0.1 1/d" },
      })),
    ]),
    experiments: [{ id: "base", length: "10 d", time_step: "0.1 d", replications: 3 }],
    run: { target: "local", fidelity: "standard" },
  };
}

export const MODELS: Readonly<Record<string, () => Model>> = {
  process: line,
  system_dynamics: tanks,
  agent: crowds,
};
