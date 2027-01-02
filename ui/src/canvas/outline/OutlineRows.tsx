/** The rows of an outline (`outline.ts`), a page at a time, and the models inside them. */
import { type RefObject, useEffect, useRef, useState } from "react";
import { PAGE, PageButtons, placeText, usePages } from "../../components/pages";
import { pointer, singular } from "../model";
import { MarkChip } from "../ReviewParts";
import { type Change, changeKind, fieldChanges } from "../review";
import type { Fact, ModelFact, Outline, Row, Section } from "./outline";

/** What is selected, by its `key`: a row, or a value of the model itself, by its place. */
export interface Chosen {
  key: string;
}

interface Shown {
  chosen: Chosen | null;
  /**
   * The choice that is still to be brought into view: its page turned to, the models that hold
   * it opened and the focus moved to it, once. A row drawn again later takes no focus.
   */
  asked: RefObject<Chosen | null>;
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

/** Moves the focus to `element` when its choice is the one asked for. */
export function useAsked(
  { chosen, asked }: Pick<Shown, "chosen" | "asked">,
  key: string,
  element: RefObject<HTMLElement | null>,
): void {
  useEffect(() => {
    if (chosen?.key !== key || asked.current !== chosen) return;
    asked.current = null;
    element.current?.focus({ preventScroll: true });
    (element.current?.closest("li") ?? element.current)?.scrollIntoView?.({ block: "nearest" });
  }, [chosen, asked, key, element]);
}

/** The model's own single values, each with its mark after an outside change. */
export function ModelFacts({ facts, marks, ...shown }: Shown & { facts: readonly ModelFact[] }) {
  if (facts.length === 0) return null;
  return (
    <dl className="outline-facts">
      {facts.map((fact) => {
        return <ModelValue key={fact.at} fact={fact} mark={markAt(marks, fact.at)} {...shown} />;
      })}
    </dl>
  );
}

function ModelValue({
  fact,
  mark,
  ...shown
}: Omit<Shown, "marks"> & { fact: ModelFact; mark: Change | undefined }) {
  const value = useRef<HTMLElement>(null);
  useAsked(shown, fact.at, value);
  return (
    <div>
      <dt>{fact.name}</dt>
      <dd ref={value} tabIndex={-1}>
        {fact.value.map(({ text }) => text).join("")}
      </dd>
      {mark === undefined ? null : (
        <dd>
          <MarkChip kind={changeKind(mark)} />
        </dd>
      )}
    </div>
  );
}

/** The change of the model's whole top-level `key`. */
export function topMark(marks: readonly Change[], key: string): Change | undefined {
  return marks.find(({ ref }) => ref.kind === "top" && ref.key === key);
}

/** The change of what stands at `at` in the model: its top-level key, or a part of that. */
export function markAt(marks: readonly Change[], at: string): Change | undefined {
  const mark = marks.find(
    ({ ref }) => ref.kind === "top" && `${at}/`.startsWith(`${pointer([ref.key])}/`),
  );
  if (mark === undefined) return undefined;
  const part = `${at.slice(pointer([mark.ref.key]).length)}/`;
  const differs = fieldChanges(mark.before, mark.after).some(
    ({ path }) => `${path}/`.startsWith(part) || part.startsWith(`${path}/`),
  );
  return differs ? mark : undefined;
}

export function OutlineSections({
  outline,
  level,
  ...shown
}: Shown & { outline: Outline; level: 3 | 4 }) {
  return outline.sections.map((section) => (
    <SectionRows
      key={`${section.key} ${section.kind ?? ""}`}
      section={section}
      level={level}
      {...shown}
    />
  ));
}

function SectionRows({ section, level, ...shown }: Shown & { section: Section; level: 3 | 4 }) {
  const { key, title, rows } = section;
  const { chosen, asked, marks } = shown;
  const at = usePages(rows.length);
  const { turn, first, end } = at;
  // A row chosen from elsewhere is on the page shown.
  useEffect(() => {
    if (chosen === null || asked.current !== chosen) return;
    const index = rows.findIndex((row) => holds(row.key, chosen));
    if (index >= 0 && (index < first || index >= end)) turn(Math.floor(index / PAGE));
  }, [chosen, asked, rows, first, end, turn]);
  const Heading = `h${level}` as const;
  const whole = topMark(marks, key);
  // A plan's goal is one thing, and its rows are its parts.
  const noun = singular(key) === key ? "part" : singular(key);
  return (
    <section className="outline-section" aria-label={title}>
      <div className="table-tools">
        <Heading className="heading">{title}</Heading>
        <span className="muted small">{placeText(at, rows.length, noun)}</span>
        {whole === undefined ? null : <MarkChip kind={changeKind(whole)} />}
        <PageButtons at={at} noun={noun} />
      </div>
      <ul className="outline-rows">
        {rows.slice(first, end).map((row) => (
          <OutlineRow
            key={row.key}
            row={row}
            mark={marks.find(
              ({ ref }) => ref.kind !== "top" && ref.key === key && ref.id === row.reviewed,
            )}
            {...shown}
          />
        ))}
      </ul>
    </section>
  );
}

/** Whether the row `key` is the one chosen, or holds it in the model inside it. */
function holds(key: string, chosen: Chosen): boolean {
  return chosen.key === key || chosen.key.startsWith(`${key}/`);
}

function OutlineRow({ row, mark, ...shown }: Shown & { row: Row; mark: Change | undefined }) {
  const { chosen, asked, onShow } = shown;
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const isChosen = chosen?.key === row.key;
  useAsked(shown, row.key, button);
  useEffect(() => {
    if (isChosen || chosen === null || asked.current !== chosen) return;
    if (holds(row.key, chosen)) setOpen(true);
  }, [isChosen, chosen, asked, row.key]);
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
