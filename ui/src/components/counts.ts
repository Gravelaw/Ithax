/**
 * How many of something, in a text people read (issue 748): thousands are separated, as in the
 * service's messages ("5,873 errors"). `counts.test.ts` finds a count shown another way. A value
 * of the model file stays as the file holds it, so that it can be found there.
 */
export function counted(count: number): string {
  return count.toLocaleString("en");
}

/** "1 error", "5,873 errors": `count` with its noun, `many` when that is not `one` and an s. */
export function plural(count: number, one: string, many = `${one}s`): string {
  return `${counted(count)} ${count === 1 ? one : many}`;
}

/** Parts of a sentence in one: "wood, glue and labour". */
export function joined(parts: readonly string[]): string {
  return parts.length < 2 ? parts.join("") : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
}
