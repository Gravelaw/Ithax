// biome-ignore-all lint/suspicious/noTemplateCurlyInString: the strings are source code the scan is tested on.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { counted, plural } from "./counts";

const NOUNS =
  "more|others?|errors?|warnings?|problems?|changes?|items|rows?|columns?|values|settings|plans|" +
  "trials|runs|repeat runs|blocks|connections?|files|scenarios|combinations|candidates";
const COUNT = new RegExp(`(?<!=)\\$?\\{([^{}]*)\\} (?:${NOUNS})\\b`, "g");

/**
 * What may stand before a noun: `counted`, `plural` and `figures` separate the thousands, a
 * constant in capitals is a limit below 1,000, `repeats` is the text the model file holds, and a
 * `noun` is a word: "Block settings"; an `option` is one by its name: "Option b changes little".
 */
const SHOWN = /^(counted|plural|figures)\(|^[A-Z_]+$|^repeats$|^option$|\bnoun\)?$/;

/** The values `source` puts before a counted noun without separating their thousands. */
function bareCounts(source: string): string[] {
  return [...source.matchAll(COUNT)].map((match) => match[1] ?? "").filter((at) => !SHOWN.test(at));
}

function sources(folder: string): string[] {
  return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const path = join(folder, entry.name);
    if (entry.isDirectory()) return sources(path);
    return /\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) ? [path] : [];
  });
}

describe("counts in the texts people read (issue 748)", () => {
  it("separates thousands, and says one of them in the singular", () => {
    expect(counted(1_048_576)).toBe("1,048,576");
    expect(plural(5873, "error")).toBe("5,873 errors");
    expect(plural(1, "error")).toBe("1 error");
    expect(plural(0, "repeat run", "repeat runs")).toBe("0 repeat runs");
  });

  it("finds a count shown without its separators", () => {
    expect(bareCounts("`${count} errors`")).toEqual(["count"]);
    expect(bareCounts("<p>{rows.length} rows</p>")).toEqual(["rows.length"]);
    expect(bareCounts('`${counted(count)} errors ${plural(2, "more", "more")}`')).toEqual([]);
  });

  it("finds none in the interface", () => {
    const folder = join(import.meta.dirname, "..");
    const files = sources(folder);
    expect(files.length).toBeGreaterThan(50);
    const bare = files.flatMap((path) =>
      bareCounts(readFileSync(path, "utf-8")).map((at) => `${path.slice(folder.length)}: ${at}`),
    );
    expect(bare).toEqual([]);
  });
});
