/** The edits of the actions on an agent model's drawing (issue 586). */
import { describe, expect, it } from "vitest";
import type { Component, Edit, Model } from "../../../api/types";
import {
  addState,
  addTransition,
  deleteEdits,
  moveEdits,
  moveEnd,
  nameProblem,
  planDelete,
  renameState,
  resize,
  setContact,
  setInitial,
} from "./edits";

type Params = Record<string, unknown>;
const people = (params: Params = {}, ui?: Params): Component => ({
  id: "people",
  type: "population",
  params: { count: 10, states: ["well", "ill", "over"], initial: { well: 9, ill: 1 }, ...params },
  ...(ui === undefined ? {} : { ui }),
});
const transition = (id: string, params: Params): Component => ({
  id,
  type: "transition",
  params: { population: "people", ...params },
});
const agents = (...components: Component[]): Model => ({ domain: "agent", components });
const MODEL = agents(
  people(),
  transition("infection", { from: "well", to: "ill", contact: "ill" }),
  transition("recovery", { from: "ill", to: "over" }),
);
const id = (name: string, population = "people") => `state:${population}:${name}`;
const set = (component: string, path: string, value: unknown): Edit => ({
  edit: "set_setting",
  id: component,
  path,
  value,
});
const unset = (component: string, path: string): Edit => ({
  edit: "remove_setting",
  id: component,
  path,
});
const drop = (component: string): Edit => ({ edit: "remove_component", id: component });

describe("adding a state", () => {
  it("writes the whole list for the first, whose parent does not exist yet", () => {
    const model = agents({ id: "people", type: "population", params: {} });
    const plan = addState(model, "people", { x: 100, y: 156 });
    expect(plan?.id).toBe(id("state_1"));
    expect(plan?.edits).toEqual([
      set("people", "/states", ["state_1"]),
      { edit: "set_ui", id: "people", ui: { states: { state_1: { x: 40, y: 128 } } } },
    ]);
  });

  it("adds a later one to the end, with a name that is free and what `ui` holds kept", () => {
    const held = { x: 8, states: { well: { x: 24, y: 128 } } };
    const model = agents(people({ states: ["well", "state_4"] }, held));
    const [add, place] = addState(model, "people", { x: 0, y: 0 })?.edits ?? [];
    expect(add).toEqual(set("people", "/states/-", "state_5"));
    // Never over the title bar, nor out of the corner.
    expect(place).toEqual({
      edit: "set_ui",
      id: "people",
      ui: { x: 8, states: { well: { x: 24, y: 128 }, state_5: { x: 0, y: 48 } } },
    });
  });

  it("does nothing where there is no population", () => {
    expect(addState(MODEL, "infection", null)).toBeNull();
    expect(addState(MODEL, "nobody", null)).toBeNull();
  });
});

describe("how many start in a state", () => {
  it("writes the count, and the whole object for the first", () => {
    expect(setInitial(MODEL, id("over"), 3)?.edits).toEqual([set("people", "/initial/over", 3)]);
    const none = agents(people({ initial: undefined }));
    expect(setInitial(none, id("well"), 10)?.edits).toEqual([
      set("people", "/initial", { well: 10 }),
    ]);
  });

  it("clears a count that is held, and sends nothing for one that is not", () => {
    expect(setInitial(MODEL, id("ill"), undefined)?.edits).toEqual([
      unset("people", "/initial/ill"),
    ]);
    expect(setInitial(MODEL, id("over"), undefined)).toBeNull();
  });
});

describe("renaming a state", () => {
  it("writes every place that names it, in one batch", () => {
    const model = agents(
      people({}, { x: 1, states: { ill: { x: 0, y: 48 } } }),
      ...(MODEL.components ?? []).slice(1),
      { ...transition("other", { from: "ill", to: "well" }), params: { population: "animals" } },
    );
    const plan = renameState(model, id("ill"), "sick");
    expect(plan?.id).toBe(id("sick"));
    expect(plan?.edits).toEqual([
      set("people", "/states/1", "sick"),
      unset("people", "/initial/ill"),
      set("people", "/initial/sick", 1),
      set("infection", "/to", "sick"),
      set("infection", "/contact", "sick"),
      set("recovery", "/from", "sick"),
      { edit: "set_ui", id: "people", ui: { x: 1, states: { sick: { x: 0, y: 48 } } } },
    ]);
  });

  it("leaves alone a count that `initial` leaves out", () => {
    expect(renameState(MODEL, id("over"), "done")?.edits).toEqual([
      set("people", "/states/2", "done"),
      set("recovery", "/to", "done"),
    ]);
  });

  it("refuses a name another state has, and an empty one", () => {
    expect(nameProblem(MODEL, id("ill"), "well")).toBe("people already has a state well.");
    expect(nameProblem(MODEL, id("ill"), "")).toBe("A state needs a name.");
    expect(nameProblem(MODEL, id("ill"), "ill")).toBeNull();
    expect(renameState(MODEL, id("ill"), "well")).toBeNull();
  });
});

