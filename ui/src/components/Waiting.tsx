/**
 * What a wait shows (issue 696). At once: what is awaited. After a second, so that a short wait
 * flashes nothing: how long it has taken, second by second, and why it can take that long. The
 * seconds are for the eye; a screen reader hears the words, once each, not a count.
 */
import { type ReactNode, useEffect, useState } from "react";
import { counted } from "./counts";

/** How often the time is told, and how long a wait is before it is told. */
export const TOLD_MS = 1000;

/** The whole seconds since this was first drawn. */
function useSeconds(): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const from = performance.now();
    const timer = setInterval(
      () => setSeconds(Math.round((performance.now() - from) / TOLD_MS)),
      TOLD_MS,
    );
    return () => clearInterval(timer);
  }, []);
  return seconds;
}

/** " 3 s" beside words that say what is awaited; nothing in the first second. */
export function Seconds() {
  const seconds = useSeconds();
  if (seconds === 0) return null;
  return (
    <span className="waited" aria-hidden="true">
      {` ${counted(seconds)} s`}
    </span>
  );
}

/** A screen that waits for the service: `children` say for what, `why` that it can take long. */
export function Waiting({
  children,
  why,
  className = "screen-message",
}: {
  children: ReactNode;
  why: string;
  className?: string;
}) {
  const long = useSeconds() > 0;
  return (
    <div className={className}>
      <p role="status">
        {children}
        {long ? <span className="muted"> {why}</span> : null}
      </p>
      <Seconds />
    </div>
  );
}
