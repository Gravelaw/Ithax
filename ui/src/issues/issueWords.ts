/**
 * What an issue says on a screen: a sentence in the screen's own words, for every code that an
 * action of the interface can cause (spec 3 "Plain words"; issue 596). It is written from the
 * code, the path and the model, and only takes from the service's own message what those do not
 * hold, such as the limit that a value passes. Where that is not found, or a code has no sentence,
 * `issueWords` is `null` and the service's message is shown. The code, the path and the service's
 * message stay under "Details" either way.
 */
import type { Issue, Model } from "../api/types";
import { paramOf, shown, valueAt } from "../canvas/model";
import { nounOf } from "../canvas/notations/registry";
import { own } from "../canvas/own";
import { opening, partsOf, placeOf } from "./place";
import { REQUESTS } from "./requestWords";

export interface Words {
  text: string;
  hint?: string;
}

interface Said {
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

type Write = (said: Said) => Words | null;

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
  ]);

const UNITS: Readonly<Record<string, string>> = {
  time: "Write a number and a unit: s, min, h or d, as in 1.5 min.",
  rate: "Write a number and a unit: per second, minute, hour or day, as in 30 1/h.",
};

/** What follows "it must be" in the service's message, where it holds no name from the file. */
function ruleOf({ issue }: Said): string | null {
  return /; it must (be [^';]+?|lie between [^';]+?)\.(?: |$)/.exec(issue.message)?.[1] ?? null;
}

/** "a time" or "a rate", where the service says that one is expected. */
function takes({ issue }: Said): "time" | "rate" | null {
  const found = /\ba (time|rate)\b[^:;]* is expected/.exec(issue.message)?.[1];
  return found === "time" || found === "rate" ? found : null;
}

/** The first name the message quotes after `before`. */
function namedAfter({ issue }: Said, before: string): string | null {
  const at = issue.message.indexOf(`${before} '`);
  return at < 0 ? null : (/'([^']*)'/.exec(issue.message.slice(at))?.[1] ?? null);
}

const missing: Write = ({ parts, Place, place, owner }) => {
  const [list, , , setting = "", key] = parts;
  if (list !== "components") return { text: `${Place} is not set.`, hint: "Fill it in." };
  const pair = ONE_OF_TWO.get(setting);
  if (pair !== undefined && key === undefined) return { text: pair.ask(owner) };
  if (setting === "weights" && key !== undefined) {
    return { text: `The route ${key} of ${owner} has no weight.`, hint: "Give it one." };
  }
  return { text: `Give ${place} a value.` };
};

