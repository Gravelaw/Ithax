/**
 * No text for people holds a JSON pointer (issue 264, reviews of pull request 521): an Undo
 * label, a notice or any other sentence names a place through `settingWords`, `placeWords`
 * or `fieldName`. The source is read by a small tokenizer that knows comments, quotes and
 * nested templates, so none of them can hide a case:
 *
 * - a sentence (a template literal, or a quoted text joined with `+`, with a space in its
 *   text) built from `pointer(`, or from a name whose value came from `pointer(`, fails;
 * - a place's parts joined with spaces (`path.join(" ")`, `segments.join(" ")`) fails
 *   anywhere, since that is a pointer in disguise.
 *
 * Element ids and paths sent to the service have no space, so they are not sentences. The
 * repository's TypeScript (7, the native compiler) has no parser for scripts, and no other
 * parser is a dependency, hence the tokenizer.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

function sources(folder: string): string[] {
  return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const path = join(folder, entry.name);
    if (entry.isDirectory()) return sources(path);
    return /\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) ? [path] : [];
  });
}

/** A piece of source: code (comments removed), a quoted text, or a template. */
type Piece =
  | { kind: "code"; text: string }
  | { kind: "quoted"; text: string }
  | { kind: "template"; texts: string[]; parts: Piece[][] };

/** `code` in pieces, from `at` up to the `}` that closes a template's part, or the end. */
function pieces(code: string, start = 0, inPart = false): { found: Piece[]; end: number } {
  const found: Piece[] = [];
  let at = start;
  let plain = "";
  let depth = 0;
  const flush = () => {
    if (plain !== "") found.push({ kind: "code", text: plain });
    plain = "";
  };
  // bound: each turn moves `at` forward by at least one character.
  while (at < code.length) {
    const here = code[at] as string;
    const next = code[at + 1];
    if (here === "/" && next === "/") {
      const stop = code.indexOf("\n", at);
      at = stop < 0 ? code.length : stop;
    } else if (here === "/" && next === "*") {
      const stop = code.indexOf("*/", at + 2);
      at = stop < 0 ? code.length : stop + 2;
    } else if (here === '"' || here === "'") {
      flush();
      let text = "";
      at += 1;
      while (at < code.length && code[at] !== here) {
        if (code[at] === "\\") at += 1;
        text += code[at] ?? "";
        at += 1;
      }
      found.push({ kind: "quoted", text });
      at += 1;
    } else if (here === "`") {
      flush();
      const texts: string[] = [""];
      const add = (text: string) => {
        texts[texts.length - 1] = `${texts.at(-1) ?? ""}${text}`;
      };
      const parts: Piece[][] = [];
      at += 1;
      while (at < code.length && code[at] !== "`") {
        if (code[at] === "\\") {
          add(code[at + 1] ?? "");
          at += 2;
        } else if (code[at] === "$" && code[at + 1] === "{") {
          const inner = pieces(code, at + 2, true);
          parts.push(inner.found);
          texts.push("");
          at = inner.end + 1;
        } else {
          add(code[at] ?? "");
          at += 1;
        }
      }
      found.push({ kind: "template", texts, parts });
      at += 1;
    } else {
      if (here === "{") depth += 1;
      if (here === "}") {
        if (inPart && depth === 0) {
          flush();
          return { found, end: at };
        }
        depth -= 1;
      }
      plain += here;
      at += 1;
    }
  }
  flush();
  return { found, end: at };
}

/** The code of `found`, its quoted texts and templates as placeholders. */
function codeOf(found: readonly Piece[]): string {
  return found
    .map((piece) =>
      piece.kind === "code"
        ? piece.text
        : piece.kind === "quoted"
          ? '""'
          : `\`${piece.parts.map(codeOf).join(" ")}\``,
    )
    .join(" ");
}

const POINTER = /\bpointer\s*\(/;
const PLACE_JOIN = /\b(path|paths|segments|parts|at|rest|place)\s*\.\s*join\s*\(\s*" "\s*\)/;

/** Each place in `code` where text for people is built from a pointer, with why. */
function pointerProse(code: string): string[] {
  const top = pieces(code).found;
  // Names whose value came from `pointer(`, anywhere in the file.
  const tainted = [
    ...codeOf(top).matchAll(
      /\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*[^;\n]*\bpointer\s*\(/g,
    ),
  ].map((match) => match[1] as string);
  const usesPointer = (text: string) =>
    POINTER.test(text) || tainted.some((name) => new RegExp(`\\b${name}\\b`).test(text));
  const problems: string[] = [];
  const visit = (found: readonly Piece[]) => {
    found.forEach((piece, index) => {
      if (piece.kind === "template") {
        const parts = piece.parts.map(codeOf).join(" ");
        if (piece.texts.some((text) => /\s/.test(text)) && usesPointer(parts)) {
          problems.push(`a sentence built from pointer(): \`${piece.texts.join("${…}")}\``);
        }
        for (const part of piece.parts) visit(part);
      }
      if (piece.kind === "quoted" && /\s/.test(piece.text)) {
        // A quoted text joined with `+`: the expression around it, to the nearest , ; or (.
        const before =
          codeOf(found.slice(0, index))
            .split(/[,;(=]/)
            .at(-1) ?? "";
        const after = codeOf(found.slice(index + 1)).split(/[,;)]/)[0] ?? "";
        if ((/\+\s*$/.test(before) || /^\s*\+/.test(after)) && usesPointer(before + after)) {
          problems.push(`a sentence built from pointer(): "${piece.text}" + …`);
        }
      }
    });
  };
  visit(top);
  // A place joined with spaces, in the code with its texts kept.
  const withTexts = top
    .map((piece) =>
      piece.kind === "quoted"
        ? `"${piece.text !== "" && piece.text.trim() === "" ? " " : "x"}"`
        : piece.kind === "code"
          ? piece.text
          : "``",
    )
    .join("");
  if (PLACE_JOIN.test(withTexts)) problems.push('a place joined with spaces, as path.join(" ")');
  return problems;
}

describe("labels in words", () => {
  it("finds a pointer in a sentence however it is built", () => {
    const cases = [
      "edit(`set ${id}${pointer(segments)}`, plan);",
      'edit("set " + id + pointer(segments), plan);',
      "const at = pointer(segments);\nedit(`add to ${id}${at}`, plan);",
      "edit(`clear ${`${id}${pointer(segments)}`}`, plan);",
      "// an odd ` backtick in a comment\nedit(`set ${id}${pointer(segments)}`, plan);",
      "/* a { brace and a ` backtick */ edit(`set ${id}${pointer(segments)}`, plan);",
      'const target = { setting: path.join(" ") };',
    ];
    for (const code of cases) expect(pointerProse(code), code).toHaveLength(1);
  });

  it("leaves element ids, paths sent to the service and other joins alone", () => {
    const cases = [
      "const id = `field-${id}${pointer(segments)}`;",
      "const edit = { path: `${pointer(segments)}/-` };",
      'const key = `${id}/${path.join("/")}`;',
      'const moved = [...ids].sort().join(" ");',
      "edit(`set ${settingWords(component, segments)}`, plan);",
      '// edit(`set ${id}${pointer(segments)}`, plan) in a comment\nconst a = "a b";',
    ];
    for (const code of cases) expect(pointerProse(code), code).toEqual([]);
  });

  it("is so in every source file", () => {
    const found = sources(join(__dirname, "..")).flatMap((path) =>
      pointerProse(readFileSync(path, "utf8")).map((why) => `${path}: ${why}`),
    );
    expect(found).toEqual([]);
  });
});
