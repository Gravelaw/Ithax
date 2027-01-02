/**
 * The text box that commits, and what stands by a field. Apart from the settings form, which only
 * the Canvas shows: other screens use these from the interface's start (issue 267).
 */
import { WarningCircleIcon } from "@phosphor-icons/react";
import {
  type AriaAttributes,
  type KeyboardEvent,
  type Ref,
  useContext,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { Issue, Model } from "../api/types";
import { useClaim } from "../issues/claims";
import { IssueModel, IssueText } from "../issues/IssueText";
import { KeepingContext, useBusy, useRevision } from "./busy";
import { byLook, isTried } from "./toFillIn";
import { UnsetMark } from "./Unset";
import type { FieldName } from "./waiting";

/** The issues of a field: "To fill in" while it has no value, else what is wrong with it. `of` is
 * the id of the control that they are about. */
export function FieldIssues({
  issues = [],
  of,
}: {
  issues?: Issue[] | undefined;
  of?: string | undefined;
}) {
  useClaim(issues);
  const { unset, error, warning } = byLook(issues, useContext(IssueModel));
  const wrong = [...error, ...warning];
  return (
    <>
      {unset.length === 0 ? null : <UnsetMark {...(of ? { id: unsetId(of) } : {})} of={unset} />}
      {wrong.length === 0 ? null : (
        <ul className="field-issues">
          {wrong.map((issue) => (
            <li key={`${issue.code} ${issue.message}`} className={`field-issue ${issue.severity}`}>
              <WarningCircleIcon aria-hidden="true" size={14} weight="fill" />
              <div>
                <IssueText issue={issue} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** The id of the mark beside the control `id`, which describes it. */
export const unsetId = (id: string) => `${id}-unset`;

/** What a control says of its issues: that it is wrong, or needed and not yet set. */
export function saidOf(
  id: string,
  issues: Issue[] | undefined,
  model: Model,
  hint?: string,
): Pick<AriaAttributes, "aria-describedby" | "aria-invalid" | "aria-required"> {
  const { unset, error, warning } = byLook(issues ?? [], model);
  const isWrong = error.length + warning.length > 0 || unset.some(isTried);
  const described = [hint, unset.length > 0 ? unsetId(id) : undefined].filter(Boolean).join(" ");
  return {
    ...(described === "" ? {} : { "aria-describedby": described }),
    ...(isWrong ? { "aria-invalid": true } : {}),
    ...(unset.length > 0 ? { "aria-required": true } : {}),
  };
}

/** What a control beside a text box does with the draft in it. */
export interface Draft {
  /** Puts `text` in the draft at the caret and moves the focus there; nothing is sent. */
  insert(text: string): void;
  /** Commits the draft, as leaving the box does. */
  commit(): void;
  /** Puts the caret before the character at `at` of the draft, if the box still has the focus. */
  point(at: number): void;
}

/** A text box that commits on Enter or on leaving it, and reverts on Escape. */
export function CommitInput({
  id,
  value,
  onCommit,
  readOnly,
  mono,
  describedBy,
  invalid,
  said,
  label,
  placeholder,
  keeps,
  onTyping,
  draft,
}: {
  id: string;
  value: string;
  /** Takes the text; `false` means nothing is sent for it, and the box shows the saved value. */
  onCommit: (text: string) => unknown;
  readOnly: boolean;
  mono?: boolean;
  describedBy?: string;
  invalid?: boolean;
  /** Both of these for a setting: what describes it, and whether it is wrong or needed (`saidOf`). */
  said?: ReturnType<typeof saidOf>;
  /** Its accessible name, where no `<label>` names it (a table cell). */
  label?: string;
  /** Shown while the box is empty, such as the value used when it is left empty. */
  placeholder?: string;
  /**
   * The field a notice names. Its `onCommit` waits its turn while a write is answered
   * (`CanvasSession.commit`; issues 795 and 872), and the box keeps what is being typed in it
   * while the canvas's own writes change the model.
   */
  keeps: FieldName;
  /** Called as something is typed in it. */
  onTyping?: () => void;
  /**
   * For a control that adds to the draft. Both are inside one `[data-draft]` element, and
   * moving the focus from the box to that control does not commit.
   */
  draft?: Ref<Draft>;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [caret, setCaret] = useState<{ at: number } | null>(null);
  const busy = useBusy();
  const revision = useRevision();
  const { outside, now, lose, settle } = useContext(KeepingContext);
  const [text, setText] = useState(value);
  // Unless it is typed in, the box shows the saved value again whenever the model changes (an
  // answer, a reload); another client's change ends what is typed too (review of PR #45).
  // The text this box has just sent, so leaving the box while its write is answered is not
  // a second commit; forgotten when the answer comes.
  const sent = useRef<string | null>(null);
  // Compared while rendering, not in an effect: an effect run late (after the first
  // keystroke) would throw that keystroke away.
  const [shownFor, setShownFor] = useState({ value, revision, outside });
  const focused = useRef(false);
  /** Whether something was typed since the box was last left. */
  const edited = useRef(false);
  // What was being typed when another client changed the model, to be told.
  const [dropped, setDropped] = useState<string | null>(null);
  const theirs = shownFor.outside !== outside;
  // One that waits stays as typed until its own write has been answered.
  const waits = busy && sent.current !== null && !theirs;
  if ((shownFor.value !== value || shownFor.revision !== revision || theirs) && !waits) {
    const typing = focused.current && text !== (sent.current ?? shownFor.value);
    setShownFor({ value, revision, outside });
    if (!typing || theirs) setText(value);
    if (typing && theirs) setDropped(text);
  }
  useEffect(() => {
    if (!busy) sent.current = null;
  }, [busy]);
  useEffect(() => {
    if (dropped === null) return;
    lose(keeps, dropped);
    setDropped(null);
  }, [dropped, keeps, lose]);
  const commit = () => {
    const isTyped = edited.current;
    edited.current = false;
    if (text === (sent.current ?? value)) {
      // Typed again and held: a notice that it was not saved is answered (issue 872).
      if (isTyped && sent.current === null) settle(keeps, text);
      return;
    }
    sent.current = text;
    if (onCommit(text) === false) {
      sent.current = null;
      setText(value);
    }
  };
  // A box taken off the screen while it is typed in (its row was removed, or its page turned)
  // is not left, so no `onBlur` comes: the change is given then, for the session to save it or to
  // tell why it cannot; not after another client's change, for it was typed for the model before.
  const taken = useRef(() => {});
  useEffect(() => {
    taken.current = () => {
      if (!focused.current || text === (sent.current ?? value)) return;
      if (now() === outside) onCommit(text);
      else lose(keeps, text);
    };
  });
  useEffect(() => () => taken.current(), []);
  useImperativeHandle(draft, () => ({
    insert: (added) => {
      const start = input.current?.selectionStart ?? text.length;
      const end = input.current?.selectionEnd ?? start;
      // Tab into the box selects all of it, which nobody chose to replace: the name goes last.
      const all = start === 0 && end === text.length;
      const before = text.slice(0, all ? end : start);
      const after = text.slice(end);
      // Never joined to a name or a number beside it.
      const name = `${/\w$/.test(before) ? " " : ""}${added}`;
      setText(before + name + (/^\w/.test(after) ? " " : "") + after);
      setCaret({ at: before.length + name.length });
    },
    commit,
    point: (at) => {
      if (document.activeElement === input.current) input.current?.setSelectionRange(at, at);
    },
  }));
  // Once the box holds what was added, the caret stands after it.
  useLayoutEffect(() => {
    if (caret === null) return;
    input.current?.focus();
    input.current?.setSelectionRange(caret.at, caret.at);
  }, [caret]);
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      commit();
    } else if (event.key === "Escape") {
      edited.current = false;
      setText(sent.current ?? value);
    }
  };
  return (
    <input
      ref={input}
      id={id}
      type="text"
      className={mono ? "mono" : undefined}
      value={text}
      readOnly={readOnly}
      aria-label={label}
      placeholder={placeholder}
      aria-describedby={describedBy}
      aria-invalid={invalid ? true : undefined}
      {...said}
      onChange={(event) => {
        edited.current = true;
        onTyping?.();
        setText(event.target.value);
      }}
      onFocus={() => {
        focused.current = true;
      }}
      onBlur={(event) => {
        focused.current = false;
        const beside = draft && event.currentTarget.closest("[data-draft]");
        if (!beside?.contains(event.relatedTarget)) commit();
      }}
      onKeyDown={onKeyDown}
      onPaste={(event) => {
        // A block of cells that the table around the box has taken (issue 822): what was typed
        // before must not be committed over the cell pasted here.
        if (event.defaultPrevented) setText(value);
      }}
    />
  );
}
