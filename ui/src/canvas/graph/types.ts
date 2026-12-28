/**
 * What a notation gives the graph canvas (`GraphCanvas.tsx`;
 * `docs/design/canvas-redesign.md`, "One frame, one notation per domain"): how a model of its
 * domain is drawn, and which edits an action on the drawing sends. It never talks to the
 * service, never holds the model and keeps no state between renders.
 */
import type { Icon } from "@phosphor-icons/react";
import type { Connection, Edge, EdgeTypes, Node, NodeTypes } from "@xyflow/react";
import type { ComponentType as ReactComponent } from "react";
import type { ApiResult } from "../../api/client";
import type {
  Component,
  ComponentType,
  Edit,
  Issue,
  Model,
  SettingDescription,
} from "../../api/types";
import type { DeletePlan } from "../Dialogs";
import type { LandingPlace } from "../Landing";
import type { Point } from "../model";
import type { EditPlan } from "../plans";
import type { Change } from "../review";
import type { FieldContext } from "../SettingFields";
import type { PanelActions, Selection } from "../SidePanel";
import type { Box } from "./box";

type Types = Record<string, ComponentType>;

/** The review's marks, by what they are drawn on. */
export interface GraphMarks {
  /** On blocks, by the block's id now. */
  live: Map<string, Change>;
  /** The removed blocks. */
  removed: Change[];
  /** On connections, by the end they start at. */
  connections: Map<string, Change>;
  /** The removed connections. */
  gone: Change[];
}

/** The line the user has just made, until it is drawn. */
export interface Drawing {
  from: string;
  to: string;
  onDrawn: () => void;
}

/** What a delete removes, with the places of the selected connections in the model. */
export type BlockDelete = DeletePlan & {
  edges: number[];
  /** Components that go with the ones chosen. */
  also?: string[];
};

/** The ports a type joins a line by. */
export interface Through {
  input: string;
  output: string;
}

/** A setting's own field: its context, as every field's, and how to select an item. */
export interface OwnFieldProps {
  ctx: FieldContext;
  setting: SettingDescription;
  actions: PanelActions;
}

interface Links {
  /** Whether a line may be let go there. */
  canLink(line: Edge | Connection): boolean;
  /** Links two ends; `notice` says what the link replaces. */
  link(
    model: Model,
    from: string,
    to: string,
  ): { label: string; edits: Edit[]; notice: string | null };
  LinkDialog: ReactComponent<{
    model: Model;
    types: Types;
    from: Component;
    onCancel: () => void;
    onLink: (from: string, to: string) => void;
  }>;
}

/** An end the user chose: an item, or a place outside the model (`null`: anywhere there). */
export type End = { item: string } | { at: Point | null };

/** Items that run from one end to another, and so are added by choosing both. */
export interface Between {
  /** Their type. */
  type: string;
  /** Whether an end can be outside the model: anywhere on the empty canvas. */
  outside: boolean;
  /** Whether an item can be an end; `other` is the end already chosen, if any. */
  takes(model: Model, id: string, other: End | null): boolean;
  /** What to tell when it cannot. */
  refusal: string;
  /** What to tell when both ends are one item. */
  same: string;
  add(model: Model, id: string, type: string, ends: Ends, centre: Point): Edit[];
  /** Moves one end of an item; `null` where it cannot go, "same" where both ends would then be
   * one item. */
  move(
    model: Model,
    id: string,
    end: keyof Ends,
    to: End,
  ): { label: string; edits: Edit[] } | "same" | null;
  /** What a line let go on an item that is no end does, if anything. */
  onto?(model: Model, from: string, id: string): { label: string; edits: Edit[] } | null;
  /** Chooses the ends by keyboard; `from` is the item that was selected, if it can be one. */
  Dialog: ReactComponent<{
    model: Model;
    from: string | null;
    onCancel: () => void;
    onAdd: (ends: Ends) => void;
  }>;
}
export interface Ends {
  from: End;
  to: End;
}

/** Entries of a component that are drawn as items of their own, as a population's states are:
 * they are selected, moved and deleted as items, and hold no component's id. */
export interface Parts {
  /** What one is called: the tool that adds one, in the palette. */
  noun: string;
  description: string;
  Icon: Icon;
  /** What to do with the tool, once it is chosen. */
  hint: string;
  /** The parts of a component, in its order, each with its name and what it leads to. */
  of(model: Model, component: Component): { id: string; name: string; goes: string[] }[];
  /** The item that a new part goes in: the one at a point, or the one a selected item is or is
   * in; `null` when there is none. */
  ownerAt(model: Model, at: Point): string | null;
  ownerOf(model: Model, id: string | null): string | null;
  /** Adds a part, at a point of the canvas or beside the others. */
  add(model: Model, owner: string, at: Point | null): PartPlan | null;
  /** What to tell when there is nothing to add one to. */
  refusal: string;
  /** The side panel of a selected part. */
  Panel: ReactComponent<{
    model: Model;
    id: string;
    places: ReadonlyMap<string, Box>;
    readOnly: boolean;
    actions: PanelActions;
    /** The key of each component (`rows.ts`). */
    keys: readonly string[];
    /** Moves the item `id` along one axis, from where it is drawn. */
    moves: (id: string, axis: "x" | "y", text: string) => EditPlan;
  }>;
}
export interface PartPlan {
  /** The part's id in the drawing. */
  id: string;
  label: string;
  edits: Edit[];
}

