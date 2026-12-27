import { describe, expect, it } from "vitest";
import type { Issue, Model, SettingDescription } from "../api/types";
import componentTypes from "../test/component-types.json";
import { issue } from "../test/fakes";
import worded from "../test/worded-issues.json";
import { issueWords, ONE_OF_TWO, WORDED, type Words, wordsOf } from "./issueWords";
import { partsOf } from "./place";

interface Case {
  base: string;
  set: Record<string, unknown>;
  remove: string[];
  issues: Issue[];
}

const BASES = worded.bases as unknown as Record<string, Model>;
const CASES = worded.cases as unknown as Case[];

/** The model of a case: its base with some places set and some removed. */
function broken({ base, set, remove }: Case): Model {
  const model = structuredClone(BASES[base]) as unknown as Record<string, unknown>;
  const holder = (path: string): [Record<string, unknown>, string] => {
    const parts = partsOf(path);
    const last = parts.pop() ?? "";
    let held = model;
    for (const part of parts) {
      held[part] ??= {};
      held = held[part] as Record<string, unknown>;
    }
    return [held, last];
  };
  for (const [path, value] of Object.entries(set)) {
    const [held, last] = holder(path);
    held[last] = structuredClone(value);
  }
  for (const path of remove) {
    const [held, last] = holder(path);
    if (Array.isArray(held)) held.splice(Number(last), 1);
    else delete held[last];
  }
  return model as unknown as Model;
}

const SAID = CASES.flatMap((one) => {
  const model = broken(one);
  return one.issues.map((found) => ({ found, words: issueWords(found, model) }));
});
/** What a main text never holds: a path, a code, a quoted key, or the gap of an empty name. */
const WRONG =
  /\/\w+\/|\b[EW]\d{3}\b|'(?!s )|\bspec\b|undefined|\[object|[{}]| {2}| [,.;:]|^[a-z]\w* of |\bparams\b/;

function said(code: string, message: string, path = ""): Words | null {
  return issueWords(issue(code, message, path));
}

describe("an issue in the screen's words", () => {
  it("has a sentence for every issue that a broken model of the service's gives", () => {
    expect(SAID.length).toBeGreaterThan(120);
    const without = SAID.filter(({ words }) => words === null).map(({ found }) => found.message);
    expect(without).toEqual([]);
  });

  it("holds no path, code, quoted key or empty name, without its model either", () => {
    const wrong = SAID.flatMap(({ found, words }) =>
      [words, issueWords(found)].flatMap((said) => [said?.text ?? "", said?.hint ?? ""]),
    ).filter((text) => WRONG.test(text));
    expect(wrong.join("\n")).toBe("");
  });

  // Each sentence was read beside the service's message: read a line that changes here the same
  // way, and then write the file with `npx vitest run src/issues -u`.
  it("says of each what the service says", async () => {
    const lines = SAID.map(({ found, words }) =>
      [
        `${found.code} ${found.path}`,
        `  service: ${found.message}`,
        `  screen:  ${words?.text} ${words?.hint ?? ""}`.trimEnd(),
      ].join("\n"),
    );
    await expect(`${[...new Set(lines)].join("\n")}\n`).toMatchFileSnapshot(
      "../test/worded-issues.txt",
    );
  });

  it("says what is wrong and what to do", () => {
    const all = new Set(SAID.map(({ words }) => `${words?.text} ${words?.hint ?? ""}`.trim()));
    for (const text of [
      "Say how often items arrive at arrivals: choose a distribution for Interarrival, or give an Arrival rate.",
      "Capacity of till is 0; it must be at least 1.",
      "Capacity of till takes a whole number, not 2.5.",
      "2min is not a time for mean of service of till. Write a number and a unit: s, min, h or d, as in 1.5 min.",
      "The route leave of split leads nowhere. Draw a line from it to another block, or remove the route.",
      "The scenario more sets tills to 9, outside its Min and Max. Change the value, or the parameter's range.",
      "Settling-in time of base is as long as the run or longer, so nothing would be measured. Shorten it, or lengthen the run.",
      "The lower bound of the decision chairs is above its upper bound. Lower the one, or raise the other.",
      "The plan has no decisions, so there is nothing to choose. Add a decision, such as how many chairs to make.",
      "Rate of infusion depends on itself (infusion). Put a stock in the loop: its value is known at the start of each step.",
    ]) {
      expect(all).toContain(text);
    }
  });

  it("names a run's block without its model, as a warning kept with the run has none", () => {
    const kept = { ...issue("W200", "m", "/components/2", "h"), component: "exit" };
    expect(issueWords(kept)?.text).toMatch(/^No item can reach exit:/);
  });

  it("asks for each setting that another may stand in for by both their names", () => {
    const types = Object.values(componentTypes) as { settings: SettingDescription[] }[];
    const pairs = types.flatMap(({ settings }) =>
      settings.flatMap(({ name, required_unless: other }) => (other ? [[name, other]] : [])),
    );
    expect(pairs.length).toBeGreaterThan(2);
    expect([...ONE_OF_TWO].map(([name, { other }]) => [name, other])).toEqual(pairs);
  });
});

describe("a refused request in the screen's words", () => {
  it("says why an edit was refused", () => {
    const refused = "Edit 0 cannot be applied: ";
    const why = (text: string) => said("E180", refused + text, "/edits/0")?.text;
    expect(why("The model already has a component 'till'.")).toBe("till is already in use.");
    expect(
      why("The parameter 'tills' is used by 'till' (its 'capacity' setting), so it cannot be."),
    ).toBe("tills cannot be removed: till uses it.");
    expect(why("The model has no component 'pump'.")).toMatch(/no longer in the model/);
    expect(why("The path '/x' cannot be followed.")).toMatch(/does not fit the model/);
  });

  it("names a form's field, and a setting", () => {
    expect(said("E184", "The request field 'name' is empty.", "/name")).toEqual({
      text: "Name is empty.",
      hint: "Fill it in.",
    });
    const idle = "The setting 'idle_minutes' must be a whole number from 1 to 1440.";
    expect(said("E184", idle, "/idle_minutes")?.text).toBe(
      "Idle minutes must be a whole number from 1 to 1440.",
    );
  });

  it("has a sentence for the refusals that need no more", () => {
    for (const code of ["E172", "E173", "E181", "E182", "E187"]) {
      expect(WORDED).toContain(code);
      expect(said(code, "The engine 'x' refused /y.")?.text).not.toMatch(/['/]/);
    }
  });

  it("shows the service's own message where it has none", () => {
    const gone = issue("E185", "There is no folder '/x'.", "", "Check it.");
    expect(wordsOf(gone, null)).toEqual({ text: gone.message, hint: "Check it." });
  });
});

it("says how many stops a routing model has, and how many one plan takes", () => {
  const stops = Array.from({ length: 1502 }, (_, at) => ({ id: `s${at}`, type: "stop" }));
  const model = { domain: "routing", components: stops } as unknown as Model;
  const found = issue("E551", "'s1000' is one stop too many.", "/components/1000");
  expect(issueWords(found, model)?.text).toBe(
    "The model has 1,502 stops, and one plan takes 1,000 at most.",
  );
});
