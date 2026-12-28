/**
 * Whole numbers of a model that a browser cannot hold (issue 873): `9007199254740993` is read as
 * `9007199254740992`, so a write that sends the model back would change it unasked. The client
 * remembers each one that it read, and the session refuses such a write (`canvas/session.ts`).
 */

/** A text, or a number, of a JSON document. */
const TOKENS = /"[^"\\]*(?:\\.[^"\\]*)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g;
/** Every whole number with fewer digits is held exactly. */
const LONG = /\d{16}/;

/** Adds to `known` the whole numbers of `json` that are read as another, by what they become. */
export function noteRounded(json: string, known: Map<number, string>): void {
  if (!LONG.test(json)) return;
  for (const [token] of json.matchAll(TOKENS)) {
    if (token.startsWith('"') || !LONG.test(token) || /[.eE]/.test(token)) continue;
    const held = Number(token);
    if (JSON.stringify(held) !== token) known.set(held, token);
  }
}

/** A number in `value` that stands for another, as the file has it; else `null`. */
export function roundedIn(value: unknown, known: ReadonlyMap<number, string>): string | null {
  if (known.size === 0) return null;
  const left = [value];
  // bound: the values held in `value`
  while (left.length > 0) {
    const one = left.pop();
    if (typeof one === "number") {
      const written = known.get(one);
      if (written !== undefined) return written;
    } else if (typeof one === "object" && one !== null) {
      for (const item of Object.values(one)) left.push(item);
    }
  }
  return null;
}
