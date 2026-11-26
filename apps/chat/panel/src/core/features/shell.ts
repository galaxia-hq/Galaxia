// The frame around the pane (../../frame/): what the pane's parts ask of it -- the pane drawn again, its actor.
import type { Pane, PageActor } from "../page/types";

export interface Shell {
  /** `draw` run for the pane, the reader's place in it kept (frame/place.ts) */
  keepingPlace(draw: () => void, p?: Pane): void;
  /** the pane drawn again from what it has (`now`: the reader's doing, at once) */
  render(now?: boolean): void;
  /** the pane: the one the panel draws, in a list (as the page's panes were) */
  allPanes(): Pane[];
  /** a pane's actor: its key; as Chat's stream lists it */
  paneKey(p: Pane | null | undefined): string | null;
  paneInfo(p: Pane | null | undefined): PageActor | null;
  /** the pane, if it shows actor `c` */
  paneWith(c: string | null): Pane | null;
}

export const shell = {} as Shell;
