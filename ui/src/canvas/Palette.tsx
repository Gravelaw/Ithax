/**
 * The palette (`docs/design/canvas-interactions.md` "Adding a block"): the block types the
 * installed adapters provide (`GET /v1/schema`), in the three groups of the design system,
 * with a filter box that reads names and descriptions, a filter by kind, and an order: by
 * kind, A to Z, or the most used in this model first (issue 272; the M9 design review,
 * choice 12). A type is added by carrying it onto the canvas (`carry.ts`); by clicking it and
 * then the canvas (Escape cancels); or from the keyboard with Enter, at the centre of the view.
 * It is a strip of icons over the drawing until the user opens it to the names (issue 1064).
 */
import { forwardRef, type KeyboardEvent, useEffect, useRef, useState } from "react";
import type { ComponentType } from "../api/types";
import { useNarrow } from "../app/narrow";
import { Pane } from "../panes/Pane";
import { isCollapsed } from "../panes/sizes";
import { useSettings } from "../settings/SettingsContext";
import { lock, useBusy } from "./busy";
import { type Carried, useCarry } from "./carry";
import type { Parts } from "./graph/types";
import { type Category, categoryOf, GROUPS, titled, typeName } from "./model";
import { iconOf } from "./notations/process/BlockNode";
import { own } from "./own";

/** The palette's order: in the design system's groups, by name, or most used first. */
export type PaletteOrder = "kind" | "name" | "used";

export const ORDERS: readonly { value: PaletteOrder; label: string }[] = [
  { value: "kind", label: "By kind" },
  { value: "name", label: "A to Z" },
  { value: "used", label: "Most used" },
];

export const KINDS: readonly { value: Category | "all"; label: string }[] = [
  { value: "all", label: "All kinds" },
  ...GROUPS.map((group) => ({ value: group.category, label: group.label })),
  { value: "other", label: "Other" },
];

export interface PaletteGroup {
  category: Category | "all";
  label: string;
  types: string[];
}

/**
 * The palette's groups: the process types of `types`, those whose name, id or description
 * holds `filter` and whose kind is `kind`, in `order`. By kind they are the design system's
 * groups (and "Other"); otherwise one list, by name, or by how many blocks of each type
 * `counts` says the model holds, most first, then by name.
 */
export function paletteGroups(
  types: Record<string, ComponentType>,
  options: {
    /** The model's domain: no other's types are listed. */
    domain: string;
    filter: string;
    kind: Category | "all";
    order: PaletteOrder;
    counts: Readonly<Record<string, number>>;
  },
): PaletteGroup[] {
  const wanted = options.filter.trim().toLowerCase();
  const fits = (type: string) => {
    const description = own<{ description?: string }>(types, type)?.description ?? "";
    return (
      (options.kind === "all" || categoryOf(type) === options.kind) &&
      (wanted === "" ||
        type.includes(wanted) ||
        typeName(type).toLowerCase().includes(wanted) ||
        description.toLowerCase().includes(wanted))
    );
  };
  const known = Object.keys(types).filter(
    (type) => own<{ domain: string }>(types, type)?.domain === options.domain && fits(type),
  );
  const byName = (a: string, b: string) => typeName(a).localeCompare(typeName(b));
  if (options.order !== "kind") {
    const used = (type: string) => own<number>(options.counts, type) ?? 0;
    const sorted = [...known].sort((a, b) =>
      options.order === "used" ? used(b) - used(a) || byName(a, b) : byName(a, b),
    );
    const label = ORDERS.find((order) => order.value === options.order)?.label ?? "";
    return sorted.length === 0 ? [] : [{ category: "all", label, types: sorted }];
  }
  return [
    ...GROUPS.map((group) => ({
      category: group.category,
      label: group.label,
      types: group.types.filter((type) => known.includes(type)),
    })),
    {
      category: "other" as const,
      label: "Other",
      types: known.filter((type) => categoryOf(type) === "other"),
    },
  ].filter((group) => group.types.length > 0);
}

/** A domain with no more types than this shows them all, with nothing to filter or sort. */
const FEW = 6;

interface PaletteProps {
  types: Record<string, ComponentType>;
  domain: string;
  /** What an item is called: "block". */
  noun: string;
  /** How many blocks of each type the model holds, for "Most used". */
  counts: Readonly<Record<string, number>>;
  placing: string | null;
  /** The type being carried to the canvas. */
  carrying: string | null;
  readOnly: boolean;
  /** Click: start (or stop) placing this type with the next click on the canvas. */
  onPlace: (type: string | null) => void;
  /** A type is carried, or was put back; and where it was let go. */
  onCarry: (carried: Carried | null) => void;
  onDrop: (carried: Carried) => void;
  /** Enter: add this type at once. */
  onAdd: (type: string) => void;
  /** The tool that adds an entry of an item, which is no type of its own. */
  part?: Pick<Parts, "noun" | "description" | "Icon"> | null;
  /** What to do next with the type chosen, when it is more than one click on the canvas. */
  hint: string | null;
}

