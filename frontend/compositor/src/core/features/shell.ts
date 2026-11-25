// The page's shell (features/page/): what the other features ask of it -- the settings panel, the stream, the page
// drawn again, its panes and their actors.
import type { At, Pane, PageActor } from "../page/types";

export interface Shell {
  /** the dashboard's panel (the settings) opened or closed (look.ts) */
  setAbout(open: boolean): void;
  /** the page's stream opened again (stream.ts) */
  connect(): void;
  /** a message of the stream taken, in order: `mine`, whether it is still this stream's; `sel`, this page's own pane's
   * actor */
  streamTake(name: string, data: string, mine?: () => boolean, sel?: At | null): void;
  /** `draw` run for pane `p`, the reader's place in it kept (place.ts) */
  keepingPlace(draw: () => void, p?: Pane): void;
  /** the page's live state said (data.ts) */
  setLive(text: string): void;
  /** the page drawn again from what it has (`now`: the reader's doing, at once); its home fetched again, then drawn */
  render(now?: boolean): void;
  refresh(now?: boolean): Promise<void>;
  /** every pane, this page's own first (pane-view.ts) */
  allPanes(): Pane[];
  /** a pane's actor: its key; as the home has it */
  paneKey(p: Pane | null | undefined): string | null;
  paneInfo(p: Pane | null | undefined): PageActor | null;
  /** the pane showing actor (or shell) `c` */
  paneWith(c: string | null): Pane | null;
}

export const shell = {} as Shell;
