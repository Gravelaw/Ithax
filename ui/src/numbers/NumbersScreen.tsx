/**
 * "Your numbers" (spec 3 "Screens"; spec 4 "Build mode"; issue 599): the few numbers of a template
 * that a user replaces with their own, each a sentence with its field in the blank, and Run. It
 * holds nothing of its own: it reads the model and the template, and each change is one edit of
 * the model, which waits its turn as a typed value of the Model screen does (`waiting.ts`).
 */
import { UploadSimpleIcon } from "@phosphor-icons/react";
import { type ReactNode, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { ApiClient } from "../api/client";
import type { ComponentType, Model, Project, TemplateBody, TemplateInput } from "../api/types";
import type { Route } from "../app/router";
import { usePicked } from "../canvas/busy";
import { experimentShown } from "../canvas/ExperimentPicker";
import { ModelScreen, useSchema } from "../canvas/ModelFrame";
import { experiments, unitLabel } from "../canvas/model";
import { Saving } from "../canvas/ReviewParts";
import { CommitInput, FieldIssues, saidOf } from "../canvas/SettingFields";
import type { CanvasSession, SessionState } from "../canvas/session";
import { RunButton, RunReason, runBlocked, useRun } from "../canvas/Toolbar";
import { ServiceProblem } from "../components/ServiceProblem";
import { Waiting } from "../components/Waiting";
import { type Filling, targetsOf } from "../data/DataScreen";
import { BLANK, heldAt, heldWords, inputCommit, numberOf, typedOf } from "./inputs";
import { useTemplate } from "./useInputs";
import "./numbers.css";

/** Said of an input whose place the model no longer has. */
export const PLACE_GONE = "The model no longer has a place for this number.";
/** Said when the Build form was told of a file that none of the numbers can come from. */
export const NO_FILE = "This model's numbers do not come from a file. Type them here.";

interface Props {
  client: ApiClient;
  project: Project | null;
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
  /** Whether the user has a file for one of the numbers, as they told the Build form. */
  hasFile: boolean;
  /** Opens the Data screen for one of the numbers; `null` when none can come from a file. */
  onFill: (filling: Filling | null) => void;
}

export function NumbersScreen(props: Props) {
  const { client, project, toolbar, onGo } = props;
  const read = useTemplate(client, project);
  const schema = useSchema(client);
  const openModel = () => project && onGo({ screen: "canvas", projectId: project.id });
  const inputs = read?.kind === "ok" ? (read.data.template.inputs ?? []) : [];
  const waits = project?.template != null && read === null;
  return (
    <ModelScreen client={client} project={project} toolbar={toolbar} heading="Your numbers">
      {({ state, model, session }) =>
        project === null || waits || schema === null ? (
          <Waiting className="screen-message" why="It holds the numbers to ask for.">
            Reading the template…
          </Waiting>
        ) : schema.kind !== "ok" ? (
          <ServiceProblem result={schema} />
        ) : read?.kind === "ok" && inputs.length > 0 ? (
          <Saving state={state} session={session}>
            <Sheet
              {...props}
              project={project}
              template={read.data}
              inputs={inputs}
              types={schema.data["x-component-types"] ?? {}}
              state={state}
              model={model}
              session={session}
              openModel={openModel}
            />
          </Saving>
        ) : (
          <section className="numbers" aria-labelledby="numbers-heading">
            <h2 className="title" id="numbers-heading">
              Your numbers
            </h2>
            {read !== null && read.kind !== "ok" ? <ServiceProblem result={read} /> : null}
            <p>This project has no list of numbers to fill in. They are all in the model.</p>
            <button type="button" className="secondary" onClick={openModel}>
              Open the model
            </button>
          </section>
        )
      }
    </ModelScreen>
  );
}

function Sheet({
  project,
  onGo,
  hasFile,
  onFill,
  template: { template, model: original },
  inputs,
  types,
  state,
  model,
  session,
  openModel,
}: Props & {
  project: Project;
  template: TemplateBody;
  inputs: readonly TemplateInput[];
  types: Record<string, ComponentType>;
  state: SessionState;
  model: Model;
  session: CanvasSession;
  openModel: () => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  // The numbers that may come from a file: those whose place takes a distribution.
  const fillings = useMemo(() => {
    const keys = new Set(targetsOf(model, types).map((target) => target.key));
    return inputs.map(({ place, label }): Filling | null => {
      const key = place.edit === "set_setting" ? place.id + place.path : null;
      return key !== null && keys.has(key) ? { key, label } : null;
    });
  }, [inputs, model, types]);
  // The Build form was told of a file: the first number it can be for asks for it at once.
  const [told, setTold] = useState(false);
  useEffect(() => {
    if (!hasFile) return;
    const first = fillings.find((filling) => filling !== null) ?? null;
    setTold(first === null);
    onFill(first);
  }, [hasFile, fillings, onFill]);

  return (
    <section className="numbers" aria-labelledby="numbers-heading">
      <h2 className="title" id="numbers-heading" ref={heading} tabIndex={-1}>
        Your numbers
      </h2>
      <p>
        These are the example's numbers. Replace those you know with your own, then press Run. You
        can change them again after you have seen the answer.
      </p>
      {told ? <p role="status">{NO_FILE}</p> : null}
      <ul className="numbers-list">
        {inputs.map((input, index) => (
          <li key={JSON.stringify(input.place)}>
            <Input
              input={input}
              original={original}
              model={model}
              state={state}
              session={session}
              onFill={fillings[index] == null ? null : () => onFill(fillings[index] ?? null)}
            />
          </li>
        ))}
      </ul>
      <RunRow
        project={project}
        experiment={template.experiment ?? null}
        state={state}
        session={session}
        onGo={onGo}
        openModel={openModel}
      />
    </section>
  );
}

/** Run and the way to the model. */
function RunRow({
  project,
  experiment,
  state,
  session,
  onGo,
  openModel,
}: {
  project: Project;
  experiment: string | null;
  state: SessionState;
  session: CanvasSession;
  onGo: (route: Route) => void;
  openModel: () => void;
}) {
  const listed = experiments(state.model);
  const chosen = listed.some(({ id }) => id === experiment)
    ? experiment
    : (experimentShown(listed, null)?.id ?? null);
  const toFirst = useCallback(() => {
    session.wantFirst();
    openModel();
  }, [session, openModel]);
  const run = useRun(session, project.id, chosen, onGo, null, toFirst);
  // Run is pressed from a field most often, whose number is saved first: the run starts once the
  // model has been saved and checked, and not when that number could not be saved. What was told
  // before the press does not count.
  const [wanted, setWanted] = useState<SessionState | null>(null);
  useEffect(() => {
    if (wanted === null) return;
    if (!state.failing && runBlocked(state)?.pointer === "busy") return;
    setWanted(null);
    const isLost =
      state.failing ||
      (state.refusal !== null && state.refusal !== wanted.refusal) ||
      state.unsaved.some((told) => !wanted.unsaved.includes(told));
    if (!isLost) run();
  }, [wanted, state, run]);
  return (
    <div className="button-row">
      <RunButton
        state={state}
        onRun={() => {
          const now = session.getState();
          if (now.starting) return;
          if (runBlocked(now)?.pointer === "busy") setWanted(now);
          else run();
        }}
      />
      <button type="button" className="secondary" onClick={openModel}>
        Open the model
      </button>
      <RunReason state={state} onErrors={openModel} onUnset={toFirst} />
    </div>
  );
}

function Input({
  input,
  original,
  model,
  state,
  session,
  onFill,
}: {
  input: TemplateInput;
  original: Model;
  model: Model;
  state: SessionState;
  session: CanvasSession;
  /** Opens the Data screen for it; `null` where it takes no data. */
  onFill: (() => void) | null;
}) {
  const id = useId();
  const held = heldAt(model, original, input);
  const number = held === null ? null : numberOf(model, held);
  // An issue of the place, or of the parameter that it uses.
  const places = [held?.path, number?.path].filter((path) => path !== undefined);
  const issues = state.issues.filter((issue) =>
    places.some((path) => issue.path === path || issue.path.startsWith(`${path}/`)),
  );
  const hint = input.help === undefined ? undefined : `${id}-help`;
  const typed = number === null ? null : typedOf(number.value);
  const [unit, setPicked] = usePicked(typed?.unit ?? "");

  let blank: ReactNode = BLANK;
  if (typed !== null) {
    blank = (
      <span className="quantity">
        <CommitInput
          id={id}
          label={input.label}
          keeps={{ place: JSON.stringify(input.place), words: `"${input.label}"` }}
          value={typed.text}
          readOnly={state.failing}
          said={saidOf(id, issues, model, hint)}
          onCommit={(text) => session.commit(inputCommit(original, input, { text }))}
        />
        {typed.unit === null ? null : (
          <select
            aria-label={`Unit of: ${input.label}`}
            value={unit}
            disabled={state.failing}
            onChange={({ target: { value: unit } }) => {
              // It waits its turn, as a number does that was typed just before.
              setPicked(unit);
              session.commit(inputCommit(original, input, { unit }));
            }}
          >
            {typed.units.map((unit) => (
              <option key={unit} value={unit}>
                {unitLabel(unit)}
              </option>
            ))}
          </select>
        )}
      </span>
    );
  } else if (held !== null) {
    blank = <strong className="number-words">{heldWords(held.value)}</strong>;
  }
  const [before = "", after = ""] = input.label.split(BLANK);
  return (
    <>
      <div className="number-line">
        {before.trim() === "" ? null : <span>{before.trim()}</span>}
        {blank}
        {after.trim() === "" ? null : <span>{after.trim()}</span>}
        {onFill === null ? null : (
          <button
            type="button"
            className="secondary small-button"
            aria-label={`Use my data for: ${input.label}`}
            disabled={state.failing}
            onClick={onFill}
          >
            <UploadSimpleIcon aria-hidden="true" size={14} />
            Use my data
          </button>
        )}
      </div>
      {held === null ? <p className="hint">{PLACE_GONE}</p> : null}
      {hint === undefined ? null : (
        <p className="hint" id={hint}>
          {input.help}
        </p>
      )}
      <FieldIssues issues={issues} of={id} />
    </>
  );
}
