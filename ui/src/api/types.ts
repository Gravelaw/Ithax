/**
 * The service's response bodies, as spec 3 "Endpoints" and spec 1 "Validation issues"
 * define them. Only what the interface reads is typed; later tickets add their routes here.
 * A route that declares `response_model` in the service has its type generated into
 * `schema.ts` (scripts/api_types.py, issue 250) and taken from there; M28 does this for all.
 */

import type { CalculatorCitation, ProjectEntry } from "./schema";

/** A spec 1 issue object: the interface shows these as the service wrote them. */
export interface Issue {
  code: string;
  severity: "error" | "warning";
  component: string | null;
  path: string;
  message: string;
  hint: string | null;
}

/** Spec 3 "Status codes and errors": every error body. */
export interface ErrorBody {
  error: { code: string; message: string };
  issues: Issue[];
}

export type TierName = "low" | "mid" | "high";

/** `GET /v1/system`, generated from the route's response model (`schema.ts`, issue 250). */
export type {
  Calculated,
  CalculatedTable,
  CalculatorCitation,
  CalculatorIssue,
  FileColumn,
  FileColumns,
  ProblemReport,
  RemoteCheck,
  SystemInfo,
} from "./schema";

/** A project as `GET /v1/projects` lists it, generated from the route's response model
 * (`schema.ts`, issue 250). The notes (issue 97) are always present, `null` when unknown. */
export type Project = ProjectEntry;

/** `PATCH /v1/projects/{pid}` (#97). */
export interface ChangeProject {
  name?: string;
  opened?: true;
  lesson_step?: number | null;
}

/** What a copy of a registered project is opened as (issue 825). */
export type CopyWay = "copy" | "replace";

/** One part of what an export holds: how many files, and the first of their names. */
export interface NamedFiles {
  count: number;
  names: string[];
}

/** `GET /v1/projects/{pid}/export/contents` (issue 825). */
export interface ExportContents {
  data: NamedFiles;
  runs: number;
  other: NamedFiles;
}

/** `POST /v1/projects`. */
export interface CreateProject {
  name: string;
  domain?: string;
  template?: string;
  path?: string;
}

/** One number a template asks for: its sentence, with a "…" for the value, and a model edit
 * without the value (spec 4 "Template package"; issue 599). */
export interface TemplateInput {
  label: string;
  place:
    | { edit: "set_parameter"; id: string }
    | { edit: "set_setting"; id: string; path: string }
    | { edit: "set_path"; path: string };
  help?: string;
}

/** A template's `template.json` (spec 4 "Template package"; AKS-122). */
export interface Template {
  id: string;
  title: string;
  summary?: string;
  audience?: string;
  minutes?: number;
  concepts?: string[];
  /** The domain of the template's model, which the service adds (issue 537). */
  domain?: string;
  /** The experiment the lesson runs; `null` for an `optimization` model. */
  experiment?: string | null;
  /** The measure the template is about, and the sentence that states it, with a "…" for its value. */
  key_measure?: { metric: string; words: string };
  /** The numbers a user replaces with their own. */
  inputs?: TemplateInput[];
  /** The template whose lesson follows this one, if any. */
  next?: string | null;
  /** The exercise's change, as spec 3 model edits. */
  exercise?: { edits: Edit[] };
  [key: string]: unknown;
}

/** `GET /v1/templates/{tid}`: `template.json`, `lesson.md`'s text and `expected.json`. */
export interface TemplateBody {
  template: Template;
  lesson: string;
  expected: unknown[];
  /** The model a project made from it starts with (issue 598). */
  model: Model;
}

export type Theme = "system" | "light" | "dark";
export type TextSize = 100 | 125 | 150 | 175 | 200;
export type Motion = "system" | "full" | "reduced" | "off";

/** The interface's preferences in `settings.json` (spec 3 `GET /v1/settings`). */
export interface InterfacePreferences {
  first_start_seen: boolean;
  ask_before_deleting: boolean;
  undo_steps: number | null;
  theme: Theme;
  text_size: TextSize;
  motion: Motion;
  colour_blind_charts: boolean;
}

/** The panes a user can resize (`docs/design/tokens.json` "panes"). */
export type PaneName = "palette" | "side-panel" | "problems" | "data-fit" | "experiment-search";

/** What the user chose for a pane: its size in rem, and whether it is collapsed. */
export interface PaneState {
  size?: number;
  collapsed?: boolean;
}

export type Panes = Partial<Record<PaneName, PaneState>>;

