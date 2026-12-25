/**
 * The items of an agent model's drawing (`docs/design/design-system.md` "Notation styles"): a
 * population is a container with a title bar, a state a rounded box inside it, and a
 * transition the card beside its arrow.
 */
import { PlusIcon } from "@phosphor-icons/react";
import { Handle, type Node, type NodeProps, Position, useReactFlow } from "@xyflow/react";
import { memo, type PointerEvent, useRef, useState } from "react";
import { counted, plural } from "../../../components/counts";
import {
  Badge,
  type ItemData,
  ItemMarks,
  markWords,
  namesOf,
  stateClasses,
  strangeType,
} from "../../graph/ItemMarks";
import { useItemActions } from "../../graph/itemActions";
import { shown, typeName } from "../../model";
import { own } from "../../own";
import { MarkButtons, MarkChip } from "../../ReviewParts";
import type { Change } from "../../review";
import { SIZES } from "./populations";

export interface PopulationData extends ItemData {
  /** Its size at 100% text. */
  size: { width: number; height: number };
  states: number;
}
export interface StateData extends Record<string, unknown> {
  population: string;
  name: string;
  initial: unknown;
}
export interface TransitionData extends ItemData {
  rate: string;
  /** Where it runs, in words: "from susceptible to infected, by contact with infected". */
  runs: string;
}

export type OtherNode = Node<ItemData, "other">;
export type PopulationNode = Node<PopulationData, "population">;
export type StateNode = Node<StateData, "state">;
export type TransitionNode = Node<TransitionData, "transition">;
export type GoneNode = Node<{ id: string; type: string; review: Change }, "gone">;

/** Where the lines meet an item: they are drawn to its border, so it is one unseen point. */
function Ends() {
  return (
    <>
      <Handle
        id="in"
        type="target"
        position={Position.Left}
        className="ref-handle"
        isConnectable={false}
      />
      <Handle
        id="out"
        type="source"
        position={Position.Right}
        className="ref-handle"
        isConnectable={false}
      />
    </>
  );
}

/** "1,000 agents"; what the file holds when that is no number. */
function countOf({ component }: ItemData): string | null {
  const count = own(component.params, "count");
  if (count === undefined) return null;
  return typeof count === "number" ? plural(count, "agent") : shown(count);
}

export function populationName(data: PopulationData): string {
  const count = countOf(data);
  return [
    ...namesOf(data.component),
    "population",
    ...(count === null ? [] : [count]),
    plural(data.states, "state"),
    ...markWords(data),
  ].join(", ");
}

/** "990 at the start"; a state that `initial` leaves out has none. */
function startOf({ initial }: StateData): string {
  const count = initial === undefined ? 0 : initial;
  return `${typeof count === "number" ? counted(count) : shown(count)} at the start`;
}

export function stateName(data: StateData): string {
  return [data.name, `state of ${data.population}`, startOf(data)].join(", ");
}

export function transitionName(data: TransitionData): string {
  return [
    ...namesOf(data.component),
    "transition",
    data.runs,
    ...(data.rate === "" ? [] : [data.rate]),
    ...markWords(data),
  ].join(", ");
}

export function otherName(data: ItemData): string {
  const { component } = data;
  return [...namesOf(component), strangeType(component.type), ...markWords(data)].join(", ");
}

const rem = (pixels: number) => `${pixels / 16}rem`;

/** The corner a population is resized by. Its fields in the side panel do the same. */
function useResize(id: string, size: PopulationData["size"]) {
  const { resize } = useItemActions();
  const { getZoom } = useReactFlow();
  const from = useRef<{ x: number; y: number; scale: number } | null>(null);
  const [dragged, setDragged] = useState<PopulationData["size"] | null>(null);
  const sizeAt = ({ clientX, clientY }: PointerEvent) => {
    if (from.current === null) return size;
    const { x, y, scale } = from.current;
    const by = (start: number, moved: number, least: number) =>
      Math.max(least, Math.round((start + moved / scale) / 8) * 8);
    return {
      width: by(size.width, clientX - x, SIZES.state.width),
      height: by(size.height, clientY - y, SIZES.state.height),
    };
  };
  const stop = () => {
    from.current = null;
    setDragged(null);
  };
  return {
    size: dragged ?? size,
    handlers: {
      onPointerDown: (event: PointerEvent) => {
        if (event.button !== 0) return;
        event.stopPropagation();
        event.currentTarget.setPointerCapture?.(event.pointerId);
        // The text size of the settings scales a population as it does every item.
        const text = Number.parseFloat(getComputedStyle(document.documentElement).fontSize) / 16;
        from.current = { x: event.clientX, y: event.clientY, scale: getZoom() * (text || 1) };
      },
      onPointerMove: (event: PointerEvent) => {
        if (from.current !== null) setDragged(sizeAt(event));
      },
      onPointerUp: (event: PointerEvent) => {
        const next = sizeAt(event);
        stop();
        if (next.width !== size.width || next.height !== size.height) resize(id, next);
      },
      onPointerCancel: stop,
    },
  };
}

