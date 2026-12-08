// FOLDERS (the list's tree, list.ts's `tree`), kept by the server so every platform on this home shows the same: one
// tree from the list's top, whatever group each thing in it is in (step 35's untie: a folder holds every group's actors
// and apps, its `group` only what starts in it gets). An item is in one folder, or at the top (one filed in a folder
// deleted since: the top); a folder in another, or at the top -- each level in its place (list.ts's byPlace: a kept
// place first, then by name). Each BOX (a folder's, or the top's) lists its folders; its actors open, the newest first,
// each staying in its place whatever its status does -- an open coordinator agent over a group or everything first, one
// over a folder at that folder's top; its apps; its saved actors once closed and its other closed ones, each folded
// till opened (boxGroups) -- a folder's its folders first, the top's its folders last, under its own rows. A folder CLOSED is listed
// in its parent's closed line, with its actors (shownClosed); one HIDDEN ("hidden" its mark) is not listed at all, but
// in the list's line of hidden folders.
import { plural } from "../format";
import { appItem } from "./keys";
import { byName, byPlace, listViews, type ListTree, type TreeFolder } from "./list";
import {
  appStatusOf,
  countState,
  groupOf,
  isCoordinator,
  isOpen,
  noStates,
  type RowGroup,
  type States,
} from "./status";
import type { Actor, ActorOf, Ctx, Group } from "./types";

export { byName, byPlace };

/** An actor with its group: what a box holds of every group. */
export interface Member<G extends Group = Group> {
  g: G;
  a: ActorOf<G>;
}
/** Every actor of the home, with its group. */
export const membersOf = <G extends Group>(ctx: Ctx<G>): Member<G>[] =>
  ctx.home.gatherers.flatMap((g) => (g.agents as ActorOf<G>[]).map((a) => ({ g, a })));

export const treeOf = (ctx: Ctx): ListTree => listViews(ctx.home).tree;
export const folderById = (ctx: Ctx, id: number | null | undefined): TreeFolder | null =>
  id === null || id === undefined ? null : treeOf(ctx).folders.find((f) => f.id === id) || null;
/** The folder a folder is in: its id, or null for the top (one gone: the top). */
export const parentOf = (ctx: Ctx, f: TreeFolder): number | null => (folderById(ctx, f.parent) ? f.parent : null);
/** The folders in folder `id` (null: the top), in their place (byPlace). */
export const kidFolders = (ctx: Ctx, id: number | null): TreeFolder[] =>
  treeOf(ctx)
    .folders.filter((f) => parentOf(ctx, f) === id)
    .sort(byPlace);

/** The channel the actor is filed as (its own, or the one it was started under); null: in none. */
export function filedAs(ctx: Ctx, a: Actor): string | null {
  const filed = treeOf(ctx).filed;
  return a.channel in filed
    ? a.channel
    : a.session && a.session.started_as && a.session.started_as in filed
      ? a.session.started_as
      : null;
}
/** The folder the actor is in: its id, or null for the top. */
export function folderOf(ctx: Ctx, a: Actor): number | null {
  const at = filedAs(ctx, a),
    id = at ? treeOf(ctx).filed[at] : null;
  return folderById(ctx, id) ? id : null;
}
/** The folder an app's instance is filed in (by its item); null: the top. */
export function appFolder(ctx: Ctx, id: string): number | null {
  const f = treeOf(ctx).filed[appItem(id)];
  return folderById(ctx, f) ? f : null;
}
/** Whether folder `id` is folder `inside`, or in it at any depth. */
export function within(ctx: Ctx, id: number | null, inside: number | null): boolean {
  for (let f = folderById(ctx, id), n = 0; f && n < 500; f = folderById(ctx, f.parent), n++)
    if (f.id === inside) return true;
  return false;
}
/** A folder's path: its name after those of the folders it is in. */
export function folderPath(ctx: Ctx, id: number | null, sep = " / "): string {
  const names: string[] = [],
    seen = new Set<number>();
  for (let f = folderById(ctx, id); f && !seen.has(f.id); f = folderById(ctx, f.parent)) {
    seen.add(f.id);
    names.unshift(f.name);
  }
  return names.join(sep);
}
/** Whether folder `id` is hidden, or in one hidden (its mark "hidden"). */
export function hiddenAt(ctx: Ctx, id: number | null): boolean {
  for (let f = folderById(ctx, id), n = 0; f && n < 500; f = folderById(ctx, f.parent), n++)
    if (f.hidden === "hidden") return true;
  return false;
}
/** The folders hidden (each with no hidden one above it: the line of hidden folders lists those), by name -- one line
 * of them from every level, where a kept place (beside others) says nothing. */
export const hiddenFolders = (ctx: Ctx): TreeFolder[] =>
  treeOf(ctx)
    .folders.filter((f) => f.hidden === "hidden" && !hiddenAt(ctx, parentOf(ctx, f)))
    .sort((x, y) => byName(x.name, y.name));
/** The actors (not a coordinator agent) in folder `id`, or in a folder in it, of every group. */
export const actorsWithin = <G extends Group>(ctx: Ctx<G>, id: number | null): Member<G>[] =>
  membersOf(ctx).filter(({ a }) => {
    if (isCoordinator(a)) return false;
    const at = folderOf(ctx, a);
    return at !== null && within(ctx, at, id);
  });

/** How many apps of a group have a notification the reader has not seen, counted from its home (`apps`: each open
 * instance with notifications), whether or not the caller has read the group's apps. */
export const appsNotified = (ctx: Ctx, g: Group): number =>
  Object.keys(g.apps || {}).filter((id) => appStatusOf(ctx, g.name, id)).length;
