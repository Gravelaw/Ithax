# Canvas redesign: one Canvas for every model domain

Design note for issue #538, written 2026-12-17 against `main` at d1e7332 (spec 3 at 1.32, spec 5 at 0.12, format 0.18). The owner accepted it on 2026-12-17 with the recommended default of each question ("Owner decisions" below; `docs/decisions/2026-12-17-canvas-notations.md`). Nothing here is built yet. The binding text is spec 3 "Canvas behaviour" and "Domains the interface opens"; where this note and the spec differ, the spec wins. The read-only fallback is built now, as the first step of milestone M23a, and the rest follows in that milestone.

## The problem

- The interface draws two domains. `ui/src/api/types.ts` has `Domain = "process" | "optimization"`. `ProjectCanvas` in `ui/src/canvas/CanvasScreen.tsx` sends `optimization` to `PlanScreen` and every other domain to `ProcessCanvas`.
- The service now makes and runs five: `process`, `optimization`, `system_dynamics`, `agent` (format 0.17) and `chain` (format 0.18). `POST /v1/projects` accepts all five. M25 adds `physical` and `multibody`.
- A `system_dynamics` or `agent` model opened in the interface is drawn wrongly, not just incompletely:
  - `buildEdges` draws `connections` and three hard-coded references (`pool`, and `target` of `schedule` and `failure`). A flow's `from` and `to`, and a transition's `population`, `from` and `to`, are settings. No line is drawn.
  - The palette filters to `domain === "process"`, so it offers servers and queues inside a stock-and-flow model.
  - The side panel has no field for the `expression` kind. A flow's `rate` falls to the plain text field. A flow's `from` cannot be set to "outside the model" (`null`).
  - A `chain` model has no `components`, so it shows the blank process canvas and its guide, "add a block".
- The Experiment screen knows nothing of `time_step` or `time_unit` (no file under `ui/src` names either). Run on the process canvas does send an `experiment_id`, which these domains need, but only by accident.
- #537 hides the two spec 5 templates from Home's gallery (`OPENABLE_DOMAINS`), so a student cannot reach them. A project made by an assistant in these domains can still be opened from Recent projects, and is then misdrawn.
- The cause is structural. `ProcessCanvas` is one 840-line component that holds the shared behaviour (selection, keyboard, zoom, find, review marks, the Save rule) and the process notation (ports, `connect`, reference kinds, block shapes) together. `PlanScreen` is a second 1,200-line screen that repeats the shared frame. A third and fourth copy for spec 5 would repeat it again, and M25 a fifth and sixth.

## What the Canvas must serve

"Where links live" is the column that decides how a domain is drawn and edited.

