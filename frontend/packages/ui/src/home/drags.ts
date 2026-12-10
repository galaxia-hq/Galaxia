// WHAT A DRAG MAY DO, and what a drop does -- apart from what draws and runs it (the Sidebar's list and rail): an actor's
// row, a task's, an app's or a folder's line dragged into a folder or the list's top (never into an item's task: DESIGN.md
// step 44, only an app makes one). A drop only
// files (step 35's untie): no one's group changes by it. What each takes with it: its task, which moves whole -- an app's
// own agent and its window together where they are one task, as starting them makes them.
import * as LG from "./groups";
import * as LK from "./tasks";
import * as LT from "./tree";
import type { Ctx, Group } from "./types";

const APP_ITEM = "app:";
const isAppItem = (k: string): boolean => k.startsWith(APP_ITEM);

/** What is dragged: items of group `g` (`cs`: actors and apps, by item), or a folder (`folder`; `g` ""). */
export interface Drag {
  g: string;
  cs: string[] | null;
  folder: number | null;
}
/** What the rules read: the home's context. */
export interface Rules {
  ctx: Ctx;
}
const named = (r: Rules, name: string): Group | null => LG.gathererNamed(r.ctx, name);

/** Whether what is dragged may go into folder `id` (null: the list's top): a folder, not into itself nor one of its
 * own, nor where it is; items, one of them at least not there yet. */
export function canDrop(r: Rules, d: Drag | null, id: number | null): boolean {
  if (!d) return false;
  if (d.folder !== null) {
    const f = LT.folderById(r.ctx, d.folder);
    return !!f && LT.parentOf(r.ctx, f) !== id && !(id !== null && LT.within(r.ctx, id, d.folder));
  }
  const g = named(r, d.g);
  return (
    !!g &&
    LK.withTasks(r.ctx, g, d.cs || []).some(
      (c) => (isAppItem(c) || !!LK.actorOf(g, c)) && LK.itemFolder(r.ctx, g, c) !== id,
    )
  );
}

/** What a drop into folder `id` (null: the top) does: a folder moved; items filed. `picks`: the selection it came from
 * let go of. */
export type Drop =
  | { do: "folder"; folder: number; id: number | null }
  | { do: "file"; g: string; items: string[]; id: number | null; picks: "actors" | null };
export function dropOf(r: Rules, d: Drag, id: number | null): Drop {
  if (d.folder !== null) return { do: "folder", folder: d.folder, id };
  const g = named(r, d.g);
  const items = g
    ? LK.withTasks(r.ctx, g, d.cs || []).filter(
        (c) => (isAppItem(c) || !!LK.actorOf(g, c)) && LK.itemFolder(r.ctx, g, c) !== id,
      )
    : [];
  return { do: "file", g: d.g, items, id, picks: (d.cs || []).length > 1 ? "actors" : null };
}
