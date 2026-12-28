# Canvas interactions

The interaction rules for the Canvas screen: adding, connecting, selecting, moving, deleting, undo and redo, zoom and pan, saving, validation and error display, running, renaming and external edits. They implement every rule in spec 3 "Canvas behaviour" and serve spec 3 "Design before building" (third item). Styles are in `design-system.md`; keyboard and screen-reader details are collected in `accessibility.md`; the layout is in `wireframes/01-canvas.svg`.

Every product detail traces to a spec. Where the specs were silent, the simplest reading was taken; those choices are marked **(design choice)** and listed in `docs/DECISIONS.md` (2026-11-06). The owner reviewed every one on 2026-11-06 ("Owner design review" in `docs/DECISIONS.md`); choices the owner changed are marked **(owner review choice N)**.

## Spec 3 rules and where they are met

| Spec 3 "Canvas behaviour" rule | Met in |
| --- | --- |
| **Single source.** The canvas shows the model file and nothing else. Every canvas action is one or more model edits. | "The model and the canvas"; the edit column of every table below |
| **Add.** Dragging a block from the palette adds a component with a generated id, such as `server_2`, and default settings. | "Adding a block" |
| **Connect.** Dragging from an output port to an input port sends `connect`. Dragging from an output port that is already connected replaces its connection. | "Connecting" |
| **Delete.** Removes the selection and its connections. | "Deleting" |
| **Undo and redo.** At least 100 steps, covering every model edit. | "Undo and redo" |
| **Save.** Automatic after every edit. There is no save button. | "Saving" |
| **Validate.** Runs half a second after the last edit. Issues appear as a marker on the block and in a list; selecting a list entry selects the block. | "Validation and error display" |
| **Run.** Disabled while errors exist, with the reason shown. | "Running" |
| **Rename.** Changing a component's id updates its connections and any references to its metrics. | "Renaming" |
| **External edits.** The canvas sends `base_revision` on every write and, on a `model` event whose revision it did not produce, reloads the model and shows a one-line notice naming the client. | "External edits", with "Reviewing an outside change" added by the owner review |

## The model and the canvas

