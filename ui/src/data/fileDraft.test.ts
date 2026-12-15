/** `useFileDraft`: a file's draft lives until that file is listed anew by another action. */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useFileDraft, useFileDraftMap } from "./fileDraft";

describe("useFileDraft", () => {
  it("keeps a draft until its file is listed anew, and drops it on demand", () => {
    const { result } = renderHook(() => useFileDraft<number>());
    act(() => result.current.keep("a.csv", 1));
    expect(result.current.draft).toEqual({ file: "a.csv", value: 1 });
    // Another file's listing leaves it.
    act(() => result.current.listed("b.csv"));
    expect(result.current.draft?.value).toBe(1);
    act(() => result.current.listed("a.csv"));
    expect(result.current.draft).toBeNull();
    act(() => result.current.keep("b.csv", 2));
    act(() => result.current.drop());
    expect(result.current.draft).toBeNull();
  });

  it("keeps a draft through a new listing only while the listing bears it out", () => {
    const { result } = renderHook(() => useFileDraft<number>());
    act(() => result.current.keep("a.csv", 1));
    act(() => result.current.relisted((file, value) => file === "a.csv" && value === 1));
    expect(result.current.draft?.value).toBe(1);
    act(() => result.current.relisted(() => false));
    expect(result.current.draft).toBeNull();
  });
});

describe("useFileDraftMap", () => {
  it("keeps a value per file until that file is listed anew", () => {
    const { result } = renderHook(() => useFileDraftMap<number>());
    act(() => {
      result.current.keep("a.csv", 1);
      result.current.keep("b.xlsx", 2);
    });
    expect([result.current.get("a.csv"), result.current.get("b.xlsx")]).toEqual([1, 2]);
    act(() => result.current.listed("a.csv"));
    expect([result.current.get("a.csv"), result.current.get("b.xlsx")]).toEqual([undefined, 2]);
    act(() => result.current.keep("b.xlsx", 3));
    expect(result.current.get("b.xlsx")).toBe(3);
  });

  it("keeps through a new listing only the values it bears out", () => {
    const { result } = renderHook(() => useFileDraftMap<number>());
    act(() => {
      result.current.keep("a.csv", 1);
      result.current.keep("b.xlsx", 2);
    });
    const before = result.current.get;
    act(() => result.current.relisted(() => true));
    // Nothing went, so nothing changed.
    expect(result.current.get).toBe(before);
    act(() => result.current.relisted((file) => file === "b.xlsx"));
    expect([result.current.get("a.csv"), result.current.get("b.xlsx")]).toEqual([undefined, 2]);
  });
});

/**
 * Every value the Data screen keeps for a file goes through `fileDraft.ts`, so a new listing
 * of the file ends it (the third finding of this class, review of pull request 534: a
 * workbook's worksheets, kept in a plain map, outlived another window's import). A `Map`
 * held in the screen's state or a ref is that mistake again.
 */
describe("the Data screen keeps no file's state outside fileDraft.ts", () => {
  const held = /\buse(?:State|Ref)\b[^;\n]*\bnew\s+(?:Map|Set)\b/;

  it("finds a map held in state or a ref", () => {
    for (const line of [
      "const held = useRef(new Map<string, File>());",
      "const [a, b] = useState(new Map<string, string[]>());",
      "const [a, b] = useState<Map<string, number>>(() => new Map());",
      "const seen = useRef(new Set<string>());",
    ]) {
      expect(held.test(line), line).toBe(true);
    }
    expect(held.test("const drafts = useFileDraftMap<OwnImport>();")).toBe(false);
  });

  it("holds none in the screen's files", () => {
    const folder = join(__dirname);
    const found = readdirSync(folder)
      .filter((name) => /\.tsx?$/.test(name) && !/\.test\./.test(name) && name !== "fileDraft.ts")
      .filter((name) => held.test(readFileSync(join(folder, name), "utf8")));
    expect(found).toEqual([]);
  });
});