export const Palette = forwardRef<HTMLElement, PaletteProps>(function Palette(
  {
    types,
    domain,
    noun,
    counts,
    placing,
    carrying,
    readOnly,
    onPlace,
    onCarry,
    onDrop,
    onAdd,
    part = null,
    hint,
  },
  ref,
) {
  const busy = useBusy();
  const [filter, setFilter] = useState("");
  const [kind, setKind] = useState<Category | "all">("all");
  const [order, setOrder] = useState<PaletteOrder>("kind");
  const { settings } = useSettings();
  const narrow = useNarrow();
  const [isShut, setShut] = useState(false);
  if (isShut && !narrow) setShut(false);
  const isShutNow = narrow && isShut;
  const isStrip = isShutNow || isCollapsed("palette", settings.panes?.palette ?? {});
  // Where the window is narrow the names cover much of the drawing: they close once a type is
  // chosen, and the focus stays on the type, whose button the strip draws anew. What the user
  // chose for a wide window is kept.
  const refocus = useRef(false);
  const taken = () => {
    if (narrow && !isStrip) setShut(true);
  };
  useEffect(() => {
    if (!isStrip || !refocus.current) return;
    refocus.current = false;
    document.querySelector<HTMLElement>('.palette-item[aria-pressed="true"]')?.focus();
  }, [isStrip]);

  const isLong = Object.values(types).filter((type) => own(type, "domain") === domain).length > FEW;

  const { carries, putBack, endsCarry } = useCarry(onCarry, (carried) => {
    onDrop(carried);
    taken();
  });

  /** Up and Down go through the types, as in any list of buttons that belong together. */
  const onArrow = (event: KeyboardEvent<HTMLElement>) => {
    const step = event.key === "ArrowDown" ? 1 : event.key === "ArrowUp" ? -1 : 0;
    const items = [...event.currentTarget.querySelectorAll<HTMLElement>(".palette-item")];
    const at = items.indexOf(event.target as HTMLElement);
    if (step === 0 || at < 0) return;
    event.preventDefault();
    items[(at + step + items.length) % items.length]?.focus();
  };

  const item = (type: string) => {
    const isPart = type === part?.noun;
    const Glyph = isPart ? part.Icon : iconOf(type);
    const says = isPart ? part.description : own<{ description: string }>(types, type)?.description;
    return (
      <li key={type}>
        <button
          type="button"
          className={`palette-item cat-${categoryOf(type)}${carrying === type ? " carried" : ""}`}
          {...lock(readOnly, busy)}
          {...(isStrip ? { "aria-label": typeName(type) } : {})}
          aria-pressed={placing === type}
          title={isStrip ? [typeName(type), says].filter(Boolean).join(": ") : says}
          {...carries(type, readOnly || busy)}
          onClick={(event) => {
            if (endsCarry(event)) return;
            onPlace(placing === type ? null : type);
            if (placing === type) return;
            refocus.current = narrow && !isStrip;
            taken();
          }}
          onKeyDown={(event) => {
            if (putBack(event)) return;
            if (event.key === "Enter") {
              event.preventDefault();
              onAdd(type);
              taken();
            }
          }}
        >
          <span className="palette-disc" aria-hidden="true">
            <Glyph size={16} weight="duotone" />
          </span>
          {isStrip ? null : <span>{typeName(type)}</span>}
        </button>
      </li>
    );
  };
  // The strip has every type, by kind: there is no field to see or to clear a filter in.
  const groups = paletteGroups(
    types,
    isStrip
      ? { domain, filter: "", kind: "all", order: "kind", counts }
      : { domain, filter, kind, order, counts },
  );
  const lists = groups.map((group) => (
    <section key={group.category} aria-labelledby={`palette-${group.category}`}>
      <h3
        className={isLong && !isStrip ? "palette-group small" : "visually-hidden"}
        id={`palette-${group.category}`}
      >
        {group.label}
      </h3>
      <ul className="palette-list">
        {[...group.types, ...(part === null ? [] : [part.noun])].map(item)}
      </ul>
    </section>
  ));
  const next =
    placing === null ? null : (
      <p className="hint palette-next" role="status">
        {hint ?? `Click the canvas to place ${placing}. Escape cancels.`}
      </p>
    );

  return (
    <Pane
      ref={ref}
      name="palette"
      side="left"
      called="the palette"
      toggles={["Show names", "Hide names"]}
      as="aside"
      className="palette"
      data-region="palette"
      aria-labelledby="palette-heading"
      tabIndex={-1}
      onKeyDown={onArrow}
      onReopen={isShutNow ? () => setShut(false) : undefined}
      strip={
        <div className="palette-strip">
          {next}
          {lists}
        </div>
      }
      title={
        <h2 className={isStrip ? "visually-hidden" : "heading"} id="palette-heading">
          {titled(noun)}s
        </h2>
      }
    >
      {isLong ? (
        <>
          <label className="visually-hidden" htmlFor="palette-filter">
            Filter blocks
          </label>
          <input
            id="palette-filter"
            className="palette-filter"
            type="search"
            placeholder="Filter blocks"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          />
          <div className="palette-choices">
            <label className="small" htmlFor="palette-kind">
              Kind
            </label>
            <select
              id="palette-kind"
              className="palette-filter"
              value={kind}
              onChange={(event) => setKind(event.target.value as Category | "all")}
            >
              {KINDS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <label className="small" htmlFor="palette-order">
              Order
            </label>
            <select
              id="palette-order"
              className="palette-filter"
              value={order}
              onChange={(event) => setOrder(event.target.value as PaletteOrder)}
            >
              {ORDERS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
        </>
      ) : null}
      {groups.length === 0 ? (
        // A status, so a filter or a kind that empties the list is announced (WCAG 4.1.3).
        <p className="hint" role="status">
          No block matches.
        </p>
      ) : null}
      {isStrip ? null : next}
      {isStrip ? null : lists}
    </Pane>
  );
});
