/** Where a click on an item puts its name in an expression (issue 1025). */
import { describe, expect, it } from "vitest";
import { nameFits } from "./naming";

describe("nameFits", () => {
  it.each([
    ["|", true],
    ["2 * |", true],
    ["max(|", true],
    ["max(a, |", true],
    ["if_then_else(a <= |", true],
    ["[2] * bag", true],
    ["2 * [bag]", true],
    ["990|", false],
    ["bag |", false],
    ["max(a, b)|", false],
    ["|990", false],
    ["2 * |990", false],
    ["max(|a, b)", false],
    ["99[00] + x", false],
    ["| + bag", true],
    // A field reached with Tab has all its text chosen, and the name goes after it.
    ["[990]", false],
    ["[2 * ]", true],
  ])("%s: %s", (shown, fits) => {
    const start = shown.search(/[[|]/);
    const text = shown.replace(/[[\]|]/g, "");
    const end = shown.includes("]") ? shown.indexOf("]") - 1 : start;
    expect(nameFits(text, start, end)).toBe(fits);
  });
});
