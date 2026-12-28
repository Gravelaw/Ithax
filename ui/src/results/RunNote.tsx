/** The user's own words about a run, kept with it (spec 3 "Results"; issue 1144). */
import { useEffect, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Run } from "../api/types";
import { ServiceProblem } from "../components/ServiceProblem";
import { usePendingRequest } from "../components/usePendingRequest";

/** The most characters the service keeps. */
const MOST = 2000;

export function RunNote({
  client,
  rid,
  note,
  onKept,
}: {
  client: ApiClient;
  rid: string;
  note: string | null;
  onKept: (note: string | null) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [problem, setProblem] = useState<ApiResult<Run> | null>(null);
  const saving = usePendingRequest();
  const field = useRef<HTMLTextAreaElement>(null);
  const change = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  const isOpen = draft !== null;
  // The focus goes into the field, and back to the button that is there again after it.
  useEffect(() => {
    if (isOpen) field.current?.focus();
    else if (wasOpen.current) change.current?.focus();
    wasOpen.current = isOpen;
  }, [isOpen]);

  if (draft === null) {
    return (
      <div className="run-note">
        {note === null ? null : <p className="run-note-text">{note}</p>}
        <button
          type="button"
          className="link"
          ref={change}
          onClick={() => {
            setProblem(null);
            setDraft(note ?? "");
          }}
        >
          {note === null ? "Add a note" : "Change the note"}
        </button>
      </div>
    );
  }
  const save = () =>
    void saving.run(
      () => client.changeRun(rid, { note: draft }),
      (result) => {
        if (result.kind !== "ok") {
          setProblem(result);
          return;
        }
        onKept(result.data.note ?? null);
        setDraft(null);
      },
    );
  return (
    <div className="run-note">
      <label>
        <span>Note on this run</span>
        <textarea
          ref={field}
          rows={3}
          maxLength={MOST}
          value={draft}
          // What is typed or left while a save is under way would not be what is kept.
          readOnly={saving.busy}
          placeholder="What you changed, and what it shows"
          onChange={(event) => setDraft(event.target.value)}
        />
      </label>
      <div className="button-row">
        <button
          type="button"
          className="secondary"
          aria-disabled={saving.busy || undefined}
          onClick={() => (saving.busy ? undefined : save())}
        >
          Save the note
        </button>
        <button
          type="button"
          className="link"
          aria-disabled={saving.busy || undefined}
          onClick={() => (saving.busy ? undefined : setDraft(null))}
        >
          Leave it as it was
        </button>
      </div>
      <ServiceProblem result={problem} />
    </div>
  );
}
