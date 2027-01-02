/**
 * A plan's formula as it is typed (spec 1 "Nonlinear expressions"; issue 853), read into the
 * `expression` that the model file holds: `exp(4.6 * latex) + sum(parts: price * share) - 2`.
 * `formulaTyped` writes one back as `readFormula` reads it.
 *
 * What cannot be read is told with the character it stands at, since a formula is one line.
 */
import type { Model } from "../../../api/types";
import { joined } from "../../../components/counts";
import { expressionText, FUNCTIONS, overOf } from "../../expression";
import { parameterOf } from "../../model";
import { hasOwn, own } from "../../own";

/** Why a formula cannot be read, and the place of the character at fault, from 0. */
export interface Fault {
  why: string;
  at: number;
}
export type Formula = { expression: unknown } | Fault;

/** An expression as the field shows it. */
export function formulaTyped(model: Model, expression: unknown): string {
  return expression === undefined ? "" : expressionText(expression, model).replaceAll("×", "*");
}

/** `why` with the character it is about, counted from 1 as a reader does. */
export function faultText({ why, at }: Fault): string {
  return `Character ${at + 1}: ${why}`;
}

class Unread extends Error {
  constructor(
    readonly why: string,
    readonly at: number,
  ) {
    super(why);
  }
}

interface Token {
  /** The text, `""` at the end. */
  text: string;
  at: number;
  kind: "number" | "name" | "sign" | "end";
}

const TOKEN =
  /\s*(?:(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)|([A-Za-z_]\w*)|(\*\*|\S))/y;

function tokensOf(typed: string): Token[] {
  const tokens: Token[] = [];
  TOKEN.lastIndex = 0;
  for (let found = TOKEN.exec(typed); found !== null; found = TOKEN.exec(typed)) {
    const text = found[1] ?? found[2] ?? found[3] ?? "";
    const kind = found[1] !== undefined ? "number" : found[2] !== undefined ? "name" : "sign";
    tokens.push({ text, at: TOKEN.lastIndex - text.length, kind });
  }
  return [...tokens, { text: "", at: typed.trimEnd().length, kind: "end" }];
}

/** How deep brackets may go: a model file's own limit is 64 levels. */
const DEPTH = 24;

type Node = number | Record<string, unknown>;

/** Reads one formula, by the usual order: a power, then × and /, then + and -. */
class Reader {
  private readonly tokens: Token[];
  private next = 0;
  private depth = 0;

  constructor(
    private readonly model: Model,
    typed: string,
    /** The sets that have a member here: the limit's own, then those of the sums around. */
    private bound: readonly string[],
  ) {
    this.tokens = tokensOf(typed);
  }

  whole(): Node {
    const node = this.sum();
    const { text, at, kind } = this.token;
    if (kind !== "end") {
      throw new Unread(
        text === ")"
          ? "this bracket closes none."
          : `${text} does not go on from what is before it. Is a * missing?`,
        at,
      );
    }
    return node;
  }

  private get token(): Token {
    return this.tokens[this.next] as Token;
  }

  private take(...texts: string[]): string | null {
    const { text, kind } = this.token;
    if (kind !== "sign" || !texts.includes(text)) return null;
    this.next += 1;
    return text;
  }

  private expect(text: string, what: string) {
    if (this.take(text) === null)
      throw new Unread(`${what} needs a "${text}" here.`, this.token.at);
  }

  private sum(): Node {
    const parts = [this.take("-") === null ? this.term() : negative(this.term())];
    for (let sign = this.take("+", "-"); sign !== null; sign = this.take("+", "-")) {
      const term = this.take("-") === null ? this.term() : negative(this.term());
      parts.push(sign === "+" ? term : negative(term));
    }
    return parts.length === 1 ? (parts[0] as Node) : { sum: parts };
  }

  private term(): Node {
    let parts = [this.factor()];
    const made = () => (parts.length === 1 ? (parts[0] as Node) : { product: parts });
    for (let sign = this.take("*", "×", "/"); sign !== null; sign = this.take("*", "×", "/")) {
      if (sign === "/") parts = [{ divide: [made(), this.factor()] }];
      else parts.push(this.factor());
    }
    return made();
  }

