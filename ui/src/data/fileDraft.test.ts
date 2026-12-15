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
 * workbook's worksheets, kept in a plain map, outlived another window's import). A keyed
 * collection held in the screen's state or a ref is that mistake again: a `Map`, `Set` or
 * `Record<string, …>` in a `useState` or `useRef` call's type or argument, however the
 * call is wrapped over lines (second review of pull request 534).
 */

/**
 * `code` with its comments and its quoted and template texts blanked to spaces, so a
 * `useState(` in prose or a string is not read as a call (third review of pull request 534).
 * A quoted text ends at its line's end; a template's placeholders are blanked with it.
 */
function codeOnly(code: string): string {
  let out = "";
  let at = 0;
  // bound: each turn moves `at` forward by at least one character.
  while (at < code.length) {
    const here = code[at] as string;
    const next = code[at + 1];
    let end = at + 1;
    if (here === "/" && next === "/") {
      end = code.indexOf("\n", at);
      if (end < 0) end = code.length;
    } else if (here === "/" && next === "*") {
      end = code.indexOf("*/", at + 2);
      end = end < 0 ? code.length : end + 2;
    } else if (here === '"' || here === "'" || here === "`") {
      // bound: the text's length.
      while (end < code.length && code[end] !== here && (here === "`" || code[end] !== "\n")) {
        end += code[end] === "\\" ? 2 : 1;
      }
      end = Math.min(end + 1, code.length);
    } else {
      out += here;
      at += 1;
      continue;
    }
    out += code.slice(at, end).replace(/[^\n]/g, " ");
    at = end;
  }
  return out;
}

/** Each `useState` or `useRef` call in `code`: its type arguments and arguments, whole. */
function stateCalls(source: string): string[] {
  const code = codeOnly(source);
  const found: string[] = [];
  for (const match of code.matchAll(/\buse(?:State|Ref)\b/g)) {
    let at = (match.index ?? 0) + match[0].length;
    const start = at;
    // bound: each turn moves `at` forward, and the text is finite.
    for (const [open, close] of [
      ["<", ">"],
      ["(", ")"],
    ] as const) {
      while (at < code.length && /\s/.test(code[at] as string)) at += 1;
      if (code[at] !== open) continue;
      let depth = 0;
      // bound: the text's length.
      while (at < code.length) {
        const here = code[at];
        if (here === open) depth += 1;
        else if (here === close && code[at - 1] !== "=") depth -= 1;
        at += 1;
        if (depth === 0) break;
      }
    }
    found.push(code.slice(start, at));
  }
  return found;
}

/**
 * Whether a call's text holds a keyed collection: a Map, a Set, a Record by string or an
 * object type with a string index signature. A type alias, `useReducer` and `useMemo` are not
 * seen (AGENTS.md says so).
 */
function keyed(call: string): boolean {
  return /\b(?:new\s+(?:Map|Set)\b|(?:ReadonlyMap|Map|ReadonlySet|Set)\s*<|Record\s*<\s*string\b)|\[\s*\w+\s*:\s*string\s*\]/.test(
    call,
  );
}

describe("the Data screen keeps no file's state outside fileDraft.ts", () => {
  it("finds a keyed collection held in state or a ref, however it is wrapped", () => {
    const caught = [
      "const held = useRef(new Map<string, File>());",
      "const [a, b] = useState(new Map<string, string[]>());",
      "const seen = useRef(new Set<string>());",
      "const [a, b] = useState<Record<string, string[]>>({});",
      [
        "const [sheets, setSheets] = useState<ReadonlyMap<string, readonly string[]>>(",
        "  () => new Map(),",
        ");",
      ].join("\n"),
      "const [a, b] = useState<\n  Map<string, number>\n>(() => new Map());",
      "const [a, b] = useState<{ [name: string]: string[] }>({});",
    ];
    for (const code of caught) expect(stateCalls(code).some(keyed), code).toBe(true);
    const passed = [
      "const drafts = useFileDraftMap<OwnImport>();",
      "const [files, setFiles] = useState<DataFile[] | null>(null);",
      "const [fit, setFit] = useState<{ id: string; path: string[] } | null>(null);",
      "const started = useRef(0);",
      "const f = useState<(a: number) => number>(() => (a) => a);",
      // A call named in prose or a string is no call, and leaves no open paren behind.
      "// useState( in a comment\nconst units: Record<string, string> = {};",
      'const said = "useState(";\nconst units: Record<string, string> = {};',
      "const said = `useState(`;\nconst units: Record<string, string> = {};",
      "/* useRef( */ const units: Record<string, string> = {};",
    ];
    for (const code of passed) expect(stateCalls(code).some(keyed), code).toBe(false);
  });

  it("holds none in the screen's files", () => {
    const folder = join(__dirname);
    const found = readdirSync(folder)
      .filter((name) => /\.tsx?$/.test(name) && !/\.test\./.test(name) && name !== "fileDraft.ts")
      .flatMap((name) =>
        stateCalls(readFileSync(join(folder, name), "utf8"))
          .filter(keyed)
          .map((call) => `${name}: ${call}`),
      );
    expect(found).toEqual([]);
  });
});
