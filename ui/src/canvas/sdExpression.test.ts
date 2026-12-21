/**
 * The interface's port of the service's rename inside an expression gives what the service
 * gives on every case of the shared fixture (`tests/fixtures/sd_rename_cases.json`, written
 * by `scripts/sd_rename_cases.py` from `ithax.model.sd_expressions.renamed` and checked by
 * `tests/model/test_sd_rename_cases.py`).
 */
import { describe, expect, it } from "vitest";
import fixture from "../../../tests/fixtures/sd_rename_cases.json";
import { renamedExpression } from "./sdExpression";

const named = fixture.cases.filter((item) => !item.name.startsWith("generated: "));
const generated = fixture.cases.filter((item) => item.name.startsWith("generated: "));

describe("renamedExpression follows the service's sd_expressions.renamed", () => {
  it.each(named.map((item) => [item.name, item] as const))("%s", (_name, item) => {
    expect(renamedExpression(item.text, item.old, item.new)).toBe(item.renamed);
  });

  it(`gives the service's result on the ${generated.length} generated texts`, () => {
    expect(generated.length).toBeGreaterThan(2000);
    const wrong = generated.filter(
      (item) => renamedExpression(item.text, item.old, item.new) !== item.renamed,
    );
    expect(wrong.map((item) => item.text)).toEqual([]);
  });
});