  private factor(): Node {
    return this.take("-") === null ? this.power() : negative(this.power());
  }

  private power(): Node {
    const base = this.atom();
    if (this.take("^", "**") === null) return base;
    const { at } = this.token;
    const exponent = this.factor();
    if (
      typeof exponent !== "number" &&
      !hasOwn(exponent, "$param") &&
      !hasOwn(exponent, "$table")
    ) {
      throw new Unread("a power must be a number, a parameter or a table.", at);
    }
    return { power: [base, exponent] };
  }

  private atom(): Node {
    const { text, at, kind } = this.token;
    if (kind === "number") {
      this.next += 1;
      const number = Number(text);
      if (!Number.isFinite(number)) throw new Unread(`${text} is too large a number.`, at);
      return number;
    }
    if (kind === "name") {
      this.next += 1;
      return this.named(text, at);
    }
    if (this.take("(") !== null) return this.inside(at, () => this.sum());
    throw new Unread(
      kind === "end"
        ? "a number or a name is missing at the end."
        : `a number or a name is needed here, not ${text}`,
      at,
    );
  }

  /** What stands in the brackets opened at `at`, and their end. */
  private inside(at: number, read: () => Node): Node {
    this.depth += 1;
    if (this.depth > DEPTH) throw new Unread("the brackets go too deep here.", at);
    const node = read();
    this.depth -= 1;
    if (this.take(")") === null) {
      const { text, kind } = this.token;
      throw kind === "end"
        ? new Unread("this bracket is never closed.", at)
        : new Unread(`a * or a closing bracket is missing before ${text}`, this.token.at);
    }
    return node;
  }

  private named(name: string, at: number): Node {
    const opens = this.token.kind === "sign" && this.token.text === "(";
    if (opens) {
      const { at: bracket } = this.token;
      this.next += 1;
      if (name === "sum") return this.inside(bracket, () => this.sumOver());
      const known = FUNCTIONS.find((one) => one === name.toLowerCase());
      if (known === undefined) {
        throw new Unread(
          `${name} is no function. Use ${joined([...FUNCTIONS, "sum"])}, or put a * before the bracket.`,
          at,
        );
      }
      return { [known]: this.inside(bracket, () => this.sum()) };
    }
    // "table price" and "parameter price", where a decision or a parameter has the same name.
    if ((name === "table" || name === "parameter") && this.token.kind === "name") {
      const { text } = this.token;
      this.next += 1;
      if (name === "table" && hasOwn(this.model.tables, text)) return this.table(text, at);
      if (name === "parameter" && parameterOf(this.model, text) !== undefined) {
        return { $param: text };
      }
      throw new Unread(`the plan has no ${name} called ${text}.`, at);
    }
    const over = overOf(this.model, name);
    if (over !== null) return this.decision(name, over, at);
    if (parameterOf(this.model, name) !== undefined) return { $param: name };
    if (hasOwn(this.model.tables, name)) return this.table(name, at);
    throw new Unread(
      hasOwn(this.model.sets, name)
        ? `${name} is a set. To add over it, write sum(${name}: ...).`
        : `${name} is no decision, parameter or table of this plan.`,
      at,
    );
  }

  /** The names in square brackets after a name; `null` where there are none. */
  private members(): { names: string[]; at: number } | null {
    const { at } = this.token;
    if (this.take("[") === null) return null;
    const names: string[] = [];
    do {
      const { text, kind, at: here } = this.token;
      if (kind !== "name") throw new Unread("the name of a set or a member is needed here.", here);
      names.push(text);
      this.next += 1;
    } while (this.take(",") !== null);
    this.expect("]", "the list");
    return { names, at };
  }

