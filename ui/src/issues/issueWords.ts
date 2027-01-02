/**
 * What an issue says on a screen: a sentence in the screen's own words, for every code that an
 * action of the interface can cause (spec 3 "Plain words"; issue 596). It is written from the
 * code, the path and the model, and only takes from the service's own message what those do not
 * hold, such as the limit that a value passes. Where that is not found, or a code has no sentence,
 * `issueWords` is `null` and the service's message is shown. The code, the path and the service's
 * message stay under "Details" either way.
 */
import type { Issue, Model } from "../api/types";
import { paramOf, shown, titled, valueAt } from "../canvas/model";
import { nounOf } from "../canvas/notations/registry";
import { own } from "../canvas/own";
import { opening, partsOf, placeOf } from "./place";
import { REQUESTS } from "./requestWords";
import { ofRouting, ROUTING } from "./routingWords";

export interface Words {
  text: string;
  hint?: string;
}

export interface Said {
  issue: Issue;
  model: Model | null;
  parts: readonly string[];
  /** The place in words, to stand within a sentence, and to begin one. */
  place: string;
  Place: string;
  /** The value there, as the file has it; `""` where there is none. */
  value: string;
  /** Whose issue it is: a block, a decision, a limit. */
  owner: string;
}

export type Write = (said: Said) => Words | null;

/** Two settings of which one is needed: how each is asked for, and what stands in its place. */
export const ONE_OF_TWO: ReadonlyMap<string, { other: string; ask: (id: string) => string }> =
  new Map([
    [
      "interarrival",
      {
        other: "arrival_rate",
        ask: (id) =>
          `Say how often items arrive at ${id}: choose a distribution for Interarrival, or give an Arrival rate.`,
      },
    ],
    [
      "reorder_point",
      {
        other: "order_up_to",
        ask: (id) => `Say when ${id} orders: give a Reorder point, or an Order up to.`,
      },
    ],
    [
      "order_quantity",
      {
        other: "order_up_to",
        ask: (id) => `Say how much ${id} orders: give an Order quantity, or an Order up to.`,
      },
    ],
  ]);

const UNITS: Readonly<Record<string, string>> = {
  time: "Write a number and a unit: s, min, h or d, as in 1.5 min.",
  rate: "Write a number and a unit: per second, minute, hour or day, as in 30 1/h.",
};

/** What follows "it must be" in the service's message, where it holds no name from the file. */
function ruleOf({ issue }: Said): string | null {
  return /; it must (be [^';]+?|lie between [^';]+?)\.(?: |$)/.exec(issue.message)?.[1] ?? null;
}

/** "a time" or "a rate", where the service says that one is expected: the last thing it names,
 * since it may name the kind that the value has before. */
function takes({ issue }: Said): "time" | "rate" | null {
  const before = / is expected\b/.exec(issue.message)?.index;
  const last = issue.message
    .slice(0, before ?? 0)
    .split(/[;:,] | but | so /)
    .at(-1);
  const found = /\ba (time|rate)\b/.exec(last ?? "")?.[1];
  return found === "time" || found === "rate" ? found : null;
}

/** The first name the message quotes after `before`. */
function namedAfter({ issue }: Said, before: string): string | null {
  const at = issue.message.indexOf(`${before} '`);
  return at < 0 ? null : (/'([^']*)'/.exec(issue.message.slice(at))?.[1] ?? null);
}

/** What else the service says is expected, such as "a whole number". */
function expectedBy({ issue }: Said): string | null {
  return /(?:but|so|;) (an? [^';,]+?) is expected/.exec(issue.message)?.[1] ?? null;
}

/** In what case the issue holds, where it is not so of the model as it stands: the service names
 * the scenario, or the parameters at a bound that a search may give them. */
function caseOf({ message }: Issue): string {
  const found = /in scenario '([^']*)'(?: of experiment '([^']*)')?/.exec(message);
  const at = [...message.matchAll(/'([^']*)' at its '(value|min|max)'/g)].map(([, name, bound]) =>
    bound === "value" ? `${name} has its own value` : `${name} is at its ${titled(bound ?? "")}`,
  );
  const cases = [
    ...(found === null ? [] : [`in the scenario ${found[1]}${found[2] ? ` of ${found[2]}` : ""}`]),
    ...(at.length === 0 ? [] : [`when ${at.join(" and ")}`]),
  ];
  return cases.length === 0 ? "" : ` This is so ${cases.join(", ")}.`;
}

