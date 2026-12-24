/**
 * The interface's port of the service's rename against the service itself, on random texts
 * (issue 653; the fixture of `sdExpression.test.ts` holds the enumerated ones).
 *
 * This test draws the texts and `scripts/sd_rename_cases.py --answer` renames them with
 * `ithax.model.sd_expressions.renamed`, so a change to either side's grammar shows here
 * without a fixture written again. The seed and the count are fixed, so every run compares
 * the same texts; `ITHAX_SD_SEED` and `ITHAX_SD_CASES` give another draw or a longer one.
 */
import { spawnSync } from "node:child_process";
import { join } from "node:path";
import { expect, it } from "vitest";
import { python, REPOSITORY_ROOT } from "../test/python";
import { renamedExpression } from "./sdExpression";

const SEED = Number(process.env.ITHAX_SD_SEED ?? 653);
const CASES = Number(process.env.ITHAX_SD_CASES ?? 20_000);
/** How long the service's side may take: 20,000 texts take it about 2 s. */
const LIMIT_MS = 60_000;

interface Case {
  text: string;
  old: string;
  new: string;
}

/** The renamed block comes first, so most texts name it; then names that look like it. */
const NAMES = ["a", "a", "a", "ab", "a_b", "b", "time", "min", "abs", "$a", "$ab"];
const NUMBERS = ["0", "1", "2.5", "10", "1e3", "2E-3", "1.5e+2", "1e308"];
/** Too large for a float, or not a number of the grammar. */
const BAD_NUMBERS = ["1e309", "01", "1.", ".5"];
const SPACES = [
  "",
  "",
  "",
  " ",
  " ",
  "  ",
  "\t",
  "\n",
  "\u00a0",
  "\x85",
  "\x1c",
  "\u2028",
  "\u3000",
];
const FUNCTIONS = ["min", "max", "exp", "ln", "abs", "if_then_else"];
const COMPARISONS = ["<", "<=", ">", ">=", "==", "!="];
/** What an edit puts into a text: every mark of the grammar, and characters outside it. */
const PIECES = [
  ..."+-*/^(),<>=!$_.aAeE019 ",
  ...FUNCTIONS.map((name) => `${name}(`),
  ...COMPARISONS,
  ...["\ufeff", "\u200b", "\u180e", "é", "٣", "😀", "%", "**", "a", "time", "$a"],
];

/** Draws from a seeded generator (mulberry32): the same seed, the same texts. */
class Draw {
  constructor(private state: number) {}

  next(): number {
    this.state = (this.state + 0x6d2b79f5) >>> 0;
    let mixed = this.state;
    mixed = Math.imul(mixed ^ (mixed >>> 15), mixed | 1);
    mixed ^= mixed + Math.imul(mixed ^ (mixed >>> 7), mixed | 61);
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 2 ** 32;
  }

  below(count: number): number {
    return Math.floor(this.next() * count);
  }

  one(items: readonly string[]): string {
    return items[this.below(items.length)] ?? "";
  }

  /** An expression of the grammar, at most `levels` operations deep. */
  expression(levels: number): string {
    const part = () => this.expression(levels - 1);
    const kind = levels === 0 ? this.below(3) : this.below(10);
    const gap = this.one(SPACES);
    if (kind < 2) return this.one(NAMES.slice(0, kind === 0 ? 3 : NAMES.length));
    if (kind === 2) return this.one(this.below(30) ? NUMBERS : BAD_NUMBERS);
    if (kind < 6) return `${part()}${gap}${this.one([..."+-*/^"])}${this.one(SPACES)}${part()}`;
    if (kind === 6) return `-${gap}${part()}`;
    if (kind === 7) return `(${gap}${part()})`;
    return this.call(levels);
  }

  /** A function's call; some have an argument too few or many, or no comparison. */
  call(levels: number): string {
    const name = this.one(FUNCTIONS);
    const parts = Array.from(
      { length: { min: 2, max: 2, if_then_else: 4 }[name] ?? 1 },
      () => this.expression(levels - 1) + this.one(SPACES),
    );
    const wrong = this.below(20);
    if (wrong === 0) parts.pop();
    if (wrong === 1) parts.push("a");
    if (wrong !== 2 && name === "if_then_else") {
      parts.unshift(`${parts.shift()}${this.one(COMPARISONS)}${parts.shift()}`);
    }
    return `${name}${this.one(SPACES)}(${parts.join(",")})`;
  }

  /** `text` with up to three characters dropped, or pieces put in or over one. */
  edited(text: string): string {
    // By whole characters: half of a surrogate pair is no text a model file can hold.
    const now = [...text];
    for (let left = 1 + this.below(3); left > 0; left -= 1) {
      const put = this.below(3) ? [this.one(PIECES)] : [];
      now.splice(this.below(now.length + 1), this.below(2), ...put);
    }
    return now.join("");
  }

  /** An expression nested about as deep as the service reads (32 levels). */
  deep(): string {
    const [open, close] = [
      ["(", ")"],
      ["-", ""],
      ["abs(", ")"],
      ["a^", ""],
      ["-(", ")"],
    ][this.below(5)] as [string, string];
    const levels = Math.round((29 + this.below(7)) / (open === "-(" ? 2 : 1));
    return open.repeat(levels) + this.expression(1) + close.repeat(levels);
  }

  text(): string {
    const kind = this.below(20);
    if (kind === 0) return this.deep();
    if (kind < 3) return Array.from({ length: this.below(12) }, () => this.one(PIECES)).join("");
    const text = this.expression(this.below(5));
    return kind < 12 ? text : this.edited(text);
  }

  case(): Case {
    const old = this.below(8) ? "a" : this.one(["ab", "a_b", "b", "time", "min"]);
    return { text: this.text(), old, new: this.one(["c", "a_c", "b"]) };
  }
}

function service(cases: Case[]): string[] {
  const script = join(REPOSITORY_ROOT, "scripts", "sd_rename_cases.py");
  const answer = spawnSync(python(), [script, "--answer"], {
    input: JSON.stringify(cases),
    encoding: "utf8",
    timeout: LIMIT_MS,
    maxBuffer: 2 ** 28,
  });
  if (answer.status !== 0) {
    throw new Error(`the service's side gave no answer: ${answer.error ?? answer.stderr}`);
  }
  return JSON.parse(answer.stdout) as string[];
}

it(
  `renames ${CASES} random texts as the service does (seed ${SEED})`,
  () => {
    const draw = new Draw(SEED);
    const cases = Array.from({ length: CASES }, () => draw.case());
    const expected = service(cases);
    expect(expected).toHaveLength(CASES);
    const wrong = cases
      .map((item, index) => ({
        ...item,
        service: expected[index],
        interface: renamedExpression(item.text, item.old, item.new),
      }))
      .filter((item) => item.interface !== item.service);
    expect(wrong.slice(0, 5), `${wrong.length} of ${CASES} texts differ`).toEqual([]);
    // The draw reaches both sides of the grammar: texts renamed, and texts that name the block
    // and are left as written because they do not parse.
    const renamed = cases.filter((item, index) => expected[index] !== item.text).length;
    const left = cases.filter(
      (item, index) => expected[index] === item.text && /(?<![$\w])a(?!\w)/.test(item.text),
    ).length;
    expect(renamed).toBeGreaterThan(CASES / 5);
    expect(left).toBeGreaterThan(CASES / 10);
  },
  LIMIT_MS,
);