- **What is drawn.** One block per entry in `components`, one line per entry in `connections`, and one dashed reference line per `pool` or `target` setting (spec 1, spec 2 "Block reference"). Nothing else is stored or shown: no free text, no groups, no shapes. A block's position is its component's `ui` object (spec 1: "The `ui` object holds canvas position and is never read by an engine"), written as `{"x": <number>, "y": <number>}` in canvas pixels at 100% zoom **(design choice: the keys inside `ui`)**.
- **How it changes.** Every action below sends one request to `POST /v1/projects/{pid}/model/edits` with a batch of edits and `base_revision`, except undo and redo, which use `PUT /v1/projects/{pid}/model` (see "Undo and redo"). A batch is one user action: one save, one undo step.
- **The response is the truth.** After every write the canvas redraws from the model in the response, not from its own guess. If the response is 400 (E180, the edit could not be applied), nothing changed: the canvas keeps the model it had and shows the issue's message as a one-line notice.
- **Where the model comes from.** On opening a project the canvas reads `GET /v1/projects/{pid}/model` and subscribes to `GET /v1/projects/{pid}/events`.
- **Optimization models.** A model with `"domain": "optimization"` has no components (spec 1). It is not tied to the three Phase 1 optimization templates: any domain's plan, mix, rota or allocation uses it. Its Canvas screen has two views of the same model, with a switch at the top **(owner review choice 4; spec 3 "Screens" item 2 updated)**:
  - **Table view:** a table of decisions (name, unit, type, lower, upper), the goal (sense and one coefficient per decision, read as a sentence: "Maximise weekly profit"), and a table of limits (name, one coefficient per decision, operator, right-hand side). Like a spreadsheet solver; quick to type into.
  - **Diagram view:** each decision is a card ("Tablets, batches per week") and each limit is a card ("Granulator hours ≤ 120"); a line joins a decision to each limit it uses, labelled with the coefficient ("2 h per batch"). After solving, decision cards show their values and each limit card fills to show how much of it is used; a limit that is fully used is marked "Tight: this is what holds you back". Cards are placed automatically, left to right; their positions are not stored in the model.
  - **Domain words.** Decisions and limits have a plain name, a unit and an optional icon (a pill, a plane, a truck, a steel coil), so the model reads in the user's terms. As built (AKS-137): spec 1's variables and constraints hold only `id`, `type`, bounds, coefficients, `op` and `rhs`, and an unknown key is E100, so the name is the id and the unit and icon wait for a place in the model file (logged in `docs/DECISIONS.md`). The Diagram view is read-only: choosing a card opens its row in the Table view.
  - Each change in either view is a `set_path` edit on `/variables`, `/objective`, `/constraints`, `/solver`, `/sets` or `/tables`. Undo, redo, saving, validation and Run work as on the graph. Network-shaped plans (for example routes from 5 depots to 40 stores) need the indexed layout, built at M10 (AKS-123: `sets`, `tables`, `over`, `for` and `terms`, format 0.2). As built, both views open an indexed plan as written: a notice says it is indexed and that its terms are changed in the model file or with an assistant, and its sets and tables in the Table view (spec 3 "Canvas behaviour"; #118); a decision reads "one for each depots × customers"; the goal and each limit read in words with Σ ("For each depots: Σ over customers ship[depots, customers] ≤ supply[depots]"); the Diagram draws one line per term. A map of sources and destinations is left for later (logged in `docs/DECISIONS.md`), and editing the terms is #618. Spec 3 listed `set_path` for `meta`, `run`, `objectives`, `constraints` and `search` only, so an optimization model's `variables` and `objective` could not be edited at all; `variables` and `objective` were added to `set_path` and `remove_path` (2026-11-06, logged in `docs/DECISIONS.md`).

## Adding a block

| Action | Pointer | Keyboard | Edit sent |
| --- | --- | --- | --- |
| Add by dragging | Drag a block type from the palette and let it go on the canvas; Escape puts it back | | `add_component` with the generated id, the type, default `params` (a branch: `rule` `least_busy`, #827) and `ui` at the drop point |
| Add without dragging | Click a block type in the palette (it shows as "placing"), then click the canvas where it should go; Escape cancels | | Same |
| Add with the keyboard | | Focus a block type in the palette and press Enter | Same, with `ui` at the centre of the visible canvas, moved down by 24 px until it overlaps no block |

- **Where it lands** (#715). While a block type is dragged, its item in the palette dims. Over the canvas the block is drawn at its own size where it will land, centred on the pointer and on the 8 px grid; anywhere else its name follows the pointer, and letting go there adds nothing.
- **Onto a connection** (#715). A block with one input and one output (server, queue, delay, batch, unbatch, store) that is let go on a connection's line, or within 8 px of it on the screen, joins it: `a.out → b.in` becomes `a.out → server_1.in` and `server_1.out → b.in`. The line turns `accent` and the drawn block says "Joins this line" before it is let go, and a notice says between which ports it now sits. It goes between the line's ends, 48 px from each; only where the gap is too short do the blocks after it give way, each no further than it must, and they are drawn there before it is let go (`docs/decisions/2026-12-25-a-joining-block-makes-room.md`). It is one batch (`add_component`, two `connect` and a `set_ui` for each block that moved) and one undo step. Clicking the type and then the line does the same; from the keyboard, add the block and connect it with C. A block without one input and one output (a source, a sink, a resource, a branch with no routes yet) lands beside the line and joins nothing (`docs/decisions/2026-12-24-a-block-joins-the-line-it-lands-on.md`).
- **Generated id.** `<type>_<n>`, with `n` one more than the highest number already used by a component id of that form in the model, whatever the component's type, so a block renamed to `server_4` is never clashed with (1 if there is none; AKS-136): the first server is `server_1`, the next `server_2` (spec 3 example), and after deleting `server_1` the next server is still `server_3`, not `server_1` **(owner review choice 5)**. Reusing a name would make the review marks of "External edits" show "server_1 changed" when one block was removed and another added, and would make older runs' results appear to describe the new block. The only reuse left is deleting the newest block of a type and then adding one; a counter that never goes back needs a stored field and is logged for the spec 3 update. This numbering matches JaamSim's (`spec-3-interface-study.md`). The id fits spec 1's identifier pattern because block type names do.
- **Two clients adding at once.** If an assistant and the canvas both add `server_2`, the second write fails with 409 E181 (its `base_revision` is stale) or 400 E180 (duplicate id); the canvas reloads as in "External edits" and nothing is overwritten.
- **Default settings.** `params` is `{}`. A setting with a default that `GET /v1/schema/components/{type}` declares is left out, since an absent setting takes its default (spec 1), and the side panel shows that default; a required setting with no default is left out too, so the new block shows an E122 error until it is filled in. This is correct behaviour, not a fault: the error tells the user what to fill in, and the block writes only what the model needs, so a model built on the canvas can equal a hand-written one (AKS-136). The side panel opens on the new block.
- **After adding,** the new block is selected and has keyboard focus.
- **Palette contents** come from `GET /v1/schema`: only block types the installed adapters provide are listed, in the three groups of `design-system.md` (flow, work, resource). A filter box at the top of the palette narrows the list by name, id or description; "Kind" shows one group (All kinds, Flow, Work, Resources, Other); "Order" lists them by kind in their groups, A to Z, or most used in this model first (the count of each type's blocks, then by name), one list in the last two (#272; owner review choice 12).

## Connecting

| Action | Pointer | Keyboard | Edit sent |
| --- | --- | --- | --- |
| Connect by dragging | Press on an output port, drag to an input port, release | | `connect` with `from` `<id>.<port>` and `to` `<id>.<port>` |
| Connect without dragging | Click an output port, then click an input port; Escape or a click on empty canvas cancels | | Same |
| Connect with the keyboard | | Select a block and press C: the "Connect" dialog lists the block's output ports and, for the chosen port, every input port in the model by block id; Enter connects | Same |
| Connect from the side panel | In the side panel's "Connections" section, each output port has a picker listing every input port | Same picker, by keyboard | Same |
| Replace a connection | Any of the above from an output port that is already connected | Same | `connect`; the service replaces the old connection (spec 3 "Model edits") |
| Disconnect | Select a connection and press Delete, or set the port's picker to "Not connected" | Same | `disconnect` with `from` |

- **Valid targets.** While connecting, the input ports of every other block get an `accent` ring. Dropping on anything else (empty canvas, an output port, a block's body) cancels and sends nothing. A connection from a block to its own input is allowed if the model allows it; the canvas does not judge the model, validation does.
- **Replacing is visible.** An already-connected output port shows its current target in its tooltip and in the side panel. When a connection replaces another, a one-line notice says so: "`arrivals.out` now goes to `queue_1.in` (was `till.in`)." It disappears after 8 seconds or on the next action, and Undo restores the old connection.
- **Routes of a branch.** Each route is its own output port, named after the route (spec 1). Adding a route in the side panel (`set_setting` on `/routes`) adds the port.
- **The order of the routes** (#715). Where the rule reads it (`least_busy` and `shortest_queue`: the first of equally busy blocks or equally short queues; `attribute`: the first match, else the last route), the side panel lists the routes under their field, in order. A row is dragged by its handle, or moved by its "Move up" and "Move down" buttons; each move is one `set_setting` on `/routes`. By probability the order means nothing, and there is no such list.
- **Reference lines** (a server's `pool`, a schedule's or failure's `target`) are not connections. They are set in the side panel with a picker of matching blocks (`set_setting`), and drawn in the resource colour with no arrowhead and a pattern, icon and word for each kind: long dashes and "staffs" for a pool, dots and "sets hours" for a schedule, dash-dot and "breaks down" for a failure (`design-system.md` "Line styles") **(owner review choice 3; spec 3 "Canvas behaviour", "References" rule)**.

## Selecting

| Action | Pointer | Keyboard |
| --- | --- | --- |
| Select one block or connection | Click it | Tab to it; Enter or Space selects |
| Add or remove from the selection | Ctrl+click | Ctrl+Space on the focused item |
| Select several by area | Shift+drag on empty canvas draws a box; blocks inside are selected | |
| Select all | | Ctrl+A |
| Clear selection | Click empty canvas | Escape |
| Find and select a block | | Ctrl+F opens "Find block": type part of an id, label or type; Enter selects the block and centres the view on it |

- **Side panel follows the selection.** One block: the issues that none of its fields shows, its settings form, connections, id, label and position (x, y) (#596). One connection: its `from` and `to`, with a "Disconnect" button. Several items: their count and a "Delete" button. Nothing (the panel is then closed, and the project's name in the top bar opens this; a project opened from the Build form starts with it, #1064): the model's name, question, run length, key measure and last answer (#845), then its parameters, with "Add a parameter", closed until it is wanted (`set_parameter`), 25 at a time with a filter by id when there are more (#752), and below them a table of every block with its type, connections and issue count, each row with a "Select" button. The table is the text alternative to the drawing (`accessibility.md`, "Screen readers").
- **Selection is not a model edit** and is not saved. It is not undone by Undo.

## Moving

| Action | Pointer | Keyboard | Edit sent |
| --- | --- | --- | --- |
| Move blocks | Drag a selected block; all selected blocks move together | Arrow keys move the selection by 8 px, or the item with the focus, which they select first (#886); Shift+arrow by 40 px | One `set_ui` per moved block, in one batch, when the drag ends; for the keys, one such batch at each press, sent at once (a press while a write awaits its answer is ignored) |
| Move without dragging | Context menu "Move to…", then one click on the canvas; or type x and y in the side panel's "Position" fields | The "Position" fields | `set_ui` |
| Snap | Blocks snap to an 8 px grid | Same | |

- **One step per move.** A drag is one batch and one undo step; a run of arrow presses on the same blocks without a 500 ms pause is one write per press joining one undo step **(design choice; AKS-136, review of PR #45)**.

## Deleting

| Action | Pointer | Keyboard | Edit sent |
| --- | --- | --- | --- |
| Delete the selection | Right-click > Delete, or the side panel's Delete button | Delete or Backspace, for the item with the focus when it is not selected (#886) | One batch: `remove_component` for each selected block (its connections go with it, spec 3 "Model edits"), and `disconnect` for each selected connection whose block is not also being removed |

- **Confirmation dialog** **(owner review, Step 4)**. Delete opens a dialog: "Delete 2 blocks?", one sentence naming what goes ("This removes Till, Baristas and 2 connections. You can undo it with Ctrl+Z."), a tick box "Don't ask me again", Cancel and Delete. Focus starts on Cancel; Escape cancels. Ticking the box turns off Settings, Canvas, "Ask before deleting" (on by default), which turns the dialog back on.
- **After deleting,** the one-line notice says what went: "Deleted `till` and 2 connections. Undo (Ctrl+Z)." Undo restores everything the delete removed.
- **Removing a single connection** (Delete on a selected connection, or a picker set to "Not connected") does not ask: it is one line and undoable.
- **References are not repaired.** Deleting a `resource_pool` that a server names in `pool` leaves the reference, and validation shows E124 on the server. The canvas does not change other blocks' settings behind the user's back.

## Undo and redo

- **Depth** **(owner review choice 1).** Settings, Canvas, "Undo steps to keep" sets how many steps are kept. The recommended value comes from the hardware tier (spec 3 "Hardware tiers"): 200 on low, 500 on mid, 1,000 on high; Settings shows "Recommended for this computer: N" with a reset button, and an estimate of the memory it costs (about 2 MB per 100 steps for a 200-component model). The smallest value allowed is 100, because spec 3 asks for at least 100 steps. Each step is one batch: one add, connect, delete, move, rename, settings change, parameter or experiment change, from any screen of the project. Undo covers every model write the interface makes, so it covers every model edit (spec 3).
- **Keys.** Undo: Ctrl+Z. Redo: Ctrl+Shift+Z or Ctrl+Y. Buttons in the top bar do the same, with the name of the step in their tooltip and accessible name: "Undo: delete `till`".
- **How it works (design choice; spec 3 "Canvas behaviour" updated).** Before each write the interface keeps the model as it was, with its revision. Undo sends that earlier model with `PUT /v1/projects/{pid}/model` and `base_revision` set to the current revision; redo sends the later one the same way. A whole-model write was chosen over inverse edits because some edits have no inverse in the edit list: `set_setting` that creates a new optional key (for example `queue_capacity`) cannot be taken back with an edit, since there is no edit that removes a component setting. A whole-model write restores exactly what was there, including `ui`. The cost is memory: one copy per kept step, held only while the project is open.
- **A new action clears the redo steps,** as in every editor.
- **Undo is a write like any other.** It increments the revision, saves automatically, triggers validation, and shows on other clients as a `model` event from `ui`.
- **The history is per open project and per window.** It is not saved; it is cleared on closing the project.
- **External edits clear the history** (see "External edits"), because an earlier model would silently undo the other client's change. The review marks of "External edits" take Undo's place as the way back from an outside change.

## Zoom and pan

| Action | Pointer | Keyboard |
| --- | --- | --- |
| Zoom in or out | Mouse wheel or touchpad pinch, centred on the pointer; or the + and − buttons | Ctrl+= and Ctrl+− |
| Zoom to fit | "Fit" button | Ctrl+0 |
| Put everything in order from left to right | "Tidy" button, one undo step (#817) | Tab to the button, Enter |
| Zoom to 100% | Click the zoom percentage | Ctrl+1 |
| Pan | Drag on empty canvas; or Space+drag anywhere; or drag in the minimap | Arrow keys when nothing is selected and no item was reached with Tab (40 px per press) |
| Overview | Minimap at the bottom right while part of the drawing is outside the view: click or drag to move the view | |

- **Range:** 20% to 200% (at larger text the least zoom is 20% divided by the text size, since the drawing grows with it) **(design choice; React Flow's default is 50% to 200%, too narrow to fit 200 blocks on one screen; `spec-3-node-editor-patterns.md`)**.
- **One fit** (#753): "Fit" and Ctrl+0 give one view: the whole model, no larger than 100%, with no block under a pane or anything else over the drawing. The opening view is the same fit as far as its text stays readable (below). A canvas lower than 20 rem has no minimap (`docs/decisions/2026-12-25-one-fit-for-the-canvas.md`).
- **On opening** a project the view fits the whole model as far as its text stays readable. Zoom and pan are not saved in the model and are not undoable.
- **A readable opening view** (#1030). The opening view, and every fit the canvas makes by itself, stops at the zoom where the smallest text of the drawing is 11 px. A larger model then opens on the start of its flow: its left edge, and its top edge or its middle where the height fits. "N outside the view" beside the zoom controls counts the items not wholly in view and, when chosen, does what "Fit" and Ctrl+0 do: the whole model, however small.
- **Fitted again** (#1030). While the view is the one a fit gave, a change of the window's or the canvas's size, or a notice, the answer card, the problems list or the names of the block types that would cover a block, fits it again by the same rule. The side panel never does ("Panes over the drawing"), though one that has been open from the start, as in a lesson, keeps its room in these fits until it is closed, and while one that opened later is open only a change of the canvas's size does: the selected item is moved clear of what comes. A view the user moved, by any pointer or key, stays until the next fit they ask for.
- **Below 50%** blocks show only their stripe, icon and badges (`design-system.md`), so markers stay visible.

## Saving

- **Automatic after every edit; no save button** (spec 3). There is no unsaved state: a change exists only once the service has written it.
- **Save state in the top bar,** as text with an icon: "Saved" (with the revision in the tooltip), "Saving…" while a write is in flight, with the seconds once it has taken one ("Saving… 2 s"; #696), "Not saved: the service is not answering. Retrying." if a write fails for a network reason. While not saved, the canvas is read-only and the pending batch is retried every 2 seconds **(design choice)**; nothing else is queued, so the user cannot pile up changes the service never saw.
- **One write at a time.** While a write awaits its answer the canvas takes no other change: the controls that change the model are unavailable (they keep the focus), keys that change it are ignored, a change tried anyway is not made and a notice says so, and a text field's commit is refused: the field shows the saved value again and the notice reads "Not saved: the canvas was saving. Make the change again." Nothing is kept or sent later. A draft never outlives a change to the model shown: whenever the model changes (a write's answer, a reload, another client's revision) every field shows the saved value (AKS-136, review of PR #45). On a local service the wait is a few milliseconds.
- **A typed value waits (#795).** The exception to the rule above: a text or a choice given in a plan's Table view or in the Parameters panel while a write awaits its answer is saved after it, and what is being typed there stays while the canvas's own write is answered. The focus stays in its cell when a row is renamed. A value that cannot be saved is never dropped in silence: "Not saved: Gap limit, "0.01"." with the reason, until it is dismissed or that field is saved. Buttons (Add, Remove, Undo) and the drawing do not wait: they keep the rule above.

## Validation and error display

- **When.** 500 ms after the last edit (spec 3), the canvas calls `POST /v1/projects/{pid}/validate`. Each new edit restarts the 500 ms timer. A validation that was sent before a later edit is ignored when it returns; the later one replaces it. Validation also runs on opening the project.
- **Markers on blocks.** An issue whose `component` names a block puts a badge on that block: a round "!" badge in `error` for errors, a triangular "!" badge in `warning` for warnings, each with a count (`design-system.md`). Errors also outline the block in `error`. Shapes differ as well as colours (WCAG 2.2 success criterion 1.4.1).
- **To fill in** (#600). A required setting that was never given is not an error: its block has a pill with a pencil and "To fill in", its field the same words in place of a message, and the list its own rows between the errors and the warnings. After a press of Run the same ones have the look of errors, until each is filled in or the screen is loaded again.
- **The problems list** lies over the bottom of the drawing, only while there are problems (the counts are still announced when there are none, #1064): one row per issue, errors first, then what is to fill in, then warnings, each in model order. A row shows the severity icon and word, the component id, the `message`, the `hint`, and last and small the code ("Code E122"; spec 1 issue object; #91). The header shows the counts: "2 errors, 1 warning"; when the last issue counts others that are not listed (spec 1 "Validation", #702), "At least 2 errors, 1 warning". More than 25 issues are read a page at a time (#752).
- **Selecting a list entry selects the block** (spec 3) and centres the view on it, and the side panel opens at the block; the focus stays in the list, so that the problems can be gone through (`accessibility.md`). Entries without a component (for example E170 on an experiment, or E150 on a parameter) open the screen that edits that part: the Experiment screen for `/experiments/...`, the side panel's parameter list for `/parameters/...`, turned to the parameter, with the focus on the field the issue names (#752).
- **From a block to its issues.** The selected block's issues are also listed at the top of its side panel, so they can be read without the list. Hovering a badge shows the messages as a tooltip, which also appears on keyboard focus (success criterion 1.4.13).
- **Field errors.** When an issue's `path` points at a setting, that field in the side panel shows the message under it in `error`, with an icon (success criterion 3.3.1), and the hint as the suggestion (success criterion 3.3.3).
- **Announcements.** When the counts change, a polite live region announces them: "2 errors, 1 warning." (success criterion 4.1.3).
- **W201 (unstable server) is shown before any run,** as a warning on the server. Findings repeat it after the run (spec 4 `unstable`).

## Running

- **The Run button** is in the top bar, beside "Run options" (below), which has the experiment picker (the model's experiments by id; default `base` or the first). Ctrl+Enter does the same from anywhere in the project. It sends `POST /v1/projects/{pid}/runs` with `experiment_id`, then opens the Run monitor. For an optimization model there is no experiment picker and no `experiment_id` (spec 3).
- **Disabled while errors exist, with the reason shown** (spec 3). Beside the disabled button a visible text says why: "2 errors. Fix them to run.", or "At least 2 errors. Fix them to run." for a list that was cut (#702). The text is a link that focuses the problems list. The reason is never only in a tooltip, because a disabled button cannot take keyboard focus.
- **Something to fill in** also keeps Run waiting: "3 settings to fill in before you can run." The text leads to the field of the first, and so does Run (#600).
- **Also disabled,** with its reason, while a write is unsaved ("Saving…") or while validation is pending ("Checking…"), so a run never starts on a model the user has not seen validated.
- **Pointer over a disabled Run** **(owner review choice 9):** the "not allowed" pointer (a circle with a line through it) when errors block the run, with a tooltip repeating the reason; the "progress" pointer (arrow with a spinner) while saving or checking, since Run is about to be ready. The visible reason text stays, because keyboard and touch users never see the pointer.
- **Changes to review do not disable Run.** When an outside change is still unreviewed, the top bar shows "N changes to review" beside Run (see "External edits").
- **Warnings do not disable Run** (spec 1: "Errors block a run. Warnings do not").
- **If the service refuses the run** with 422 (errors appeared since the last validation) or E172 (target unavailable), the issues go into the problems list and a one-line notice says the run did not start.

- **Run options** (#1064). A button after Run, "Run options", opens the experiment, the fidelity and "Run on", each only where the domain has it (a plan has "Run on" alone, and a line that says it runs on this computer while there is no remote host); it closes with Escape, with a press outside it, as the focus leaves it, or by its button, and Escape gives the focus back. It is a caret of one size; what is not as usual (an experiment other than the default, a sketch, a remote host) stands in words before Undo, "Next run: rush, Sketch", so that no button moves.

## Panes over the drawing

The drawing has the whole screen and the panes lie over it (#1064); a plan and the outline have it too, but what they show with it takes its own room, since it would cover their rows. On a model drawn as a graph no pane that opens, closes or is resized changes the drawing's size.

| Pane | Shown | Pointer | Keyboard |
| --- | --- | --- | --- |
| Block types | Always, as a strip of icons; the outline and the plan have none | "Show names" opens it to the filter, Kind, Order and names; the choice is remembered | F6 to it, arrows through the types, Enter adds; Tab to "Show names" |
| Side panel, the selection | While something is selected, in a lesson and in a review | Select an item; Close, or a click on the empty canvas, clears the selection | Enter on an item; F6 to the panel; Escape clears the selection |
| Side panel, the model | On demand | The project's name in the top bar, again to close | Tab to the name, Enter; Escape closes it and gives the focus back |
| Problems list | While it has an entry: an error, a warning or a setting to fill in (#600) | As before | F6 to it, or "N errors" beside Run |
| Minimap | While part of the drawing is outside a view the user did not fit whole | Click or drag | Not needed: the arrow keys pan |

- **A selected or focused item is never left under a pane** (WCAG 2.2 success criterion 2.4.11). When a pane lies over it, the view moves sideways, or up or down, by just enough, at the same zoom, once the pointer is up; when the panel closes and the user has not moved the view since, it moves back.
- **The panes keep clear of each other.** The notices, the zoom controls, the answer card and the problems list lie between the strip and the side panel, and narrow with them. The answer card stands above the problems list.

## Renaming

- **Where.** The side panel's "Id" field, or F2 on a selected block, which moves the focus to that field (AKS-136: editing in place on the block is left for later). Enter accepts; Escape cancels; leaving the field accepts.
- **Edit sent.** `rename_component` with `id` and `new_id`. The service rewrites connections, `schedule` and `failure` targets, `pool` references, objectives and constraints (spec 3 "Model edits"), so references to the component's metrics (`till.wait.mean` becomes `counter.wait.mean`) follow. That is how the spec 3 rule "updates its connections and any references to its metrics" is met: by the service, in one edit, so the assistant and the interface behave the same.
- **A duplicate id** is rejected by the service (E180, 400): the field shows the message under it and keeps the typed text; nothing changes.
- **An id that does not match the identifier pattern** is applied, and validation shows E111 on the block, as for any other edit (spec 3: a batch that applies is saved even if validation then reports errors). The field's hint states the pattern before the user types.
- **Label.** The optional `label` (spec 1) is edited in its own field under the id. It is free text, shown as the block title (`design-system.md`); ids stay what findings and metrics use. Edit sent: `set_label` with `id` and `label`; an empty field sends `label` `null`, which removes it.

> **Spec gap found and closed.** Spec 1 gives each component an optional `label` outside `params`, but spec 3's edit list had no edit that sets it: `add_component` takes `id`, `type`, `params` and `ui`; `set_setting` works inside `params`; `set_path` is limited to named top-level keys; `set_ui` only sets `ui`. Spec 3 "Model edits" now has a `set_label` edit (2026-11-06, logged in `docs/DECISIONS.md`).

## External edits

- **Every write carries `base_revision`** (spec 3), the revision of the model the canvas is showing.
- **Knowing its own writes.** The canvas records the revision returned by each of its writes. A `model` event on `GET /v1/projects/{pid}/events` whose revision is one of them is ignored. An event that arrives while one of the canvas's own writes is still waiting for its answer is held until that answer arrives, so the canvas does not mistake its own write for someone else's.
- **On a `model` event it did not produce,** the canvas reloads the model (`GET .../model`), keeps the selection where the selected ids still exist, clears the undo and redo history (see "Undo and redo"), and shows a one-line notice naming the client from the event's `client` field (spec 3 "Client header"): "The model was changed by an assistant (mcp). The canvas has been reloaded; undo history was cleared." For `script`: "by a script"; for `ui`: "in another window"; with no client: "by another program".
- **On 409 E181** (the canvas's own write raced another client's), nothing was applied. The canvas reloads as above, and the notice says: "Your last change was not saved because the model had just been changed by an assistant (mcp). Please make it again." The change is not replayed automatically, because it may no longer make sense.
- **Notices are one line,** stay until dismissed or replaced, and are announced in a polite live region. They lie over the top of the canvas, so that one that comes or goes does not move the drawing (#712). One that would cover a block of the fitted view has the view fitted again below it; a view the user moved stays (#753).

### Reviewing an outside change **(owner review choice 2)**

Like a "show diff" view in version control: the canvas shows what another client changed, and the user accepts or rejects each change.

- **Baseline.** Before reloading, the canvas keeps the model it was showing. It compares that model with the reloaded one, by component id, connection `from` and setting path. A component whose only difference is its id, with every reference rewritten to match, is one "Renamed: `till` → `counter`" change, not a removal and an addition.
- **Marks** (`design-system.md`, "Block states"): an added block or connection gets a dashed `success` box and an "Added" chip; a changed block a dashed `accent` box and a "Changed" chip, with the changed fields marked in the side panel showing old and new values; a removed block stays as a ghost outline with a "Removed" chip. Each mark has a word, so it does not rely on colour.
- **Accept or reject.** Hovering a marked item, or focusing it, shows Accept and Reject. Accept clears the mark. Reject puts that one item back as it was in the baseline: the canvas builds the current model with that item restored and writes it with `PUT /v1/projects/{pid}/model` and `base_revision`, so it is an ordinary save and other clients see it as a `model` event from `ui`. The notice offers "Review N changes", "Accept all" and "Reject all".
- **Keyboard and screen readers.** The side panel's "Changes to review" list holds one row per change with Accept and Reject buttons; selecting a row selects and centres the item.
- **The change is already saved.** The service applied the other client's edit before the canvas saw it. Until reviewed, the model with the change is the model: Run uses it, and the top bar shows "N changes to review" beside Run.
- **Ending a review.** Marks clear when every change is accepted or rejected, when the user chooses "Accept all", or when the project is closed. A further outside change starts a new comparison against the model then shown, keeping unreviewed marks from before.
- **Conflicts.** If a Reject's write fails with 409 E181 because yet another change arrived, the canvas reloads, recomputes the marks against its baseline, and says so in the notice.
- **As built (AKS-137, review of PR #46; spec 3 "Canvas behaviour", External edits).** The canvas keeps one baseline, the model before the first outside change not yet reviewed, with the user's own writes taken into it; the marks are always the baseline compared with the model shown, so a later outside change composes with the earlier ones, and an item the other client puts back loses its mark. A rename was shown as a removal and an addition at first: keeping renames as one change across several outside writes by composing them went wrong (the review of PR #46). Since #263 a block's rename is one "Renamed" change again, read from the one comparison of the baseline with the model shown, never composed: the removed and added block that differ only by the rename, and every change the rename alone explains, are its parts (`reviewChanges` in `ui/src/canvas/review.ts`). Accept takes the item into the baseline and writes nothing; Accept all makes the model shown the baseline; Reject of a rename sends the service's `rename_component` back (#498), and every other Reject and Reject all (which writes the baseline) are whole-model writes; each is one undo step, and like every other change they wait while a write awaits its answer. A removed connection is drawn as a dashed ghost line when both its blocks are drawn. A change of the user's own to the renamed block, or to an item naming it, takes a marked rename in with it, with the notice "Your change builds on the renamed block, so the rename till → counter was accepted. To take it back, rename the block." until dismissed: the one marked item that comes in without Accept (judge's decision, 2026-12-14, B limited to the rename; review of PR #505). A Reject of one item, or an Accept, that would leave the model or the baseline naming a missing block is refused with a message naming the block and what to do first; a rename's own Reject and Reject all are never refused, and Reject all says when the baseline it writes names a missing block (judge's decisions C and later, 2026-12-14).

## Trying a change

Added from the AI persona walkthroughs (`docs/research/spec-3-persona-walkthrough-business.md`, problem 1), confirmed in the owner design review.

- **"Try a change"** sits beside any number or quantity field in the side panel, including each number or quantity field inside a distribution (its `mean`, `sd`, `min`, `max` and so on), but not beside the distribution as a whole. Spec 1 "Parameters" allows only `integer`, `number` and `quantity` parameters, so a whole distribution cannot be one. It opens a small form: "What value do you want to try?" (for example service time 1.2 min instead of 1.8 min, or capacity 3 instead of 2), and a name for the option ("Faster coffee machine").
- **Edits sent, in one batch and one undo step:** `set_parameter` creating a parameter (named from the block and setting, such as `till_service_mean`, with the current value), `set_setting` linking the field to it (`{"$param": "..."}`), with `path` naming the field itself; for a distribution that is the field inside it, such as `/service/mean`, so the `dist` and its other fields stay as they are, and `set_scenario` on the selected experiment adding a scenario that sets the parameter to the tried value. If the field is already linked to a parameter, only the scenario is added. If the experiment's search varies that parameter, `remove_path` first takes the search out, which the form says before the option is added (#824), since the search would replace the value tried. A capacity that a schedule's shift holds back, or the other way round, is raised together with it, and the form says so (#1035).
- **Keeping the baseline.** If the selected experiment has no scenarios of its own, it is running the implicit `default` scenario (spec 1 "Experiments"), and adding the tried option would replace it. So the same batch first adds a `set_scenario` with id `baseline`, an empty `set` and the name "Current model". If `baseline` is already taken, it uses `baseline_2`, then `baseline_3`. `default` is reserved and never used. The comparison then always has the current model on one side.
- **Result:** the field shows "Uses parameter `till_service_mean`", and the Experiment screen lists the new option beside the others. The user never has to learn the word "parameter" to compare two options.
- **As built (AKS-120; spec 3 "Canvas behaviour", Try a change).** "Try a change" is a link under each number or time field of the side panel (a distribution's fields too); its form asks "What value do you want to try?" (filled with the value now) and "Name for the option", and "Add the option" sends the one batch above to the experiment chosen under "Run options". The parameter's type is `quantity` for a time, `integer` for a whole-number setting and `number` otherwise; the option's id is its name made an identifier ("Faster coffee machine" is `faster_coffee_machine`, with `_2` when taken). The field then shows "= till_service_mean", as any field linked to a parameter does. The form is a draft: it closes whenever the model shown changes, and while a write awaits its answer "Add the option" is refused with the wait notice. With no experiment the form says so and sends nothing. The Experiment screen shows the options as rows of its scenarios table, a column per parameter.

## Context menu

Right-click on a block, a connection or the canvas opens a menu with the same commands as the keys above, each showing its shortcut: Rename (F2), Connect (C), Move to…, Delete (Del), Select all (Ctrl+A), Find block (Ctrl+F), Fit view (Ctrl+0), Undo, Redo. Shift+F10 or the Menu key opens it for the focused item. The menu adds no command that is not available elsewhere.

## Other domains

Built in M23a (#538); the rules are spec 3 "Canvas behaviour", and the design is `canvas-redesign.md`. Selecting, moving, zoom, undo, saving, validation, running and outside changes work as above in every drawn domain. What a line stands for differs, so adding and linking do too. Each row is one batch and one undo step.

What a drag does depends on where it starts **(design choice)**. A drag on an item's body moves it. A line starts only from the item's grip, a round handle that shows on its edge while the pointer is over it or it is selected, or from anywhere on the item while a line tool of the palette (Flow, Transition) is chosen.

### System dynamics

Layout: `wireframes/10-stock-and-flow.svg`.

| Action | Pointer | Keyboard | Edits sent |
| --- | --- | --- | --- |
| Add a stock or an auxiliary | Drag it from the palette, or click it and then the canvas | Focus it in the palette, Enter | `add_component` with `params` `{}` and `ui` |
| Add a flow | Choose Flow, then click each end: a stock, or empty canvas for outside the model; or, with Flow chosen, drag from one end to the other | Focus Flow, Enter: the Link dialog lists the stocks and "Outside the model" for each end | `add_component` with `from`, `to` and `ui`: the valve's place halfway, and `from_at` or `to_at` where an end is on empty canvas |
| Move a flow's end | Drag the pipe's end to a stock or to empty canvas | The From or To picker | `set_setting` at `/from` or `/to`, `null` for outside the model, and `set_ui` with the flow's whole `ui` where a cloud's place is chosen or no longer needed |
| Reverse a flow | "Reverse" in the side panel | Same | `set_setting` at `/from` and `/to`; and, where an end has a cloud's place, `set_ui` with the flow's whole `ui`, `from_at` and `to_at` exchanged |
| Use one item in another | Drag from the first one's grip to the second; or, with an expression field in focus, click the first where a name can stand: in an empty field, or after an operator, a bracket or a comma, and before another or the end. After a finished value the click selects the item (#1025) | "Name to insert" and Insert beside the expression | None until the field is committed, then `set_setting` |
| Move a cloud | Drag it; or type its x and y in the flow's "Position" fields, which hold the valve and each cloud | The "Position" fields | `set_ui` on the flow, with `from_at` or `to_at` |
| Delete a stock | Delete in the side panel; the dialog lists its flows and offers "Detach these flows" | Delete | `remove_component`, and `set_setting` to `null` for each detached end |

An information link is not selectable: clicking it selects the item whose expression holds the name and focuses that field.

### Agents

Layout: `wireframes/11-agents.svg`.

| Action | Pointer | Keyboard | Edits sent |
| --- | --- | --- | --- |
| Add a population | Drag it from the palette, or click it and then the canvas | Focus it in the palette, Enter | `add_component` with `params` `{}` and `ui` |
| Add a state | "Add state" on the population; or click State, then a place inside a population | "Add state" in the population's side panel | `set_setting` at `/states` for the first, `/states/-` after, and `set_ui` |
| Add a transition | Choose Transition, then click two states of one population; or drag from the first one's grip to the second | Select a state and press C: the Link dialog lists the population's other states | `add_component` with `population`, `from` and `to` |
| Move a transition's end | Drag the end to another state of the population | The From or To picker | `set_setting` at `/from` or `/to` |
| Set or clear the contact | Drag from the state's grip to the transition's label; or the "By contact with" picker | The "By contact with" picker | `set_setting` or `remove_setting` at `/contact` |
| Set a starting count | The count field of the state | Same | `set_setting` at `/initial/<state>`, or at `/initial` for the first |
| Rename a state | The name field of the state | F2 on the state | The batch of spec 3 "Renaming a state" |
| Remove a state | Delete, or "Remove" beside it in the population's side panel; the dialog lists the transitions that go with it | Delete, or the same "Remove" | The batch of spec 3 "Removing a state" |
| Remove a population | Delete; the dialog lists its transitions, which go with it | Delete | `remove_component` for each of them and for the population |
| Move a state | Drag it inside its population; or type x and y in its "Position" fields | Arrow keys | `set_ui` on the population, the whole object |
| Resize a population | Drag its corner; or type its width and height in the side panel | Width and Height in the side panel | `set_ui` on the population |

A state of another population is never offered as a target. A state cannot leave its population.

### A domain without a drawing

Layout: `wireframes/12-outline.svg`. The outline itself is read-only: no row or field of it sends an edit.

| Action | Pointer | Keyboard |
| --- | --- | --- |
| Select a row | Click it, or a name that links to it, or its problem in the problems list | Tab to it, Enter |
| Let the row go, and close its details (#1064) | Close in the details | Escape, on the rows or in the details |
| Run, Undo, Redo, review an outside change | As on every canvas | Same |

## Learn mode on the canvas

Learn mode uses this same canvas and model file (spec 4 "Learn and Build modes").

- **Step card.** A card above the side panel shows the lesson step: "Step 2 of 5", the step text (up to 80 words, spec 4 "Template package"), and Back and Next buttons.
- **Highlight.** Each step names one component (spec 4), except "Run it", which highlights nothing (#598). That block gets the `learn` ring and a "Step 2 of 5" tag, is selected, and the view centres on it unless it is already in clear view. Other blocks are not dimmed, so their text keeps full contrast.
- **The canvas stays editable** during a lesson; edits are ordinary edits. If the user deletes or renames the highlighted block, the step card says "This step's block is no longer in the model" and Next still works.
- **The exercise step** names the change to make and **the exact place to make it**: "In the side panel of Till, set Capacity to 2." The block is selected, the side panel opens, and that one field gets the `learn` ring, so there is only one place to look (persona walkthrough, student problem 1). The step then offers the predictions as a single-choice list under the heading "What do you think will happen?"; after the user picks one, the step card enables "Run". When the run is done, the Results screen opens with the step's explanation shown above the findings, beside "You predicted: …" (spec 4). Built at M10 (AKS-124; spec 4 "Learn and Build modes"), with two differences, owner to confirm: the field is not ringed; the step card lists the change itself ("tills: 1 → 2") with "Make the change", which sends the template's exercise edits, and its Run waits until the model holds the change and a prediction is chosen; and the Run monitor opens first, Results of that run showing the answer once the user opens them.
- **Results say why.** The headline card names the cause the findings point to, in one clause: "Two tills cut the average wait from 4.5 min to 0.25 min, because one till was busy 75% of the time." The cause comes from the run's findings (spec 4 finding rules), and only from one that names the same station; with none, the headline gives the change only. What the change does to the whole comes first (#1023): fewer items finished or more lost, then the time in the system, then the items finished. When none of these differs, the headline says that nothing is gained overall before it gives a station's wait.

## Out of scope for Phase 1

Grouping, sub-models, copy and paste, comments on the canvas, alignment tools, delete-and-reconnect, and palette sorting and filtering by date or industry (by kind, by text and by use in the model are built: #272; inserting a block into a connection: #715). None is required by spec 3, and grouping, sub-models and comments have no place in the model file. See `docs/research/spec-3-node-editor-patterns.md`.

Owner review (choice 6): these come after Phase 1, with **grouping and sub-models first in line**, because large models in the owner's target domains (airports, car plants, hospitals) need them to stay readable.
