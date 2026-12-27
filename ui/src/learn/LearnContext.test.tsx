import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Model, Template } from "../api/types";
import { coffeeShop } from "../test/fakeModel";
import { LearnProvider, newLearning, useLearning } from "./LearnContext";
import { isOwnVersion, type Lesson } from "./lesson";

const TEMPLATE: Template = { id: "coffee_shop", title: "Coffee shop queue" };
const lesson = (title: string) => ({ title, steps: [] }) as unknown as Lesson;

describe("a run started for a lesson (issue 598)", () => {
  it("is kept with that lesson, and never with one opened meanwhile", () => {
    const first = newLearning("p1", TEMPLATE, lesson("one"), coffeeShop());
    const second = newLearning("p2", TEMPLATE, lesson("two"), coffeeShop());
    const { result } = renderHook(useLearning, {
      wrapper: ({ children }) => <LearnProvider initial={first}>{children}</LearnProvider>,
    });
    // The step may have moved on since the run was started.
    act(() => result.current.update({ step: 1 }));
    act(() => result.current.keep(first, { firstRun: "r1" }));
    expect(result.current.learning).toMatchObject({ step: 1, firstRun: "r1" });
    act(() => result.current.start(second));
    act(() => result.current.keep(first, { firstRun: "r2" }));
    expect(result.current.learning).toMatchObject({ projectId: "p2", firstRun: null });
  });
});

describe("isOwnVersion", () => {
  const changed = (change: (model: Model) => void): boolean => {
    const model = coffeeShop();
    change(model);
    return isOwnVersion(coffeeShop(), model);
  };
  const first = (model: Model) => {
    const [block] = model.components ?? [];
    if (block === undefined) throw new Error("no block");
    return block;
  };

  it("reads a place, a label or the name of the model as no change of the system", () => {
    expect(changed((model) => Object.assign(first(model), { ui: { x: 9, y: 9 } }))).toBe(false);
    expect(changed((model) => Object.assign(first(model), { label: "Door" }))).toBe(false);
    expect(changed((model) => Object.assign(model, { meta: { name: "Mine" } }))).toBe(false);
  });

  it("reads a setting, a parameter or a block as one", () => {
    expect(changed((model) => Object.assign(first(model), { params: {} }))).toBe(true);
    expect(changed((model) => Object.assign(model, { parameters: { x: { value: 1 } } }))).toBe(
      true,
    );
    expect(changed((model) => Object.assign(model, { components: [] }))).toBe(true);
  });
});
