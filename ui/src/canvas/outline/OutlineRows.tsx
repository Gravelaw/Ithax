/** The rows of an outline (`outline.ts`), a page at a time, and the models inside them. */
import { useEffect, useRef, useState } from "react";
import { PageButtons, placeText, usePages } from "../../components/pages";
import { singular } from "../model";
import { MarkChip } from "../ReviewParts";
import { type Change, changeKind } from "../review";
import type { Fact, Outline, Row, Section } from "./outline";

/** The row selected; a new object each time one is chosen, so that it is shown again. */
export interface Chosen {
  path: string;
}

interface Shown {
  chosen: Chosen | null;
  marks: readonly Change[];
  onShow: (path: string) => void;
}

/** A name that selects the row it names. */
export function RowLink({
  text,
  to,
  onShow,
}: {
  text: string;
  to: string;
  onShow: (path: string) => void;
}) {
  return (
    <button type="button" className="link mono" onClick={() => onShow(to)}>
      {text}
    </button>
  );
}

/** Each field of an entry, its name and its value in words. */
export function Facts({
  facts,
  onShow,
}: {
  facts: readonly Fact[];
  onShow: (path: string) => void;
}) {
  if (facts.length === 0) return null;
  return (
    <dl className="outline-facts">
      {facts.map(({ name, value }, place) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: two names of a broken file can read alike
        <div key={place}>
          <dt>{name}</dt>
          <dd>
            {value.map(({ text, to }, index) =>
              to === undefined ? (
                text
              ) : (
                // biome-ignore lint/suspicious/noArrayIndexKey: the parts of one value, in order
                <RowLink key={index} text={text} to={to} onShow={onShow} />
              ),
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function OutlineSections({
  outline,
  level,
  ...shown
}: Shown & { outline: Outline; level: 3 | 4 }) {
  return outline.sections.map((section) => (
    <SectionRows
      key={`${section.key} ${section.title}`}
      section={section}
      level={level}
      {...shown}
    />
  ));
}

function SectionRows({ section, level, ...shown }: Shown & { section: Section; level: 3 | 4 }) {
  const { key, title, rows } = section;
  const { chosen, marks } = shown;
  const at = usePages(rows.length);
  const { turn, first, end } = at;
  // A row chosen from elsewhere is on the page shown.
  const seen = useRef(chosen);
  useEffect(() => {
    if (seen.current === chosen) return;
    seen.current = chosen;
    const index = rows.findIndex(({ path }) => holds(path, chosen));
    if (index >= 0 && (index < first || index >= end)) turn(Math.floor(index / (end - first)));
  }, [chosen, rows, first, end, turn]);
  const Heading = `h${level}` as const;
  const whole = marks.find(({ ref }) => ref.kind === "top" && ref.key === key);
  return (
    <section className="outline-section" aria-label={title}>
      <div className="table-tools">
        <Heading className="heading">{title}</Heading>
        <span className="muted small">{placeText(at, rows.length, singular(key))}</span>
        {whole === undefined ? null : <MarkChip kind={changeKind(whole)} />}
        <PageButtons at={at} noun={singular(key)} />
      </div>
      <ul className="outline-rows">
        {rows.slice(first, end).map((row) => (
          <OutlineRow
            key={row.path}
            row={row}
            mark={marks.find(
              ({ ref }) => ref.kind !== "top" && ref.key === key && ref.id === row.id,
            )}
            {...shown}
          />
        ))}
      </ul>
    </section>
  );
}

/** Whether the row at `path` is the one chosen, or holds it in the model inside it. */
function holds(path: string, chosen: Chosen | null): boolean {
  return chosen !== null && (chosen.path === path || chosen.path.startsWith(`${path}/`));
}

function OutlineRow({ row, mark, ...shown }: Shown & { row: Row; mark: Change | undefined }) {
  const { chosen, onShow } = shown;
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const isChosen = chosen?.path === row.path;
  useEffect(() => {
    if (isChosen && chosen !== null) {
      button.current?.focus({ preventScroll: true });
      button.current?.closest("li")?.scrollIntoView?.({ block: "nearest" });
    } else if (holds(row.path, chosen)) setOpen(true);
  }, [isChosen, chosen, row.path]);
  return (
    <li className={`outline-row${isChosen ? " chosen" : ""}`}>
      <div className="outline-row-name">
        <button
          ref={button}
          type="button"
          className={`outline-name${row.named ? " mono" : ""}`}
          aria-current={isChosen || undefined}
          onClick={() => onShow(row.path)}
        >
          {row.id}
        </button>
        <span className="muted small">{row.kind}</span>
        {mark === undefined ? null : <MarkChip kind={changeKind(mark)} />}
      </div>
      <Facts facts={row.facts} onShow={onShow} />
      {row.inside === undefined ? null : (
        <details open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
          <summary>What is inside {row.id}</summary>
          {open ? <Inside outline={row.inside} {...shown} /> : null}
        </details>
      )}
    </li>
  );
}

function Inside({ outline, ...shown }: Shown & { outline: Outline }) {
  return (
    <div className="outline-inside">
      {outline.name === null ? null : <p>{outline.name}</p>}
      {outline.description === null ? null : <p className="muted">{outline.description}</p>}
      <Facts facts={outline.facts} onShow={shown.onShow} />
      {/* A change inside is one of the entry that holds this model. */}
      <OutlineSections outline={outline} level={4} {...shown} marks={[]} />
    </div>
  );
}
