/**
 * Keeps an element that was taken away until it has faded (docs/design/design-system.md
 * "Motion"): `<Presence>{open ? <Dialog/> : null}</Presence>`. CSS cannot do it in every
 * engine the interface runs in (docs/research/spec-3-motion-and-transitions.md).
 *
 * The child reads `useLeaving`: it hands over its element with `hold`, and while `leaving` it
 * is inert, takes no click and no focus, and holds back nothing on the page. With no motion
 * it goes at once. A child that comes back while the old one fades is a new one, so it starts
 * empty.
 */
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { whenSettled } from "../theme/motion";

export interface Leaving {
  leaving: boolean;
  /** Names the element whose motion is waited for. */
  hold: (element: HTMLElement | null) => void;
}

const LeavingContext = createContext<Leaving>({ leaving: false, hold: () => {} });

export function useLeaving(): Leaving {
  return useContext(LeavingContext);
}

export function Presence({ children }: { children: ReactNode }) {
  const here = Boolean(children);
  const [shown, setShown] = useState({ here, gone: !here, turn: 0 });
  if (shown.here !== here) {
    setShown({ here, gone: false, turn: here ? shown.turn + 1 : shown.turn });
  }
  const last = useRef(children);
  const element = useRef<HTMLElement | null>(null);
  const hold = useCallback((held: HTMLElement | null) => {
    element.current = held;
  }, []);
  const leaving = !here && !shown.gone;
  useLayoutEffect(() => {
    if (here) last.current = children;
  }, [here, children]);
  useLayoutEffect(() => {
    if (!leaving) return;
    return whenSettled(element.current, () => setShown((now) => ({ ...now, gone: true })));
  }, [leaving]);
  const value = useMemo(() => ({ leaving, hold }), [leaving, hold]);
  if (!here && !leaving) return null;
  return (
    <LeavingContext key={shown.turn} value={value}>
      {here ? children : last.current}
    </LeavingContext>
  );
}