export interface GraphNotation {
  /** What an item is called: "block". */
  noun: string;
  /** What can be moved and where it is drawn, by its id in the drawing: every item, and what
   * else has a place of its own. The sizes are those the places are for: at 100% text and before `spread`.
   * With the marks of a review, as the drawing under review has them. */
  places(model: Model, marks?: GraphMarks): ReadonlyMap<string, Box>;
  /** The edits that put them at new places. */
  moves(model: Model, to: ReadonlyMap<string, Point>): Edit[];
  /** The places a component holds, each with the words of its "Position" fields. */
  placesOf(component: Component): readonly { id: string; words: string }[];
  /** What the undo step of a move calls something with a place; its id when left out. */
  wordsOf?(model: Model, id: string): string;
  /** The setting a click on a line opens, when the line comes from that setting's text. */
  opens?(model: Model, line: Edge): { item: string; setting: string } | null;
  /** The size an item is added at, at 100% text and before `spread`. */
  sizeOf(type: string): { width: number; height: number };
  /** How much further apart the places of a model are drawn, where its items are drawn larger
   * than the size their places are for; left out for not at all. */
  spread?: Point;
  /** The smallest text of the drawing at 100% zoom, in pixels; left out for 12. */
  leastText?: number;
  /** What an item leads to, for the table that says the drawing in words; `null` when an item
   * of its kind can lead nowhere. */
  leadsTo(model: Model, component: Component, types: Types): string[] | null;
  nodeTypes: NodeTypes;
  edgeTypes: EdgeTypes;
  marks(marks: readonly Change[]): GraphMarks;
  /** The nodes, each keeping what the drawing knew of it before (`previous`). */
  nodes(
    model: Model,
    types: Types,
    issues: Issue[],
    previous: Node[],
    /** The ids to select; `null` keeps the selection. */
    wanted: string[] | null,
    locked: boolean,
    renamed: Readonly<Record<string, string>>,
    marks: GraphMarks,
    learn: { id: string; tag: string } | null,
    /** The item just let go on the canvas. */
    landing: string | null,
  ): Node[];
  edges(
    model: Model,
    types: Types,
    previous: Edge[],
    /** Whether the selection is cleared. */
    clear: boolean,
    marks: GraphMarks,
    drawing: Drawing | null,
  ): Edge[];
  /** The ports by which an item of `type` can join a line, or `null` when it cannot. */
  through(type: string, types: Types): Through | null;
  add(
    current: Model,
    id: string,
    type: string,
    place: LandingPlace,
    through: Through | null,
  ): Edit[];
  /** What deleting the selection removes; `null` when nothing is selected. */
  planDelete(model: Model, selection: Selection): BlockDelete | null;
  /** `detach` frees what the plan's `flows` name from the items removed. */
  remove(model: Model, plan: BlockDelete, detach: boolean): { label: string; edits: Edit[] };
  /** An item of `type` as it is held over the canvas, before it is let go. */
  Landing: ReactComponent<{ type: string; joins: boolean }>;
  between?: Between;
  /** Whether an item's name can be used in another's expression: with such a field in focus, a
   * click on an item puts its name there. */
  hasNames: boolean;
  parts?: Parts;
  /** The fields of settings that the drawing knows more of than the schema does, by
   * `<type>.<setting>`; `null` for one that another's field holds. */
  fields?: ReadonlyMap<string, ReactComponent<OwnFieldProps> | null>;
  /** Gives an item another size, where a component of its type has one of its own. */
  size?: {
    has(component: Component): boolean;
    set(model: Model, id: string, size: { width?: unknown; height?: unknown }): Edit[];
  };
  /** What else can be done with an item, in the side panel. */
  Actions?: ReactComponent<{
    component: Component;
    readOnly: boolean;
    edit: (label: string, edits: EditPlan) => void;
  }>;
  /** Lines a user draws from one item to another; without this the domain has none. */
  links?: Links;
  /** Whether its blocks show what the last run says of them (`AfterRun.tsx`). */
  hasRunMarks?: boolean;
  /** The guide on an empty canvas. */
  Blank: ReactComponent;
  /** What the domain adds to the run's options. */
  Tools?: ReactComponent<{
    model: Model;
    readOnly: boolean;
    busy: boolean;
    send: (label: string, edits: EditPlan) => Promise<ApiResult<unknown> | null>;
  }>;
}
