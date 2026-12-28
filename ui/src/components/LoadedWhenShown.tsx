/**
 * A component whose code is loaded when it is first shown, so that the interface's start does
 * not carry it (issue 704; `ui/plugins/budget.ts`). Once loaded it is drawn at once.
 */
import { type ComponentType, type ReactNode, useEffect, useState } from "react";

/** The component to load, and it once it is: one for the page, made beside its loader. */
export interface Part<Props> {
  load: () => Promise<ComponentType<Props>>;
  loaded: ComponentType<Props> | null;
}

export function partOf<Props>(load: Part<Props>["load"]): Part<Props> {
  return { load, loaded: null };
}

/** A failed load reaches the screen's boundary, whose "Reload this screen" asks again. */
export function LoadedWhenShown<Props extends object>({
  part,
  props,
  children,
}: {
  part: Part<Props>;
  props: Props;
  /** What is shown meanwhile. */
  children: ReactNode;
}) {
  const [Shown, setShown] = useState<ComponentType<Props> | null>(() => part.loaded);
  const [failure, setFailure] = useState<{ error: unknown } | null>(null);
  useEffect(() => {
    if (part.loaded !== null) return;
    let live = true;
    part.load().then(
      (component) => {
        part.loaded = component;
        if (live) setShown(() => component);
      },
      (error: unknown) => {
        if (live) setFailure({ error });
      },
    );
    return () => {
      live = false;
    };
  }, [part]);
  if (failure !== null) throw failure.error;
  return Shown === null ? children : <Shown {...props} />;
}