export interface FindingThresholds {
  bottleneck_utilization: number;
  idle_utilization: number;
  relative_half_width: number;
  min_time_s: number;
  min_rate_per_s: number;
}

/** The remote host as Settings holds it (spec 3 "Remote host"). */
export interface RemoteHost {
  destination: string;
  python: string;
  folder: string;
}

/** `settings` of `GET /v1/settings`. */
export interface Settings {
  tier: TierName;
  max_concurrent_runs: number;
  run_time_limit_s: number;
  run_memory_limit_bytes: number | null;
  /** Spec 3 "Lifetime": a whole number from 1 to 10,080, default 30 (AKS-141). */
  idle_timeout_minutes: number;
  finding_thresholds: FindingThresholds;
  interface: InterfacePreferences;
  /** The remote host (spec 3 "Remote host"); `null` or absent when none is set. */
  remote?: RemoteHost | null;
  /** The panes the user has changed (spec 3 "Service rules", Panes; issue 714). */
  panes?: Panes;
}

/** `GET /v1/settings` and `PUT /v1/settings`. */
export interface SettingsBody {
  settings: Settings;
  issues: Issue[];
}

/**
 * A `PUT /v1/settings` body: a key given replaces the stored one whole, but `panes` only the
 * panes it names; `null` removes it.
 */
export type SettingsChange = {
  [K in keyof Settings]?: K extends "finding_thresholds" | "interface"
    ? Partial<Settings[K]> | null
    : Settings[K] | null;
};

/** A component of a `process` model (spec 1 "Components and ports"). */
export interface Component {
  id: string;
  type: string;
  params: Record<string, unknown>;
  label?: string;
  ui?: Record<string, unknown>;
}

/** A connection: `<id>.<port>` to `<id>.<port>`. */
export interface Connection {
  from: string;
  to: string;
}

export type ParameterType = "integer" | "number" | "quantity";

/** A parameter (spec 1 "Parameters"). Values are as the file holds them. */
export interface Parameter {
  value: unknown;
  type: ParameterType | string;
  /** A `quantity`'s unit, such as `1/d`; without one it is a time (spec 5 "Parameters"). */
  unit?: unknown;
  min?: unknown;
  max?: unknown;
  description?: string;
}

export interface Experiment {
  id: string;
  [key: string]: unknown;
}

/**
 * A model file (spec 1 "Model file"). Only what the interface reads is typed; every other
 * key is kept as the file holds it, so a whole-model write (undo, redo) loses nothing.
 */
export interface Model {
  domain?: string;
  parameters?: Record<string, Parameter>;
  components?: Component[];
  connections?: Connection[];
  experiments?: Experiment[];
  [key: string]: unknown;
}

/** A variable of an `optimization` model (spec 2 "Mathematical optimization"); as the file holds it. */
export interface Variable {
  id: string;
  type: unknown;
  lower?: unknown;
  upper?: unknown;
  /** It may also be 0, whatever its bounds (issue 1158). */
  or_zero?: unknown;
}

/** The objective of an `optimization` model. */
export interface LinearObjective {
  sense: unknown;
  linear: Record<string, unknown>;
}

/** A constraint of an `optimization` model. */
export interface LinearConstraint {
  id: string;
  linear: Record<string, unknown>;
  op: unknown;
  rhs: unknown;
}

/** `GET /v1/projects/{pid}/model`. */
export interface ModelBody {
  model: Model;
  revision: number;
}

/** `PUT /v1/projects/{pid}/model` and `POST .../model/edits`. */
export interface ModelWriteBody {
  model: Model;
  revision: number;
  issues: Issue[];
}

/** `POST /v1/projects/{pid}/validate`. */
export interface ValidateBody {
  revision: number;
  issues: Issue[];
}