/** How many apps in folder `inside` (its folders' too) have a notification the reader has not seen: from the caller's
 * apps, which say where each is. */
export const appsNotifiedIn = (ctx: Ctx, inside: number): number =>
  ctx.home.gatherers.reduce(
    (n, g) =>
      n +
      ctx.apps(g.name).filter((o) => {
        if (!appStatusOf(ctx, g.name, o.id)) return false;
        const f = appFolder(ctx, o.id);
        return f !== null && within(ctx, f, inside);
      }).length,
    0,
  );

/** What a folder holds, its folders' too: how many of its actors do what, as the top bar counts them (status.ts's
 * `countState`) -- the coordinator agents over it and over its folders among them; how many apps have a notification;
 * how many actors are open, saved (closed), closed. */
export interface Tally extends States {
  open: number;
  saved: number;
  closed: number;
}
export function folderTally(ctx: Ctx, id: number): Tally {
  const t = { ...noStates(), notified: appsNotifiedIn(ctx, id), open: 0, saved: 0, closed: 0 };
  const crews = membersOf(ctx).filter(({ a }) => {
    const over = crewFolder(a);
    return over !== null && within(ctx, over, id);
  });
  for (const { g, a } of [...actorsWithin(ctx, id), ...crews]) {
    const group = groupOf(ctx, g, a);
    if (!countState(t, group, a)) continue; // a coordinator agent at rest
    if (group === "Saved") t.saved++;
    else if (group === "Closed") t.closed++;
    else t.open++;
  }
  return t;
}

/** A CLOSED folder is listed in its parent's closed line for as long as nothing in it is open again: no actor in it
 * open and used since it was closed (messaged, opened again: active, or its process started, since). */
export function shownClosed(ctx: Ctx, f: TreeFolder | null): boolean {
  if (!f || !f.closed) return false;
  const at = Date.parse(f.closed) / 1000;
  return !actorsWithin(ctx, f.id).some(
    ({ g, a }) => isOpen(groupOf(ctx, g, a)) && ((a.last || 0) > at || !!(a.session && (a.session.since || 0) > at)),
  );
}
/** The folders in folder `id` (null: the top) listed in its closed line. */
export const closedKids = (ctx: Ctx, id: number | null): TreeFolder[] =>
  kidFolders(ctx, id).filter((f) => f.hidden !== "hidden" && shownClosed(ctx, f));
/** What a box's closed line counts: its own closed actors (`own`), and every actor in its closed folders. */
export const closedCount = (ctx: Ctx, id: number | null, own: number): number =>
  own + closedKids(ctx, id).reduce((n, f) => n + actorsWithin(ctx, f.id).length, 0);
/** "N closed", or, none but closed folders, "K closed folders". */
export function closedSays(ctx: Ctx, id: number | null, own: number): string {
  const n = closedCount(ctx, id, own),
    k = closedKids(ctx, id).length;
  return n || !k ? `${n} closed` : plural(k, "closed folder");
}

/** The folder a coordinator agent is over (its `over`, "folder:<n>"); null: over a group or everything -- an actor
 * like others there, listed where it is filed. */
export function crewFolder(a: Actor): number | null {
  if (!isCoordinator(a)) return null;
  const m = /^folder:(\d+)$/.exec(a.over || "");
  return m ? Number(m[1]) : null;
}
/** Whether the actor is listed in box `id` (the folder; null, the top): one filed there -- a coordinator agent over a
 * folder only closed or saved, in the box of that folder; open, it is at the folder's top, in no box. */
export function inBox(ctx: Ctx, g: Group, a: Actor, id: number | null): boolean {
  const over = crewFolder(a);
  if (over === null) return folderOf(ctx, a) === id;
  return !isOpen(groupOf(ctx, g, a)) && (folderById(ctx, over) ? over : null) === id;
}

/** A box's groups: open actors, then its saved actors once closed, its other closed ones. */
export const OPEN = "Open";
export type BoxGroup<G extends Group = Group> = readonly [typeof OPEN | "Saved" | "Closed", Member<G>[]];
/** A box's actors as it lists them: [group, list] for each that has any -- its actors open, an open coordinator agent
 * over a group or everything first, then the newest first, whatever their status; then its saved actors once closed,
 * its other closed ones, the latest active first -- its closed line there too while it holds only closed folders
 * (closedKids); a coordinator agent over a folder closed or saved among them, as any actor (inBox). `id`: the folder;
 * null, the top. */
export function boxGroups<G extends Group>(ctx: Ctx<G>, id: number | null): BoxGroup<G>[] {
  const mine = membersOf(ctx).filter(({ g, a }) => inBox(ctx, g, a, id));
  const groups = new Map(mine.map((m) => [m, groupOf(ctx, m.g, m.a)] as [Member<G>, RowGroup]));
  const latest = (x: Member<G>, y: Member<G>) => (y.a.last || 0) - (x.a.last || 0);
  const crewFirst = (x: Member<G>) => (isCoordinator(x.a) ? 0 : 1);
  const opens = mine
    .filter((m) => isOpen(groups.get(m)!))
    .sort((x, y) => crewFirst(x) - crewFirst(y) || (y.a.created || 0) - (x.a.created || 0));
  const saved = mine.filter((m) => groups.get(m) === "Saved").sort(latest);
  const closed = mine.filter((m) => groups.get(m) === "Closed").sort(latest);
  const out: BoxGroup<G>[] = [];
  if (opens.length) out.push([OPEN, opens]);
  if (saved.length) out.push(["Saved", saved]);
  if (closed.length || closedKids(ctx, id).length) out.push(["Closed", closed]);
  return out;
}
