/**
 * The open project's name in the top bar as a button (issue 1064): on the Model screen it shows
 * and hides the model's facts and parameters. The screen says so with `useTitleButton`, and the
 * frame draws it (`App.tsx`), so that the name keeps its place on every screen.
 */
import { CaretDownIcon } from "@phosphor-icons/react";
import {
  createContext,
  type ReactNode,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

interface TitleButton {
  isOpen: boolean;
  toggle: () => void;
}

interface TitleState {
  button: TitleButton | null;
  setButton: (button: TitleButton | null) => void;
}

const TitleContext = createContext<TitleState>({ button: null, setButton: () => {} });

export function TitleProvider({ children }: { children: ReactNode }) {
  const [button, setButton] = useState<TitleButton | null>(null);
  const value = useMemo(() => ({ button, setButton }), [button]);
  return <TitleContext value={value}>{children}</TitleContext>;
}

/** Makes the title a button while the screen is shown. */
export function useTitleButton(isOpen: boolean, toggle: () => void): void {
  const { setButton } = useContext(TitleContext);
  const latest = useRef(toggle);
  latest.current = toggle;
  useLayoutEffect(() => {
    setButton({ isOpen, toggle: () => latest.current() });
    return () => setButton(null);
  }, [isOpen, setButton]);
}

export function Title({ children }: { children: string }) {
  const { button } = useContext(TitleContext);
  return (
    <p className="topbar-title">
      {button === null ? (
        children
      ) : (
        <button
          type="button"
          className="title-button"
          aria-expanded={button.isOpen}
          title="The model's facts and parameters"
          onClick={button.toggle}
        >
          {children}
          <CaretDownIcon aria-hidden="true" size={14} />
        </button>
      )}
    </p>
  );
}
