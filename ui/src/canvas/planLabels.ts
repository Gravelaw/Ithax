/**
 * Where the Diagram view of a plan writes its coefficients (issue 796): each on its own line,
 * between the two columns of cards, and never one over another.
 *
 * The space between the cards is cut into columns of the widest label. The lines to one card
 * write theirs in the same column, no further than three quarters of the way to it, where two
 * lines from neighbouring cards are still a label's height apart; so up to as many cards as
 * columns no two can meet. With more cards a label takes the nearest free column, and one
 * that finds none is not written: the card's text and the Table view have every coefficient.
 */
import type { DecisionCard, Line, TargetCard } from "./plan";

export const CARD_WIDTH = 220;
export const CARD_HEIGHT = 64;
const LEAST_GAP = 240;
const MOST_GAP = 560;
/** A longer label is cut; its card has it in full. */
const MOST_LETTERS = 16;
const LETTER = 6.7;
export const LABEL_HEIGHT = 20;
/** The empty space kept around a label. */
const ROOM = 2;
/** How far along the way to its card a label may stand. */
const FURTHEST = 0.75;

export interface Label {
  text: string;
  x: number;
  y: number;
  width: number;
}

function written(label: string): string {
  const letters = [...label];
  return letters.length > MOST_LETTERS ? `${letters.slice(0, MOST_LETTERS - 1).join("")}…` : label;
}

function widthOf(label: string): number {
  return Math.max(32, Math.ceil([...written(label)].length * LETTER) + 12);
}

function widest(lines: readonly Line[]): number {
  return lines.reduce((most, line) => Math.max(most, widthOf(line.label)), 32) + 2 * ROOM;
}

/** The space between the columns of cards that gives each of `cards` a column of labels. */
export function gapFor(lines: readonly Line[], cards: number): number {
  const wanted = (cards * widest(lines)) / FURTHEST;
  return Math.ceil(Math.min(MOST_GAP, Math.max(LEAST_GAP, wanted)));
}

/** The label of each line, or `null` where there is no room for it. */
export function placeLabels(layout: {
  decisions: DecisionCard[];
  targets: TargetCard[];
  lines: Line[];
  gap: number;
}): (Label | null)[] {
  const { lines, gap } = layout;
  const from = new Map(layout.decisions.map((card) => [card.id, card.y + CARD_HEIGHT / 2]));
  const to = new Map(
    layout.targets.map((card, at) => [card.key, { at, y: card.y + CARD_HEIGHT / 2 }]),
  );
  const wide = widest(lines);
  const columns = Math.max(1, Math.floor((gap * FURTHEST) / wide));
  // The labels written, by the band of a label's height they start in.
  const bands = new Map<number, Label[]>();
  const free = (label: Label) => {
    const band = Math.floor(label.y / LABEL_HEIGHT);
    return [band - 1, band, band + 1].every((each) =>
      (bands.get(each) ?? []).every(
        (other) =>
          Math.abs(other.x - label.x) >= (other.width + label.width) / 2 + ROOM ||
          Math.abs(other.y - label.y) >= LABEL_HEIGHT + ROOM / 2,
      ),
    );
  };
  return lines.map((line) => {
    const start = from.get(line.from);
    const end = to.get(line.to);
    if (start === undefined || end === undefined) return null;
    const own = end.at % columns;
    const order = Array.from({ length: columns }, (_, at) => at).sort(
      (a, b) => Math.abs(a - own) - Math.abs(b - own),
    );
    for (const column of order) {
      const along = ((column + 0.5) * gap * FURTHEST) / columns;
      const label = {
        text: written(line.label),
        x: CARD_WIDTH + along,
        y: start + (end.y - start) * (along / gap),
        width: widthOf(line.label),
      };
      if (!free(label)) continue;
      const band = Math.floor(label.y / LABEL_HEIGHT);
      bands.set(band, [...(bands.get(band) ?? []), label]);
      return label;
    }
    return null;
  });
}
