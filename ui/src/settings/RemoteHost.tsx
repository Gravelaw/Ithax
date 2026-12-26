/**
 * The remote host on Settings (spec 3 "Remote host"; issue 591): where `remote` runs go, asked
 * whether it can run what this computer can before or after it is saved.
 */
import { useEffect, useId, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { RemoteCheck, RemoteHost as Stored } from "../api/types";
import { plural } from "../components/counts";
import { ServiceProblem } from "../components/ServiceProblem";
import { usePendingRequest } from "../components/usePendingRequest";
import { Seconds } from "../components/Waiting";

const FIELDS = [
  { key: "destination", label: "Host", hint: "me@build-1, or a name from your SSH configuration" },
  { key: "python", label: "Python there", hint: "the command that runs Ithax there: python3" },
  { key: "folder", label: "Folder there", hint: "for runs while they run: ithax-runs" },
] as const;

const EMPTY: Stored = { destination: "", python: "", folder: "" };

/** What a host's answer means. */
export function checkText({ problem, cores, lacks }: RemoteCheck): string {
  if (problem !== null) {
    return `The host cannot run models: ${problem}. "ssh" to it must work without a prompt, and it needs this version of Ithax.`;
  }
  const size = `The host can run models, with ${plural(cores ?? 1, "processor")}.`;
  return lacks.length === 0
    ? size
    : `${size} It cannot run models of ${lacks.join(", ")}: that engine is not there, or in another version.`;
}

export function RemoteHost({
  client,
  saved,
  inUse,
  busy,
  onSave,
}: {
  client: ApiClient;
  saved: Stored | null;
  /** The host that runs go to until the service restarts; `undefined` while it is not known. */
  inUse: string | null | undefined;
  busy: boolean;
  onSave: (host: Partial<Stored> | null) => void;
}) {
  const id = useId();
  const [typed, setTyped] = useState<Stored>(saved ?? EMPTY);
  const check = usePendingRequest();
  const [checked, setChecked] = useState<{ host: string; result: ApiResult<RemoteCheck> } | null>(
    null,
  );
  const destination = useRef<HTMLInputElement>(null);
  // A saved host is shown as it was stored, its defaults filled in; the fields stay, so that the
  // keyboard keeps its place, which goes to the first of them with "Remove the host".
  const stored = useRef(saved);
  /** The fields as they were when they were sent to be stored: what is typed since then stays. */
  const sent = useRef<Stored | null>(null);
  useEffect(() => {
    const before = stored.current;
    if (JSON.stringify(before) === JSON.stringify(saved)) return;
    stored.current = saved;
    const written = sent.current;
    sent.current = null;
    setTyped((now) => (written === null || now === written ? (saved ?? EMPTY) : now));
    if (saved === null) destination.current?.focus();
  }, [saved]);
  /** The host as typed; a field left empty takes the service's default. */
  const host = Object.fromEntries(
    Object.entries(typed)
      .map(([key, value]) => [key, value.trim()])
      .filter(([, value]) => value !== ""),
  ) as Partial<Stored>;
  const asWritten = JSON.stringify(host);
  /** Runs `act` with the host, or goes to the field that must be filled in first. */
  const withHost = (act: () => void) => {
    if (host.destination === undefined) destination.current?.focus();
    else act();
  };
  const save = (next: Partial<Stored> | null) => {
    // While another save is under way this one is refused, with a notice.
    if (!busy) sent.current = typed;
    onSave(next);
  };
  const answer = checked?.host === asWritten ? checked.result : null;
  return (
    <form
      className="remote-host"
      aria-labelledby={`${id}-heading`}
      onSubmit={(event) => {
        event.preventDefault();
        withHost(() => save(host));
      }}
    >
      <h3 className="subheading" id={`${id}-heading`}>
        Remote host
      </h3>
      <p className="muted">
        Runs can go to another computer over SSH. Ithax stores no password or key: they stay in your
        SSH configuration.
      </p>
      <div className="settings-fields">
        {FIELDS.map(({ key, label, hint }) => (
          <div className="settings-field" key={key}>
            <label htmlFor={`${id}-${key}`}>{label}</label>
            <input
              id={`${id}-${key}`}
              ref={key === "destination" ? destination : undefined}
              type="text"
              spellCheck={false}
              autoComplete="off"
              required={key === "destination"}
              value={typed[key]}
              aria-describedby={`${id}-${key}-hint`}
              onChange={(event) => {
                setTyped({ ...typed, [key]: event.target.value });
                setChecked(null);
              }}
            />
            <span className="muted small" id={`${id}-${key}-hint`}>
              {hint}
            </span>
          </div>
        ))}
      </div>
      <div className="button-row">
        <button type="submit" className="secondary" aria-disabled={busy || undefined}>
          Save the host
        </button>
        <button
          type="button"
          className="secondary"
          aria-disabled={check.busy || undefined}
          onClick={() =>
            withHost(() => {
              if (check.busy) return;
              setChecked(null);
              void check.run(
                () => client.checkRemote(host),
                (result) => setChecked({ host: asWritten, result }),
              );
            })
          }
        >
          Check the host
        </button>
        {saved === null ? null : (
          <button
            type="button"
            className="link"
            aria-disabled={busy || undefined}
            onClick={() => save(null)}
          >
            Remove the host
          </button>
        )}
      </div>
      <div role="status">
        {check.busy ? (
          <p>
            Asking the host…
            <Seconds />
          </p>
        ) : null}
        {answer?.kind === "ok" ? <p>{checkText(answer.data)}</p> : null}
      </div>
      {answer !== null && answer.kind !== "ok" ? <ServiceProblem result={answer} /> : null}
      <p className="takes-effect">{hostText(saved, inUse)}</p>
    </form>
  );
}

const FROM_THE_NEXT_START = "What is saved here is used from the next start of the engine service.";

/** Which host runs go to now, and which after the next start. The service tells only the name of
 * the one in use, so a changed Python or folder is never said to be used already. */
export function hostText(saved: Stored | null, inUse: string | null | undefined): string {
  if (inUse === undefined) return FROM_THE_NEXT_START;
  const next = saved?.destination ?? null;
  if (next === inUse) {
    return next === null
      ? FROM_THE_NEXT_START
      : `Runs can go to ${next}: choose it beside Run. ${FROM_THE_NEXT_START}`;
  }
  const now = inUse === null ? "no host" : inUse;
  return `Until the engine service starts again, ${now} is used; then ${next ?? "none"}.`;
}