function PopulationView({ data, selected }: NodeProps<PopulationNode>) {
  const { component } = data;
  const { locked, addPart } = useItemActions();
  const { size, handlers } = useResize(component.id, data.size);
  const count = countOf(data);
  return (
    <div
      className={`ag-population${stateClasses(data, selected)}`}
      style={{ width: rem(size.width), height: rem(size.height) }}
    >
      <div className="ag-title">
        <span className="ag-name" title={component.label ? component.id : undefined}>
          {component.label ?? component.id}
        </span>
        {count === null ? null : <span className="ag-count small">{count}</span>}
        <button
          type="button"
          className="secondary ag-add nodrag nopan small"
          aria-disabled={locked}
          onClick={(event) => {
            event.stopPropagation();
            if (!locked) addPart(component.id);
          }}
        >
          <PlusIcon aria-hidden="true" size={12} />
          Add state
        </button>
      </div>
      {locked ? null : (
        <span className="ag-corner nodrag nopan" title="Drag to resize" {...handlers}>
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d="M4 14 L14 4 M9 14 L14 9" />
          </svg>
        </span>
      )}
      <Badge data={data} />
      <ItemMarks data={data} noun="population" />
    </div>
  );
}
export const PopulationItem = memo(PopulationView);

function StateView({ id, data, selected }: NodeProps<StateNode>) {
  const { locked } = useItemActions();
  return (
    <div className={`ag-state${selected ? " block-selected" : ""}`}>
      <Ends />
      <span className="ag-name" title={data.name}>
        {data.name}
      </span>
      <span className="ag-start small">{startOf(data)}</span>
      {locked ? null : (
        <span
          className="ag-grip nodrag nopan"
          data-start-of={id}
          title="Drag to another state for a transition, or to a transition for its contact"
        />
      )}
    </div>
  );
}
export const StateItem = memo(StateView);

function TransitionView({ data, selected }: NodeProps<TransitionNode>) {
  const { component, rate } = data;
  return (
    <div className={`ag-transition${stateClasses(data, selected)}`}>
      <Ends />
      <span className="ag-name" title={component.label ? component.id : undefined}>
        {component.label ?? component.id}
      </span>
      {rate === "" ? null : (
        <span className="ag-rate small mono" title={rate}>
          {rate}
        </span>
      )}
      <Badge data={data} />
      <ItemMarks data={data} noun="transition" />
    </div>
  );
}
export const TransitionItem = memo(TransitionView);

/** A component of a type the domain has not. */
function OtherView({ data, selected }: NodeProps<OtherNode>) {
  const { component } = data;
  return (
    <div className={`ag-transition ag-other${stateClasses(data, selected)}`}>
      <span className="ag-name" title={component.label ? component.id : undefined}>
        {component.label ?? component.id}
      </span>
      <span className="ag-rate small">{component.type}</span>
      <Badge data={data} />
      <ItemMarks data={data} noun="item" />
    </div>
  );
}
export const OtherItem = memo(OtherView);

/** An item held over the canvas, before it is let go. */
export function AgentsLanding({ type }: { type: string }) {
  if (type === "population") {
    const { width, height } = SIZES.population;
    return (
      <div className="ag-population" style={{ width: rem(width), height: rem(height) }}>
        <div className="ag-title">
          <span className="ag-name">{typeName(type)}</span>
        </div>
      </div>
    );
  }
  return (
    <div className={type === "transition" ? "ag-transition" : "ag-state"}>
      <span className="ag-name">{typeName(type)}</span>
    </div>
  );
}

/** An item another client removed, where it was until its change is reviewed. */
function GoneView({ data }: NodeProps<GoneNode>) {
  return (
    <div className="ag-transition block-ghost">
      <span className="ag-name">{data.id}</span>
      <span className="visually-hidden">, removed by another client, to review</span>
      <span className="block-review-mark">
        <MarkChip kind="removed" />
        <MarkButtons item={data.review} subject={`${typeName(data.type)} ${data.id}`} />
      </span>
    </div>
  );
}
export const Gone = memo(GoneView);
