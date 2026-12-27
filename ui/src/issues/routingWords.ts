/**
 * What the issues of a routing model say on a screen (issues 596 and 627;
 * `docs/specs/domains/routing.md` "What is refused"), by the titles of its screen's fields
 * (`placeOf`).
 */

import type { Issue, Model } from "../api/types";
import { components } from "../canvas/model";
import { counted } from "../components/counts";
import type { Said, Words, Write } from "./issueWords";
import { partsOf } from "./place";

/** The two tables of ways, by what they give. */
const WAYS: Readonly<Record<string, string>> = { distance_to: "distance", time_to: "time" };

/** The stops that one plan takes, as the service has them (`MAX_STOPS`). */
const MOST_STOPS = "1,000";

/** An issue of any model that says more of a routing one; `null` where it does not. */
export function ofRouting(said: Said): Words | null {
  const { issue, parts, place, Place, value, owner, model } = said;
  if (waitsForDepot(issue, model)) return { text: `${owner} needs a depot to start at: add one.` };
  const [, , , setting = "", to = ""] = parts;
  const way = WAYS[setting];
  if (way !== undefined && to !== "" && issue.code === "E122") {
    return {
      text: `The ${way} from ${owner} to ${to} is not given, and the other table has that way.`,
      hint: "Give it in the model file or with an assistant, or take it out of the other table.",
    };
  }
  if (way !== undefined && to !== "" && issue.code === "E124") {
    if (!/no component has that id/.test(issue.message)) {
      return {
        text: `${owner} gives a ${way} to ${to}, which is neither a depot nor a stop.`,
        hint: `Take the ${way} out in the model file or with an assistant.`,
      };
    }
    return {
      text: `${owner} gives a ${way} to ${to}, which the model does not have.`,
      hint: `Add ${to}, or take the ${way} out in the model file or with an assistant.`,
    };
  }
  if (way !== undefined && / a way to itself that is not 0/.test(issue.message)) {
    return { text: `${owner} gives a ${way} to itself.`, hint: "Take it out, or make it 0." };
  }
  const isTimeOfDay = setting === "earliest" || setting === "latest";
  if (isTimeOfDay && value !== "" && /\ba time (?:with a unit )?is expected/.test(issue.message)) {
    return { text: `${value} is not a time of day for ${place}.`, hint: "Write it as 8:30." };
  }
  const size = / is too (small|large) to plan with/.exec(issue.message)?.[1];
  return size === undefined
    ? null
    : {
        text: `${Place} is too ${size} to plan with.`,
        ...(issue.hint ? { hint: issue.hint } : {}),
      };
}

/** Whether a vehicle has no start because there is no depot to choose. The service says that a depot
 * is lacking (E550) only once every vehicle has its start. */
function waitsForDepot({ code, path }: Issue, model: Model | null): boolean {
  const [list, index, part, setting, ...rest] = partsOf(path);
  if (code !== "E122" || list !== "components" || part !== "params") return false;
  if (setting !== "start" || rest.length > 0) return false;
  const all = components(model);
  return all[Number(index)]?.type === "vehicle" && !all.some(({ type }) => type === "depot");
}

/** "a depot and a stop": what a routing model needs and has none of; `null` of another issue. */
export function lackingParts(issue: Issue, model: Model | null): string | null {
  if (waitsForDepot(issue, model)) return "a depot";
  const { code, message } = issue;
  return code === "E550" ? (/needs (an? [^'.]+)\./.exec(message)?.[1] ?? null) : null;
}

export const ROUTING: Readonly<Record<string, Write>> = {
  E550: ({ issue, model }) => {
    const parts = lackingParts(issue, model);
    return parts === null ? null : { text: `There is nothing to plan yet: add ${parts}.` };
  },
  E551: ({ model }) =>
    model === null
      ? null
      : {
          text: `The model has ${counted(components(model).filter(({ type }) => type === "stop").length)} stops, and one plan takes ${MOST_STOPS} at most.`,
          hint: "Split the stops, by area or by day, into models of their own.",
        },
  E552: ({ owner, issue }) =>
    /^The window/.test(issue.message)
      ? {
          text: `"Not after" of ${owner} is earlier than its "Not before".`,
          hint: 'Make the one later, or the other earlier. An empty "Not before" is 0:00.',
        }
      : {
          text: `"Back by" of ${owner} is not later than its "Leaves at or after".`,
          hint: 'Make the one later, or the other earlier. An empty "Leaves at or after" is 0:00.',
        },
  E553: () => ({
    text: "No vehicle costs anything, so every plan is as good as another.",
    hint: "Give a vehicle a cost: of one distance unit, of an hour out, or when it is used.",
  }),
  E554: ({ issue }) => {
    const [from, to] = [...issue.message.matchAll(/'([^']*)'/g)].map(([, name]) => name);
    return from === undefined || to === undefined
      ? null
      : {
          text: `No way leads from ${from} to ${to}${/ and [\d,]+ more/.exec(issue.message)?.[0] ?? ""}, not through other places either.`,
          hint: "Give the ways that are missing in the model file or with an assistant.",
        };
  },
  W550: ({ owner, parts }) =>
    parts.length > 1
      ? {
          text: `No vehicle can carry the demand of ${owner}, so there is no plan.`,
          hint: "Split the stop in two, or add a larger vehicle.",
        }
      : {
          text: "The stops ask for more than all the vehicles carry, so there is no plan.",
          hint: 'Each vehicle makes one route: raise "How many" there are, or their "Capacity".',
        },
};