/** The value that the issue is about: of a parameter, the one it has in the issue's case. */
function heldBy({ message }: Issue, held: unknown): string {
  const id = paramOf(held);
  if (id === null) return shown(held);
  return / is ([^',;]+?)(?= in scenario | with (?:the parameters? )?')/.exec(message)?.[1] ?? id;
}

/** The name that is wrong: the text at the path, or the key that the path ends in. */
function nameAt({ parts, model }: Said): string {
  const last = parts.at(-1) ?? "";
  const held = valueAt(model, parts);
  if (last !== "id" && !/^\d+$/.test(last)) return last;
  return typeof held === "string" ? held : "";
}

const taken: Write = (said) => {
  const { parts, model, owner } = said;
  const name = nameAt(said);
  if (parts[3] === "routes" || parts[3] === "states") {
    return {
      text: `${owner} has the ${parts[3] === "routes" ? "route" : "state"} ${name} twice.`,
      hint: "Rename one of them, or remove it.",
    };
  }
  const noun =
    parts[0] === "sets"
      ? `member of ${parts[1]}`
      : parts[2] === "scenarios"
        ? "scenario"
        : nounOf(model?.domain, parts[0] ?? "");
  return {
    text: `Another ${noun} is already called ${name}.`,
    hint: "Give one of them another name.",
  };
};

const missing: Write = ({ parts, Place, place, owner }) => {
  const [list, , , setting = "", key] = parts;
  if (list !== "components") return { text: `${Place} is not set.`, hint: "Fill it in." };
  const pair = ONE_OF_TWO.get(setting);
  if (pair !== undefined && key === undefined) return { text: pair.ask(owner) };
  if (setting === "discipline") {
    return {
      text: `${owner} lets a more urgent item interrupt, and nothing says which is more urgent.`,
      hint: "Choose priority as its Discipline, or turn the interruption off.",
    };
  }
  if (setting === "repair_pool") {
    return {
      text: `${owner} puts its repairs first, and nothing says who does them.`,
      hint: "Choose a resource under Repaired by someone of, or clear the tick at Repairs go before other work.",
    };
  }
  if (setting === "weights" && key !== undefined) {
    return { text: `The route ${key} of ${owner} has no weight.`, hint: "Give it one." };
  }
  return { text: `Give ${place} a value.` };
};

/** The settings that hold expressions on an item (issue 1168). */
const OF_ITEMS: ReadonlySet<string> = new Set(["set", "service_factor", "time_factor"]);

const notAKey: Write = ({ parts, owner, value }) => {
  const [, , , setting = "", ...rest] = parts;
  if (setting === "keep") {
    return {
      text: `${owner} lets items keep ${value}, and takes none of its units.`,
      hint: `Add ${value} to its Units of each pool, or clear it under Keep after this step.`,
    };
  }
  const name = rest.at(-1) ?? setting;
  if (setting === "types" && rest.at(-2) === "setup_after") {
    const own = rest.at(-3);
    return own === name
      ? {
          text: `The type ${own} of ${owner} has a set-up time after itself.`,
          hint: "A unit that goes on with the same type needs no set-up: remove it.",
        }
      : {
          text: `The type ${own} of ${owner} has a set-up time after ${name}, which is not one of its types.`,
          hint: `Add the type ${name}, or remove the time.`,
        };
  }
  const ofRoute = { weights: "weight", matches: "match", conditions: "condition" };
  if (Object.hasOwn(ofRoute, setting) && rest.length === 1) {
    const what = ofRoute[setting as keyof typeof ofRoute];
    return {
      text: `${name} has a ${what}, and is not a route of ${owner}.`,
      hint: `Remove the ${what}, or add the route.`,
    };
  }
  return { text: `${owner} has no setting ${name}.`, hint: "Remove it, or correct its spelling." };
};

const wrongValue: Write = (said) => {
  const { Place, value, issue, parts } = said;
  if (/^The 'lower' of .* above its 'upper'/.test(issue.message)) {
    return {
      text: `The lower bound of the decision ${said.owner} is above its upper bound.`,
      hint: "Lower the one, or raise the other.",
    };
  }
  if (/^The 'set' of .* has no entry/.test(issue.message)) {
    return { text: `${said.owner} calculates nothing yet.`, hint: "Add an attribute to it." };
  }
  if (/^The 'types' of .* have no entry/.test(issue.message)) {
    return {
      text: `${said.owner} tells item types apart, and has none yet.`,
      hint: "Add a type, or remove the item types.",
    };
  }
  if (/so how many of its units an item needs is not clear/.test(issue.message)) {
    return {
      text: `${parts[4]} is both the Pool of ${said.owner} and among its Units of each pool.`,
      hint: "Clear the Pool, or remove it from the list.",
    };
  }
  const same = /^The item type '(.*)' of .* is told by the number (\S+), as '(.*)' already is/.exec(
    issue.message,
  );
  if (same !== null) {
    return {
      text: `The types ${same[1]} and ${same[3]} of ${said.owner} are both told by the number ${same[2]}.`,
      hint: "Give each type its own number.",
    };
  }
  if (value === "") return null;
  const rule = ruleOf(said);
  if (rule !== null) return { text: `${Place} is ${value}; it must ${rule}.` };
  const kind = takes(said);
  if (kind !== null) return { text: `${Place} takes a ${kind}, not ${value}.`, hint: UNITS[kind] };
  if (/^Every value in .* is 0/.test(issue.message)) {
    return { text: `Every weight of ${said.owner} is 0.`, hint: "Give a route a weight above 0." };
  }
  if (/ is (?:text, )?not a number/.test(issue.message)) {
    return { text: `${Place} takes a number, not ${value}.` };
  }
  const within = /, the 'end' \(.*\) is (not after the 'start'|after the end)/.exec(issue.message);
  if (within !== null) {
    return within[1] === "after the end"
      ? {
          text: `${Place} is after its period ends.`,
          hint: "End it earlier, or lengthen the period.",
        }
      : { text: `${Place} is not after its start.`, hint: "Make it end later." };
  }
  const expected = expectedBy(said);
  if (expected !== null && parts.at(-1) !== "expression") {
    return { text: `${Place} takes ${expected}, not ${value}.` };
  }
  const parameter = namedAfter(said, "refers to the parameter");
  if (parameter !== null) {
    return {
      text: `${Place} uses the parameter ${parameter}, which is too large a number.`,
      hint: "Use a number below 1.8e308.",
    };
  }
  return /beyond the largest number/.test(issue.message)
    ? { text: `${Place} is too large a number.`, hint: "Use a number below 1.8e308." }
    : null;
};

const wrongUnit: Write = (said) => {
  const { Place, place, value, issue } = said;
  if (/too large to be read/.test(issue.message)) {
    return { text: `${Place} is too large.`, hint: "Use a smaller number or a larger unit." };
  }
  const kind = takes(said);
  if (kind === null || value === "") return null;
  return issue.code === "E140"
    ? {
        text: `${Place} takes a ${kind}, and ${value} has another kind of unit.`,
        hint: UNITS[kind],
      }
    : { text: `${value} is not a ${kind} for ${place}.`, hint: UNITS[kind] };
};

const wrongBlock: Write = ({ Place, value, issue }) => {
  if (value === "") return null;
  return /no component has that id/.test(issue.message)
    ? { text: `${Place} names ${value}, which the model does not have.`, hint: "Choose another." }
    : { text: `${Place} names ${value}, which it cannot use.`, hint: "Choose one from its list." };
};

/** A line by the blocks it joins: "The line from till to exit". */
function lineOf({ model, parts }: Said): string {
  const end = (key: string) => shown(valueAt(model, ["connections", parts[1] ?? "", key]));
  const block = (text: string) => text.split(".")[0] || "nothing";
  return `The line from ${block(end("from"))} to ${block(end("to"))}`;
}

const wrongLine: Write = (said) => ({
  text: `${lineOf(said)} starts or ends where there is no block or no such side of it.`,
  hint: "Remove the line and draw it again.",
});

const noLine: Write = ({ parts, owner, value }) =>
  parts[3] === "routes"
    ? {
        text: `The route ${value} of ${owner} leads nowhere.`,
        hint: "Draw a line from it to another block, or remove the route.",
      }
    : {
        text: `${owner} leads nowhere: no line leaves it.`,
        hint: "Draw a line from it to another block or to a sink.",
      };

const outside: Write = ({ parts, place, owner, value, model }) => {
  if (parts[0] === "experiments") {
    const [, at = "", , option = "", , parameter = ""] = parts;
    const scenario = shown(valueAt(model, ["experiments", at, "scenarios", option, "id"]));
    return {
      text: `The scenario ${scenario} sets ${parameter} to ${value}, outside its Min and Max.`,
      hint: "Change the value, or the parameter's range.",
    };
  }
  if (parts[2] === "min") {
    return {
      text: `The Min of ${owner} is above its Max.`,
      hint: "Lower the one, or raise the other.",
    };
  }
  return {
    text: `The ${place}, ${value}, is outside its Min and Max.`,
    hint: "Change the value, or the range.",
  };
};

const noParameter: Write = (said) => {
  const [list, , kind, , , named] = said.parts;
  if (list === "experiments") {
    const [id, who] = kind === "scenarios" ? [named, "A scenario"] : [said.value, "The search"];
    return {
      text: `${who} names ${id}, which is not a parameter of the model.`,
      hint: `Add ${id} to the parameters, or take it out here.`,
    };
  }
  const id = namedAfter(said, "parameter") ?? paramOf(valueAt(said.model, said.parts));
  if (id === null) return null;
  return {
    text: `${said.Place} uses the parameter ${id}, which the model does not have.`,
    hint: `Add ${id} to the parameters, or choose another.`,
  };
};

const wrongParameter: Write = (said) => {
  const id = namedAfter(said, "parameter");
  if (id === null || said.parts[0] !== "components") return null;
  return {
    text: `${said.Place} cannot use the parameter ${id}, which holds another kind of value.`,
    hint: `Choose another parameter, or change the type or unit of ${id}.`,
  };
};

const distribution: Write = ({ Place, value, issue, parts, model }) => {
  // The distribution itself, which an item type holds further in (issue 1164).
  let deep = parts.length;
  while (deep > 4 && own(Object(valueAt(model, parts.slice(0, deep))), "dist") === undefined) {
    deep -= 1;
  }
  const of = placeOf(model, `/${parts.slice(0, deep).join("/")}`) ?? "";
  if (/is missing|has no 'dist'/.test(issue.message)) return { text: `${Place} is not set.` };
  if (/must be greater than zero/.test(issue.message)) {
    return { text: `${Place} is ${value}; it must be above zero.` };
  }
  if (/cannot be below zero/.test(issue.message)) {
    return { text: `${Place} is ${value}; a time cannot be below zero.` };
  }
  if (/is not a known distribution|is not a distribution/.test(issue.message)) {
    return { text: `${opening(of)} is not a distribution.`, hint: "Choose one from its list." };
  }
  if (/^In .* \(.*\) is (above|below) the '/.test(issue.message)) {
    return {
      text: `The numbers of ${of} are out of order.`,
      hint: "The min comes first, then the mode if it has one, then the max.",
    };
  }
  return /The 'values' of .* is empty/.test(issue.message)
    ? {
        text: `${opening(of)} has no values to draw from.`,
        hint: "List one, or choose a data file.",
      }
    : null;
};

const fromFile: Write = ({ parts, model, issue }) => {
  if (parts[0] !== "components") return null;
  const setting = placeOf(model, `/${parts.slice(0, 4).join("/")}`) ?? "";
  const reference = valueAt(model, parts.slice(0, parts.indexOf("data") + 1));
  const file = shown(own(Object(reference), "file"));
  const column = shown(own(Object(reference), "column"));
  if (file === "") return null;
  if (/is not in the project's data/.test(issue.message)) {
    return {
      text: `${opening(setting)} reads the file ${file}, which the project does not have.`,
      hint: "Import the file on the Data screen, or choose another.",
    };
  }
  if (parts.at(-1) === "file") {
    return {
      text: `${opening(setting)} reads the file ${file}, which has changed or cannot be read.`,
      hint: "Import the file again on the Data screen.",
    };
  }
  if (parts.at(-1) !== "column") return null;
  return /is not a column of/.test(issue.message)
    ? { text: `The file ${file} has no column ${column}.`, hint: "Choose one of its columns." }
    : {
        text: `The column ${column} of ${file} cannot be used for ${setting}.`,
        hint: "Its values must be numbers with the unit that the setting takes, and none of them missing. Choose another column, or correct the file and import it again.",
      };
};

const experiment: Write = (said) => {
  const { parts, Place, value, issue } = said;
  if (parts[2] === "warmup" && /not less than/.test(issue.message)) {
    return {
      text: `${Place} is as long as the run or longer, so nothing would be measured.`,
      hint: "Shorten it, or lengthen the run.",
    };
  }
  const rule = ruleOf(said)?.replace(/, both excluded$/, "") ?? null;
  if (rule !== null && value !== "") return { text: `${Place} is ${value}; it must ${rule}.` };
  const kind = takes(said) ?? (/such as '5 min'/.test(issue.message) ? "time" : null);
  if (value === "") return null;
  const expected = expectedBy(said);
  if (kind === null) {
    return expected === null ? null : { text: `${Place} takes ${expected}, not ${value}.` };
  }
  return { text: `${Place} takes a ${kind}, not ${value}.`, hint: UNITS[kind] };
};

const search: Write = ({ parts, value, issue }) => {
  if (parts[3] === "objective" || parts[3] === "objectives") {
    if (value !== "") {
      return {
        text: `The search asks for the objective ${value}, which the model does not have.`,
        hint: "Choose another, or add one first if the model has none.",
      };
    }
    return {
      text: "The search does not say what is best.",
      hint: "Choose its objective; add one first if the model has none.",
    };
  }
  if (parts[4] === undefined) {
    return {
      text: "The search has nothing to change.",
      hint: "Give a parameter a Min and a Max, and tick it here.",
    };
  }
  if (/ already names;/.test(issue.message)) {
    return { text: `The search changes ${value} twice.`, hint: "Remove one of them." };
  }
  return {
    text: `The search cannot change ${value}.`,
    hint: "It changes each parameter once, between its Min and its Max: give it both.",
  };
};

const metric: Write = ({ value, owner, parts, model }) => ({
  text: `A run does not measure ${value}, which the ${nounOf(model?.domain, parts[0] ?? "")} ${owner} asks for.`,
  hint: "Choose a metric from the list.",
});

const notADecision: Write = ({ parts, model }) => {
  const name = parts[0] === "objective" ? parts[2] : parts[3];
  if (parts[parts.length - 2] !== "linear" || name === undefined) return null;
  const where = placeOf(model, `/${parts.slice(0, parts[0] === "objective" ? 1 : 2).join("/")}`);
  return {
    text: `${opening(where ?? "the goal")} counts ${name}, which is not a decision.`,
    hint: "Add the decision, or take it out here.",
  };
};

const nothingToDecide: Write = ({ parts, owner }) =>
  parts[0] === "variables"
    ? {
        text: "The plan has no decisions, so there is nothing to choose.",
        hint: "Add a decision, such as how many chairs to make.",
      }
    : {
        text: `The limit ${owner} counts no decision, so it limits nothing.`,
        hint: "Give a decision a number in it, or remove the limit.",
      };

/** A table that lacks a number, or has one too many, and a set with no members. */
const notByMember: Write = (said) => {
  const [list, id = "", values, ...names] = said.parts;
  if (list === "sets") {
    return { text: `The set ${id} has no members yet.`, hint: "Add one under Sets." };
  }
  if (list !== "tables" || values !== "values") return null;
  const absent = namedAfter(said, "has no value for");
  if (absent !== null) {
    return {
      text: `The table ${id} has no number for ${[...names, absent].join(", ")}.`,
      hint: "Fill it in under Tables.",
    };
  }
  const set = namedAfter(said, "is not a member of the set");
  if (set === null) return null;
  return {
    text: `The table ${id} has numbers for ${names.at(-1)}, which is not a member of ${set}.`,
    hint: `Add it to ${set}, or take it out of the table in the model file.`,
  };
};

const overlap: Write = ({ parts, owner }) => {
  const what = own<string>({ shifts: "Shift", hours: "Opening" }, parts[3] ?? "") ?? "Piece";
  const place = Number(parts.at(-2)) + 1;
  return {
    text: `${what} ${place} of ${owner} overlaps another.`,
    hint: "Move or shorten one of them.",
  };
};

const states: Write = ({ parts, Place, owner, value }) => {
  if (parts[3] === "initial") {
    return parts[4] === undefined
      ? {
          text: `The starting numbers of ${owner} do not add up to its count.`,
          hint: "Change them, or the count; a state left out starts with none.",
        }
      : { text: `${parts[4]} is not a state of ${owner}.`, hint: "Remove it, or add the state." };
  }
  return value === ""
    ? null
    : { text: `${Place} names ${value}, which is not a state.`, hint: "Choose one of the states." };
};

/** The names of a loop, which the service lists with arrows between. */
const loop: Write = ({ Place, issue }) => {
  const names = [...issue.message.matchAll(/'([^']+)'(?= →|\.)/g)].map(([, name]) => name);
  const others = [...new Set(names)].join(", ");
  return {
    text: `${Place} depends on itself${others === "" ? "" : ` (${others})`}.`,
    hint: /before the first step/.test(issue.message)
      ? "Give a stock in the loop a starting value that does not use the others."
      : "Put a stock in the loop: its value is known at the start of each step.",
  };
};

/** A warning about a run's own numbers, which only the service's sentence holds; what to change is
 * named by its label. */
const ofNumbers: Write = ({ issue }) => ({
  text: issue.message,
  ...(issue.hint
    ? {
        hint: issue.hint
          .replaceAll("'time_step'", "Time step")
          .replaceAll("'warmup'", "the Settling-in time"),
      }
    : {}),
});

const unsolved: Write = ({ parts, issue }) => {
  const what = parts[0] === "trade_off" ? "several goals" : "a formula";
  if (/ together with /.test(issue.hint ?? "")) {
    return {
      text: "No solver in Ithax can take a formula together with several goals yet.",
      hint: "Take one of them out of the model.",
    };
  }
  const [solver] = issue.message.split(" ");
  const other = /to '([^']+)'/.exec(issue.hint ?? "")?.[1];
  if (other === undefined || !/^(trade_off|objective|constraints)$/.test(parts[0] ?? ""))
    return null;
  return {
    text: `The solver ${solver} cannot take ${what}, which this plan has.`,
    hint:
      what === "a formula" && other === "scip"
        ? "Take it out, or press Solve with SCIP."
        : `Take it out, or name the solver ${other} as the engine in the model file.`,
  };
};

