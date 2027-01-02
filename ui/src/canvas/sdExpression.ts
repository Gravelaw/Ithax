/**
 * The service's rename inside a system dynamics expression (`ithax.model.sd_expressions`,
 * `renamed`), ported so the review renames exactly what the service's `rename_component`
 * renames (review r641b): each use of a component's id, found by parsing; a text that does
 * not parse is left as written. Only whether the text parses and where its names start are
 * kept, not the tree. The cases both sides must agree on are
 * `tests/fixtures/sd_rename_cases.json`.
 */

/** Each function and its number of arguments; `if_then_else` takes a comparison first. */
const FUNCTIONS: Readonly<Record<string, number>> = {
  min: 2,
  max: 2,
  exp: 1,
  ln: 1,
  abs: 1,
  if_then_else: 3,
};
const COMPARISONS = ["<=", ">=", "==", "!=", "<", ">"];
/** The deepest nesting a text may have (`MAX_DEPTH`). */
const MAX_DEPTH = 32;

/** The service's token pattern, anchored where a token starts. */
const TOKEN =
  /(?<number>(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)|(?<param>\$[a-z][a-z0-9_]*)|(?<name>[a-z][a-z0-9_]*)|(?<op><=|>=|==|!=|[-+*/^(),<>])/y;

/** Python's `str.isspace`, which differs from `\s` in a few characters. */
function isSpace(char: string): boolean {
  if (char === "\ufeff") return false;
  return /\s/.test(char) || "\x1c\x1d\x1e\x1f\x85".includes(char);
}

interface Token {
  kind: "number" | "param" | "name" | "op" | "end";
  text: string;
  position: number;
}

/** The tokens of `text`, or `null` when a character cannot start one. */
function tokens(text: string): Token[] | null {
  const found: Token[] = [];
  let position = 0;
  // bound: each pass consumes at least one character, or returns.
  for (;;) {
    while (position < text.length && isSpace(text.charAt(position))) position += 1;
    if (position === text.length) {
      found.push({ kind: "end", text: "", position });
      return found;
    }
    TOKEN.lastIndex = position;
    const match = TOKEN.exec(text);
    const groups = match?.groups;
    if (match === null || groups === undefined) return null;
    const kind = (["number", "param", "name", "op"] as const).find(
      (name) => groups[name] !== undefined,
    );
    if (kind === undefined) return null;
    found.push({ kind, text: groups[kind] ?? "", position });
    position = TOKEN.lastIndex;
  }
}

/** Raised inside the reader only: the text is not an expression. */
class Fail extends Error {}

/** The service's recursive descent, keeping the start of each `Name`. */
class Reader {
  index = 0;
  depth = 0;
  readonly names: { id: string; position: number }[] = [];
  readonly params: { id: string; position: number }[] = [];

  constructor(private readonly tokens: Token[]) {}

  get token(): Token {
    return this.tokens[this.index] ?? { kind: "end", text: "", position: 0 };
  }

  take(text: string): boolean {
    if (this.token.kind === "op" && this.token.text === text) {
      this.index += 1;
      return true;
    }
    return false;
  }

  expect(text: string): void {
    if (!this.take(text)) throw new Fail();
  }

  deeper(): void {
    this.depth += 1;
    if (this.depth > MAX_DEPTH) throw new Fail();
  }

  whole(): void {
    this.sum();
    if (this.token.kind !== "end") throw new Fail();
  }

  sum(): void {
    this.product();
    // bound: each pass takes a token.
    while (this.token.kind === "op" && (this.token.text === "+" || this.token.text === "-")) {
      this.index += 1;
      this.product();
    }
  }

  product(): void {
    this.unary();
    // bound: each pass takes a token.
    while (this.token.kind === "op" && (this.token.text === "*" || this.token.text === "/")) {
      this.index += 1;
      this.unary();
    }
  }

  unary(): void {
    if (this.take("-")) {
      this.deeper();
      this.unary();
      this.depth -= 1;
      return;
    }
    this.power();
  }

  power(): void {
    this.atom();
    if (this.take("^")) {
      this.deeper();
      this.unary();
      this.depth -= 1;
    }
  }

  atom(): void {
    const token = this.token;
    if (token.kind === "number") {
      this.index += 1;
      if (!Number.isFinite(Number(token.text))) throw new Fail();
      return;
    }
    if (token.kind === "param") {
      this.index += 1;
      this.params.push({ id: token.text.slice(1), position: token.position });
      return;
    }
    if (token.kind === "name") {
      this.index += 1;
      if (this.token.kind === "op" && this.token.text === "(") {
        this.call(token);
        return;
      }
      if (token.text !== "time") this.names.push({ id: token.text, position: token.position });
      return;
    }
    if (this.take("(")) {
      this.deeper();
      this.sum();
      this.expect(")");
      this.depth -= 1;
      return;
    }
    throw new Fail();
  }

  call(name: Token): void {
    const arity = Object.hasOwn(FUNCTIONS, name.text) ? FUNCTIONS[name.text] : undefined;
    if (arity === undefined) throw new Fail();
    this.expect("(");
    this.deeper();
    let count = 0;
    if (name.text === "if_then_else") {
      this.comparison();
      this.expect(",");
      count += 1;
    }
    this.sum();
    count += 1;
    // bound: each pass takes a token.
    while (this.take(",")) {
      this.sum();
      count += 1;
    }
    this.expect(")");
    this.depth -= 1;
    if (count !== arity) throw new Fail();
  }

  comparison(): void {
    this.sum();
    if (this.token.kind !== "op" || !COMPARISONS.includes(this.token.text)) throw new Fail();
    this.index += 1;
    this.sum();
  }
}

/** `text` as the reader reads it, or `null` when it does not parse. */
function readerOf(text: string): Reader | null {
  const found = tokens(text);
  if (found === null) return null;
  const reader = new Reader(found);
  try {
    reader.whole();
  } catch (error) {
    if (error instanceof Fail) return null;
    throw error;
  }
  return reader;
}

/** Whether `text` parses. */
export function isExpression(text: string): boolean {
  return readerOf(text) !== null;
}

/** A name in an expression: a component's, or a parameter's with its `$`. */
export interface Use {
  id: string;
  parameter: boolean;
  /** Where it stands in the text, its `$` included. */
  start: number;
  end: number;
}

/** The names read from the texts seen last, so that an edit reads only what it changed. */
const read = new Map<string, readonly Use[]>();
const READ_MAX = 5000;

/**
 * Each component and parameter that `text` names, in the order written; none for a text that
 * does not parse, which the service reports (E404).
 */
export function usesIn(text: string): readonly Use[] {
  const known = read.get(text);
  if (known !== undefined) return known;
  const uses = readUses(text);
  if (read.size >= READ_MAX) read.clear();
  read.set(text, uses);
  return uses;
}

function readUses(text: string): Use[] {
  const reader = readerOf(text);
  if (reader === null) return [];
  const names = reader.names.map(({ id, position }) => {
    return { id, parameter: false, start: position, end: position + id.length };
  });
  const params = reader.params.map(({ id, position }) => {
    return { id, parameter: true, start: position, end: position + id.length + 1 };
  });
  return [...names, ...params].sort((a, b) => a.start - b.start);
}

/**
 * `text` with each use of the component `from` renamed `to`, spliced in at its position so
 * the rest stays as written (or, with `parameter`, each `$from`); a text that does not parse
 * is returned unchanged.
 */
export function renamedExpression(
  text: string,
  from: string,
  to: string,
  parameter = false,
): string {
  const reader = readerOf(text);
  if (reader === null) return text;
  const skip = parameter ? 1 : 0; // A parameter's position is its `$`.
  const starts = (parameter ? reader.params : reader.names)
    .filter((name) => name.id === from)
    .map((name) => name.position + skip)
    .sort((a, b) => a - b);
  let done = 0;
  let out = "";
  for (const start of starts) {
    out += text.slice(done, start) + to;
    done = start + from.length;
  }
  return out + text.slice(done);
}
