/** What a plan's limits are worth, in words (issue 1157). */
import { describe, expect, it } from "vitest";
import { type PlanLimit, solutionOf } from "./summary";
import { rangeText, worthOfMore, worthSentences, worthText } from "./worth";

const limits = (constraints: Record<string, unknown>): PlanLimit[] =>
  solutionOf({ constraints } as never).limits;
const tight = (more: Record<string, unknown>) => ({ tight: true, slack: 0, ...more });

describe("what a limit is worth", () => {
  it("is told with the numbers it holds between, the largest first", () => {
    const found = limits({
      wood: tight({ dual: 1, range: { from: 225, to: 600 } }),
      labour: tight({ dual: 4, range: { from: 300, to: 800 } }),
      demand: tight({ dual: -2, range: { from: null, to: 9 } }),
      cap: tight({ dual: 0.5, range: { from: 3, to: null } }),
      fixed: tight({ dual: 0.1, range: { from: null, to: null } }),
      room: { tight: false, slack: 3, dual: 0, range: { from: 24, to: null } },
    });
    expect(worthSentences(found, 0)).toEqual([
      "Raising labour adds 4 to the goal for each unit, while the limit is between 300 and 800.",
      "Raising demand takes 2 off the goal for each unit, while the limit is up to 9.",
      "Raising wood adds 1 to the goal for each unit, while the limit is between 225 and 600.",
      "Raising cap adds 0.5 to the goal for each unit, while the limit is from 3 up.",
      "Raising fixed adds 0.1 to the goal for each unit.",
    ]);
    expect(found.map(rangeText)).toEqual([
      "between 225 and 600",
      "between 300 and 800",
      "up to 9",
      "from 3 up",
      "always",
      "from 24 up",
    ]);
  });

  it("is two numbers where more limits meet than fix the plan", () => {
    const [packing, least] = limits({
      packing: tight({ dual: 33, range: { from: 30, to: null }, more: 0, less: 33 }),
      least: tight({ dual: 1, range: { from: 0, to: 4 }, more: null, less: 1 }),
    }) as [PlanLimit, PlanLimit];
    expect(worthSentences([packing, least], 0)).toEqual([
      "packing is not worth one number here, as more limits meet at this plan than fix it: raising it changes nothing; lowering it takes 33 off the goal for each unit, down to 30.",
      "least is not worth one number here, as more limits meet at this plan than fix it: raising it leaves no plan; lowering it takes 1 off the goal for each unit, down to 0.",
    ]);
    expect([worthOfMore(packing), worthOfMore(least)]).toEqual([0, null]);
    expect([worthText(packing, 0), worthText(least, 0)]).toEqual(["0", "no plan"]);
    expect(rangeText(packing)).toBe("from 30 up, more and less differ");
  });

  it("is what one more brings in a plan with whole numbers, and nothing where it is not told", () => {
    const found = limits({
      wood: tight({ dual: null, one_more: 5 }),
      labour: tight({ dual: null, one_more: 0 }),
      other: tight({ dual: null }),
      full: tight({ dual: null, one_more: null }),
    });
    expect(worthSentences(found, 0)).toEqual([
      "One more of wood adds 5 to the goal, with the plan made again for it.",
      "One more of labour changes nothing, with the plan made again for it.",
      "One more of full leaves no plan.",
    ]);
    expect(new Set(found.map(rangeText))).toEqual(new Set(["not given"]));
  });
});
