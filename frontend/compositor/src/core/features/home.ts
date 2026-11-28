// The page's own home (features/layout/seen.ts, home.ts): what the other features ask of it -- the home the stream sent
// taken, what the reader has seen, the actor a group opens on, the groups hidden, and the page's parts that read the
// home drawn again. (The list of actors is the Sidebar's, apps/sidebar, in its frame: it follows the home itself.)
import type { PageActor, PageGatherer, PageHome } from "../page/types";

/** An open app instance of a group, as the page has it. */
export interface GroupApp {
  app: { label?: string };
  name?: string;
  title?: string;
}

export interface Home {
  /** the home the stream sent, taken: the page's state, what the reader has seen (seen.ts) */
  takeHome(home: PageHome): void;
  /** when the reader last looked at each item, by its key; what the page shows, seen */
  seenAt(): Readonly<Record<string, number>>;
  markSeen(): void;
  /** the actor a group opens on; whether the home hides it; the groups hidden for being inactive, by name */
  firstAgent(g: PageGatherer): PageActor | undefined;
  isHidden(g: PageGatherer): boolean;
  staleNames(): string[];
  /** hiding kept in this browser from before, moved to the server once */
  moveHidingToServer(): Promise<void>;
  /** the page's parts that read the home drawn again: the top bar's counts, the work area's blocks, the tabs' marks
   * (features/layout/home-drawn.ts) */
  renderAgents(): void;
}

/** What a change of groups took (layout.follow's): the group it left and the one it went to, the actors and apps'
 * instances that moved, those closed for `to`'s own ({id: that one's}), the folders of `to` to show open. */
export interface GroupsChange {
  group?: string;
  to?: string;
  actors?: string[];
  apps?: string[];
  joined?: Record<string, string>;
  open?: number[];
}

/** The keys held as an item was clicked. */
export interface Keys {
  alt?: boolean;
  shift?: boolean;
  ctrl?: boolean;
  meta?: boolean;
}

export const home = {} as Home;
