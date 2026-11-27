// WHAT THE PAGE SHOWS, as the Sidebar's rows say it (layout.watch: the screen's tabs and the tasks in each, the panes and
// panels in sight and the one in focus, this page's own pane's actor and whether it is out of sight, the task of what is
// selected, a task of apps only shown, the actors whose turn a pane saw open, the page in front, the folders a change of
// groups made elsewhere said to show open) -- followed from now on, again a second after it ends, the list drawn again
// as it changes.
import { key } from "@galaxia/ui/home/keys";
import { state } from "../page/state";
import { galaxia } from "./features";

type Item = { group: string; item: string };
export interface Shown {
  tabs: { id: string; title: string; here: boolean; items: Item[] }[];
  shown: (Item & { focus: boolean })[];
  front: boolean;
  own: Item | null;
  away: boolean;
  task: Item | null;
  apps_only: Item | null;
  opened: Item[];
  /** the folders of `group` the last change of groups the page followed said to show open, `n` counting such */
  open_folders: { group: string; folders: number[]; n: number } | null;
}
export const NOTHING: Shown = {
  tabs: [],
  shown: [],
  front: false,
  own: null,
  away: false,
  task: null,
  apps_only: null,
  opened: [],
  open_folders: null,
};
export let shown: Shown = NOTHING;
const keyOf = (i: Item | null): string | null => (i ? key(i.group, i.item) : null);

let drawn: () => void = () => {};
/** What the page shows, followed: fn() each time it changes. */
export function followShown(fn: () => void): void {
  drawn = fn;
  const open = () => {
    let s;
    try {
      s = galaxia.system.layout.watch((item) => {
        shown = { ...NOTHING, ...(item as unknown as Partial<Shown>) };
        fn();
      });
    } catch {
      setTimeout(open, 1000);
      return;
    }
    void s.done.then(() => setTimeout(open, 1000));
  };
  open();
}

let foldersOpened = 0; // (the last change of groups whose folders were shown open here)
/** The folders a change of groups made elsewhere said to show open (layout.follow's `open`), each change's once, as it
 * comes: fn(group, folders) -- the list's to open. */
export function followedFolders(fn: (group: string, folders: number[]) => void): void {
  const o = shown.open_folders;
  if (!o || o.n === foldersOpened) return;
  foldersOpened = o.n;
  fn(o.group, o.folders);
}

/** The task item `item` of group `group` is in ("t<n>"; a task's own, itself), as the home's tasks have it; none, null. */
function taskOfItem(group: string, item: string): Item | null {
  if (/^t\d+$/.test(item)) return { group, item };
  const t = (state.home?.tasks || {})[group];
  const n = t && t.tasked[item];
  return n !== undefined && t.tasks.some((x) => x.id === n) ? { group, item: `t${n}` } : null;
}

/** A row pressed: its item taken as the one in focus at once, and its task as the one selected (a task's row: itself),
 * drawn so -- what the page shows next says the rest. */
export function pressed(group: string, item: string): void {
  shown = {
    ...shown,
    shown: [
      { group, item, focus: true },
      ...shown.shown.filter((i) => !(i.group === group && i.item === item)).map((i) => ({ ...i, focus: false })),
    ],
    task: taskOfItem(group, item),
  };
  drawn();
}
/** The actors whose panes are in sight, as [group, channel] (the page's own first, when it is in sight). */
export const openActors = (): [string, string][] =>
  shown.shown.filter((i) => !i.item.startsWith("app:") && !/^t\d+$/.test(i.item)).map((i) => [i.group, i.item]);
/** The actor in focus. */
export const focusedActor = (): [string, string] | null => {
  const f = shown.shown.find((i) => i.focus && !i.item.startsWith("app:"));
  return f ? [f.group, f.item] : null;
};
/** The app whose panel is in focus (its instance's id). */
export const appSelected = (): string | null => {
  const f = shown.shown.find((i) => i.focus && i.item.startsWith("app:"));
  return f ? f.item.slice("app:".length) : null;
};
/** The apps whose panels are in sight, by instance. */
export const appPanels = (): Set<string> =>
  new Set(shown.shown.filter((i) => i.item.startsWith("app:")).map((i) => i.item.slice("app:".length)));
export const selectedTask = (): string | null => keyOf(shown.task);
export const appsOnlyKey = (): string | null => keyOf(shown.apps_only);
export const openedActor = (k: string): boolean => shown.opened.some((i) => keyOf(i) === k);
/** Where task `k` is open in the screen tabs: its tab's number, and whether it is the one shown. */
export function tabWhere(k: string): { n: number; here: boolean } | null {
  const at = shown.tabs.findIndex((t) => t.items.some((i) => keyOf(i) === k));
  return at < 0 ? null : { n: at + 1, here: shown.tabs[at].here };
}
