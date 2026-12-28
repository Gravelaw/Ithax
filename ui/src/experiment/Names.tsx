/**
 * Names typed on the Experiment screen (issue 798). One that the model would refuse is
 * refused where it is typed, with a name it takes one press away, so no E111 waits at Run.
 */
import { PlusIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { type FormEvent, useContext, useId, useRef, useState } from "react";
import { KeepingContext } from "../canvas/busy";
import { type NameRefusal, nameRefusal } from "../canvas/identifiers";
import { CommitInput } from "../canvas/SettingFields";
import type { FieldName } from "../canvas/waiting";

function Refused({
  id,
  refusal,
  readOnly,
  onUse,
}: {
  id: string;
  refusal: NameRefusal;
  readOnly: boolean;
  onUse: (name: string) => void;
}) {
  return (
    <div className="name-refused">
      <p id={id} role="alert">
        <WarningCircleIcon aria-hidden="true" size={14} weight="fill" />
        <span>{refusal.why}</span>
      </p>
      <button
        type="button"
        className="secondary small-button"
        disabled={readOnly}
        onClick={() => onUse(refusal.suggestion)}
      >
        Use {refusal.suggestion}
      </button>
    </div>
  );
}

/** Why a typed name was refused. It stays while the canvas's own changes are saved, until
 * something is typed again; another client's change ends it, as it ends what is typed. */
function useRefusal() {
  const { outside } = useContext(KeepingContext);
  const [held, setHeld] = useState<{ refusal: NameRefusal | null; outside: number } | null>(null);
  const refusal = held?.outside === outside ? held.refusal : null;
  return [refusal, (next: NameRefusal | null) => setHeld({ refusal: next, outside })] as const;
}

/** A box and a button that adds a `what` by the typed id. What is typed stays while the model
 * changes, and one added while another change is saved waits its turn (issue 872). */
export function AddForm({
  what,
  taken,
  readOnly,
  onAdd,
}: {
  what: "experiment" | "scenario";
  taken: readonly string[];
  readOnly: boolean;
  onAdd: (id: string) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [refusal, setRefusal] = useRefusal();
  const add = (name: string) => {
    setRefusal(null);
    setText("");
    onAdd(name);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const typed = text.trim();
    if (typed === "") return;
    const refused = nameRefusal(typed, taken, what);
    if (refused === null) add(typed);
    else setRefusal(refused);
  };
  return (
    <form className="add-form" onSubmit={submit}>
      <label htmlFor={id} className="field-label">
        New {what} id
      </label>
      <div className="add-row">
        <input
          ref={input}
          id={id}
          className="mono"
          value={text}
          readOnly={readOnly}
          aria-invalid={refusal !== null || undefined}
          aria-describedby={refusal !== null ? `${id}-refused` : undefined}
          onChange={(event) => {
            setText(event.target.value);
            setRefusal(null);
          }}
        />
        <button type="submit" className="secondary" disabled={readOnly}>
          <PlusIcon aria-hidden="true" size={14} />
          Add {what}
        </button>
      </div>
      {refusal !== null ? (
        <Refused
          id={`${id}-refused`}
          refusal={refusal}
          readOnly={readOnly}
          onUse={(name) => {
            // Its button goes with what it said (WCAG 2.4.3).
            input.current?.focus();
            add(name);
          }}
        />
      ) : null}
    </form>
  );
}

/** The box that holds the name of a `what` the model has, and renames it. */
export function NameInput({
  id,
  what,
  label,
  value,
  taken,
  readOnly,
  keeps,
  onRename,
}: {
  id: string;
  what: "scenario" | "objective" | "constraint";
  label: string;
  value: string;
  /** The names of the others of its list. */
  taken: readonly string[];
  readOnly: boolean;
  /** The field a notice names. */
  keeps: FieldName;
  /** `false` means nothing is saved for it, and the box shows the saved name. */
  onRename: (name: string) => boolean;
}) {
  const [refusal, setRefusal] = useRefusal();
  const refused = `${id}-refused`;
  return (
    <span className="name-input">
      <CommitInput
        id={id}
        label={label}
        keeps={keeps}
        value={value}
        mono
        readOnly={readOnly}
        {...(refusal === null ? {} : { describedBy: refused })}
        onTyping={() => setRefusal(null)}
        onCommit={(text) => {
          const typed = text.trim();
          // Left empty or unchanged, it shows the saved name again.
          const found = typed === "" ? null : nameRefusal(typed, taken, what);
          setRefusal(found);
          if (typed === "" || typed === value || found !== null) return false;
          return onRename(typed);
        }}
      />
      {refusal !== null ? (
        <Refused
          id={refused}
          refusal={refusal}
          readOnly={readOnly}
          onUse={(name) => {
            document.getElementById(id)?.focus();
            setRefusal(null);
            onRename(name);
          }}
        />
      ) : null}
    </span>
  );
}
