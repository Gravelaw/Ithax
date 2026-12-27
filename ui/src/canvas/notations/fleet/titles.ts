/** What the Model screen of a routing model calls the settings of its parts (issue 627). Pure. */

const PLACE = { x: "East (x)", y: "North (y)" };

export const TITLES = {
  depot: PLACE,
  stop: {
    ...PLACE,
    demand: "Demand",
    service: "Stay",
    earliest: "Not before",
    latest: "Not after",
  },
  vehicle: {
    start: "Starts at",
    end: "Ends at, if elsewhere",
    count: "How many",
    capacity: "Capacity",
    speed: "Speed, for each hour",
    earliest: "Leaves at or after",
    latest: "Back by",
    max_time: "Longest time out",
    max_distance: "Longest distance",
    fixed_cost: "Cost when it is used",
    distance_cost: "Cost of one distance unit",
    time_cost: "Cost of an hour out",
  },
};

/** The title of a setting of a part, by the part's type; `undefined` where the screen has none. */
export function titleOf(type: unknown, setting: string): string | undefined {
  const byType = new Map<unknown, object>(Object.entries(TITLES));
  return new Map<string, string>(Object.entries(byType.get(type) ?? {})).get(setting);
}
