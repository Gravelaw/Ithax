/** What a run is called where runs are listed: when it was started, and how much it is (issue
 * 592). Its id is for the files. */
import type { Run } from "../api/types";
import { counted, plural } from "../components/counts";
import { whenText } from "../results/display";

/** Each run's time to the minute, with the seconds where two share a minute, and a number where
 * two share a second, as a chain and its first model do. */
export function runNames(runs: readonly Run[]): ReadonlyMap<string, string> {
  const times = new Map<string, number>();
  for (const { created } of runs) {
    times.set(whenText(created), (times.get(whenText(created)) ?? 0) + 1);
  }
  const given = new Map<string, number>();
  return new Map(
    runs.map(({ run_id, created }) => {
      const time = whenText(created);
      const name = (times.get(time) ?? 0) > 1 ? `${time}:${secondsOf(created)}` : time;
      const same = (given.get(name) ?? 0) + 1;
      given.set(name, same);
      return [run_id, same > 1 ? `${name} (${counted(same)})` : name];
    }),
  );
}

function secondsOf(iso: string): string {
  const seconds = new Date(iso).getSeconds();
  return Number.isNaN(seconds) ? "" : String(seconds).padStart(2, "0");
}

/** "2 options, 30 repeat runs each"; "" for a run that does not say. */
export function sizeText({ size, chain, experiment_id }: Run): string {
  if (chain) return plural(chain.members.length, "model");
  if (!size) return experiment_id === null ? "one plan" : "";
  if (size.search) {
    return size.scenarios > 1
      ? `a search for each of ${counted(size.scenarios)} options`
      : "a search";
  }
  if (size.replications === null) {
    return size.scenarios > 1 ? plural(size.scenarios, "option") : "one run";
  }
  const each = plural(size.replications, "repeat run");
  return size.scenarios > 1 ? `${plural(size.scenarios, "option")}, ${each} each` : each;
}