const SENTENCES: Readonly<Record<string, Write>> = {
  ...REQUESTS,
  ...ROUTING,
  E110: taken,
  E111: (said) => ({
    text: `${nameAt(said)} cannot be a name here.`,
    hint: "Use lower-case letters, digits and _, and begin with a letter, as in till_2.",
  }),
  E112: (said) => ({
    text: `Ithax keeps the name ${nameAt(said)} for itself.`,
    hint: "Choose another name.",
  }),
  E121: notAKey,
  E122: missing,
  E123: wrongValue,
  E124: wrongBlock,
  E125: ({ value, owner, issue }) =>
    / twice\.$/.test(issue.message)
      ? { text: `${owner} names ${value} twice.`, hint: "Take one of them out." }
      : {
          text: `${owner} is the second block to set this for ${value}, which can have only one.`,
          hint: "Put both in one, or remove one.",
        },
  E130: wrongLine,
  E131: noLine,
  E132: (said) => ({
    text: `${lineOf(said)} is the second one from the same side.`,
    hint: "Remove one of them. To send items several ways, put a branch there.",
  }),
  E140: wrongUnit,
  E141: wrongUnit,
  E150: noParameter,
  E151: outside,
  E152: wrongParameter,
  E160: distribution,
  E161: wrongLine,
  E162: fromFile,
  E170: experiment,
  E171: search,
  E174: metric,
  E175: notADecision,
  E177: notByMember,
  E179: nothingToDecide,
  E197: ({ Place, parts }) =>
    parts.includes("expression")
      ? null
      : {
          text: `${Place} is too large to be counted exactly.`,
          hint: "Measure in a larger unit, such as thousands.",
        },
  E198: overlap,
  E401: ({ parts, Place }) => ({
    text:
      parts[2] === "warmup"
        ? `${Place} is not a whole number of record intervals.`
        : `${Place} does not fit a whole number of time steps, or the run length.`,
    hint: "Choose one that divides evenly.",
  }),
  E402: states,
  E403: (said) => {
    const name = namedAfter(said, "names");
    return name === null
      ? null
      : {
          text: `${said.Place} uses ${name}, which it cannot find in the model.`,
          hint: `Correct the name, or add ${name}. A parameter is written with $ before it.`,
        };
  },
  E404: ({ Place, issue, parts }) => {
    const at = /at character (\d+)/.exec(issue.message)?.[1];
    if (parts.includes("conditions")) {
      return {
        text: `${Place} cannot be read as a condition${at === undefined ? "" : `, from character ${at}`}.`,
        hint: "Compare two values, such as size > 10, and join more with and, or.",
      };
    }
    const isOfItems =
      parts.some((part) => OF_ITEMS.has(part)) || (parts[2] === "params" && parts[3] === "value");
    return {
      text: `${Place} cannot be read as a formula${at === undefined ? "" : `, from character ${at}`}.`,
      hint: `Use numbers, names and + - * / ^ with brackets, such as ${isOfItems ? "size * 2" : "0.1 * stock"}.`,
    };
  },
  E405: loop,
  E407: ({ Place }) => ({
    text: `${Place} is not a whole number of time steps.`,
    hint: "Choose a run length that the time step divides evenly.",
  }),
  E500: ({ owner, parts }) => ({
    text: `${owner} has both an Order up to and ${parts[3] === "multiples" ? "Multiples" : "an Order quantity"}, and can use only one.`,
    hint: "Clear one of them.",
  }),
  E501: ({ owner }) => ({
    text: `Order up to of ${owner} must be above its Reorder point.`,
    hint: "Raise the one, or lower the other.",
  }),
  W200: ({ owner }) => ({
    text: `No item can reach ${owner}: no lines lead to it from a source.`,
    hint: "Join it to a block that items pass through, or remove it.",
  }),
  W201: ({ owner }) => ({
    text: `More work comes to ${owner} than it can do, so its queue grows without end.`,
    hint: "Raise its Capacity, shorten the Service times, or send it less work.",
  }),
  W203: ({ owner, value }) => ({
    text: `${owner} takes down one unit of ${value} at a time; its other units keep working.`,
    hint: "To have each unit fail by itself, turn on Per unit.",
  }),
  W206: ({ owner, issue }) =>
    / asks for /.test(issue.message)
      ? {
          text: `A shift of ${owner} asks for more units than there are.`,
          hint: "Lower its capacity, or raise that of the block it is for.",
        }
      : {
          text: `The shifts of ${owner} never put every unit to work.`,
          hint: "Raise their capacity, or lower that of the block they are for.",
        },
  W207: ({ Place, issue }) => {
    const step = /of (\S+ (?:s|min|h|d)) or shorter/.exec(issue.hint ?? "")?.[1];
    return {
      text: `${Place} is long for how fast the model changes, so its numbers can be far off.`,
      hint: `Use ${step === undefined ? "a shorter one" : `${step} or shorter`}.`,
    };
  },
  W208: ({ owner, issue }) => ({
    text: `${owner} never stops its block: it waits for more failed units than can fail at once.`,
    hint: /'per_unit'/.test(issue.message)
      ? "Lower how many units must have failed, or turn on Per unit."
      : "Lower how many units must have failed, or raise the block's Capacity.",
  }),
  W209: ({ owner }) => ({
    text: `The experiment changes ${owner}, which nothing in the model uses.`,
    hint: `Use ${owner} in the setting it stands for, or take it out of the experiment.`,
  }),
  W210: ofNumbers,
  W212: ofNumbers,
  W213: (said) => {
    const { owner, parts } = said;
    if (parts[3] === "repair_pool") {
      const machine = /^The repair of '([^']*)'/.exec(said.issue.message)?.[1];
      // Where items wait, and the machines, this one too, whose repair waits.
      const waits = said.issue.message.matchAll(/(?:wait at |, and |: )'([^']*)'/g);
      const others = new Set([...waits].map(([, at]) => at).filter((at) => at !== machine));
      const where = others.size === 0 ? "" : `, at ${[...others].join(" or ")},`;
      return {
        text: `The repair of ${machine} can wait for ever: every unit of ${said.value} can be with items that wait${where} for ${machine} or what its items have.`,
        hint: "Choose another resource under Repaired by someone of, or have items give it back before the step where they wait.",
      };
    }
    if (parts[3] === "keep") {
      const waits = [...said.issue.message.matchAll(/wait at '([^']*)'/g)].map(([, at]) => at);
      return {
        text: `Items can stop for ever: each waits, at ${[...new Set(waits)].join(" or ")}, for what another keeps, and ${owner} is where they begin to keep ${said.value}.`,
        hint: "Take all the units at the first of these steps, or in the same order everywhere, or give them back before the step that waits.",
      };
    }
    const after = namedAfter(said, "next block, and");
    if (after === null) return null;
    const value = parts[3] === "pools" ? (parts[4] ?? "") : said.value;
    const [, units, shifts] =
      /'capacity' of (\S+) or more(, its shifts too)?/.exec(said.issue.hint ?? "") ?? [];
    const more = units === undefined ? "" : ` to ${units}`;
    return {
      text: `Items can stop for ever at ${owner}: a finished one keeps its ${value} while it waits for room, and ${after} needs ${value} too.`,
      hint: `Clear the Queue capacity of ${after}, so that items can always wait there, or raise the Capacity of ${value}${more}${shifts === undefined ? "" : ", and that of its shifts"}.`,
    };
  },
  W215: ({ owner, value, parts, issue }) =>
    parts[3] === "give_back"
      ? {
          text: `${owner} gives back ${value}, and no item that comes there keeps any.`,
          hint: `Tick ${value} under Keep after this step at an earlier server, or clear it here.`,
        }
      : {
          text: `Items keep ${value} after ${owner} and can reach ${/can reach '([^']*)'/.exec(issue.message)?.[1]} without giving it back: it comes free as they leave.`,
          hint: `At the last step that needs ${value}, tick it under Give back after this step.`,
        },
  W216: ({ owner, parts, issue }) => {
    const shift = /of which at most (\S+) are at work/.exec(issue.message)?.[1];
    const has =
      shift === undefined ? "which has fewer" : `of which its shifts have ${shift} at most`;
    return {
      text: `An item at ${owner} needs ${/needs (\S+) units/.exec(issue.message)?.[1]} units of ${parts[4]}, ${has}, so none is ever served there.${caseOf(issue)}`,
      hint: `Raise the Capacity of ${shift === undefined ? "" : "the shifts of "}${parts[4]}, or ask for fewer of its units.`,
    };
  },
  W214: ({ owner, issue }) => {
    const found = / over (\S+ [a-z]+).*? but (.*) repeats every (\S+ [a-z]+):/.exec(issue.message);
    const [, length, alone] = /to (\S+ [a-z]+)(?:,| (to cover))/.exec(issue.hint ?? "") ?? [];
    if (found === null) return null;
    const [, over, what = "", every] = found;
    const name = /'([^']*)'$/.exec(what)?.[1];
    const who = what.startsWith("schedule")
      ? `the shifts of ${name}`
      : what.startsWith("opening-hours")
        ? `the hours of ${name}`
        : `the arrivals at ${name}`;
    return {
      text: `The results of ${owner} cover ${over}, but ${who} repeat every ${every}, so some hours count more often than others.`,
      hint:
        length === undefined
          ? "Give a Run length that covers whole repeats of them."
          : alone === undefined
            ? `Set the Run length to ${length}, so that every hour counts equally.`
            : `Set the Run length to ${length} for these; no run of up to a year fits everything in the model that repeats.`,
    };
  },
  W211: () => ({
    text: "Other plans are just as good; this is one of them.",
    hint: "To prefer one, add a small cost or a limit that tells them apart.",
  }),
  W520: ({ owner }) => ({
    text: `The numbers of the limit ${owner} are very far apart in size, so the best plan may be missed.`,
    hint: "Where a large number only means no limit, use the smallest that still leaves room.",
  }),
  W521: ({ owner }) => ({
    text: `The formula of the limit ${owner} names one member, and every limit it stands for reads that same one.`,
    hint: "Write the decision's name alone to read each limit's own member, or keep this if one is meant for all.",
  }),
  W202: ({ place }) => ({
    text: `Many of the times drawn for ${place} fall below zero and count as zero.`,
    hint: "Choose lognormal, which is never below zero, or a smaller sd.",
  }),
  W204: ({ parts }) =>
    parts[0] === "components"
      ? {
          text: "The model is empty, so a run has nothing to do.",
          hint: "Add a first block: a source, a server and a sink in a line are enough to run.",
        }
      : null,
  W500: ({ owner }) => ({
    text: `Every rate of ${owner} is 0, so no items arrive.`,
    hint: "Give at least one piece a rate above 0.",
  }),
  E523: unsolved,
  W501: ({ value, owner, issue }) => {
    // The setting may be an expression that names it among others.
    const name = /^No block gives the attribute '(.*?)' that the '/.exec(issue.message)?.[1];
    return {
      text: `No block gives the attribute ${name ?? value} that ${owner} looks at, so every item counts as 0.`,
      hint: "Add it to a source's Attributes or to an assign block, or correct its spelling.",
    };
  },
};

