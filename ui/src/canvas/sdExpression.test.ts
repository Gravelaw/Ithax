/**
 * The interface's port of the service's rename inside an expression gives what the service
 * gives on every case of the shared fixture (`tests/fixtures/sd_rename_cases.json`, checked
 * against `ithax.model.sd_expressions.renamed` by `tests/model/test_sd_rename_cases.py`).
 */
import { describe, expect, it } from "vitest";
import cases from "../../../tests/fixtures/sd_rename_cases.json";
import { renamedExpression } from "./sdExpression";

describe("renamedExpression follows the service's sd_expressions.renamed", () => {
  it.each(cases.cases.map((item) => [item.name, item] as const))("%s", (_name, item) => {
    expect(renamedExpression(item.text, item.old, item.new)).toBe(item.renamed);
  });
});
