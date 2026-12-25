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
  remove(model: Model, plan: BlockDelete): { label: string; edits: Edit[] };
  /** An item of `type` as it is held over the canvas, before it is let go. */
  Landing: ReactComponent<{ type: string; joins: boolean }>;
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