/** The codes that have a sentence of the interface's. */
export const WORDED: readonly string[] = Object.keys(SENTENCES);

export function issueWords(issue: Issue, model: Model | null = null): Words | null {
  const write = own<Write>(SENTENCES, issue.code);
  if (write === undefined) return null;
  const parts = partsOf(issue.path);
  const place = placeOf(model, issue.path, issue.component);
  const isRequest = own(REQUESTS, issue.code) !== undefined;
  if (place === null && !isRequest && !PLACELESS.has(issue.code)) return null;
  const [list = "", at = ""] = parts;
  const id = issue.component ?? valueAt(model, [list, at, "id"]);
  const said: Said = {
    issue,
    model,
    parts,
    place: place ?? "",
    Place: opening(place ?? ""),
    value: heldBy(issue, valueAt(model, parts)),
    owner: typeof id === "string" ? id : list === "parameters" ? at : "",
  };
  const words = ofRouting(said) ?? write(said);
  if (words === null || NAMELESS.test(`${words.text} ${words.hint ?? ""}`)) return null;
  const where = words.text === issue.message ? "" : caseOf(issue);
  return where === "" ? words : { ...words, text: words.text + where };
}

/** A sentence whose name or value is not known, as where a run's own warning has no model. */
const NAMELESS = / {2}| [.,;:](?: |$)|^ |\bfrom nothing to nothing\b/;

/** The codes whose sentences do not need the place in words. */
const PLACELESS: ReadonlySet<string> = new Set([
  "E130",
  "E132",
  "E150",
  "E161",
  "E171",
  "E179",
  "E523",
  "E550",
  "W550",
  "W204",
  "W210",
  "W212",
]);

/** The model that each issue was found in, which the screen's may have left behind. */
const FOUND_IN = new WeakMap<Issue, Model>();

export function foundIn(model: Model | null, issues: Issue[]): Issue[] {
  if (model !== null) for (const issue of issues) FOUND_IN.set(issue, model);
  return issues;
}

export const modelOf = (issue: Issue): Model | null => FOUND_IN.get(issue) ?? null;

/** What to show of `issue`: the interface's sentence, else the service's own. */
export function wordsOf(issue: Issue, model: Model | null): Words {
  return (
    issueWords(issue, FOUND_IN.get(issue) ?? model) ?? {
      text: issue.message,
      ...(issue.hint ? { hint: issue.hint } : {}),
    }
  );
}
