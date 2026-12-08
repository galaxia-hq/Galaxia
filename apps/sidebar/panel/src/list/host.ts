// What the list in React (AgentList.tsx) calls of the page around it (list-host.ts's LIST_HOST): what a press, a key or a
// drag on a row does, the words the page says things in, and the parts of a row the page still builds -- its start
// buttons' menus, a harness's mark, the form for a new actor -- which the list puts in its own elements as they are.
import type { MouseEvent, KeyboardEvent, DragEvent } from "react";
import type { BadgeShown, Offered } from "../frame/contributions";
import type { AgentPicked, AgentPicks } from "./card-wire";
import type { TaskRow } from "./rows";
import type { Actor, AppItem, Folder, Gatherer } from "./types";

/** An event of the list's (React's) or the page's own: what the page's handlers read of it. */
export type AnyEvent = MouseEvent | KeyboardEvent | Event;
export type AnyDrag = DragEvent | globalThis.DragEvent;

/** The button starting a coordinator agent over a node that has none, on its row or in its menu (crewButton). One the
 * node has is no button: its row is at the node's top, listed whenever the node is open. */
export interface CrewInfo {
  busy: boolean;
  disabled: boolean;
  title: string;
  label: string;
}

/** An item of a menu of the page's: its mark (else an icon of ICONS), what it is, a note under it; a separator; set in
 * by `depth`. `run`, given the button the menu hangs from: what choosing it does -- a box or a drop-down of its own
 * opened from that button, for some; a new agent's line (`picks`: its harness and machine drop-downs), given what they
 * said. */
export interface MenuItem {
  sep?: boolean;
  mark?: Node | null;
  icon?: string;
  text: string;
  note?: string | null;
  depth?: number;
  /** a small line under the item before it: the same, another way */
  small?: boolean;
  picks?: AgentPicks;
  run: (button: HTMLElement, picked?: AgentPicked) => void;
}
/** A menu of the page's: its heading (a second line under it, muted: `sub`) and its items. */
export interface MenuInfo {
  head: string;
  title?: string | null;
  sub?: string | null;
  items: MenuItem[];
}
/** A gatherer's or a folder's "+": its menu, and its button -- its key (data-pop: what it opens a second step from), what
 * it says, starting (busy), something starting anywhere (off). No items: none can start there (`title` says why). */
export interface StartMenu extends MenuInfo {
  key: string;
  busy: boolean;
  off: boolean;
  label: string;
}

/** A "+" adding to an item's task (addButton): what it says it adds. */
export interface AddInfo {
  title: string;
}
/** The list's own buttons, as its shape is now: folded to the rail or not, over the whole page, hidden; in a pane's
 * frame (no list to hide). */
export interface ListButtonsInfo {
  mode: "list" | "folded";
  hidden: boolean;
  pane: boolean;
}
/** An item of its menu: a new agent (`picks`: its harness and machine drop-downs; `run` given what they said), or an
 * app. */
export interface AddItem {
  mark: Node | null;
  icon?: string;
  text: string;
  note?: string;
  depth?: number;
  small?: boolean;
  picks?: AgentPicks;
  run: (picked?: AgentPicked) => void;
}

/** What every view of the list -- the list, the rail, the monitor, a card -- draws as the page draws it. */
export interface PageParts {
  /** a snapshot of the page: no server, nothing to press */
  snapshot: boolean;
  /** where the pointer hovers, a row's card says who it is: no title */
  hovers(): boolean;
  /** "⌘" on a Mac, else "Ctrl" */
  besideKey: string;
  harnessName(h: string | null | undefined): string;
  ago(t: number | null | undefined): string;
  /** where an actor's face is: its avatar in its frame (a coordinator agent's in a hexagon: @galaxia/ui's stage/model.ts
   * `avatarSrc`), or a snapshot's own copy; null, none */
  avatarSrc(a: Actor | null | undefined): string | null;
  /** a harness's mark, for an actor with no avatar */
  harnessLogo(h: string | null | undefined): Node;
  /** an app's face, and its mark */
  appFace(o: AppItem): Node;
  appMark(o: AppItem): Node;
  /** an icon: a stroke ICONS names; a bookmark (filled: saved); the coordinator agent hidden; a ×; a check */
  icon(name: string, size: number): Node;
  saveIcon(on: boolean): Node;
  hideIcon(): Node;
  closeIcon(): Node;
}

export interface ListHost extends PageParts {
  // -- words
  /** who named an actor, and how it went ("" for none) */
  nameNote(g: Gatherer, a: Actor): string;
  /** what runs in the background, by its kind */
  taskKind(kind: string | null | undefined): string;

  // -- the list's head (Head.tsx): the drop outside every group, a new group, an actor on its own, the list's buttons
  outsideCan(): boolean;
  outsideDrop(): void;
  newGroup(): void;
  /** its "+" for an actor on its own, as a group's "+" (startMenu): its menu (none: no such "+" here) */
  aloneMenu(): StartMenu | null;
  /** that "+" pressed: any drop-down or box of the page's open, closed */
  aloneOpening(): void;
  listButtons(): ListButtonsInfo;
  setListMode(mode: ListButtonsInfo["mode"]): void;
  setListHidden(on: boolean): void;
  /** a stroke icon's path (ICONS) */
  iconPath(name: string): string;

