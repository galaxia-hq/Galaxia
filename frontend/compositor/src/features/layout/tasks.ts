// Each TASK's arrangement (arrange.ts's tree, work.ts lays it out), kept in this browser -- and its TABS: a task may hold
// several, one shown at a time, each a set of its panels and how they are arranged. A task of one tab is as a task
// always was. A panel may be in several tabs of its task. The tab shown is the tree the work area lays out; one added to
// gets the panel opened in the task since; one emptied (its last panel closed, or moved out) goes. And a task's strip
// (work.ts places it), drawn: its name, then, its tabs being two or more, each tab's name (pressed, shown; double-clicked,
// named; its ×, closed), and a "+" for another.
import { createElement } from "react";
import { flushSync } from "react-dom";
import { mountIn, type Mount } from "../../core/ui/mounts";
import { TaskStrip } from "./TaskStrip";
import * as M from "../../core/model/layout";
import type { TaskLayout, TaskTab } from "../../core/model/layout";
import * as store from "../../core/store/layout";
import type { Node } from "../../core/model/tree";

export type { TaskTab };

export class Tasks {
  // each task's record: the layout model's (core/model/layout.ts, kept by the layout's store) -- changed by its rules, kept with it
  private get kept(): Record<string, TaskLayout> {
    return store.now().tasks;
  }

  /** Each task's tree shown: its tab's. */
  trees(): Record<string, Node> {
    const out: Record<string, Node> = {};
    for (const [k, v] of Object.entries(this.kept)) if (v.tree) out[k] = v.tree;
    return out;
  }
  tree(key: string): Node | null {
    return this.kept[key]?.tree ?? null;
  }
  /** The tree of a task's tab shown, as it is now (changed in place: a bar dragged; or given a new one). */
  set(key: string, tree: Node): void {
    store.update(M.setTree, key, tree, Date.now());
  }
  touch(key: string): void {
    store.update(M.touchTask, key, Date.now());
  }

  /** A task's tabs, with the one shown -- none, a task of one tab. */
  tabs(key: string): { tabs: TaskTab[]; shown: string } | null {
    const k = this.kept[key];
    return k && k.tabs && k.tabs.length > 1 ? { tabs: k.tabs, shown: k.tab! } : null;
  }
  /** Another tab of a task, holding `tree` (a panel moved or copied there, its lead actor's): its id. The task's one tab so
   * far named "Tab 1". */
  addTab(key: string, tree: Node): string {
    store.update(M.addTaskTab, key, tree, Date.now());
    const tabs = this.kept[key].tabs!;
    return tabs[tabs.length - 1].id;
  }
  /** A tab of a task shown: its tree. */
  showTab(key: string, id: string): Node | null {
    if (!this.kept[key]?.tabs?.some((t) => t.id === id)) return null;
    store.update(M.showTaskTab, key, id, Date.now());
    return this.kept[key].tree ?? null;
  }
  /** A tab's tree, changed as `change` says (the tab shown: its tree shown too); emptied, the tab gone: false. */
  changeTab(key: string, id: string, change: (tree: Node) => Node | null): boolean {
    const tab = this.kept[key]?.tabs?.find((t) => t.id === id);
    if (!tab) return false;
    const tree = change(tab.tree);
    store.update(M.changeTaskTab, key, id, tree);
    return !!tree;
  }
  /** A tab closed: the next one shown, if it was (its id); one tab left, the task as a task of one tab. */
  closeTab(key: string, id: string): string | null {
    if (!this.kept[key]?.tabs?.some((t) => t.id === id)) return null;
    store.update(M.closeTaskTab, key, id);
    return this.kept[key].tab ?? null;
  }
  rename(key: string, id: string, name: string): void {
    store.update(M.renameTaskTab, key, id, name);
  }

  save(): void {
    store.persist();
  }
}

export interface StripHooks {
  show: (tab: string) => void;
  close: (tab: string) => void;
  rename: (tab: string, name: string) => void;
  /** Another tab of the task (its lead actor's chat in it); null: none to put in one (a task of apps alone). */
  add: (() => void) | null;
  /** The task closed here (its × ): its panels out of the tab shown, its agents going on; none, no ×. */
  closeTask?: (() => void) | null;
}
/** What a task's card's head says: its name, its actors' faces (and its apps' marks), what is in it in words. */
export interface StripHead {
  name: string;
  faces: HTMLElement[];
  about: string;
}
/** A task's strip -- the head of its card -- drawn (TaskStrip.tsx, a mount of the page's root in it): a grip, its
 * faces, its name and what is in it; its tabs, if it has two or more, as a switch, each pressed to be shown,
 * double-clicked to be named, closed by its ×; and a "+" for another tab. Drawn at once (flushSync: work.ts reads where
 * each tab's name is as it places them). */
export function drawStrip(
  e: HTMLElement,
  head: StripHead,
  tabs: { tabs: TaskTab[]; shown: string } | null,
  hooks: StripHooks,
): void {
  e.dataset.name = head.name; // (a move of it says what is moved: moves.ts)
  let m = strips.get(e);
  if (!m) strips.set(e, (m = mountIn(e)));
  const mount = m;
  flushSync(() => mount.render(createElement(TaskStrip, { head, tabs, hooks })));
}
/** A task's strip gone: what was drawn in it let go, and it out of the page. */
export function dropStrip(e: HTMLElement): void {
  strips.get(e)?.unmount();
  strips.delete(e);
  e.remove();
}
const strips = new WeakMap<HTMLElement, Mount>();