| Domain | State | Engine | Node kinds | Where links live | Spec's words for the Canvas |
| --- | --- | --- | --- | --- | --- |
| `process` | Built (M9) | SimPy | 13 block types | `connections` (port to port); references in settings (`pool`, `target`) | Blocks and connections |
| `optimization` | Built (M9) | HiGHS, SCIP | Decisions, goal, limits | Coefficient keys and terms | Table view and Diagram view |
| `system_dynamics` | Engine built (M23), not drawn | PySD | `stock`, `flow`, `auxiliary` | A flow's `from` and `to` settings; names inside expressions | "Stock-and-flow diagram" (spec 5) |
| `agent` | Engine built (M23), not drawn | Mesa | `population`, `transition`; states are entries of `states` | A transition's `population`, `from`, `to`, `contact` settings | "Populations and rules" |
| `chain` | Engine built (M23), not drawn | the run manager | Member models | `links` (top-level list of objects) | None yet |
| `physical` | Specified, M25 | OpenModelica, FMPy | Modelica Standard Library classes from a fixed catalogue | `connections`, undirected, between connectors of one kind | "Component diagram with physical connectors" |
| `multibody` | Specified, M25 | MuJoCo | `body`, `joint`, `world` | A joint's `parent` and `child` settings | "Bodies and joints; plots in Phase 2" |
| Block diagrams, fault trees | Proposed, M24; home undecided (#234 item 6) | calculators, `faultree` | Blocks; gates and events | Not yet written; nested by nature | None yet |
| Calculators (NIOSH, SPAR-H), studies, surrogates | Proposed, M24 and M26 | calculators, libraries | None: forms and tables | n/a | Not a graph |
| `flowsheet` (annex H) | Open, Phase 3 | none adopted | Unit operations | `components` and `connections` | Left to the annex |
| `solid`, `fluid`, `explicit`, `forming`, `electromagnetic`, `manufacturing`, `particles`, `materials` | Proposed framework, Phase 3 | per annex | Geometry, regions, materials, physics entries, loads, supports | Bindings to region ids | "Left to each milestone's design step"; the 3D viewer |

Three things follow.

1. **Most planned domains do not keep their links in `connections`.** Only `process`, `physical` and `flowsheet` do. A Canvas built around `connections` fits a minority.
2. **Not every domain is a free node graph.** A fault tree and a block diagram are nested structures with a computed layout. A physics model is a 3D shape with lists bound to regions. An optimization model is a table first. The Canvas screen needs views, not only one graph.
3. **A domain will always arrive before its drawing.** M23 showed it. The Canvas needs an honest fallback for a domain it cannot draw.

### Visual grammar per domain

Every domain keeps the design system's rule: a kind reads by shape, pattern and word, never by colour alone.

**`process` (unchanged).** Blocks with ports; solid arrows for `connections`; dashed reference lines for `pool` and `target`, each with its word. As `docs/design/design-system.md` "Block styles" and "Line styles".

**`optimization` (unchanged).** Table view first; Diagram view with decision cards, goal and limit cards, and one line per coefficient. Layout computed, nothing stored.

**`system_dynamics`.**

| Drawn | From the model | Shape | Changed by |
| --- | --- | --- | --- |
| Stock | a `stock` component | Rectangle, square corners, the id and its `initial` | Palette; side panel |
| Flow | a `flow` component | A double-line pipe with a valve (a small bow-tie) at the flow's position, an arrowhead at the `to` end, the id and `rate` under the valve | Flow tool; dragging a pipe end; side panel |
| Cloud | a flow end that is `null` | A small cloud at the pipe's free end. It is not a component and cannot be selected alone | Dropping a pipe end on empty canvas |
| Auxiliary | an `auxiliary` component | Circle, the id and its `equation` | Palette; side panel |
| Information link | a name inside an expression (`rate`, `equation`, `initial`) | Thin single line, curved, small arrowhead at the user. A link that only feeds a stock's `initial` is dotted, with the word "starts from" | Only by changing the expression |
| Parameter use | `$id` inside an expression | A chip on the node, "uses infusion_rate". Parameters are not nodes | The expression; the Parameters panel |

- No ports. A pipe attaches to the nearest side of a stock.
- Position: each component's `ui` `{x, y}`, as today. A flow's position is its valve. A cloud's place is computed from the valve unless the flow's `ui` holds `from_at` or `to_at`.
- Read-only on the canvas: information links and parameter chips. They are derived from the model, never stored.
- No nesting in Phase 2. XMILE's groups and modules have no counterpart in spec 5.

**`agent`.**

| Drawn | From the model | Shape | Changed by |
| --- | --- | --- | --- |
| Population | a `population` component | A container with a title bar: the id and "1,000 agents". It holds its states | Palette; side panel |
| State | an entry of the population's `states` | A rounded box inside its population, the name and its `initial` count. Not a component | "Add state" on the container; the State tool |
| Transition | a `transition` component | A solid arrow from its `from` state to its `to` state, inside its population, labelled with the id and `rate` | Dragging from a state to a state; dragging an end; side panel |
| Contact | a transition's `contact` setting | A dashed line from the contact state to the middle of the transition arrow, with the word "by contact with" | Side panel picker; dragging from a state to a transition |

- A transition is a component that is drawn as an edge. Selecting the arrow opens the transition in the side panel.
- A transition stays inside one population: the format gives it one `population`.
- Position: the population's `ui` holds `{x, y, width, height}` and `states: {<state>: {x, y}}`, relative to the container. Spec 1 allows any key under `ui` and no engine reads it, so this adds nothing to the format.
- Phase 3 (spaces, movement rules) will need a second view. The container leaves room for it.

**`chain`.** A member model is a card: its id, its model's name and domain, and its experiment. A link is an arrow from the upstream card to the downstream one, labelled "cycle.value.final → cycle_time (s)". Layout is computed left to right from the links (a chain is a directed acyclic graph). Read-only until the edits reach `/models` and `/links`: today a chain's members are set with `PUT .../model`.

**`physical` (M25).** A component is an icon in the manner of the Modelica Standard Library (spring, damper, mass, resistor), with connectors on its sides. A connector's kind (translational, rotational, electrical, thermal) is a shape and a letter, not only a colour. A connection is an undirected line with no arrowhead, and a connector takes any number of them. While connecting, only connectors of the same kind are offered (E406 otherwise). `ui` holds `{x, y, rotation}`. The schema route must name each connector's kind; that is M25's catalogue work.

**`multibody` (M25).** A body is a box. The fixed frame `world` is a ground mark that is always present and cannot be deleted. A joint is a component drawn as an edge from its `parent` to its `child`, with a hinge or slide mark. The joints form a tree (E408), so the layout can be computed from `world`. This is a topology diagram, not the geometry; the 3D preview is Phase 3.

**Block diagrams and fault trees (M24, if they become model data).** Both are structured, not free. A fault tree is drawn top down from the top event, gates as the standard AND, OR and k-of-n shapes. A block diagram is drawn left to right between a start and an end, series in a row, parallel stacked. Both are edited by "add a child" or "add in series", never by free wiring, and both have a computed layout with no stored positions. Spec 5's block diagrams are "nested series, parallel and k-out-of-n blocks", which a nested layout draws exactly.

**Physics domains (Phase 3).** Not a node graph. Their Canvas is the 3D viewer with an outline of geometry, regions, materials, physics, loads, supports and analysis steps. Spec 6 leaves the screens to each milestone. This note only makes sure the frame can host such a view.

## Survey: how established tools draw and edit these models

Read on 2026-12-17. Sources are at the end.

**Stock and flow.**

- Vensim's Rate tool makes "perpendicular arrows, a valve and, if necessary, sources and sinks (clouds)" with two clicks, one at each end. A click on empty sketch makes the cloud. Its Shadow Variable tool puts an existing variable on the sketch a second time, in angle brackets, to cut line crossings.
- Stella separates flows from connectors. A connector shows "an immediate effect of one variable on another", may start at a stock, flow or converter, may end only at a converter or a flow, and cannot feed a stock. Its ghost is the same idea as Vensim's shadow.
- NetLogo's System Dynamics Modeler has four parts: stocks, variables, flows and links. A flow is dragged from a stock or from empty space to a stock or empty space. The generated code cannot be edited; the diagram is the source.
- Insight Maker has stocks, flows, variables, converters and links, and a Ghost primitive "to reduce visual clutter". It draws agent models in the same editor, with states and transitions: "Flows and Transitions ... can only be used to connect certain types of primitives (Stocks for Flows and States for Transitions)".
- XMILE 1.0 keeps the picture apart from the equations. The `<views>` section is optional: "any software which supports XMILE should be able to simulate all whole-models, even those without diagrams". A view holds a position for each stock, flow and aux, the flow's `pts` (which "MUST form right angles"), connectors with `from`, `to` and `angle`, aliases, and groups.

What this gives us:

1. The grammar is the same everywhere: box, pipe with valve, cloud, round auxiliary, thin information arrow. Users who have seen one tool can read another. Ithax should not invent its own.
2. A flow is made by two clicks or one drag, from a stock or empty space to a stock or empty space. Empty space means a cloud.
3. In Vensim, Stella and XMILE the information arrows are stored and the equations must then agree with them. Spec 5 chose otherwise: `connections` is not allowed, and "links follow from equations". So in Ithax an arrow can only be derived. That removes a whole class of error (an arrow the equation does not use) and keeps "Single source".
4. A model without a picture must still open. XMILE says so, and the two spec 5 templates have no `ui` at all. A computed layout is required, not optional.
5. Ghosts answer crowding in large models. They can live under `ui` later. Not needed for #538.

**Agents.**

- AnyLogic draws an agent's behaviour as a statechart: states, and transitions triggered by a timeout, a rate, a condition or a message. A rate transition is "a sporadic state change with a known mean time", exponentially distributed. States may be nested.
- NetLogo has no diagram for agents: the code is the model, and the view shows the world.
- Mesa has none either. Its visualisation is a dashboard of the running model (space, plots), not an editor.
- Insight Maker draws states and transitions inside an agent definition, beside stocks and flows.

What this gives us: spec 5's `population` with `states`, and `transition` with a `rate`, is a rate-only statechart. The statechart drawing (boxes and arrows inside a frame) is the known notation for it, and the well-mixed `contact` setting is the dashed arrow of every textbook SIR diagram. The world view (grid, network) belongs to Phase 3's spaces and to Results.

**Physical components.**

- OMEdit shows each class in three layers: Icon, Diagram and Text. A component is dragged from the Libraries Browser onto the diagram. A connection is drawn from connector to connector in a connect mode. Placement and line routes are stored as annotations beside the model, not in its equations.
- Connections are acausal: no direction, and connectors must match.

What this gives us: the process canvas's port-to-port wiring carries over, with three changes (no arrowhead, many lines per connector, kinds must match), plus rotation. Annotations beside the model are what `ui` already is.

**Reliability.**

- BlockSim has k-out-of-n nodes, mirrored blocks (one component drawn in several places) and subdiagrams, and links fault trees and block diagrams to each other.
- JMP's block diagram starts with a Start block on the left and an End block on the right.
- OpenFTA places the tree itself: the top event at the top centre and children placed automatically, and it greys out gate types that are not valid for the selected symbol.
- EMFTA offers a tree diagram and a table view of the same fault tree.

What this gives us: these are structured editors with computed layout. Offering only valid actions (OpenFTA's greyed gates) is the same rule as offering only valid link targets. A table view beside the diagram is common, as Ithax already does for optimization.

**Node editors in general.** `docs/research/spec-3-node-editor-patterns.md` (M9) still holds: render only what is visible, memoise nodes, a minimap, find, errors on the node and in a list. Two additions from React Flow 12, which the interface already uses (`@xyflow/react` 13.1.0 since 2026-12-24, #704):

- A node with `parentId` is positioned inside its parent and can be held there (`extent: "parent"`). That is the population container, and later grouping.
- Custom edge components can draw a pipe, a valve or a label, and an edge can attach to a node's outline without a handle. That is the flow pipe and the transition arrow.
- React Flow has no layout of its own. Its guide names dagre (MIT) and elkjs. elkjs is EPL-2.0, which this project has already had to keep out of process once (spec 5, OpenSim's Ipopt). dagre has an open fault with nodes inside a parent that link outside it.

## Proposed architecture

### One frame, one notation per domain

The Canvas screen becomes a frame that is the same for every domain, and a **notation** that is chosen by the model's `domain`.

```text
ui/src/canvas/
  frame/        the shared frame: top bar, side panel shell, problems list, review, Run
  graph/        GraphView: the one React Flow host, with selection, keyboard, zoom, find, placing, linking, deleting
  outline/      OutlineView: the read-only fallback
  notations/
    registry.ts     domain -> Notation; the only place a domain's name is compared
    types.ts        the Notation contract
    process/        blocks and connections (moved from CanvasScreen.tsx, model.ts, BlockNode.tsx, ReferenceEdge.tsx)
    plan/           optimization: Table and Diagram (PlanScreen.tsx, plan.ts)
    stockflow/      system_dynamics
    agents/         agent
  session.ts, review.ts, plans.ts, SettingFields.tsx, ...   unchanged, shared
```

A notation is data and pure functions. It never talks to the service, never holds the model, and never keeps state between renders. The frame owns the session.

```ts
interface Notation {
  domain: string;
  /** Whether this notation draws the model. Only the fallback says false. */
  drawn: boolean;
  /** The views of this domain, the first shown first: "graph", "table", "outline". */
  views: readonly ViewSpec[];
  /** Words for the review, undo names and screen readers: "stock", "flow", "transition". */
  nouns: Readonly<Record<string, string>>;

  /** Palette groups: component types, and tools that add something that is not a component (a state). */
  palette(types: ComponentTypes): readonly PaletteGroup[];
  /** The model as a graph. Pure: the same model, types and issues give the same graph. */
  toGraph(model: Model, types: ComponentTypes): Graph;
  /** Places for the nodes that hold none. Pure and deterministic. */
  layout(graph: Graph): ReadonlyMap<string, Point>;
  /** React Flow node and edge components for this notation's kinds. */
  nodeTypes: NodeTypes;
  edgeTypes: EdgeTypes;

  /** Every change is an edit plan built from the model shown, or a refusal with its reason. */
  add(model: Model, item: PaletteItem, at: Point, inside: string | null): EditPlan | Refusal;
  canLink(model: Model, from: End, to: End): boolean;
  link(model: Model, from: End, to: End): EditPlan | Refusal;
  relink(model: Model, edge: GraphEdge, end: "source" | "target", to: End | null): EditPlan | Refusal;
  remove(model: Model, selection: Selection): DeletePlan;
  move(model: Model, places: ReadonlyMap<string, Point>): EditPlan;

  /** What the side panel shows for a selected node or edge: which component, which settings, extra sections. */
  inspect(model: Model, selected: GraphNode | GraphEdge): InspectorSpec;
  /** The accessible name of a node or edge: "Flow infusion, from bag to body, rate $infusion_rate". */
  describe(item: GraphNode | GraphEdge): string;
  /** Whether Run needs an experiment, and why Run is unavailable beyond the shared reasons. */
  run: { experiment: boolean; blocked(model: Model, issues: Issue[]): string | null };
}
```

### The graph, and where each edge comes from

`toGraph` returns nodes and edges. Each carries its **origin**: the place in the model file it stands for. The origin is what makes editing general, because it says which edit changes the thing.

| Origin | Stands for | Examples | Made or changed by | Removed by |
| --- | --- | --- | --- | --- |
| `component` | an entry of `components`, drawn as a node or as an edge | a block; a stock; a transition arrow; a joint | `add_component`, `set_setting` | `remove_component` |
| `connection` | an entry of `connections` | a process connection; a physical connection | `connect` | `disconnect` |
| `setting` | a setting of one component that names another item | a server's `pool`; a flow's `from` and `to`; a transition's `contact`; a joint's `parent` | `set_setting` at that setting | `set_setting` to `null` where the setting allows it, else `remove_setting` |
| `entry` | an entry of a list or object setting of one component | a population's state | `set_setting` at `/states` (the whole list) for the first, at `/states/-` after | `remove_setting` |
| `item` | an entry of another top-level list | a chain's member and link; a decision and a limit | `set_path` | `remove_path` |
| `derived` | something read out of other values | an information link from an expression; a coefficient line; a cloud; a parameter chip | Nothing on the canvas. The value it is read from is changed | Nothing |

A `derived` node or edge is read-only by construction: the frame offers no drag, no delete and no rename for it. Selecting one selects the thing it is read from and focuses the field that holds it.

The frame applies one rule to all of them: an action is a plan of documented edits (`ui/src/canvas/plans.ts`), one batch, one undo step, under the Save rule. A notation cannot write a whole model. That keeps the request-log acceptance row ("only documented `/v1` routes") true for every domain without a new test per domain.

### What the schema already says, and what a notation adds

`GET /v1/schema` already gives each type's `domain`, its settings with `kind`, `refers_to`, `nullable`, `many`, `values`, and `metrics_from` (`src/ithax/service/engines.py`, `describe_setting`). So three things come free for any domain:

- the palette's contents: the types whose `domain` is the model's;
- the side panel's fields, from the settings (as today);
- a `setting` edge for every setting with `refers_to` that holds a value. This is the general form of `references()` in `ui/src/canvas/model.ts`, which hard-codes three.

What the schema does not say, and a notation must:

- shapes, and which component is drawn as an edge (a transition, a joint);
- which settings are the two ends of a pipe or an arrow, as against a side reference;
- links the catalogue does not mark: a transition's `from`, `to` and `contact` are plain identifiers, with nothing to say they name an entry of their population's `states`;
- nesting (a state inside its population).

This split is deliberate. The catalogue stays about meaning, which the model layer and MCP need. The notation is about drawing, which only the interface needs. No layer rule is touched: a notation is interface code, and it reads the service only through the documented schema route.

### What stays shared

All of it is in the frame or in `GraphView`, written once:

- **The session.** `session.ts`, `plans.ts`, `review.ts`, `busy.ts`: one load of the model, one events socket, one undo history, one write at a time. Unchanged.
- **Save, Validate, Run, Undo and redo, Clearing, External edits.** The rules of spec 3 "Canvas behaviour" as they stand. The review compares items by stable id whatever the domain; a notation supplies only its nouns ("stock infusion", not "block infusion") and where a mark is drawn.
- **Selection, moving, deleting, zoom, pan, minimap, fit, find.** One implementation. Find searches each node's and edge's `describe` text.
- **Keyboard and pointer-only use.** The keyboard map of `docs/design/accessibility.md` belongs to `GraphView`. Each drag has a single-pointer form: click the palette item then the canvas; click one end then the other. The Connect dialog becomes a Link dialog that lists the ends `canLink` allows.
- **The side panel.** `SidePanel.tsx` and `SettingFields.tsx` stay the one form for a component. Every `setting` edge can be set from its picker there, which is the universal keyboard and screen-reader path for linking, in every notation, at no extra cost.
- **Problems.** Issues are placed by `path`, as now. An issue on a component drawn as an edge marks the edge.
- **Learn mode.** The step card and highlight take a node or edge id.
- **Parameters, Data and Experiment screens.** Already domain-neutral in how they write. The Experiment screen learns the stepped fields (below).

### How a new domain plugs in

1. Its adapter and catalogue land in the service, with its component types served by `GET /v1/schema` (the domain's own milestone).
2. From that moment the interface opens the domain in the read-only fallback. Nothing is misdrawn, and nothing in the interface changes.
3. A notation folder is added and named in `registry.ts`. The contract test (below) then runs against it without being told to.
4. Its e2e file builds the domain's template by pointer and compares the saved model with the template's.
5. `drawn: true` puts the domain's templates in Home's gallery. `OPENABLE_DOMAINS` is read from the registry, not kept by hand.

A conventions check keeps this honest: outside `notations/registry.ts`, no interface code compares `model.domain` with a literal. Today `CanvasScreen.tsx`, `Palette.tsx`, `review.ts`, `ExperimentScreen.tsx` and `learn/StepCard.tsx` each do.

## Links that live in parameters

The question in #538: can a flow's arrows be drawn and edited without changing the model format? Yes. Each case maps to edits that exist.

### System dynamics

| Action | Pointer | Edits sent (one batch) |
| --- | --- | --- |
| Add a stock or auxiliary | Drag from the palette, or click the type then the canvas | `add_component` `{id: "stock_1", type: "stock", params: {}, ui: {x, y}}`. `initial` is required and left out, so E122 shows until it is filled, as for any block |
| Add a flow between two stocks | Flow tool: click the first stock, then the second. Or drag from one to the other with the tool on | `add_component` `{type: "flow", params: {"from": "bag", "to": "body"}, ui}` with the valve halfway. The side panel opens on `rate` |
| Add an inflow or outflow | The same, starting or ending on empty canvas | `"from": null` or `"to": null`. The cloud is drawn at the click, kept as `ui.from_at` or `ui.to_at` |
| Move a pipe end to another stock | Drag the end; or the side panel's From or To picker | `set_setting` `/from` or `/to` |
| Detach a pipe end | Drag the end to empty canvas; or choose "Outside the model" in the picker | `set_setting` `/from` to `null` |
| Reverse a flow | Context menu, "Reverse" | `set_setting` `/from` and `/to`, one batch |
| Make B depend on A | Drag from A to B with the Link tool; or focus B's expression and click A | Nothing yet. B's expression field opens with `a` put at the caret, as a draft. Committing the field sends `set_setting` `/rate` (or `/equation`, `/initial`) |
| Remove a dependency | Edit the expression | `set_setting` |
| Delete a stock | Delete | `remove_component`. Flows that name it are not removed: validation reports E124 on each, and the pipe end is drawn broken. The confirmation lists them and offers "Detach these flows", which adds a `set_setting` to `null` for each, in the same batch |
| Rename | F2 or the Id field | `rename_component`. The service rewrites `from`, `to` and every expression (`ithax.model.references`) |

Notes.

- **Information links are derived, and only derived.** The interface reads the names in an expression with the whole-name reader it already has (`review.ts`, used for rename marks, checked against `tests/fixtures/rename_cases.json`). It does not parse or judge the expression: E403, E404 and E405 stay the service's. A name that is not a component draws no link, and the service's issue marks the field.
- **The draft is not hidden state.** A link drag only opens a field with text in it. Until the user commits, the model and the picture are unchanged, and the draft dies when the model shown changes (the existing draft rule). There is never an arrow the model does not hold.
- **Clouds are drawn, not stored.** `null` is in the model already. Only the cloud's place is kept, under `ui`.
- **Loops.** A feedback loop is a cycle of derived links and pipes. The canvas draws it as it is; E405 marks an unbroken one. Loop labels (R and B marks) are out of scope.

### Agents

| Action | Pointer | Edits sent (one batch) |
| --- | --- | --- |
| Add a population | Drag from the palette | `add_component` `{type: "population", params: {}, ui}`. E122 shows for `count`, `states` and `initial` until filled |
| Add a state | "Add state" on the container, or the State tool then a click inside it | `set_setting` with `state_<n>`: at `/states` with the whole list for the first state, since a population added with `{}` holds no `states` and a path's parent must exist; at `/states/-` after. And `set_ui` with the whole `ui`, `states.<name>` added |
| Add a transition | Drag from one state to another in the same population; or click one then the other | `add_component` `{type: "transition", params: {"population": "people", "from": "susceptible", "to": "infected"}}`. The side panel opens on `rate` |
| Move a transition's end | Drag the end to another state; or the picker | `set_setting` `/from` or `/to` |
| Set the contact state | Drag from a state to the transition's label; or the picker | `set_setting` `/contact` |
| Clear the contact | The picker's "None" | `remove_setting` `/contact` |
| Set a state's starting count | The count on the state; or the population's side panel | `set_setting` `/initial/<state>` |
| Remove a state | Delete | `remove_setting` at the state's place in `/states`; `remove_setting` `/initial/<state>` when present; `remove_component` for each transition whose `from` or `to` is the state (as a block's connections go with it); and `set_ui`. A `contact` that names it is left, and validation reports E402. The confirmation lists all of it |
| Rename a state | F2 on the state | `set_setting` at its place in `/states`; `remove_setting` and `set_setting` moving its `/initial` key, only when `initial` holds it; `set_setting` on each transition of that population whose `from`, `to` or `contact` is the old name; `set_ui`. One batch, one undo step |
| Rename a population or transition | F2 or the Id field | `rename_component` |

Notes.

- **A state rename is the one place the interface rewrites names itself.** The service has no edit for it, and the catalogue does not mark a transition's `from` as naming a state. The Plan view does the same for a decision and its coefficients, through one resolver. Here it would be one helper in the agents notation that both draws the arrows and renames, so the two cannot disagree. The better home is the service, where an edit for it is planned for M28 (decision 4).
- **E402 stays the service's.** The canvas does not check that `initial` sums to `count`. It shows the issue on the population.

### No format change is needed

Everything on the canvas uses `add_component`, `remove_component`, `rename_component`, `set_setting`, `remove_setting`, `set_ui` and `set_label`, on format 0.18 as it is. `set_ui` replaces a component's `ui` whole, so the interface always sends the whole object. Spec 1 gains one informative paragraph that records the `ui` keys the Canvas writes, so a second client (an assistant placing nodes) writes the same ones. `ui` keys are unchecked by design, so this is documentation, not a format minor.

(Built in M23f, #807, with one change: a new experiment in a stepped domain takes the `length` and `time_step` of the model's first one, `docs/decisions/2026-12-25-a-new-stepped-experiment.md`.) One additive `/v1` change is needed, and the review of PR #620 found it: `set_experiment` takes `time_step` (and `remove_experiment_field` names it), from M23a. Today `set_experiment` refuses the field (E184), so the Experiment screen of step 5 could not set it. With it, a new experiment in a stepped domain takes no default: no `warmup` and no `replications`, which `system_dynamics` refuses (E100), and no `length`, since 8 h is not a whole number of steps in days (E407). The edit gives `length` and `time_step`, which the screen copies from the experiment shown. The Parameters panel also gains a unit field, which needs no `/v1` change (`set_parameter` takes `unit`, #530).

Three more additive `/v1` changes would each make something better. None is needed to close #538. The first is adopted for M23a, the second is planned for M28, and the third is answered by making a clash a load error (decisions 5, 4 and 8):

1. `set_path` reaching `/time_unit` in a `system_dynamics` model. Without it, the time unit can only be shown, since no screen writes a whole model.
2. An edit that renames an entry of a list setting and what names it (a state), so MCP and the interface share one renamer.
3. Component types keyed by domain. `x-component-types` holds one entry per type name, and `_component_types` keeps the first adapter's when two adapters use one name. Nothing clashes today. M25's catalogue or a flowsheet's (`source`, `store`, `body`, `flow`) could.

## The read-only fallback

For any model whose domain has no notation in the registry (today `chain`; after M25, `physical` and `multibody` until theirs land; any domain a newer file names), the Canvas screen shows the **Outline**: the model as written, in words, and nothing that pretends to be a diagram.

- A notice at the top, which stays: "Ithax cannot draw <domain in words> models yet. This is the model as it is written. To change it, ask an assistant or edit the model file. You can still run it and see its results."
- Sections in the file's order: the model's name and description; parameters; components, grouped by type, each with its id, label and settings in the words the side panel uses ("rate of infusion: $infusion_rate"); connections, where the domain has them; and any other top-level list (`models`, `links`) as rows.
- A setting that names another component is a link that selects that row. So a flow's "from bag, to body" can be followed even with no picture.
- No palette. No field can be edited. Nothing is dragged.
- The rest of the frame works: validation and the problems list (an entry selects its row), the notice and marks of an outside change with Accept and Reject, Undo and Redo of what other screens wrote, the experiment picker where the domain has experiments, and Run.
- The Data and Experiment screens behave as for any model.
- Home's gallery does not list a template whose domain is shown this way. A lesson needs the picture.

The Outline is also what a `process` model falls back to when a component names a type no installed adapter has: that component is listed in a "Not drawn" strip, as today's "Other" block is.

The Outline can later be offered as a second view of every domain. It is a linear, text form of the whole model, which is what a screen-reader user needs and what the graph cannot give. That is an option, not part of #538.

## Impact on the process and optimization canvases

Nothing a user can see or do changes. The work is a move behind tests that already exist.

| Today | After | Kind of change |
| --- | --- | --- |
| `CanvasScreen.tsx` `ProjectCanvas` (the `domain === "optimization"` branch) | `frame/` asks the registry | Small rewrite |
| `CanvasScreen.tsx` `ProcessCanvas`: React Flow host, selection, keyboard, zoom, find, placing, delete, notices | `graph/GraphView.tsx` | Move, with the process parts lifted out |
| `CanvasScreen.tsx` `buildNodes`, `buildEdges`; `model.ts` `portsOf`, `references`, `GROUPS`, `categoryOf`, `typeLine`, `nextId` | `notations/process/` (`toGraph`, `palette`, `link`); `nextId` stays shared | Move |
| `BlockNode.tsx`, `ReferenceEdge.tsx` | `notations/process/` | Move |
| `Palette.tsx` (filters to `"process"`) | Shared palette, groups from the notation | Small rewrite |
| `Dialogs.tsx` `ConnectDialog` | Shared Link dialog fed by `canLink` | Small rewrite |
| `review.ts` `NOUNS` by domain | Each notation's `nouns` | Move |
| `PlanScreen.tsx`, `plan.ts` | `notations/plan/`, with views `table` and `diagram`; its copy of the top bar and review wiring goes to the frame | Move, then removal of the copy |
| `session.ts`, `plans.ts`, `review.ts` (rest), `SidePanel.tsx`, `SettingFields.tsx`, `Parameters.tsx`, `ProblemsList.tsx`, `ModelFrame.tsx` | Unchanged | None |
| `SettingFields.tsx` | Gains an `expression` field and "Outside the model" for a `nullable` reference | Addition |
| `ui/src/api/types.ts` `Domain`, `OPENABLE_DOMAINS` | `Domain` is `string` at the edges; the openable set is read from the registry | Small rewrite |

No-regression gates for the move, all existing: `npm run check` with no test removed; `ui/e2e/canvas.spec.ts`, `pointer-only.spec.ts`, `plan.spec.ts`, `learn.spec.ts`, `palette-filters.spec.ts`; the saved coffee shop still equal to `examples/coffee_shop.json` except `ui` and `format_version`; the request log still only documented routes; `ui/perf/canvas.perf.ts` within the M9 measure. The move is made in steps that each keep these green, with no behaviour change in the same pull request as a move.

Two things do change for these domains, both by owner design choices already on record:

- The generic `setting` edge draws a reference for any `refers_to` setting, so a future process block with one gets its line without canvas work. The three existing kinds keep their pattern, icon and word through the process notation.
- Grouping and sub-models (owner review choice 6, "first in line" after Phase 1) get their mechanism: `parentId` nodes in `GraphView`, proven by the population container. They still need a place in the model file, which is its own decision.

## Performance

- **The budget.** Spec 3: with 200 components, selecting a block paints within 100 ms. Measured at M9: at most 30 to 36 ms, median 20 to 22 ms, on 4 cores (`docs/research/perf-M9.md`). That is the baseline every notation is held to.
- **Where a notation could lose it.**
  - `toGraph` on every render. It must run once per model revision and issue set, not per selection. The frame memoises it on the model object, which the session replaces only on a write or reload.
  - New node data objects for unchanged components, which defeat `React.memo`. `toGraph` reuses the previous node's data when the component, its issues and its marks are the same objects.
  - Derived edges. A 200-component stock-and-flow model can carry 400 or more information links. Reading names from an expression is cached by the expression's text. Edges are memoised like nodes.
  - Selection must not rebuild the graph. Selection stays React Flow's own state, as now.
  - Layout. Computed once per model for the nodes without a place; never on selection or pan. It is a pure function of the graph.
- **`onlyRenderVisibleElements` stays on** for every notation. Container nodes work with it.
- **Measured per notation.** `ui/perf/canvas.perf.ts` takes the model to write. Each drawn domain adds a 200-component model: for `system_dynamics`, 67 stocks in a line with 67 flows and 66 auxiliaries that each read two stocks; for `agent`, 10 populations of 6 states with 190 transitions (states are not components, so 200 in all). Same 12 selections, same measure. The numbers go in a research note. They are baselines until targets are set (#206), as M9's is.
- **The bundle.** Notations are split by route, so a process user does not load the stock-and-flow renderers. The interface's JavaScript was 1,283 kB at M9, and M21 already splits the charts.

## Accessibility

The contract makes these a property of every notation, not a per-domain review:

- **Names.** `describe` is required. `GraphView` uses it for `aria-label`, for find and for the live region. A node or edge without a name fails the contract test.
- **Not by colour.** Each node kind has its own shape; each edge kind its own pattern and word (solid pipe, thin link, dotted "starts from", dashed "by contact with"). The contract test checks that no two kinds of one notation share shape and pattern.
- **Keyboard.** The map is `GraphView`'s, so it is the same in every domain. Linking has two keyboard paths everywhere: the Link dialog (C), and the side panel's picker for the setting.
- **Single pointer (WCAG 2.5.7).** Every drag has a click-then-click form in `GraphView`. A notation cannot add a drag-only action, because it adds no pointer handling of its own.
- **Target size, focus, contrast, text size.** From the design system's tokens. A pipe end, a valve and a transition's label are at least 24 × 24 px.
- **Checked.** The axe run of `canvas.spec.ts` (light and dark) is repeated on each drawn domain's template.
- **Owner decision C5** (mouse-first; new keyboard work deferred) is respected: this adds no new keyboard design. It keeps what is built and makes new domains inherit it.
- **The Outline** gives a text reading of any model.

## Testing

- **Contract test, over the registry** (`ui/src/canvas/notations/contract.test.ts`). For every registered notation and every fixture model of its domain (the templates' `model.json`, `benchmarks/spec_5/*/model.json`, the `tests/compat/models/` files of that domain):
  - every component is drawn exactly once, as a node or an edge;
  - every setting with `refers_to` that holds a value is an edge, or its node carries a broken-reference mark;
  - every node and edge has an origin and a non-empty `describe`;
  - `layout` gives every unplaced node a place, twice the same, with no two nodes on one spot;
  - `toGraph` of an empty model and of a model with a type the schema lacks returns without throwing (the interface's version of "no input makes a loader raise").
- **Edit fixtures.** Each action's plan is asserted as the exact edits, then applied by the real service in e2e. For the rename of a state, a shared fixture file is read by the interface test and by a Python test that applies the batch and loads the result with no new issue.
- **e2e per drawn domain** (`ui/e2e/<notation>.spec.ts`):
  - the template opens from Home's gallery and shows its picture (the counts of each node and edge kind are asserted from the model, not from a number in the test);
  - the template's model is built from an empty project by pointer, and the saved model equals `templates/<id>/model.json` except `ui`;
  - it runs, and Results shows the template's expected value;
  - an outside change is named, marked, accepted and rejected;
  - the canvas works from the keyboard for add, link, rename and delete;
  - the axe check passes in both themes.
- **e2e for the fallback.** A `chain` project opens in the Outline, shows the notice, lists its members and links, offers no edit, and runs.
- **A conventions check.** No `domain ===` or `domain !==` against a literal outside `notations/registry.ts`.
- **Python.** Nothing in `src/` changes for #538 itself, so `scripts/check.sh` is unaffected. Each optional `/v1` addition comes with its compat fixture and route test in its own pull request.

## Phased plan

Sizes are in pull requests of the guide's size (one purpose, under about 400 changed lines of product code) and are estimates. "#538" marks what the issue's "Done when" needs. Steps 1 and 2 alone close the issue's second branch ("or that the interface shows them read-only with a message"). Steps 1 to 8 close its first.

| Step | What | Size | #538 |
| --- | --- | --- | --- |
| 0 | Owner decisions, spec text, wireframes | Docs only, 1 PR | Yes |
| 1 | The registry and the contract | 1 PR, about 200 lines | Yes |
| 2 | The read-only fallback (Outline) | 1 PR, about 350 lines | Yes |
| 3 | `GraphView` and the process notation, by moving | 3 PRs, about 1,000 lines moved, under 300 new | Yes |
| 4 | The plan notation and one frame | 1 or 2 PRs, mostly moves | No |
| 5 | Fields and screens for stepped domains | 2 PRs, about 500 lines | Yes |
| 6 | The stock-and-flow notation | 3 PRs, about 900 lines | Yes |
| 7 | The agents notation | 3 PRs, about 900 lines | Yes |
| 8 | Gallery, Learn mode, performance and accessibility records | 1 or 2 PRs, about 300 lines | Yes |
| 9 | A read-only drawing of a chain | 1 PR, about 300 lines | No |
| 10 | Later, each with its own milestone: `physical` and `multibody` notations (M25); block diagrams and fault trees (M24, once #234 item 6 says where they live); grouping; the Outline as a second view everywhere | Not sized | No |

As milestones (decision 1): steps 0 to 2 are built now, as the start of milestone M23a, and stop the misdrawing at once. Steps 3 to 8 are the rest of M23a, about 13 pull requests. It closes before M25, whose two templates would otherwise be hidden the same way. Step 9 is in no milestone yet.

Acceptance checks, in the guide's style. Each is a row for spec 3's "Acceptance tests".

**Step 0. Decisions and design.**
- The owner's answers are recorded in `docs/decisions/2026-12-17-canvas-notations.md` (done).
- Spec 3 carries the rules, with a dated line under "Changes in this version" (done, with this note).
- `docs/design/wireframes/` has a stock-and-flow canvas, an agents canvas and the Outline; `design-system.md` has their node and line styles; `canvas-interactions.md` has their action tables.
- `docs/research/spec-3-canvas-notations.md` holds the survey with its sources.

**Step 1. Registry and contract.**
- `notations/registry.ts` maps `process` and `optimization` to notations that wrap today's screens unchanged, and every other domain to the fallback entry.
- The contract test runs over the registry and passes.
- The conventions check finds no domain literal outside the registry.
- `npm run check`, `npm run build` and `npm run e2e` pass with no test removed.

**Step 2. Fallback.**
- A project of each of `system_dynamics`, `agent` and `chain`, made through `POST /v1/projects` from its template or benchmark model, opens in the Outline with the notice, lists every component and each setting in words, and offers no control that changes the model (`ui/e2e/outline.spec.ts`).
- Run starts a run from the Outline and the Run monitor follows it to done.
- A script's write to that project is named and marked, and Reject restores it.
- No process block is offered for a model that is not a `process` model.
- The request log holds only documented routes.

**Step 3. `GraphView` and the process notation.**
- `CanvasScreen.tsx` holds no process-specific code; `ProcessCanvas` is gone.
- Every existing canvas test passes unchanged in what it asserts: `canvas.spec.ts`, `pointer-only.spec.ts`, `learn.spec.ts`, `palette-filters.spec.ts`, `canvas-layout.spec.ts`, and `CanvasScreen.test.tsx`.
- The coffee shop built by pointer equals `examples/coffee_shop.json` except `ui` and `format_version`.
- `taskset -c 0-3 pytest -m perf`: selecting a block on the 200-component canvas paints within 100 ms, and the new figure is recorded beside M9's.
- No pull request in this step changes behaviour and moves code at once.

**Step 4. Plan notation, one frame.**
- `plan.spec.ts` and `PlanScreen.test.tsx` pass unchanged in what they assert.
- The top bar, review list and Run are rendered by one frame for both domains; `PlanScreen.tsx` holds no copy of them.

**Step 5. Fields and screens.**
- A setting of kind `expression` has a field that shows the service's issues for it (E403, E404, E405) and inserts a name chosen from a list of the model's stocks, flows, auxiliaries and parameters.
- A reference setting the schema marks `nullable` offers "Outside the model" and writes `null`.
- `set_experiment` takes `time_step`; a new experiment in a stepped domain starts with the `length` and `time_step` its edit gives, or the first experiment's (#807), and no `warmup` or `replications` (a request test and a compat test).
- The Experiment screen sets `time_step` and `record_interval` for a stepped domain, and does not offer `replications` or `warmup` for a deterministic one; each field shows the service's issue (E170, E401, E407).
- The Parameters panel's unit field writes and clears a `quantity` parameter's `unit`.
- "New empty project" offers every domain the registry draws.
- Results shows a run of each spec 5 template: its key numbers and its time series.

**Step 6. Stock-and-flow notation.**
- The Drug infusion template opens as three stocks, two flows with pipes between the stocks they name, and the information links its expressions give.
- From an empty `system_dynamics` project, the template's model is built by pointer; the saved model equals `templates/drug_infusion/model.json` except `ui`, `format_version` and `meta.description` (`ui/e2e/stockflow.spec.ts`).
- A flow from empty canvas to a stock saves `"from": null` and draws a cloud; dragging the end onto a stock saves that stock's id.
- Renaming a stock on the canvas changes every flow and expression that names it, by one `rename_component`.
- `benchmarks/spec_5/sir_system_dynamics/model.json`, which holds no `ui`, opens with no two nodes overlapping.
- The contract test passes for the notation over every `system_dynamics` fixture.

**Step 7. Agents notation.**
- The Epidemic among people template opens as one population holding three states, two transitions between them, and the contact line from `infected` to `infection`.
- From an empty `agent` project, the template's model is built by pointer; the saved model equals `templates/epidemic_agents/model.json` except `ui`, `format_version` and `meta.description` (`ui/e2e/agents.spec.ts`).
- Renaming a state is one undo step, and the model then validates with no new issue; so is renaming a state that `initial` leaves out (the template's `recovered`): the batch then holds no edit at `/initial`.
- Removing a state removes the transitions from and to it, after the confirmation lists them.
- A transition cannot be drawn between states of two populations.
- The contract test passes for the notation over every `agent` fixture.

**Step 8. Gallery, Learn, records.**
- Home's gallery lists Drug infusion and Epidemic among people; `ui/e2e/gallery.ts` reads the openable domains from the registry.
- Each of the two lessons runs from "Start the lesson" to its result, with the step highlight on a stock, a flow and a transition (`learn.spec.ts`).
- The pointer-only rule holds for both: any key press other than typing a value fails the test.
- Selecting a node on a 200-component canvas of each drawn domain paints within 100 ms; `docs/research/perf-canvas-notations.md` records the figures.
- The axe check passes for each drawn domain in the light and dark themes.
- `docs/decisions/2026-12-15-gallery-shows-openable-domains.md` gains a dated line that #538 widened the set; spec 3 and spec 4 say so.

**Step 9. Chain drawing.**
- A chain project opens as one card per member and one arrow per link, read-only, with the Outline as its second view.

## Not verified

- Whether the Results screen already draws a stepped domain's `timeseries` and key numbers. It reads tables by name, so it may; nobody has opened one. Step 5 has the check.
- Whether React Flow's `onlyRenderVisibleElements` culls children of a parent node correctly at 200 nodes. The M9 measure had no parent nodes. Step 7's perf run finds out.
- The Modelica Standard Library icons' licence for redrawing as interface icons (BSD-3-Clause as the library is, most likely). M25's question, not this note's.
- No code was run for this note. The line counts are read from the files; the sizes of the steps are estimates.

## Owner decisions

The owner accepted the recommended default of each question on 2026-12-17 (`docs/decisions/2026-12-17-canvas-notations.md`). The options not taken are kept here so the reasons can be read.

1. **When is this built?** Steps 0 to 2 now, as the start of milestone M23a; steps 3 to 8 as the rest of M23a, before M25. The proposal's wording was "with M23's stabilisation"; the build guide's M23a row holds all of steps 0 to 8, so the fallback is that milestone's first step. Not taken: everything after M26; or the fallback only, with drawing left to Phase 3. The fallback is small and ends the misdrawing, and M25 adds two more domains that would otherwise be hidden too.
2. **Information links are derived only.** A link drag opens the target's expression with the name inserted as a draft. Not taken: arrows stored under `ui` with a warning when an expression and its arrows disagree, as Vensim and Stella do. Spec 5 says links follow from equations, and "Single source" says the canvas shows the model and nothing else; stored arrows would be a second truth.
3. **A state's place and a cloud's place live under the owning component's `ui`** (`states.<name>`, `from_at`, `to_at`). No format change; spec 1 lists the keys, informatively. Not taken: states as objects (`{id, ui}`), a format change with a migration.
4. **A state is renamed by the interface now**, in one batch of `set_setting` edits, through one helper that also draws the arrows. **A service edit for it is planned for M28** (parity, C6), since an assistant renaming a state has the same problem; the interface then sends that edit.
5. **The interface can change a system dynamics model's `time_unit`**: `set_path` gains `/time_unit` in a `system_dynamics` model (additive), in step 5. `remove_path` there fails the schema pass, since the key is required.
6. **A model without positions is laid out by the interface's own layered placement** (ranks from the flow or transition graph, order from the model), as the Plan's Diagram and the process grid are today. No dependency is added. Not taken: dagre (`@dagrejs/dagre`); and elkjs, which is EPL-2.0 and was never offered. Templates are small; this is looked at again when a 200-node model without positions is a real case.
7. **The gallery does not list a template of a domain shown only in the Outline**, as #537 decided.
8. **One component type name in two adapters is a load error of the adapter registry**, from M23a. `x-component-types` keeps the first today; nothing clashes yet, and this turns a silent loss into a failing test for M25. Not taken now: a second annotation keyed by domain.

## Sources

Read on 2026-12-17.

- OASIS, "XML Interchange Language for System Dynamics (XMILE) Version 1.0", sections 2.2.1, 5.1 and 6.1: https://docs.oasis-open.org/xmile/xmile/v1.0/xmile-v1.0.html
- Vensim documentation, "Sketch Tools": https://vensim.com/documentation/ref_sketch_tools.html
- isee systems, Stella help, "Connectors": https://www.iseesystems.com/resources/help/v3/Content/08-Reference/01-ObjectsAndProperties/01-BuildingBlocks/Connectors.htm
- isee systems, Stella help, "Creating and Removing a Variable Alias (Ghost)": https://www.iseesystems.com/resources/help/v3/Content/03-BuildingModels/Creating_variable_aliases.htm
- NetLogo, "System Dynamics Guide": https://docs.netlogo.org/systemdynamics
- Insight Maker, manual and primitives: https://insightmaker.com/docs/manual and https://insightmaker.com/primitives
- Insight Maker, "Ghosting": https://insightmaker.com/docs/ghosting
- AnyLogic help, "Transitions" and "Statecharts": https://anylogic.help/anylogic/statecharts/transition.html and https://anylogic.help/anylogic/statecharts/statecharts.html
- Mesa, "Visualization" API: https://mesa.readthedocs.io/latest/apis/visualization.html
- OpenModelica User's Guide, "OMEdit – OpenModelica Connection Editor": https://openmodelica.org/doc/OpenModelicaUsersGuide/latest/omedit.html
- HBK ReliaSoft, BlockSim key features: https://www.hbkworld.com/de/products/software/reliability/blocksim-system-reliability-availability-maintainability-ram-analysis-software/key-features
- JMP, "The Reliability Block Diagram Window": https://www.jmp.com/support/help/en/19.0/jmp/the-reliability-block-diagram-window.shtml
- OpenFTA manual, version 1 (2005): https://www.scribd.com/doc/311251504/OpenFTA-Manual-v1-pdf
- SEI, "EMFTA: an Open Source Tool for Fault Tree Analysis": https://www.sei.cmu.edu/blog/emfta-an-open-source-tool-for-fault-tree-analysis/
- React Flow, "Sub Flows" and "Layouting": https://reactflow.dev/learn/layouting/sub-flows and https://reactflow.dev/learn/layouting/layouting
- In the repository: `docs/research/spec-3-node-editor-patterns.md`, `docs/research/perf-M9.md`, `docs/design/canvas-interactions.md`, `docs/design/design-system.md`, `docs/design/accessibility.md`, `docs/decisions/2026-12-15-gallery-shows-openable-domains.md`.

Two statements in the survey come from search summaries of the vendor's pages, not from the pages read whole: BlockSim's mirrored blocks and subdiagrams, and OpenFTA's automatic placement. The elkjs licence (EPL-2.0) and dagre's (MIT) are stated from memory and must be read from their repositories before either is recorded as a dependency.
