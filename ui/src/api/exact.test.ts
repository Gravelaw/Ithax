import { describe, expect, it } from "vitest";
import { noteRounded, roundedIn } from "./exact";

const known = (json: string) => {
  const found = new Map<number, string>();
  noteRounded(json, found);
  return [...found.values()];
};

describe("the whole numbers that a browser holds as another", () => {
  it.each([
    ["one past what is held exactly", '{"seed": 9007199254740993}', ["9007199254740993"]],
    ["a negative one, in a list", "[1,-9007199254740993]", ["-9007199254740993"]],
    // It would be written as 1e+21, which is no whole number to the service.
    ["one written back in another form", "[1000000000000000000000]", ["1000000000000000000000"]],
    ["none that is held exactly", "[9007199254740992, 9007199254740991, 0]", []],
    ["none in a text", '{"id 9007199254740993": "a \\" 9007199254740993"}', []],
    ["no number with a point or a power", "[0.12345678901234567891, 1e300, 1E+22]", []],
  ])("finds %s", (_, json, found) => {
    expect(known(json)).toEqual(found);
  });

  it("is told of a value that holds one, however deep, as the file has it", () => {
    const found = new Map<number, string>();
    noteRounded('{"a": 9007199254740993}', found);
    expect(roundedIn({ a: [{ b: Number("9007199254740993") }] }, found)).toBe("9007199254740993");
    expect(roundedIn({ a: ["9007199254740993", 5, null] }, found)).toBeNull();
  });
});
