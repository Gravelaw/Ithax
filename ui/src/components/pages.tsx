/**
 * A long list a page at a time (issues 693, 696, 752): only a page's rows are drawn, so a list
 * of thousands costs what a list of 25 does. Real pages, not rows made as the list scrolls: the
 * Tab key, a screen reader and find-in-page meet a list as it is, and a filter finds the rest.
 */
import { useState } from "react";
import { counted, plural } from "./counts";
import "./pages.css";

/** How many rows a page holds. */
export const PAGE = 25;

export interface Pages {
  /** The page shown, from 0, and how many there are. */
  page: number;
  pages: number;
  /** The rows on it: `list.slice(first, end)`. */
  first: number;
  end: number;
  /** Turns to a page, or to the last where there are not so many. */
  turn: (to: number) => void;
}

/** The page shown of `count` items, `rows` on each; a list that got shorter shows its last page. */
export function usePages(count: number, rows = PAGE): Pages {
  const [asked, setAsked] = useState(0);
  const pages = Math.max(Math.ceil(count / rows), 1);
  const page = Math.min(asked, pages - 1);
  const first = page * rows;
  return { page, pages, first, end: Math.min(first + rows, count), turn: setAsked };
}

/** "26 to 50 of 9,001 parameters"; a list of one page has only its count. */
export function placeText({ first, end, pages }: Pages, count: number, noun: string): string {
  const part = pages > 1 ? `${counted(first + 1)} to ${counted(end)} of ` : "";
  return `${part}${plural(count, noun)}`;
}

/** Previous and Next, for a list of more than one page; both keep the focus at an end. */
export function PageButtons({ at, noun }: { at: Pages; noun: string }) {
  if (at.pages === 1) return null;
  return (
    <span className="page-buttons">
      {[
        { word: "Previous", to: at.page - 1 },
        { word: "Next", to: at.page + 1 },
      ].map(({ word, to }) => {
        const none = to < 0 || to >= at.pages;
        return (
          <button
            key={word}
            type="button"
            className="secondary small-button"
            aria-label={`${word} ${noun}s`}
            aria-disabled={none || undefined}
            onClick={() => {
              if (!none) at.turn(to);
            }}
          >
            {word}
          </button>
        );
      })}
    </span>
  );
}
