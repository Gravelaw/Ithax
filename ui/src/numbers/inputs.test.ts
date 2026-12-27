/** The places of the inputs, for the templates that ship and for models changed since (issue 599). */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { Model, Template, TemplateInput } from "../api/types";
import { filled, heldAt, heldWords, inputCommit, numberOf, typedOf } from "./inputs";

const TEMPLATES = join(__dirname, "..", "..", "..", "templates");
const ids = readdirSync(TEMPLATES);

function read(id: string): { template: Template; model: Model } {
  const of = (name: string) => JSON.parse(readFileSync(join(TEMPLATES, id, name), "utf8"));
  return { template: of("template.json"), model: of("model.json") };
}

const setting = (id: string, path: string): TemplateInput => ({
  label: "It is …",
  place: { edit: "set_setting", id, path },
});

const NO_ROWS = {} as Parameters<ReturnType<typeof inputCommit>["plan"]>[1];

/** The edits that typing `text` for `input` sends to `model`. */
function edits(model: Model, original: Model, input: TemplateInput, text: string, unit?: string) {
  const write = inputCommit(original, input, unit === undefined ? { text } : { unit }).plan(
    model,
    NO_ROWS,
  );
  return write?.kind === "edits" ? write.edits : write;
}

describe("the numbers a template asks for", () => {
  it.each(ids)("%s: each has one number to type, which one edit sets", (id) => {
    const { template, model } = read(id);
    const inputs = template.inputs ?? [];
    expect(inputs.length).toBeGreaterThan(1);
    for (const input of inputs) {
      const held = heldAt(model, model, input);
      const number = held && numberOf(model, held);
      expect(number, input.label).not.toBeNull();
      expect(typedOf(number?.value).text).toMatch(/^[\d.]+$/);
      expect(edits(model, model, input, "77")).toHaveLength(1);
      // The value there now is no change.
      expect(edits(model, model, input, typedOf(number?.value).text)).toBeNull();
    }
  });

  it("writes a distribution's number, in the unit typed or picked", () => {
    const { model } = read("coffee_shop");
    const input = setting("till", "/service");
    const at = { edit: "set_setting", id: "till", path: "/service/mean" };
    expect(edits(model, model, input, "3")).toEqual([{ ...at, value: "3 min" }]);
    expect(edits(model, model, input, "90 seconds")).toEqual([{ ...at, value: "90 s" }]);
    expect(edits(model, model, input, "", "h")).toEqual([{ ...at, value: "1.5 h" }]);
    // Text that is no number goes as typed, for the service to say what is wrong.
    expect(edits(model, model, input, "soon")).toEqual([{ ...at, value: "soon min" }]);
    expect(edits(model, model, input, " ")).toBeNull();
  });

  it("types a value again in the template's unit after one that was not read", () => {
    const { model } = read("coffee_shop");
    const input = setting("till", "/service");
    const now = structuredClone(model);
    const till = now.components?.find((each) => each.id === "till");
    if (till === undefined) throw new Error("no till");
    till.params = { ...till.params, service: { dist: "exponential", mean: "2 weeks" } };
    expect(edits(now, model, input, "14")).toEqual([
      { edit: "set_setting", id: "till", path: "/service/mean", value: "14 min" },
    ]);
  });

  it("writes the parameter that a setting has come to use", () => {
    const { model } = read("coffee_shop");
    expect(edits(model, model, setting("till", "/capacity"), "2")).toEqual([
      { edit: "set_parameter", id: "tills", value: 2 },
    ]);
  });

  it("finds a limit at its new place in the list, and says when it is gone", () => {
    const { model } = read("product_mix");
    const input: TemplateInput = {
      label: "There are … units",
      place: { edit: "set_path", path: "/constraints/1/rhs" },
    };
    const turned = structuredClone(model) as Model & { constraints: { id: string }[] };
    turned.constraints.reverse();
    expect(edits(turned, model, input, "500")).toEqual([
      { edit: "set_path", path: "/constraints/0/rhs", value: 500 },
    ]);
    turned.constraints.shift();
    expect(heldAt(turned, model, input)).toBeNull();
    const commit = inputCommit(model, input, { text: "500" });
    expect(commit.gone(turned, NO_ROWS)).toBe("It was removed.");
    expect(commit.gone(model, NO_ROWS)).toBeNull();
  });

  it("says in words what is no one number", () => {
    const { model } = read("coffee_shop");
    const till = model.components?.find((each) => each.id === "till");
    if (till === undefined) throw new Error("no till");
    const input = setting("till", "/service");
    for (const [service, words] of [
      [{ dist: "normal", mean: "2 min", sd: "1 min" }, "normal, mean 2 min, sd 1 min"],
      [{ dist: "empirical", data: { file: "a.csv", column: "took" } }, "as in took of a.csv"],
    ] as const) {
      till.params = { ...till.params, service };
      const held = heldAt(model, model, input);
      if (held === null) throw new Error("gone");
      expect(numberOf(model, held)).toBeNull();
      expect(heldWords(held.value)).toBe(words);
    }
  });

  it("fills the blank of a sentence", () => {
    expect(
      filled({ label: "A chair earns £…", place: { edit: "set_path", path: "/a" } }, "$&"),
    ).toBe("A chair earns £$&");
  });
});
