/**
 * No text for people holds a JSON pointer (issue 264, review of pull request 521): an Undo
 * label, a refusal or any other sentence names a place through `settingWords`, `placeWords`
 * or `fieldName`. A template literal with a space in it is text for people; one built with
 * `pointer(` fails here, so the next label written the old way is caught. Element ids and
 * paths sent to the service (no space) are not text for people.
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

/** Each template literal of `text` that holds a space and calls `pointer(`. */
export function pointerProse(text: string): string[] {
  return [...text.matchAll(/`[^`]*`/g)]
    .map(([literal]) => literal)
    .filter((literal) => /\s/.test(literal) && /\$\{[^}]*\bpointer\(/.test(literal));
}

describe("labels in words", () => {
  it("finds a pointer in a sentence, and not in an element id or a path", () => {
    expect(pointerProse("edit(`set ${id}${pointer(segments)}`, plan)")).toHaveLength(1);
    expect(pointerProse("`add to ${id}${pointer(segments)}`")).toHaveLength(1);
    expect(pointerProse("const id = `field-${id}${pointer(segments)}`;")).toEqual([]);
    expect(pointerProse("path: `${pointer(segments)}/-`")).toEqual([]);
  });

  it("is so in every source file", () => {
    const found = sources(join(__dirname, "..")).flatMap((path) =>
      pointerProse(readFileSync(path, "utf8")).map((literal) => `${path}: ${literal}`),
    );
    expect(found).toEqual([]);
  });
});