const notAKey: Write = ({ parts, owner }) => {
  const [, , , setting = "", ...rest] = parts;
  const name = rest.at(-1) ?? setting;
  if (setting === "weights") {
    return {
      text: `${name} has a weight, and is not a route of ${owner}.`,
      hint: "Remove the weight, or add the route.",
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
  if (value === "") return null;
  const rule = ruleOf(said);
  if (rule !== null) return { text: `${Place} is ${value}; it must ${rule}.` };
  const kind = takes(said);
  if (kind !== null) return { text: `${Place} takes a ${kind}, not ${value}.`, hint: UNITS[kind] };
  if (/^Every value in .* is 0/.test(issue.message)) {
    return { text: `Every weight of ${said.owner} is 0.`, hint: "Give a route a weight above 0." };
  }
  if (/ is text, not a number/.test(issue.message)) {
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
  const expected = /(?:but|so|;) (an? [^';]+?) is expected/.exec(issue.message)?.[1];
  if (expected !== undefined && parts.at(-1) !== "expression") {
    return { text: `${Place} takes ${expected}, not ${value}.` };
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
  const of = placeOf(model, `/${parts.slice(0, 4).join("/")}`) ?? "";
  if (/is missing|has no 'dist'/.test(issue.message)) return { text: `${Place} is not set.` };
  if (/must be greater than zero/.test(issue.message)) {
    return { text: `${Place} is ${value}; it must be above zero.` };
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
        text: `The column ${column} of ${file} does not fit ${setting}.`,
        hint: "Choose another column, or import the file again with the right unit.",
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
  return kind === null || value === ""
    ? null
    : { text: `${Place} takes a ${kind}, not ${value}.`, hint: UNITS[kind] };
};

const search: Write = ({ parts, value }) => {
  if (parts[3] === "objective" || parts[3] === "objectives") {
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

const overlap: Write = ({ parts, owner }) => {
  const isShift = parts[3] === "shifts";
  const place = Number(parts.at(-2)) + 1;
  return {
    text: `${isShift ? "Shift" : "Piece"} ${place} of ${owner} overlaps another.`,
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
    hint: "Put a stock in the loop: its value is known at the start of each step.",
  };
};

const SENTENCES: Readonly<Record<string, Write>> = {
  ...REQUESTS,
  E110: ({ value, parts, model }) => ({
    text: `Another ${parts[2] === "scenarios" ? "scenario" : nounOf(model?.domain, parts[0] ?? "")} is already called ${value}.`,
    hint: "Give one of them another name.",
  }),
  E111: ({ value, parts }) => ({
    text: `${value || (parts[1] ?? "This")} cannot be a name here.`,
    hint: "Use lower-case letters, digits and _, and begin with a letter, as in till_2.",
  }),
  E112: ({ value }) => ({
    text: `Ithax keeps the name ${value} for itself.`,
    hint: "Choose another name.",
  }),
  E121: notAKey,
  E122: missing,
  E123: wrongValue,
  E124: wrongBlock,
  E125: ({ value, owner }) => ({
    text: `${owner} is the second of its kind for ${value}, which can have only one.`,
    hint: "Put both in one, or remove one.",
  }),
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
  E404: ({ Place, issue }) => {
    const at = /at character (\d+)/.exec(issue.message)?.[1];
    return {
      text: `${Place} cannot be read as a formula${at === undefined ? "" : `, from character ${at}`}.`,
      hint: "Use numbers, names and + - * / ^ with brackets, such as 0.1 * stock.",
    };
  },
  E405: loop,
  E407: ({ Place }) => ({
    text: `${Place} is not a whole number of time steps.`,
    hint: "Choose a run length that the time step divides evenly.",
  }),
  E500: ({ owner }) => ({
    text: `${owner} has both an Order up to and Multiples, and can use only one.`,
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
  W208: ({ owner }) => ({
    text: `${owner} never stops its block: it waits for more failed units than can fail at once.`,
    hint: "Lower how many units must have failed, or turn on Per unit.",
  }),
  W209: ({ owner }) => ({
    text: `The experiment changes ${owner}, which nothing in the model uses.`,
    hint: `Use ${owner} in the setting it stands for, or take it out of the experiment.`,
  }),
  W211: () => ({
    text: "Other plans are just as good; this is one of them.",
    hint: "To prefer one, add a small cost or a limit that tells them apart.",
  }),
  W520: ({ owner }) => ({
    text: `The numbers of ${owner || "the goal"} are very far apart in size, so the best plan may be missed.`,
    hint: "Where a large number only means no limit, use the smallest that still leaves room.",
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
  W501: ({ value, owner }) => ({
    text: `No source gives the attribute ${value} that ${owner} looks at, so every item counts as 0.`,
    hint: "Add it to a source's Attributes, or correct its spelling.",
  }),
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
  const id = valueAt(model, [list, at, "id"]);
  return write({
    issue,
    model,
    parts,
    place: place ?? "",
    Place: opening(place ?? ""),
    value: shown(valueAt(model, parts)),
    owner: typeof id === "string" ? id : list === "parameters" ? at : (issue.component ?? ""),
  });
}

/** The codes whose sentences do not need the place in words. */
const PLACELESS: ReadonlySet<string> = new Set([
  "E130",
  "E132",
  "E150",
  "E161",
  "E171",
  "E179",
  "W204",
]);

/** What to show of `issue`: the interface's sentence, else the service's own. */
export function wordsOf(issue: Issue, model: Model | null): Words {
  return (
    issueWords(issue, model) ?? {
      text: issue.message,
      ...(issue.hint ? { hint: issue.hint } : {}),
    }
  );
}
