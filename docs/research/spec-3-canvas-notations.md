# Spec 3 research: how other tools draw and edit these models (M23a)

## Question

How do stock-and-flow editors, statechart and agent tools, Modelica editors and reliability tools draw and edit their models, and what does React Flow give for nested nodes, custom lines and layout? (Spec 3, "Research before building", M23a · Notations; #579.) The design that uses the answers is `docs/design/canvas-redesign.md`.

## Finding

Read on 2026-12-17 for the Canvas design of #538, and moved here from it on 2026-12-25.

### Stock and flow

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

### Agents

- AnyLogic draws an agent's behaviour as a statechart: states, and transitions triggered by a timeout, a rate, a condition or a message. A rate transition is "a sporadic state change with a known mean time", exponentially distributed. States may be nested.
- NetLogo has no diagram for agents: the code is the model, and the view shows the world.
- Mesa has none either. Its visualisation is a dashboard of the running model (space, plots), not an editor.
- Insight Maker draws states and transitions inside an agent definition, beside stocks and flows.

What this gives us: spec 5's `population` with `states`, and `transition` with a `rate`, is a rate-only statechart. The statechart drawing (boxes and arrows inside a frame) is the known notation for it, and the well-mixed `contact` setting is the dashed arrow of every textbook SIR diagram. The world view (grid, network) belongs to Phase 3's spaces and to Results.

### Physical components

- OMEdit shows each class in three layers: Icon, Diagram and Text. A component is dragged from the Libraries Browser onto the diagram. A connection is drawn from connector to connector in a connect mode. Placement and line routes are stored as annotations beside the model, not in its equations.
- Connections are acausal: no direction, and connectors must match.

What this gives us: the process canvas's port-to-port wiring carries over, with three changes (no arrowhead, many lines per connector, kinds must match), plus rotation. Annotations beside the model are what `ui` already is.

### Reliability

- BlockSim has k-out-of-n nodes, mirrored blocks (one component drawn in several places) and subdiagrams, and links fault trees and block diagrams to each other.
- JMP's block diagram starts with a Start block on the left and an End block on the right.
- OpenFTA places the tree itself: the top event at the top centre and children placed automatically, and it greys out gate types that are not valid for the selected symbol.
- EMFTA offers a tree diagram and a table view of the same fault tree.

What this gives us: these are structured editors with computed layout. Offering only valid actions (OpenFTA's greyed gates) is the same rule as offering only valid link targets. A table view beside the diagram is common, as Ithax already does for optimization.

### Node editors in general

`docs/research/spec-3-node-editor-patterns.md` (M9) still holds: render only what is visible, memoise nodes, a minimap, find, errors on the node and in a list. Two additions from React Flow 12, which the interface already uses (`@xyflow/react` 13.1.0 since 2026-12-24, #704):

- A node with `parentId` is positioned inside its parent and can be held there (`extent: "parent"`). That is the population container, and later grouping.
- Custom edge components can draw a pipe, a valve or a label, and an edge can attach to a node's outline without a handle. That is the flow pipe and the transition arrow.
- React Flow has no layout of its own. Its guide names dagre (MIT) and elkjs. On 2026-12-25 the npm registry gives `@dagrejs/dagre` 3.1.5 as MIT and `elkjs` 0.12.2 as "EPL-2.0 OR GPL-3.0-or-later"; the design note of 2026-12-17 had elkjs as EPL-2.0 alone. dagre has an open fault with nodes inside a parent that link outside it.

## Decision it supports

- The stock-and-flow notation uses the shared grammar: box, pipe with a valve, cloud, circle, thin arrow. A flow is made from one end to the other, and empty canvas is a cloud.
- Information links are derived from the expressions and never stored.
- The agents notation is a statechart in a frame, with the contact setting as a dashed line.
- A model without places is laid out by the interface. No layout library is added (`docs/decisions/2026-12-17-canvas-notations.md`, decision 6): the models are small, and dagre's open fault is with the nesting that the agents notation needs. That elkjs now also offers the GPL removes the licence reason against it, not the others.

## Not verified

- OpenFTA's automatic placement and its greyed gate types come from a search summary of its manual, not from the manual read whole; a second search on 2026-12-25 did not find it.
- BlockSim's mirrored blocks and subdiagrams are described from search summaries of the vendor's help pages.
- The licences are what the npm registry states; the licence files were not read. Neither library is a dependency.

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
- HBK ReliaSoft, BlockSim help, "Mirroring (Using Blocks in Multiple Locations)": https://help.reliasoft.com/blocksim/content/mirroring_using_blocks_in_multiple_locations.htm
- npm registry, read on 2026-12-25: `npm view @dagrejs/dagre version license` and `npm view elkjs version license`.