describe("a transition", () => {
  it("joins two states of one population, and no others", () => {
    const ends = { from: { item: id("well") }, to: { item: id("ill") } };
    expect(addTransition(MODEL, "transition_1", "transition", ends)).toEqual([
      {
        edit: "add_component",
        id: "transition_1",
        type: "transition",
        params: { population: "people", from: "well", to: "ill" },
      },
    ]);
    const apart = { ...ends, to: { item: id("ill", "animals") } };
    expect(addTransition(MODEL, "transition_1", "transition", apart)).toEqual([]);
  });

  it("moves an end or takes a contact inside its population alone", () => {
    const { from, to } = Object.fromEntries(
      Object.entries((MODEL.components ?? []).find((one) => one.id === "recovery")?.params ?? {}),
    ) as Record<string, string>;
    expect(moveEnd(MODEL, "recovery", "to", { item: id("well") })).toMatchObject({
      edits: [set("recovery", "/to", "well")],
    });
    // Let go where it was, and on the state at its other end.
    expect(moveEnd(MODEL, "recovery", "to", { item: id(to ?? "") })).toMatchObject({ edits: [] });
    expect(moveEnd(MODEL, "recovery", "to", { item: id(from ?? "") })).toBe("same");
    expect(moveEnd(MODEL, "recovery", "to", { item: id("well", "animals") })).toBeNull();
    expect(moveEnd(MODEL, "recovery", "to", { at: null })).toBeNull();
    expect(setContact(MODEL, id("ill"), "recovery")?.edits).toEqual([
      set("recovery", "/contact", "ill"),
    ]);
    expect(setContact(MODEL, id("ill", "animals"), "recovery")).toBeNull();
    expect(setContact(MODEL, id("ill"), "people")).toBeNull();
  });
});

describe("moving and resizing", () => {
  it("moves the first of two components with one id, and one of an unknown type", () => {
    const model = {
      domain: "agent",
      components: [people(), people({}, { width: 900 }), { id: "odd", type: "server", params: {} }],
    };
    const at = { x: 80, y: 80 };
    expect(
      moveEdits(
        model,
        new Map([
          ["people", at],
          ["odd", at],
        ]),
      ),
    ).toEqual([
      { edit: "set_ui", id: "people", ui: at },
      { edit: "set_ui", id: "odd", ui: at },
    ]);
  });

  it("moves a population and its states in one edit", () => {
    const at = new Map([
      ["people", { x: 80, y: 80 }],
      [id("ill"), { x: 200, y: 136 }],
      ["infection", { x: 0, y: 0 }],
    ]);
    expect(moveEdits(MODEL, at)).toEqual([
      {
        edit: "set_ui",
        id: "people",
        ui: { x: 80, y: 80, states: { ill: { x: 200, y: 136 } } },
      },
    ]);
  });

  it("moves a transition that is of no population", () => {
    const model = agents({ id: "lost", type: "transition", params: {} });
    expect(moveEdits(model, new Map([["lost", { x: 8, y: 16 }]]))).toEqual([
      { edit: "set_ui", id: "lost", ui: { x: 8, y: 16 } },
    ]);
  });

  it("resizes a population alone", () => {
    expect(resize(MODEL, "people", { width: 800 })).toEqual([
      { edit: "set_ui", id: "people", ui: { width: 800 } },
    ]);
    expect(resize(MODEL, "infection", { width: 800 })).toEqual([]);
  });
});

describe("deleting", () => {
  const plan = (...blocks: string[]) => {
    const made = planDelete(MODEL, { blocks, connections: [] });
    if (made === null) throw new Error("nothing to delete");
    return made;
  };

  it("removes a state with the transitions from and to it, and leaves a contact", () => {
    const made = plan(id("over"));
    expect(made).toMatchObject({ noun: "state", words: "over, with 1 transition (recovery)" });
    expect(deleteEdits(MODEL, made).edits).toEqual([
      drop("recovery"),
      unset("people", "/states/2"),
    ]);
    const model = agents(
      people(),
      transition("infection", { from: "well", to: "over", contact: "ill" }),
    );
    expect(planDelete(model, { blocks: [id("ill")], connections: [] })?.also).toEqual([]);
  });

  it("removes several states from the last, with their counts and places", () => {
    const model = agents(people({}, { states: { ill: { x: 0, y: 48 }, over: { x: 9, y: 48 } } }));
    const made = planDelete(model, { blocks: [id("well"), id("ill")], connections: [] });
    expect(made && deleteEdits(model, made).edits).toEqual([
      unset("people", "/states/1"),
      unset("people", "/states/0"),
      unset("people", "/initial/ill"),
      unset("people", "/initial/well"),
      { edit: "set_ui", id: "people", ui: { states: { over: { x: 9, y: 48 } } } },
    ]);
  });

  it("removes a population with its transitions, and its chosen states with it", () => {
    const made = plan("people", id("ill"));
    expect(made.blocks).toEqual(["people"]);
    expect(deleteEdits(MODEL, made).edits).toEqual([
      drop("infection"),
      drop("recovery"),
      drop("people"),
    ]);
  });

  it("removes a transition alone, and nothing with nothing selected", () => {
    expect(deleteEdits(MODEL, plan("recovery")).edits).toEqual([drop("recovery")]);
    expect(planDelete(MODEL, { blocks: [], connections: [] })).toBeNull();
  });
});
