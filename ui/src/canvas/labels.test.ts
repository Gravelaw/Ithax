// biome-ignore-all lint/suspicious/noTemplateCurlyInString: the strings are source code the scan is tested on.
// biome-ignore-all lint/style/useTemplate: the same.
/**
 * No text for people holds a JSON pointer (issue 264, reviews of pull request 521): an Undo
 * label, a notice or any other sentence names a place through `settingWords`, `placeWords`
 * or `fieldName`. The source is read by a small tokenizer that knows comments, quotes,
 * nested templates, regular expressions and JSX text (where an apostrophe is a letter):
 *
 * - a sentence (a template literal, or a quoted text joined with `+`, with a space in its
 *   text) built from `pointer(`, or from a name whose value came from `pointer(`, fails;
 * - a place's parts joined with spaces (`path.join(" ")`, `segments.join(" ")`) fails, at the
 *   top level and inside a template's parts.
 *
 * A tokenizer can still lose its place on a form it does not know, so the last test appends
 * a known-bad label to every file it reads and expects it found in each: a file read wrongly
 * fails there. Element ids and paths sent to the service have no space, so they are not
 * sentences. The repository's TypeScript (7, the native compiler) has no parser for scripts,
 * and no other parser is a dependency, hence the tokenizer.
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

/** Where an expression may start: after these, `/` opens a regular expression. */
const OPERATORS = "(,=:[!&|?{};+-*%~^";
/** Words after which an expression starts, as after an operator. */
const KEYWORDS =
  /\b(return|typeof|case|in|of|new|delete|void|throw|else|do|yield|await|from|import|export|default)$/;

/** `code` in pieces, from `start` up to the `}` that closes a template's part, or the end. */
function pieces(code: string, start = 0, inPart = false): { found: Piece[]; end: number } {
  const found: Piece[] = [];
  let at = start;
  let plain = "";
  let depth = 0;
  // What came last, code or a placeholder for a literal: decides what `/` and a quote are.
  let recent = "";
  const flush = () => {
    if (plain !== "") found.push({ kind: "code", text: plain });
    plain = "";
  };
  const seen = (text: string) => {
    recent = (recent + text).slice(-24);
  };
  const atExpression = (operators: string) => {
    const before = recent.trimEnd();
    const last = before.at(-1);
    return (
      last === undefined ||
      operators.includes(last) ||
      before.endsWith("=>") ||
      KEYWORDS.test(before)
    );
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
    } else if (here === "/" && atExpression(OPERATORS)) {
      // A regular expression: to its closing `/`, past escapes and classes, then its flags.
      at += 1;
      let inClass = false;
      while (at < code.length && (inClass || code[at] !== "/") && code[at] !== "\n") {
        if (code[at] === "\\") at += 1;
        else if (code[at] === "[") inClass = true;
        else if (code[at] === "]") inClass = false;
        at += 1;
      }
      at += 1;
      while (at < code.length && /[a-z]/.test(code[at] as string)) at += 1;
      plain += "/re/";
      seen("0");
    } else if ((here === '"' || here === "'") && atExpression(`${OPERATORS}<`)) {
      // A quoted text; elsewhere (JSX text, "This step's") a quote is a letter. A quoted text
      // cannot hold a raw newline, so a quote with no close on its line is a letter too
      // (JSX text such as `{name}'s`), and nothing past the line is hidden.
      let close = at + 1;
      let text = "";
      while (close < code.length && code[close] !== here && code[close] !== "\n") {
        if (code[close] === "\\") close += 1;
        text += code[close] ?? "";
        close += 1;
      }
      if (code[close] === here) {
        flush();
        found.push({ kind: "quoted", text });
        seen("0");
        at = close + 1;
      } else {
        plain += here;
        seen(here);
        at += 1;
      }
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
      seen("0");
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
      seen(here);
      at += 1;
    }
  }
  flush();
  return { found, end: at };
}

/** The code of `found`, its texts as placeholders: a quoted text "x", or " " if all spaces. */
function codeOf(found: readonly Piece[]): string {
  return found
    .map((piece) => {
      if (piece.kind === "code") return piece.text;
      if (piece.kind === "quoted")
        return piece.text !== "" && piece.text.trim() === "" ? '" "' : '"x"';
      return `\`${piece.parts.map(codeOf).join(" ")}\``;
    })
    .join(" ");
}

const POINTER = /\bpointer\s*\(/;
const PLACE_JOIN =
  /\b(path|paths|segments|parts|at|rest|place)(\s*\([^()]*\))?\s*\.\s*join\s*\(\s*" "\s*\)/;

/** Each place in `code` where text for people is built from a pointer, with why. */
function pointerProse(code: string): string[] {
  const top = pieces(code).found;
  const all = codeOf(top);
  // Names whose value came from `pointer(`, anywhere in the file.
  const tainted = [
    ...all.matchAll(/\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*[^;\n]*\bpointer\s*\(/g),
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
  // A place joined with spaces, the templates' parts included.
  for (const match of all.matchAll(new RegExp(PLACE_JOIN, "g"))) {
    problems.push(`a place joined with spaces: ${match[0]}`);
  }
  return problems;
}

/** A known-bad label: every file the scan reads must show it, or the scan lost its place. */
const PROBE = "\nexport const probe = edit(`set ${id}${pointer(segments)}`, plan);\n";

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
      // Inside a template's part (main's old lesson.ts).
      'const where = `${id}: ${segments(path).join(" ")}`;',
    ];
    for (const code of cases) expect(pointerProse(code), code).toHaveLength(1);
  });

  it("keeps its place past regular expressions and JSX text", () => {
    const cases = [
      // `//` and a backtick inside regular expressions are not a comment or a template.
      'const a = text.replace(/\\//g, "~1");' + PROBE,
      "const b = /`[^`]*`/g.test(text);" + PROBE,
      "const c = x / 2 / y;" + PROBE,
      // A regular expression after an arrow, holding a quote and a backtick.
      "const f = (text) => /['`]/.test(text);" + PROBE,
      // An apostrophe in JSX text is a letter, not a quote.
      "const d = <p>This step's block is gone. Don't worry.</p>;" + PROBE,
      'const e = <p className="hint">It\'s "quoted" (or \'not\').</p>;' + PROBE,
    ];
    for (const code of cases) expect(pointerProse(code), code).toHaveLength(1);
  });

  it("hides nothing between two apostrophes of JSX text after a brace", () => {
    // `{name}'s` twice: the apostrophes are letters, and the label between them is read.
    const code =
      "const g = (\n  <p>\n    {name}'s block\n    {edit(`set ${id}${pointer(segments)}`)}\n    {other}'s too\n  </p>\n);";
    expect(pointerProse(code)).toHaveLength(1);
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

  it("reads every source file to its end: a known-bad label appended to each is found", () => {
    const lost = sources(join(__dirname, "..")).filter((path) => {
      const code = readFileSync(path, "utf8");
      return pointerProse(code + PROBE).length <= pointerProse(code).length;
    });
    expect(lost).toEqual([]);
  });
});