/** One edit of spec 3 "Model edits"; `edit` names its kind. */
export type Edit =
  | {
      edit: "add_component";
      id: string;
      type: string;
      params: Record<string, unknown>;
      ui?: Record<string, unknown>;
    }
  | { edit: "remove_component"; id: string }
  | { edit: "rename_component"; id: string; new_id: string }
  | { edit: "set_setting"; id: string; path: string; value: unknown }
  /** Removes a setting or a value inside one (issue 262). */
  | { edit: "remove_setting"; id: string; path: string }
  | { edit: "connect"; from: string; to: string }
  | { edit: "disconnect"; from: string }
  | {
      edit: "set_parameter";
      id: string;
      value?: unknown;
      type?: unknown;
      /** A `quantity` parameter's unit, such as `1/d` for a rate (issue 530). */
      unit?: unknown;
      min?: unknown;
      max?: unknown;
    }
  /** Removes a parameter's `min` or `max` (issue 262) or `unit` (issue 530). */
  | { edit: "remove_parameter_field"; id: string; field: "min" | "max" | "unit" }
  | { edit: "remove_parameter"; id: string }
  | { edit: "rename_parameter"; id: string; new_id: string }
  | { edit: "set_ui"; id: string; ui: Record<string, unknown> }
  | { edit: "set_label"; id: string; label: string | null }
  | { edit: "set_experiment"; id: string; [field: string]: unknown }
  /** Removes one of an experiment's fields that `set_experiment` sets (issue 262). */
  | { edit: "remove_experiment_field"; id: string; field: string }
  | { edit: "remove_experiment"; id: string }
  | { edit: "set_scenario"; experiment_id: string; id: string; set: Record<string, unknown> }
  | { edit: "remove_scenario"; experiment_id: string; id: string }
  | { edit: "set_path"; path: string; value: unknown }
  | { edit: "remove_path"; path: string };

/** One setting of a component type, as `GET /v1/schema/components/{type}` describes it. */
export interface SettingDescription {
  name: string;
  kind: "number" | "quantity" | "distribution" | "identifier" | "object" | string;
  required: boolean;
  dimension?: string;
  integer?: boolean;
  many?: boolean;
  choices?: string[];
  refers_to?: string[];
  /** The component types that the keys of an object setting name (a place's `distance_to`). */
  keys_refer_to?: string[];
  fields?: SettingDescription[];
  keyed_by?: string;
  values?: SettingDescription;
  required_when?: [string, string];
  minimum?: number;
  exclusive_minimum?: boolean;
  maximum?: number;
  exclusive_maximum?: boolean;
  min_items?: number;
  default?: unknown;
  required_unless?: string;
  excludes?: string[];
  takes_parameter?: boolean;
  /** Whether the setting may be `null`, such as a flow's end outside the model. */
  nullable?: boolean;
}

/** `GET /v1/schema/components/{type}`. */
export interface ComponentType {
  type: string;
  domain: string;
  engine: string;
  description: string;
  inputs: string[];
  outputs: string[];
  outputs_from: string | null;
  inputs_from?: string | null;
  /** The setting whose entries name more measures, each with the stepped statistics. */
  metrics_from?: string | null;
  /** The measure that each of these settings adds when it is given (issue 819). */
  metrics_if?: Record<string, string>;
  /** The measures that each of these settings adds when it is given (issue 1172). */
  metrics_with?: Record<string, string[]>;
  /** The measures also reported for each of the component's item types (issue 1164). */
  metrics_by_type?: string[];
  /** How the type's expression settings are written, when it has one (issue 807). */
  expression?: { grammar: string; functions: string[]; comparisons: string[]; example: string };
  settings: SettingDescription[];
  metrics: string[];
}

/** A domain an installed engine runs, as `GET /v1/schema` describes it (issue 604). */
export interface DomainDescription {
  name: string;
  words: string;
  engine: string;
  component_types: string[];
  /** How its experiments run; `null` for one that is solved once, without any. */
  experiment_kind: {
    new: Record<string, unknown>;
    stepped: boolean;
    deterministic: boolean;
    search: boolean;
  } | null;
  /** The top-level keys its model file must or may have, beside those of every domain. */
  keys: string[];
  model_measures: string[];
}

/** `GET /v1/schema`: the composed schema; the interface reads its component types. */
export interface SchemaBody {
  "x-component-types": Record<string, ComponentType>;
  "x-domains"?: Record<string, DomainDescription>;
  [key: string]: unknown;
}

/** What a write's edits renamed, in their order, on its `model` event (issue 506). */
export interface Rename {
  kind: "component" | "parameter";
  from: string;
  to: string;
}

/** The first and every later event of `GET /v1/projects/{pid}/events`. */
export type ProjectEvent =
  | { type: "model"; revision: number; client: string | null; renames?: Rename[] }
  | { type: "run"; run_id: string; state: string }
  /** A data file imported, removed or with its units changed (`change`: `imported`, `removed`,
   * `units`; issue 266): every screen reads the data again. */
  | { type: "data"; file: string; change: string; client: string };

/** A column of an imported file (spec 3 `GET .../data`). */
export interface DataColumn {
  name: string;
  type: "number" | "text" | "empty";
  /** A Phase 1 time unit, or `null` for plain numbers. */
  unit: string | null;
  /** A `number` column's largest absolute value; `null` for another type. */
  largest: number | null;
  /** Whether a `number` column numbers its rows, as an id does; `null` when not known. */
  evenly_rising?: boolean | null;
}

