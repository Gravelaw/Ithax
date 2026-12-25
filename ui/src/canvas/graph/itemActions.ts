/** What an item drawn on the canvas can do by itself, with a button or a grip of its own. */
import { createContext, useContext } from "react";

export interface ItemActions {
  /** Whether the canvas takes no change now. */
  locked: boolean;
  /** Adds a part to an item, beside those it has. */
  addPart: (owner: string) => void;
  resize: (id: string, size: { width: number; height: number }) => void;
}

export const ItemActionsContext = createContext<ItemActions>({
  locked: true,
  addPart: () => {},
  resize: () => {},
});

export function useItemActions(): ItemActions {
  return useContext(ItemActionsContext);
}
