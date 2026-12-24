/**
 * What the interface shows when a screen fails to draw (issue 535). Without a boundary, one
 * error in rendering or an effect unmounts React's whole root and leaves a blank page.
 *
 * - **A screen.** `ScreenBoundary` wraps the screen shown in the main area. Its error
 *   replaces that screen alone with a message naming it and what failed, and "Reload this
 *   screen", which draws it afresh. The navigation rail, the top bar and the project's
 *   session (its model, undo steps and events; `ProjectSession`) stay, so the project and
 *   its saved changes are kept and the other screens still work. Going to another screen
 *   or project starts that one afresh.
 * - **The root.** `RootBoundary` wraps the whole interface, for an error outside a screen,
 *   with "Reload the interface", which loads the page again.
 *
 * Each logs the error with React's component stack on the console.
 */
import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  /** What failed, in words: "the Results screen". */
  what: string;
  /** What is kept and how to carry on, true for this boundary alone (review of PR 536). */
  hint: string;
  /** The button that recovers, and what it does. */
  action: { label: string; run: () => void };
  children: ReactNode;
}

/** A screen failed: the rail, the top bar and the project's session are still there. */
export const SCREEN_HINT =
  "Your project and its saved changes are kept. The other screens still work.";
/** The whole interface failed: nothing but reloading the page is left. */
export const ROOT_HINT = "Your saved changes are kept. Reload the interface to carry on.";

interface State {
  error: unknown;
}

/** An error's message for people, or what kind of value was thrown. */
export function errorText(error: unknown): string {
  if (error instanceof Error && error.message !== "") return error.message;
  return typeof error === "string" && error !== "" ? error : "An error with no message.";
}

class Boundary extends Component<Props, State> {
  override state: State = { error: null };

  static getDerivedStateFromError(error: unknown): State {
    // A thrown `null` or `undefined` is still a failure.
    return { error: error ?? new Error("") };
  }

  override componentDidCatch(error: unknown, info: ErrorInfo): void {
    console.error(`Ithax: ${this.props.what} failed.`, error, info.componentStack);
  }

  override render(): ReactNode {
    const { error } = this.state;
    if (error === null) return this.props.children;
    return (
      <section className="screen-failed" role="alert" aria-labelledby="failed-heading">
        <h1 className="title" id="failed-heading">
          {`${this.props.what.charAt(0).toUpperCase()}${this.props.what.slice(1)} failed`}
        </h1>
        <p>
          It met an error it cannot recover from by itself:{" "}
          <span className="mono">{errorText(error)}</span>
        </p>
        <p className="hint">{this.props.hint}</p>
        <button type="button" className="secondary" onClick={() => this.props.action.run()}>
          {this.props.action.label}
        </button>
      </section>
    );
  }
}

/**
 * The screen shown in the main area, `name` as the navigation rail names it ("Results").
 * "Reload this screen" draws it afresh; another screen or project (`screenKey`) starts
 * afresh too.
 */
export function ScreenBoundary({
  name,
  screenKey,
  attempt,
  onReload,
  children,
}: {
  name: string;
  screenKey: string;
  attempt: number;
  onReload: () => void;
  children: ReactNode;
}) {
  return (
    <Boundary
      key={`${screenKey}#${attempt}`}
      what={`the ${name} screen`}
      hint={SCREEN_HINT}
      action={{ label: "Reload this screen", run: onReload }}
    >
      {children}
    </Boundary>
  );
}

/** The whole interface; "Reload the interface" loads the page again. */
export function RootBoundary({ reload, children }: { reload: () => void; children: ReactNode }) {
  return (
    <Boundary
      what="the interface"
      hint={ROOT_HINT}
      action={{ label: "Reload the interface", run: reload }}
    >
      {children}
    </Boundary>
  );
}