  private decision(name: string, over: readonly string[], at: number): Node {
    const given = this.members();
    if (given === null) {
      this.chosen(name, over, at);
      return { variable: name };
    }
    const { names } = given;
    if (names.length !== over.length) {
      throw new Unread(
        over.length === 0
          ? `${name} is one decision, with no set to choose from.`
          : `${name} takes ${over.length === 1 ? "one name" : `${over.length} names`}: ${name}[${over.join(", ")}].`,
        given.at,
      );
    }
    const isSet = names.map((one) => hasOwn(this.model.sets, one));
    if (isSet.every(Boolean)) {
      names.forEach((one, place) => {
        if (baseOf(this.model, one) !== baseOf(this.model, over[place] ?? "")) {
          throw new Unread(
            `${one} does not go in the place of ${over[place]}, whose members are others.`,
            given.at,
          );
        }
      });
      this.chosen(name, names, at);
      const isOwn = names.every((one, place) => one === over[place]);
      return isOwn ? { variable: name } : { variable: name, index: names };
    }
    names.forEach((one, place) => {
      const members = membersOf(this.model, over[place] ?? "");
      if (members.includes(one)) return;
      throw new Unread(
        isSet[place]
          ? `${name}[...] takes sets or members, not some of each.`
          : `${one} is no member of ${over[place]}.`,
        given.at,
      );
    });
    return { variable: `${name}[${names.join(",")}]` };
  }

  private table(name: string, at: number): Node {
    const list = own(own(this.model.tables, name), "over");
    const over = Array.isArray(list) ? list.map(String) : [];
    const given = this.members();
    if (given !== null && given.names.join() !== over.join()) {
      throw new Unread(`the table ${name} is read as ${name}[${over.join(", ")}].`, given.at);
    }
    this.chosen(name, over, at);
    return { $table: name };
  }

  /** Refuses `name` where one of its sets has no member: nothing says which to take. */
  private chosen(name: string, over: readonly string[], at: number) {
    const free = over.find((one) => !this.bound.includes(one));
    if (free === undefined) return;
    throw new Unread(
      `${name} has a number for each of ${free}, and nothing says which. To add them, write sum(${free}: ...).`,
      at,
    );
  }

  /** `parts, others: <formula>`, after "sum(". */
  private sumOver(): Node {
    const sets: string[] = [];
    do {
      const { text, kind, at } = this.token;
      if (kind !== "name" || !hasOwn(this.model.sets, text)) {
        throw new Unread(
          kind === "name"
            ? `${text} is no set of this plan. A sum names its sets first: sum(parts: ...).`
            : "a sum names its sets first: sum(parts: ...).",
          at,
        );
      }
      if (this.bound.includes(text) || sets.includes(text)) {
        throw new Unread(
          `${text} has one member here already, so there is nothing to add up over it.`,
          at,
        );
      }
      sets.push(text);
      this.next += 1;
    } while (this.take(",") !== null);
    this.expect(":", "a sum");
    const before = this.bound;
    this.bound = [...before, ...sets];
    const of = this.sum();
    this.bound = before;
    return { sum_over: { sets, of } };
  }
}

/** `node` with the other sign, in the number it starts with where it has one. */
function negative(node: Node): Node {
  if (typeof node === "number") return -node;
  const factors = own(node, "product");
  if (Array.isArray(factors) && typeof factors[0] === "number") {
    return { product: [-factors[0], ...factors.slice(1)] };
  }
  if (Array.isArray(factors)) return { product: [-1, ...factors] };
  const parts = own(node, "divide");
  if (Array.isArray(parts) && typeof parts[0] === "number") {
    return { divide: [-parts[0], parts[1]] };
  }
  return { product: [-1, node] };
}

/** The set whose members `name` has: itself, or the one it is an alias of. */
function baseOf(model: Model, name: string): string {
  const alias = own(own(model.sets, name), "alias");
  return typeof alias === "string" ? alias : name;
}

function membersOf(model: Model, set: string): readonly unknown[] {
  const list = own(model.sets, baseOf(model, set));
  return Array.isArray(list) ? list : [];
}

/** Reads `typed` for a goal, or for a limit over the sets `bound`. */
export function readFormula(model: Model, typed: string, bound: readonly string[]): Formula {
  try {
    return { expression: new Reader(model, typed, bound).whole() };
  } catch (error) {
    if (error instanceof Unread) return { why: error.why, at: error.at };
    throw error;
  }
}
