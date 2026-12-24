/**
 * Category names beside their rows (`docs/design/design-system.md` "Chart theme"): on one or
 * two lines, never rotated or clipped. A name too long for two lines loses its middle, which
 * its tooltip and its table give in full.
 */

const LINE = 24;

/** `name` in at most `lines` lines of `width` characters, broken after a space, `_`, `-`, `.` or `/`. */
export function nameLines(name: string, width = LINE, lines = 2): string {
  const letters = [...name];
  if (letters.length <= width) return name;
  let end = width;
  for (let at = width; at > width / 3; at -= 1) {
    if (/[\s_\-./]/.test(letters[at - 1] ?? "")) {
      end = at;
      break;
    }
  }
  const rest = letters.slice(end);
  const first = letters.slice(0, end).join("").trimEnd();
  if (rest.length <= width) return `${first}\n${rest.join("")}`;
  if (lines > 2) return `${first}\n${nameLines(rest.join(""), width, lines - 1)}`;
  const half = Math.floor((width - 1) / 2);
  return `${first}\n${rest.slice(0, half).join("")}…${rest.slice(-half).join("")}`;
}

/**
 * The height of a chart with a row for each name, so that rows never crowd. With `options`
 * rows to a name, the name's second line has the row below it.
 */
export function rowsHeight(names: readonly string[], options = 1): string {
  const wrapped = options === 1 && names.some((name) => nameLines(name).includes("\n"));
  return `${names.length * options * (wrapped ? 2.5 : 1.875) + 2}rem`;
}