/** An imported file as `GET .../data` lists it. */
export interface DataFile {
  name: string;
  format: "csv" | "xlsx" | "parquet";
  sheet: string | null;
  /** A CSV's encoding and delimiter as it was read; `null` for an Excel or Parquet file. */
  encoding: string | null;
  delimiter: string | null;
  size: number;
  sha256: string;
  imported: string;
  rows: number;
  columns: DataColumn[];
}

/**
 * How `POST .../data` reads a file (issue 260): a CSV's encoding and delimiter, each found
 * by the service when left out, or a workbook's worksheet, its first when left out.
 */
export interface ReadAs {
  encoding?: string;
  delimiter?: string;
  sheet?: string;
}

/** `POST .../data`: the file as listed, with its first 10 records. */
export interface ImportedFile extends DataFile {
  /** A workbook's worksheets in order, so another can be chosen; `null` for a CSV or Parquet. */
  sheets: string[] | null;
  preview: (number | string | null)[][];
}

/** `GET .../data/{file}/preview`: the first records of a listed file (issue 888). */
export interface FirstRows {
  file: string;
  preview: ImportedFile["preview"];
}

/** One candidate of a fit: a spec 1 distribution object and its Kolmogorov–Smirnov score. */
export interface FitCandidate {
  distribution: Record<string, unknown>;
  score: number;
}

/** `POST .../data/{file}/fit`. */
export interface FitBody {
  file: string;
  column: string;
  unit: string | null;
  values: number;
  score: string;
  candidates: FitCandidate[];
  /** The column's values counted in bins of equal width, in its unit (AKS-120). */
  histogram: { edges: number[]; counts: number[] };
}

/** A run's state (spec 1 "Job states"). */
export type RunState = "queued" | "running" | "done" | "failed" | "cancelled";

/** The run states that are final. */
export const FINAL_STATES: readonly RunState[] = ["done", "failed", "cancelled"];

/** A run as the run endpoints show it (spec 3; `engine` from AKS-138). */
export interface Run {
  run_id: string;
  project_id: string | null;
  experiment_id: string | null;
  engine: { name: string; version: string | null } | null;
  /** The run target and the machine that ran it, a remote run's SSH destination (spec 1
   * "Manifest values"); `null` in a record changed outside the product. */
  target: string | null;
  host: string | null;
  state: RunState;
  fraction: number;
  message: string;
  created: string;
  started: string | null;
  ended: string | null;
  /** When a plain experiment's first replication started and its last ended, how many can run at
   * once where it ran, `null` for an engine that runs them one after another, and how many the
   * engine runs at once at most, `null` for no limit (spec 1 "Manifest values"); `null` or absent for any other run. */
  replicating?: {
    started: string;
    ended: string | null;
    at_once: number | null;
    at_most?: number | null;
  } | null;
  /** The repeat runs, over every option, that a stopped run had finished and kept the results of
   * (issue 813); `null` or absent for any other run. */
  partial?: { finished: number; planned: number } | null;
  /** How much the run is: its options, the repeat runs each is to have, and whether it is a
   * search (issue 592); `null` or absent for a run with no experiment and for an older one. */
  size?: { scenarios: number; replications: number | null; search: boolean } | null;
  error: Issue | null;
  /** A chain run's members in order (spec 5 "Combining engines"), `null` for any other run. */
  chain?: { members: ChainMember[] } | null;
  /** The time after which the service stops the run, in seconds: the limit the service started
   * with. `null` once the run has ended and for a chain, whose members each have it; absent from
   * a service older than issue 799. */
  time_limit_s?: number | null;
  /** What the user wrote about the run (issue 1144); absent from an older service. */
  note?: string | null;
}

/** One member of a chain run: an ordinary run of the project, `run_id` `null` until made. */
export interface ChainMember {
  id: string;
  /** `null` for a model that is solved once, as a plan is (issue 1159). */
  experiment_id: string | null;
  run_id: string | null;
  reused: boolean;
  /** What the links to it gave it; `null` or absent for a chain an older build ran. */
  inputs?: ChainInput[] | null;
}

/** A value a link of a chain passed on: to `parameter`, from a `metric` or, where it is a
 * plan's decision, a `variable` of `member`. */
export interface ChainInput {
  parameter: string;
  member: string;
  metric: string | null;
  variable: string | null;
  value: number;
  unit: string | null;
}

