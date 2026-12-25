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

/** How tall a row is, in rem, with a name on one line and on two. */
const [ONE_LINE, TWO_LINES] = [1.875, 2.5];

function rowRem(names: readonly string[], options: number): number {
  const wrapped = options === 1 && names.some((name) => nameLines(name).includes("\n"));
  return wrapped ? TWO_LINES : ONE_LINE;
}

/** Room beside the rows, for the axis's values. */
const AXIS_REM = 2;

/** How many of `names`, from the first, have a row in a chart at most `rem` tall. */
export function rowsThatFit(names: readonly string[], rem: number): number {
  const room = (row: number) => Math.min(names.length, Math.floor((rem - AXIS_REM) / row));
  const most = room(ONE_LINE);
  return rowRem(names.slice(0, most), 1) === ONE_LINE ? most : room(TWO_LINES);
}

/**
 * The height of a chart with a row for each name, so that rows never crowd. With `options`
 * rows to a name, the name's second line has the row below it.
 */
export function rowsHeight(names: readonly string[], options = 1): string {
  return `${names.length * options * rowRem(names, options) + AXIS_REM}rem`;
}
