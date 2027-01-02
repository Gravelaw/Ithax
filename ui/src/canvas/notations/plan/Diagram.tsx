/**
 * The Diagram view of a plan: each decision as a card linked to the goal and the limits that
 * use it.
 */
import { GaugeIcon, SlidersHorizontalIcon, TargetIcon } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import type { Issue, Model } from "../../../api/types";
import { wordsOf } from "../../../issues/issueWords";
import { own } from "../../own";
import { byLook, isTried } from "../../toFillIn";
import { UnsetWords, unsetClass } from "../../Unset";
import {
  amountText,
  type Card,
  constraintsOf,
  diagramLayout,
  goalSentence,
  limitText,
  repeatsText,
  text,
  variablesOf,
} from "./plan";
import { CARD_HEIGHT, CARD_WIDTH, LABEL_HEIGHT, placeLabels } from "./planLabels";

/** A length of the Diagram view, which grows with the text size. */
const rem = (length: number) => `${length / 16}rem`;

/** Scrolls `words` as `key` asks; `false` when it is no scrolling key or they are whole. */
function scrollWords(words: HTMLElement | null, key: string): boolean {
  if (words === null || words.scrollHeight <= words.clientHeight) return false;
  const line = Number.parseFloat(getComputedStyle(words).lineHeight) || 20;
  const page = words.clientHeight - line;
  const steps: Record<string, number> = {
    ArrowUp: -line,
    ArrowDown: line,
    PageUp: -page,
    PageDown: page,
    Home: -words.scrollHeight,
    End: words.scrollHeight,
  };
  const step = own<number>(steps, key);
  if (step === undefined) return false;
  words.scrollTop += step;
  // In a low window the words may lie partly under the diagram's edge, which no key would move.
  words.scrollIntoView({ block: "nearest", inline: "nearest" });
  return true;
}

/**
 * A card of the Diagram view: its name and one line of words. What the card cuts is shown whole
 * beside it, over the lines, on hover and on focus, until Escape (issue 796); words longer than
 * the room there scroll, by the wheel or, while the card has the focus, by the scrolling keys.
 */