/** Where a run goes, as it is chosen beside Run. */
export type RunTarget = "local" | "remote";

/** `POST /v1/projects/{pid}/runs`. */
export interface StartedRun {
  run_id: string;
}

/** An event of `GET /v1/runs/{rid}/events` (spec 3 "Progress events"). */
export type RunEvent =
  | { type: "state"; state: RunState }
  | {
      type: "progress";
      fraction: number;
      message: string;
      /** In the first of a stream opened during a run, how long ago the fraction came. */
      age_s?: number;
    }
  | {
      /** An option's key numbers so far, from its `finished` repeat runs (issue 116). */
      type: "metrics";
      scenario: string;
      values: Record<string, Estimate>;
      /** How many measures the option has; `values` holds the first ones of a large model. */
      measures: number;
      finished: number;
      planned: number;
    }
  | {
      /** A search's trial that finished; `candidate` 0 is the model's own settings. */
      type: "candidate";
      scenario: string | null;
      candidate: number;
      values: Record<string, Measured>;
      objectives: Record<string, Measured>;
      feasible: boolean;
    };

/** A value in SI units; `null` where it is not defined. */
export interface Measured {
  value: number | null;
  unit: string;
}

/** A metric's estimate in `summary.json` (spec 1), in SI units. */
export interface Estimate {
  mean: number | null;
  half_width: number | null;
  unit: string;
  n: number;
}

/** A finding of spec 4 "Finding rules". */
export interface Finding {
  rule: string;
  severity: "info" | "warning";
  component: string | null;
  scenario: string | null;
  text: string;
  evidence: Record<string, unknown>;
}

/**
 * `summary.json` (spec 1 "Run folder and results"; spec 2 for `search` and an optimization's
 * solution). Read defensively: what the interface does not find, it does not show.
 */
export type Summary = Record<string, unknown>;

/** `GET /v1/runs/{rid}/summary`. */
export interface SummaryBody {
  summary: Summary;
  findings: Finding[];
  issues: Issue[];
  /** Whether the project's model is no longer the one that ran (issue 592); `null` where it cannot
   * be told, absent from an older service. */
  model_changed?: boolean | null;
  /** The build of Ithax that made the run (issue 1137), absent from an older service. */
  made_by?: MadeBy;
}

/** What a run's manifest records of the code that made it, `null` where it records none. */
export interface MadeBy {
  product_version: string | null;
  code_sha256: string | null;
  /** Whether that code is the running service's. */
  this_build: boolean;
}

/**
 * Which rows of a run's table are asked for: those of one replication or metric; of these, at
 * most `points` of each series, evenly spread (issue 606).
 */
export interface TablePart {
  replication?: number;
  metric?: string;
  points?: number;
}

/** One row of `GET /v1/runs/{rid}/tables/{name}?format=json`. */
export type TableRow = Record<string, unknown>;

/** An installed adapter as `GET /v1/engines` lists it. */
/** A package, engine or crate with its licence, as Help lists it (issue 89). */
export interface LicencedPart {
  name: string;
  version?: string;
  licence: string;
  /** The people its metadata names; absent for a crate and a library built into Python. */
  authors?: string;
}

/** The part of JSON Schema that a calculator's inputs are described in. */
export interface CalculatorSchema {
  type?: string;
  title?: string;
  description?: string;
  default?: number | string;
  examples?: string[];
  properties?: Record<string, CalculatorSchema>;
  required?: string[];
  items?: CalculatorSchema;
  maxItems?: number;
  oneOf?: { const: string; title: string }[];
  anyOf?: CalculatorSchema[];
}

/** An entry of `GET /v1/calculators`. */
export interface Calculator {
  kind: string;
  title: string;
  summary: string;
  domain: string;
  inputs: CalculatorSchema;
  citation: CalculatorCitation;
  /** The inputs of the published worked example. */
  example: Record<string, unknown>;
  /** What a file's row is to its lists: a row of each, one row of all, or one period of each. */
  rows: "apart" | "together" | "periods";
}

/** `GET /v1/licences`: everything the service runs on, with its licence and authors. */
export interface Licences {
  product: { name: string; version: string; licence: string; source: string };
  engines: (LicencedPart & { distribution: string; authors: string })[];
  python: LicencedPart & { version: string; bundled: LicencedPart[] };
  packages: (LicencedPart & { version: string; authors: string })[];
  crates: LicencedPart[];
}

export interface Engine {
  name: string;
  version: string;
  domains: string[];
  component_types: string[];
  hardware: string[];
  parallel_modes: string[];
  licence: string;
  invocation: string;
}
