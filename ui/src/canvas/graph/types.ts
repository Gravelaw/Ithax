/**
 * What a notation gives the graph canvas (`GraphCanvas.tsx`;
 * `docs/design/canvas-redesign.md`, "One frame, one notation per domain"): how a model of its
 * domain is drawn, and which edits an action on the drawing sends. It never talks to the
 * service, never holds the model and keeps no state between renders.
 */
import type { Connection, Edge, EdgeTypes, Node, NodeTypes } from "@xyflow/react";
import type { ComponentType as ReactComponent } from "react";
import type { ApiResult } from "../../api/client";
import type { Component, ComponentType, Edit, Issue, Model } from "../../api/types";
import type { DeletePlan } from "../Dialogs";
import type { LandingPlace } from "../Landing";
import type { Point } from "../model";
import type { EditPlan } from "../plans";
import type { Change } from "../review";
import type { Selection } from "../SidePanel";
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
export type BlockDelete = DeletePlan & { edges: number[] };

/** The ports a type joins a line by. */
export interface Through {
  input: string;
  output: string;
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
  /** Whether an item of `type` is one. */
  is(type: string): boolean;
  /** Whether an item of the model can be an end. */
  takes(model: Model, id: string): boolean;
  /** What to tell when it cannot. */
  refusal: string;
  /** What to tell when both ends are one item. */
  same: string;
  add(model: Model, id: string, type: string, ends: Ends, centre: Point): Edit[];
  /** Moves one end of an item; `null` when both ends would then be one item. */
  move(model: Model, id: string, end: keyof Ends, to: End): { label: string; edits: Edit[] } | null;
  /** Chooses the ends by keyboard. */
  Dialog: ReactComponent<{ model: Model; onCancel: () => void; onAdd: (ends: Ends) => void }>;
}
export interface Ends {
  from: End;
  to: End;
}

export interface GraphNotation {
  /** What an item is called: "block". */
  noun: string;
  /** What can be moved and where it is drawn, by its id in the drawing: every item, and what
   * else has a place of its own. The sizes are those at 100% text, which the places are for. */
  places(model: Model): ReadonlyMap<string, Box>;
  /** The edits that put them at new places. */
  moves(model: Model, to: ReadonlyMap<string, Point>): Edit[];
  /** The places a component holds, each with the words of its "Position" fields. */
  placesOf(component: Component): readonly { id: string; words: string }[];
  /** What the undo step of a move calls something with a place; its id when left out. */
  wordsOf?(model: Model, id: string): string;
  /** The setting a click on a line opens, when the line comes from that setting's text. */
  opens?(model: Model, line: Edge): { item: string; setting: string } | null;
  /** The size an item is added at, at 100% text. */
  sizeOf(type: string): { width: number; height: number };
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
  /** What else can be done with an item, in the side panel. */
  Actions?: ReactComponent<{
    component: Component;
    readOnly: boolean;
    edit: (label: string, edits: EditPlan) => void;
  }>;
  /** Lines a user draws from one item to another; without this the domain has none. */
  links?: Links;
  /** The guide on an empty canvas. */
  Blank: ReactComponent;
  /** What the domain adds to the top bar, before Run. */
  Tools?: ReactComponent<{
    model: Model;
    readOnly: boolean;
    busy: boolean;
    send: (label: string, edits: EditPlan) => Promise<ApiResult<unknown> | null>;
  }>;
}
