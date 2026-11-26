// WHAT A DRAG IN MANAGE GROUPS MAY DO, and what its drop does -- the list's own rules (the page's features/list/
// drag-rules.ts, the Sidebar's), as Manage groups' rows are dragged as the list's are: an actor's row (with its task),
// a folder's or a group's row, dropped within its group (into a folder), into another group (a move or a merge, asked
// first), or outside every group; what each takes with it (a task moves whole, an app's own agent with its window).
import * as H from "./home";
import type { Actor, Ctx, Gatherer } from "./types";

/** What is dragged, of its group only: actors and apps (`cs`, by item), a group (`gs`: one), or a folder. */
export interface Drag {
  g: string;
  cs: string[] | null;
  gs: string[] | null;
  folder: number | null;
}
/** What the rules read: the home, and the app instance an actor is the own agent of (its role), if any. */
export interface Rules {
  ctx: Ctx;
  ownKey(a: Actor): string | null;
}
const named = (r: Rules, name: string): Gatherer | null => H.gathererNamed(r.ctx, name);

/** What dragging `cs` (items of group `g`) takes (groups.py's `actors`): each one's task, which moves whole, and an app's
 * own agent with its window, the window with its agents, as they are one task. */
export function withOwn(r: Rules, g: Gatherer, cs: string[]): string[] {
  let out = H.withTasks(r.ctx, g, cs);
  for (;;) {
    const more = new Set(out);
    for (const a of g.agents) {
      const key = r.ownKey(a);
      if (!key) continue;
      if (more.has(H.appItem(key))) more.add(a.channel);
      else if (more.has(a.channel) && H.appInfo(r.ctx, g.name, key)) more.add(H.appItem(key));
    }
    const grown = H.withTasks(r.ctx, g, [...more]);
    if (grown.length === out.length) return out;
    out = grown;
  }
}
const ownAgentIn = (r: Rules, gname: string, id: string, items: string[]): boolean => {
  const g = named(r, gname);
  return !!g && g.agents.some((a) => items.includes(a.channel) && r.ownKey(a) === id);
};
/** Whether the app item `k` of group `gname` may go to another group with `items`: one with many instances, or a
 * group's only one of its app with its own agent among them (groups.py's `apps`) -- else it stays. */
export function appCanMove(r: Rules, gname: string, k: string, items: string[] = []): boolean {
  const o = H.appInfo(r.ctx, gname, k.slice(H.APP.length));
  return !!o && (o.app.instances === "many" || ownAgentIn(r, gname, o.id, items));
}
/** Whether folder `id` of group `g` may go: it is there, and every app in it, or in its actors' tasks, may go too. */
export function folderCanMove(r: Rules, g: Gatherer, id: number): boolean {
  if (!H.folderById(r.ctx, g.name, id)) return false;
  const filed = r.ctx.apps(g.name).filter((o) => {
    const f = H.appFolder(r.ctx, g.name, o.id);
    return f !== null && H.within(r.ctx, g.name, f, id);
  });
  const items = withOwn(r, g, [
    ...H.actorsWithin(r.ctx, g, id).map((a) => a.channel),
    ...filed.map((o) => H.appItem(o.id)),
  ]);
  return items.every((c) => !H.isApp(c) || appCanMove(r, g.name, c, items));
}

/** Whether what is dragged may go into group `g` from another -- asked first. */
export function canCross(r: Rules, d: Drag | null, g: Gatherer): boolean {
  const home = r.ctx.home;
  if (!d || d.g === g.name || !home.merged || d.gs || g.alone || !home.gatherers.some((x) => x.name === g.name))
    return false;
  const from = named(r, d.g);
  if (!from) return false;
  if (d.folder !== null) return folderCanMove(r, from, d.folder);
  const items = withOwn(r, from, d.cs || []);
  return (
    items.length > 0 &&
    items.every((c) => {
      if (H.isApp(c)) return appCanMove(r, from.name, c, items);
      const a = H.actorOf(from, c);
      return !!a && !H.isCoordinator(a);
    })
  );
}
/** Whether the group dragged (`gs`: one) may go into group `g`: in the home's one database, neither on its own, not
 * into itself, nor into one inside it, nor where it is. */
