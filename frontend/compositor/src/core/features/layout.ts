// The panes, their tasks and the work area (features/layout/): what the other features ask of them -- the panes and
// the actors open in them, the apps' panels and tabs above them, a minimized pane, where a new actor starts.
import type { Pane } from "../page/types";
import type { GroupApp, GroupsChange, Keys } from "./home";

/** What the page shows (features/layout/shown.ts), as the system tier's layout.watch tells it: the screen's tabs, the
 * actors' panes and apps' panels in sight, whether the page is in front. Each item as the page keys it. */
export interface Shown {
  tabs: { id: string; title: string; here: boolean; items: { group: string; item: string }[] }[];
  shown: { group: string; item: string; focus: boolean }[];
  front: boolean;
  /** this page's own pane's actor, out of sight (`away`); the task of what is selected; a task of apps only shown; the
   * actors whose turn a pane's Chat saw opened before ag stored it */
  own: { group: string; item: string } | null;
  away: boolean;
  task: { group: string; item: string } | null;
  apps_only: { group: string; item: string } | null;
  opened: { group: string; item: string }[];
  /** the folders of `group` a change of groups followed last said to show open in the list, `n` counting such */
  open_folders: { group: string; folders: number[]; n: number } | null;
}

/** Where things start from a new tab (new-tab.ts's start place): a group and its folder, or on its own. */
export interface StartPlace {
  alone?: boolean;
  g?: string;
  folder?: number | null;
}

export interface Layout {
  /** the pane in focus; focused */
  focusedPane(): Pane | null;
  focusPane(p: Pane | null): void;
  /** a pane closed; this page's own closed, the next pane's actor moved into it; and by its × */
  closePane(p: Pane): void;
  closeHere(): unknown;
  closeHerePane(): unknown;
  /** the panes kept in this browser, and opened again */
  savePanes(): void;
  restorePanes(): void;
  /** an actor's task, by its key */
  taskKey(g: string, c: string): string | null;
  /** a pane's head drawn (none given: every pane's); what of the panes the list draws from; a note in the page */
  drawWho(p?: Pane): void;
  paneSig(): unknown;
  paneNote(text: string): void;
  /** a pane's head watched for its height (the top row's) */
  watchTop(node: HTMLElement, who: string): void;
  /** the task the page opened on by itself; the tab shown as it was left; the work area placed from now on */
  setAutoShown(k: string | null): void;
  startTabs(): unknown;
  startPlacing(): void;
  /** an app's actor: its app's panel above; the apps' panels kept in this browser opened again */
  showActorsApp(g: string, c: string): unknown;
  restoreAppPanes(): unknown;
  /** an app's instance closed */
  appClosed(id: string): void;
  /** Settings (the home's own) shown in its tab, handed a link to a place in it; its instance opened ahead, no frame
   * made (settings-page.ts) */
  showSettings(href: string): Promise<void>;
  settingsAhead(): Promise<unknown>;
  /** (1.4) each slot's app placed, as the apps found say; the overlay's apps, and one opened over the screen (none
   * named: the first) -> whether it is one */
  placeSlots(): Promise<void>;
  overlayApps(): { name: string; label: string }[];
  openOverlay(name?: string): boolean;
  /** the panes' buttons and the top row, as the apps known now say; its row put where it goes; an app's panel shown
   * above the panes (top.ts) */
  topChanged(): void;
  topMount(): void;
  /** a pane's chat minimized, and whether it can be */
  chatMin(p: Pane): boolean;
  /** pane `p` drawn by Chat's panel (chat-frames.ts), if the agent panes are its: whether it was -- the page draws
   * nothing of its own in it then */
  framedPane(p: Pane): boolean;
  /** the name of the app that draws the agent panes (the agent slot's), if found */
  agentApp(): string | null;
  canMinimize(p: Pane): boolean;
  /** what the page shows now (layout.watch's items); fn() each time it may have changed -> what stops it */
  shown(): Shown;
  onShown(fn: () => void): () => void;
  /** what the page shows told again to whoever follows it, where it changed (the list drawn, a pane's turn seen open) */
  shownChanged(): void;
  /** the new tab the Launcher draws (layout.new_tab's items: new-tab.ts); fn() each time it may have changed -> what stops
   * it; what is typed on it, kept with its tab as its draft (layout.set_draft); where this browser starts things next,
   * kept (layout.set_start: either left out, kept as it was); `run` done as the new tab's page opening something: what
   * it shows goes in that tab (tabs.ts's filling) */
  newTab(): NewTabShown;
  onNewTab(fn: () => void): () => void;
  setNewTabDraft(text: string): void;
  setStart(pick: { place?: StartPlace; harness?: string }): void;
  filling<T>(run: () => Promise<T>): Promise<T>;
  /** the message box of the pane in focus given the keyboard (an actor started from a new tab, shown there) */
  focusBox(): void;
  /** item `item`'s panel's menu (an app's, "app:<id>": where it can be moved, and the panel closed, the app left open)
   * opened at (x, y) of the page, as its row's right click opens it -> whether a panel of it is in sight */
  panelMenu(g: string, item: string, x: number, y: number): boolean;
  /** an item of group `g` shown as a click on its row shows it -- an actor (its pane on `view`, none: as it was), an
   * app's instance ("app:<id>"), a task of several ("t<n>") -- `keys` those held as it was clicked (the page's tab
   * rules); and an item's panes and panels closed wherever the page shows them, and out of the tabs' tasks, as its row's
   * × closes them there (the system tier's layout.show, layout.close) -- items.ts */
  showItem(g: string, item: string, keys: Keys, view: string | null): Promise<void>;
  closeItem(g: string, item: string): Promise<void>;
  /** what a change of groups made elsewhere (Groups') took, followed: the home read again, the panes and panels showing
   * what moved from group `group` shown in `to` (the system tier's layout.follow) */
  follow(f: GroupsChange): Promise<void>;
  /** a group's open app, by its instance's id, as the page last read them (null: none); a group's read again (`now`:
   * whatever the time since); one shown, as a click on its row (group-apps.ts, items.ts) */
  appInfo(gname: string, id: string): GroupApp | null;
  readApps(gname: string, now?: boolean): Promise<void>;
  selectApp(gname: string, o: GroupApp): Promise<void>;
}

/** The new tab the Launcher's frame draws for (the system tier's layout.new_tab: new-tab.ts's): its id (null: none in sight),
 * its draft, the keyboard given it, the actor the list has selected, whose keys, and where this browser starts things
 * (the place and harness kept: null, none). */
export interface NewTabShown {
  tab: string | null;
  draft: string;
  focus: number;
  selected: { group: string; channel: string } | null;
  desktop: boolean;
  start: { place: StartPlace | null; harness: string | null };
}

export const layout = {} as Layout;