function PlanCard({
  card,
  gap,
  height,
  icon,
  name,
  words,
  unset = [],
  onOpen,
}: {
  card: Card;
  gap: number;
  /** The diagram's, so that a low card's words go up from it. */
  height: number;
  icon: ReactNode;
  /** `null` for the goal, which has no id. */
  name: string | null;
  words: string;
  /** Its issues that are to fill in: a limit on nothing. */
  unset?: Issue[];
  onOpen: () => void;
}) {
  const [whole, setWhole] = useState(false);
  const beside = useRef<HTMLSpanElement>(null);
  const shownWords = useRef<HTMLSpanElement>(null);
  // Brought into view for the keyboard; a pointer's press must end where it began.
  useEffect(() => {
    const part = beside.current;
    if (whole && part?.parentElement?.matches(":focus-visible"))
      part.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [whole]);
  const show = (button: HTMLElement) => {
    const cut = [...button.querySelectorAll(".plan-cut")];
    setWhole(cut.some((part) => part.scrollWidth > part.clientWidth));
  };
  const hide = () => setWhole(false);
  const side = card.x === 0 ? "left" : "right";
  const edge = card.y > height / 2 ? "bottom" : "top";
  return (
    <button
      type="button"
      className="plan-card"
      style={{
        left: rem(card.x),
        top: rem(card.y),
        width: rem(CARD_WIDTH),
        height: rem(CARD_HEIGHT),
      }}
      title={unset.length > 0 ? unset.map((one) => wordsOf(one, null).text).join("\n") : undefined}
      onClick={onOpen}
      onPointerEnter={(event) => show(event.currentTarget)}
      onPointerLeave={hide}
      onFocus={(event) => show(event.currentTarget)}
      onBlur={hide}
      onKeyDown={(event) => {
        if (event.key === "Escape") hide();
        else if (scrollWords(shownWords.current, event.key)) event.preventDefault();
      }}
    >
      {unset.length === 0 ? null : (
        <span className={`badge ${unsetClass(unset.some(isTried))}`}>
          <UnsetWords />
        </span>
      )}{" "}
      <span className="plan-card-title">
        {icon}
        <span className={`plan-cut${name === null ? "" : " mono"}`}>{name ?? "Goal"}</span>
      </span>{" "}
      <span className="plan-cut small muted">{words}</span>
      {whole ? (
        <span
          ref={beside}
          className="plan-card-whole small"
          aria-hidden="true"
          style={{ [side]: "100%", [edge]: 0, width: rem(gap - 16) }}
        >
          <strong className={name === null ? undefined : "mono"}>{name ?? "Goal"}</strong>
          {/* Not a stop of its own, as Chromium makes a box that scrolls: the card's keys scroll it. */}
          <span ref={shownWords} className="plan-card-words" tabIndex={-1}>
            {words}
          </span>
        </span>
      ) : null}
    </button>
  );
}

/** The Diagram view: decision cards linked to the goal and limit cards that use them. */
export function Diagram({
  model,
  issues,
  onOpen,
}: {
  model: Model;
  issues: Issue[];
  onOpen: (path: string) => void;
}) {
  const layout = useMemo(() => diagramLayout(model), [model]);
  const variables = variablesOf(model);
  const limits = new Map(constraintsOf(model).map((row) => [row.index, row.item]));
  const labels = useMemo(() => placeLabels(layout), [layout]);
  const centre = new Map<string, { x: number; y: number }>();
  for (const card of layout.decisions)
    centre.set(`decision:${card.id}`, { x: card.x + CARD_WIDTH, y: card.y + CARD_HEIGHT / 2 });
  for (const card of layout.targets)
    centre.set(card.key, { x: card.x, y: card.y + CARD_HEIGHT / 2 });
  return (
    <div className="plan-diagram" style={{ width: rem(layout.width), height: rem(layout.height) }}>
      <svg
        className="plan-lines"
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        aria-hidden="true"
      >
        {layout.lines.map((line) => {
          const from = centre.get(`decision:${line.from}`);
          const to = centre.get(line.to);
          if (!from || !to) return null;
          return (
            <line
              key={`${line.from}>${line.to}`}
              x1={from.x}
              y1={from.y}
              x2={to.x}
              y2={to.y}
              className="plan-line"
            />
          );
        })}
        {/* Over every line, so that none crosses a number. */}
        {layout.lines.map((line, at) => {
          const label = labels[at];
          if (!label) return null;
          return (
            <g key={`${line.from}>${line.to}`}>
              <rect
                x={label.x - label.width / 2}
                y={label.y - LABEL_HEIGHT / 2}
                width={label.width}
                height={LABEL_HEIGHT}
                rx={LABEL_HEIGHT / 2}
                className="plan-line-label"
              />
              <text x={label.x} y={label.y + 4} textAnchor="middle" className="plan-line-text">
                {label.text}
              </text>
            </g>
          );
        })}
      </svg>
      {layout.decisions.map((card) => {
        const variable = variables.find((row) => row.index === card.index)?.item;
        const bounds = [
          variable?.lower !== undefined ? `≥ ${amountText(model, variable.lower)}` : null,
          variable?.upper !== undefined ? `≤ ${amountText(model, variable.upper)}` : null,
        ].filter(Boolean);
        return (
          <PlanCard
            key={card.key}
            card={card}
            gap={layout.gap}
            height={layout.height}
            icon={<SlidersHorizontalIcon aria-hidden="true" size={16} />}
            name={card.id}
            words={`decision, ${text(variable?.type)}${bounds.length > 0 ? ` ${bounds.join(", ")}` : ""}${repeatsText(variable) ? `, ${repeatsText(variable)}` : ""}`}
            onOpen={() => onOpen(`/variables/${card.index}/id`)}
          />
        );
      })}
      {layout.targets.map((card) => {
        const limit = limits.get(card.index);
        const goal = card.kind === "goal";
        const { unset } = byLook(
          goal ? [] : issues.filter(({ path }) => path === `/constraints/${card.index}/linear`),
          model,
        );
        return (
          <PlanCard
            key={card.key}
            card={card}
            gap={layout.gap}
            height={layout.height}
            icon={
              goal ? (
                <TargetIcon aria-hidden="true" size={16} />
              ) : (
                <GaugeIcon aria-hidden="true" size={16} />
              )
            }
            name={goal ? null : text(limit?.id)}
            words={goal ? goalSentence(model) : limit ? limitText(limit, model) : ""}
            unset={unset}
            onOpen={() => onOpen(goal ? "/objective/sense" : `/constraints/${card.index}/id`)}
          />
        );
      })}
    </div>
  );
}
