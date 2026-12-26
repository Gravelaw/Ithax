/**
 * What a run is started with, behind a button beside Run (issue 1064; spec 3 "Canvas behaviour",
 * Run; docs/design/canvas-interactions.md "Running"): the experiment, what the domain adds, and
 * where the run goes, each only where the model has it. The button keeps its size, so that nothing
 * in the bar moves; what is not as usual is said at the bar's start (`NextRun`).
 */
import { CaretDownIcon } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import type { Experiment, Model } from "../api/types";
import { isSketch, targetOf } from "../experiment/runCount";
import { ExperimentPicker, experimentShown } from "./ExperimentPicker";
import { RunTargetPicker, type TargetChoice } from "./RunTarget";

interface Choices {
  model: Model;
  /** The model's experiments; left out where the domain has none. */
  experiments?: Experiments;
  where: TargetChoice;
}

/** What the next run has that a run does not usually have, in the order of the options. */
function unusual({ model, experiments, where }: Choices): string {
  const usual = experimentShown(experiments?.listed ?? [], null)?.id;
  const { host, picked } = where;
  const words = [
    experiments?.shown === usual ? undefined : experiments?.shown,
    isSketch(model) ? "Sketch" : undefined,
    host !== null && (picked ?? targetOf(model)) === "remote" ? host : undefined,
  ];
  return words.filter((word) => word !== undefined).join(", ");
}

/**
 * What is not as usual, in words. It comes and goes, so it stands with the reason Run waits,
 * before Undo and what follows it (issue 799).
 */
export function NextRun(choices: Choices) {
  const said = unusual(choices);
  if (said === "") return null;
  return (
    <span className="next-run small" title={`Next run: ${said}`}>
      Next run: {said}
    </span>
  );
}

export interface Experiments {
  listed: readonly Experiment[];
  /** The id of the experiment shown. */
  shown: string | undefined;
  onChoose: (id: string) => void;
}

export function RunOptions({
  model,
  experiments,
  where,
  children = null,
}: Choices & {
  /** What the domain adds; `null` for nothing. */
  children?: ReactNode;
}) {
  const [isOpen, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!isOpen) return;
    const onPress = ({ target }: PointerEvent) => {
      if (target instanceof Node && root.current?.contains(target)) return;
      // The focus goes on from here, unless the press gives it to something.
      if (root.current?.contains(document.activeElement)) button.current?.focus();
      setOpen(false);
    };
    window.addEventListener("pointerdown", onPress, true);
    return () => window.removeEventListener("pointerdown", onPress, true);
  }, [isOpen]);

  const picks = experiments !== undefined && experiments.listed.length > 0 ? experiments : null;
  const said = unusual({ model, where, ...(experiments && { experiments }) });
  const name = said === "" ? "Run options" : `Run options: ${said}`;
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape and the focus leaving close it
    <div
      ref={root}
      className="run-options"
      onKeyDown={(event) => {
        if (!isOpen || event.key !== "Escape") return;
        event.stopPropagation();
        button.current?.focus();
        setOpen(false);
      }}
      onBlur={({ relatedTarget }) => {
        if (relatedTarget !== null && !root.current?.contains(relatedTarget)) setOpen(false);
      }}
    >
      <button
        ref={button}
        type="button"
        className="secondary tool run-options-button"
        aria-label={name}
        title={name}
        aria-expanded={isOpen}
        aria-controls={isOpen ? id : undefined}
        onClick={() => setOpen(!isOpen)}
      >
        <CaretDownIcon aria-hidden="true" size={14} />
      </button>
      {isOpen ? (
        // biome-ignore lint/a11y/useSemanticElements: a fieldset takes no part in a grid everywhere
        <div
          id={id}
          className="run-options-list"
          role="group"
          aria-label="Run options"
          tabIndex={-1}
        >
          {picks === null ? null : <ExperimentPicker {...picks} />}
          {children}
          <RunTargetPicker choice={where} model={model} />
          {picks === null && children === null && where.host === null ? (
            <p>Runs go on this computer. Settings can add another one.</p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