  // -- the page's own drawing, put in the list's elements as it builds it, afresh at each draw
  /** the form for a new actor, under a gatherer's row; what it shows, in a word (made again when that changes) */
  newForm(): Node;
  formAt(): string;

  // -- a gatherer's and a folder's buttons (Menus.tsx): "+" and "⋯", and a folder's own
  startMenu(g: Gatherer, f: Folder | null): StartMenu;
  /** "+" pressed: what it starts goes there; any drop-down of the page's open, closed */
  startOpening(g: Gatherer, f: Folder | null): void;
  closePops(): void;
  gathererMore(g: Gatherer, title: string): MenuInfo;
  folderMore(g: Gatherer, f: Folder, crew: boolean): MenuInfo;
  /** (step 35) an actor's "Group…": the groups it may go into, each saying what changes and when */
  actorGroupMenu(g: Gatherer, a: Actor): MenuInfo;
  deleteFolder(gname: string, id: number): void;
  reopenFolder(gname: string, id: number): void;
  /** a folder's ×: closed, or asked first */
  pressClose(g: Gatherer, f: Folder): void;

  // -- a button starting a coordinator agent, a "+" adding to a task
  crew(g: Gatherer | null, node: string): CrewInfo | null;
  openCoordinator(g: Gatherer | null, node: string): void;
  adds(g: Gatherer, k: string): AddInfo | null;
  /** (1.4) What apps offer in an actor's menu ("⋯": the contribution point actor.row), for it as it is now (`status`,
   * the list's word for what it does), and the badges they set on it. */
  contributed(g: Gatherer, a: Actor, status: string): Offered[];
  /** (1.4) What apps offer in a task's menu ("⋯": the contribution point task), for it as it is now. */
  taskContributed(g: Gatherer, r: TaskRow): Offered[];
  badges(g: Gatherer, a: Actor): BadgeShown[];
  contributionIcon(name: string, size: number): Element | null;
  /** its menu: where it adds to, and what it can add (a harness's mark, or an app's; else an icon of ICONS) */
  addMenu(g: Gatherer, k: string): { where: string; items: AddItem[] } | null;

  // -- what a press does
  toggleGatherer(name: string): void;
  /** a gatherer's or a folder's box opened, if it is folded (something held over it) */
  openGatherer(name: string): void;
  openFolder(gname: string, id: number): void;
  toggleFolder(gname: string, id: number): void;
  toggleFold(name: string, key: string): void;
  pick(gname: string, c: string, ev: AnyEvent): void;
  pickBeside(gname: string, c: string, ev: AnyEvent): void;
  togglePick(g: Gatherer, a: Actor): void;
  cardHide(ev?: AnyEvent): void;
  openTask(gname: string, id: number, ev: AnyEvent): void;
  selectApp(gname: string, o: AppItem, ev: AnyEvent): void;
  appPanelMenu(gname: string, o: AppItem, ev: AnyEvent): void;
  setSaved(gname: string, a: Actor, save: boolean): void;
  closeActor(g: Gatherer, a: Actor, how: "close" | "discard"): void;
  saveTask(gname: string, id: number, save: boolean): void;
  closeTask(gname: string, id: number): void;
  closeApp(gname: string, o: AppItem): void;
  setHidden(g: Gatherer, hide: boolean): void;
  startFolderEdit(gname: string, id: number | null, parent?: number | null): void;

  // -- naming, in a box in its row
  startRename(g: Gatherer, a: Actor): void;
  startItemRename(g: Gatherer, k: string): void;
  /** the box an actor, a task, an app or a gatherer is named in, and the folder's: what is typed, and how it ends */
  renaming(): { value: string; placeholder: string; label: string } | null;
  nameRef(el: HTMLInputElement | null): void;
  nameTyped(value: string): void;
  nameBlur(): void;
  endRename(keep: boolean): void;
  folderEditing(): { value: string; label: string } | null;
  folderRef(el: HTMLInputElement | null): void;
  folderTyped(value: string): void;
  folderBlur(): void;
  endFolderEdit(keep: boolean): void;

  // -- a folder's × asking first
  closeAsk(g: Gatherer, f: Folder): { said: string; where: string };
  closeFolderGo(g: Gatherer, f: Folder): void;
  closeAskCancel(): void;
  askFocus(which: string): void;

  // -- dragging rows, and dropping on them: into a folder (`id`; null, the gatherer's top) or into an item's task
  dragActor(ev: AnyDrag, g: Gatherer, a: Actor): void;
  dragItems(ev: AnyDrag, g: Gatherer, items: string[]): void;
  dragFolder(ev: AnyDrag, g: Gatherer, f: Folder): void;
  dragGatherer(ev: AnyDrag, g: Gatherer): void;
  /** a gatherer's row clicked with ⌘/Ctrl: selected to drag with others (true: the click is taken) */
  pickGatherer(ev: MouseEvent, g: Gatherer): boolean;
  dragEnd(): void;
  dropEnter(ev: AnyDrag, g: Gatherer, id: number | null, open: () => void): void;
  dropOver(ev: AnyDrag, g: Gatherer, id: number | null): void;
  dropLeave(ev: AnyDrag): void;
  drop(ev: AnyDrag, g: Gatherer, id: number | null): void;
  joinEnter(ev: AnyDrag, g: Gatherer, k: string): void;
  joinOver(ev: AnyDrag, g: Gatherer, k: string): void;
  joinDrop(ev: AnyDrag, g: Gatherer, k: string): void;
}