export function canMerge(r: Rules, d: Drag | null, g: Gatherer, id: number | null = null): boolean {
  const home = r.ctx.home;
  if (!d || !d.gs || d.gs.length !== 1 || !home.merged || g.name === H.GF || g.alone || d.gs[0] === g.name)
    return false;
  const from = named(r, d.gs[0]),
    p = from && H.placeOf(r.ctx, from.name);
  return (
    !!from &&
    !from.alone &&
    home.gatherers.some((x) => x.name === g.name) &&
    !H.insideOf(r.ctx, g.name, from.name) &&
    !(p && p.in === g.name && p.folder === id)
  );
}
/** Whether what is dragged may go outside every group: in the home's one database, from a group, a folder whose apps may
 * go with it, or one actor -- not the coordinator agent, and not one of a task with other actors (a task moves whole) --
 * with the apps of its task, and its window if it is an app's own agent, that may go. */
export function canOutside(r: Rules, d: Drag | null): boolean {
  if (!d || !r.ctx.home.merged) return false;
  if (d.gs) return d.gs.length === 1 && !!H.placeOf(r.ctx, d.gs[0]); // a group inside a folder: back at the top
  const from = named(r, d.g);
  if (!from) return false;
  if (from.alone) return d.folder === null && !!H.placeOf(r.ctx, from.name); // on its own in a folder: back at the top
  if (d.folder !== null) return folderCanMove(r, from, d.folder);
  const items = withOwn(r, from, d.cs || []),
    actors = items.filter((c) => !H.isApp(c));
  const a = actors.length === 1 ? H.actorOf(from, actors[0]) : null;
  return !!a && !H.isCoordinator(a) && items.every((c) => !H.isApp(c) || appCanMove(r, from.name, c, items));
}
/** Whether what is dragged may go into folder `id` of `g` (null: the group's top): of that group, a folder not into
 * itself nor one of its own, nor where it is; items, one of them at least not there yet. A group into another: a folder
 * of it, or a group inside it. From another group: as canCross says. */
export function canDrop(r: Rules, d: Drag | null, g: Gatherer, id: number | null): boolean {
  if (!d) return false;
  if (d.gs && g.name !== H.GF) return canMerge(r, d, g, id);
  if (d.g !== g.name) return canCross(r, d, g);
  if (d.folder !== null) {
    const f = H.folderById(r.ctx, g.name, d.folder);
    return !!f && H.parentOf(r.ctx, g.name, f) !== id && !(id !== null && H.within(r.ctx, g.name, id, d.folder));
  }
  if (d.gs) return false;
  return H.withTasks(r.ctx, g, d.cs || []).some(
    (c) => (H.isApp(c) || !!H.actorOf(g, c)) && H.itemFolder(r.ctx, g, c) !== id,
  );
}

/** What a drop into folder `id` of `g` does: a group put in place (its own group kept) or merged into `g`; what is
 * dragged moved to `g` from its group; a folder moved; items filed. */
export type Drop =
  | { do: "place"; name: string; to: string; id: number | null }
  | { do: "merge"; name: string; id: number | null }
  | { do: "move"; id: number | null }
  | { do: "folder"; folder: number; id: number | null }
  | { do: "file"; items: string[]; id: number | null };
export function dropOf(r: Rules, d: Drag, g: Gatherer, id: number | null): Drop {
  const now = named(r, g.name) || g;
  const was = H.placeOf(r.ctx, d.gs ? d.gs[0] : d.g); // a group, or an actor on its own, already inside `g`: just moved
  if (d.gs)
    return was && was.in === g.name
      ? { do: "place", name: d.gs[0], to: g.name, id }
      : { do: "merge", name: d.gs[0], id };
  if (d.g !== g.name)
    return H.isAloneName(d.g) && was && was.in === g.name
      ? { do: "place", name: d.g, to: g.name, id }
      : { do: "move", id };
  if (d.folder !== null) return { do: "folder", folder: d.folder, id };
  const items = H.withTasks(r.ctx, now, d.cs || []).filter(
    (c) => (H.isApp(c) || !!H.actorOf(now, c)) && H.itemFolder(r.ctx, now, c) !== id,
  );
  return { do: "file", items, id };
}
/** What a drop outside every group does: a group back at the list's top, a folder made a group of its own, an actor on
 * its own back at the top, or an actor taken out of its group. */
export type OutsideDrop = "place-group" | "split" | "place-alone" | "alone";
export const outsideOf = (d: Drag): OutsideDrop =>
  d.gs ? "place-group" : d.folder !== null ? "split" : H.isAloneName(d.g) ? "place-alone" : "alone";
