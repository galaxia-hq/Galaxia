// The list of actors (features/list/): what the other features ask of it -- the home taken, each actor's status and
// what the reader has seen, how it names and shows actors, groups and apps, and the list drawn again.
import type { PageActor, PageGatherer, PageHome } from "../page/types";

/** An open app instance, as the list has it. */
export interface ListApp {
  app: { label?: string };
  name?: string;
  title?: string;
}

export interface List {
  /** the home the stream sent, taken: the list's state and the page's (seen.ts) */
  takeHome(home: PageHome): void;
  /** an actor's status: [its class, its word] */
  statusOf(a: PageActor): readonly [string, string];
  /** when the reader last looked at each item, by its key; what the page shows, seen */
  seenAt(): Readonly<Record<string, number>>;
  markSeen(): void;
  /** the actor a group opens on; whether the list hides it; the groups hidden for being inactive, by name */
  firstAgent(g: PageGatherer): PageActor | undefined;
  isHidden(g: PageGatherer): boolean;
  staleNames(): string[];
  /** hiding kept in this browser from before, moved to the server once */
  moveHidingToServer(): Promise<void>;
  /** names and faces: a group's, an actor's, an app instance's (faces.ts, tasks.ts) */
  titleOf(g: PageGatherer): string;
  actorTitle(a: PageActor): string;
  appInfo(gname: string, id: string): ListApp | null;
  appTitle(o: ListApp): string;
  plainFace(a: PageActor): Node;
  appFace(o: ListApp): Node;
  /** a group's apps read again; an app's panel shown, as a click on its row */
  readApps(gname: string, now: boolean): Promise<void>;
  selectApp(gname: string, o: ListApp): Promise<void>;
  /** the list drawn again; and its hover card too, if shown */
  renderAgents(): void;
  changed(): void;
  /** a start aimed at a group's folder (folders.ts) */
  aimStart(gname: string, folder: number | null): void;
  /** an actor shown, as a click on its row (modes.ts) */
  select(g: string, c: string): Promise<void>;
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

export const list = {} as List;
