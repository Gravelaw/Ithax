/**
 * What a refused request says on a screen (issue 596): a request has no place in the model, so
 * its sentence comes from the code and from what the service says of it. The refusals of a file, a
 * folder and a run that is gone (E185, E186, E188, E189) name what the user knows, and are shown
 * as the service writes them.
 */
import { titled } from "../canvas/model";
import type { Words } from "./issueWords";

interface Refused {
  issue: { message: string };
  parts: readonly string[];
}

/** Why an edit was refused, by how the service says it; the names are the user's own. */
const EDITS: readonly (readonly [RegExp, (...names: string[]) => Words])[] = [
  [
    /already has (?:a|an) (\w+) '([^']*)'/,
    (_kind, name) => ({
      text: `${name} is already in use.`,
      hint: "Choose a name that nothing else has.",
    }),
  ],
  [
    /parameter '([^']*)' is used by '([^']*)'/,
    (name, user) => ({
      text: `${name} cannot be removed: ${user} uses it.`,
      hint: "Give each place that uses it a value first.",
    }),
  ],
  [
    /has no (component|parameter|experiment|scenario|connection)\b/,
    () => ({
      text: "What this would change is no longer in the model.",
      hint: "Someone or something else changed the model. Look at it again, then repeat the change.",
    }),
  ],
];

const change = ({ issue }: Refused): Words => {
  for (const [reason, say] of EDITS) {
    const found = reason.exec(issue.message);
    if (found !== null) return say(...found.slice(1));
  }
  // The service's own reason, where it is in words and not a place in the file.
  const why = issue.message.replace(/^Edit \d+ cannot be applied: /, "");
  if (!/'\/|'[a-z]+(_[a-z]+)*' is not|schema/.test(why)) return { text: titled(why) };
  return {
    text: "This change does not fit the model, so nothing was changed.",
    hint: "The reason is under Details.",
  };
};

/** A form's fields, by the name that the service gives each. */
const FIELDS: ReadonlyMap<string, string> = new Map([
  ["name", "Name"],
  ["path", "Folder"],
  ["domain", "Kind of model"],
  ["template", "Template"],
  ["target", "Run on"],
]);

const form = ({ issue, parts }: Refused): Words | null => {
  const [first = "", ...inside] = parts;
  if (first === "edits") return change({ issue, parts });
  if (first === "experiment_id") {
    if (/has no experiment '/.test(issue.message)) {
      return {
        text: "The chosen experiment is no longer in the model.",
        hint: "Choose another under Run options.",
      };
    }
    return { text: "The run needs an experiment.", hint: "Choose one under Run options." };
  }
  if (first === "path" && /not a full path/.test(issue.message)) {
    return {
      text: "Give the folder's full path.",
      hint: "It starts at the drive or at /, such as /home/me/projects/shop.",
    };
  }
  const setting = /^The setting '[^']+' must be ([^']+)\.$/.exec(issue.message)?.[1];
  if (setting !== undefined) {
    const name = (parts.at(-1) ?? "").replaceAll("_", " ");
    return {
      text: `${titled(name)} must be ${setting}.`,
      hint: "Leave the field empty for the usual value.",
    };
  }
  const label = inside.length === 0 ? FIELDS.get(first) : undefined;
  if (label === undefined) return null;
  return /is empty|is missing/.test(issue.message)
    ? { text: `${label} is empty.`, hint: "Fill it in." }
    : { text: `${label} cannot be used as it is.`, hint: "Choose or type another." };
};

export const REQUESTS: Readonly<Record<string, (refused: Refused) => Words | null>> = {
  E172: ({ issue }) =>
    /remote host cannot run|not configured/.test(issue.message)
      ? {
          text: "The remote host cannot run this model now.",
          hint: 'Check it under Settings, "Remote host", or run on this computer.',
        }
      : {
          text: "This version of Ithax cannot run models there.",
          hint: 'Choose "This computer" under Run options.',
        },
  E173: () => ({
    text: "This kind of model cannot run at the chosen fidelity.",
    hint: "Choose Standard under Run options.",
  }),
  E180: change,
  E181: () => ({
    text: "The model was changed somewhere else in the meantime, so this change was not made.",
    hint: "Look at the model as it is now, then repeat the change.",
  }),
  E182: () => ({
    text: "This page is no longer signed in to Ithax.",
    hint: "Close it, and open Ithax again.",
  }),
  E184: form,
  E187: () => ({
    text: "Something went wrong inside Ithax.",
    hint: "Try again. If it goes wrong again, the log under Settings says more.",
  }),
};
