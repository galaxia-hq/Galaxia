// What Groups works out of the home, as the dashboard's list works it out (the page's features/list/: tree.ts,
// status.ts, groups.ts, tasks.ts -- the Sidebar's, step 11), those parts of it Manage groups reads, the same rules:
//
//   FOLDERS     each group's tree (home.folders: {group: {folders, filed}}): an actor in one folder or at its group's
//               top, a folder in another or at the top; the folders groups are kept in (gatherer_folders), the tree of
//               GF, a name no group has
//   STATUS      an actor's, as the list puts it in a group of its rows (groupOf): closed and saved are "shut"
//   GROUPS      hidden or not (home.hiding, a week idle), named (home.titles), placed in another's folder
//               (home.places), an actor on its own (a group of one, "self:<channel>"), the coordinator agents
//   TASKS       what moves whole (home.tasks: {group: {tasks, tasked}}): an actor by its channel, an app by its item
import { firstLine } from "@galaxia/ui/format";
import type { Actor, AppItem, Ctx, Folder, Gatherer, Place, Task, Tasks, Tree } from "./types";

// ---------------------------------------------------------------- keys

export const APP = "app:";
/** Whether an item is an app's instance ("app:<id>"). */
export const isApp = (id: string | null | undefined): boolean => String(id ?? "").startsWith(APP);
/** An app instance's item. */
export const appItem = (instance: string): string => APP + instance;

// ---------------------------------------------------------------- folders

/** The group the folders of groups are kept under (gatherer_folders.py): a name no group has. */
export const GF = "/";
/** Names for a person, by name (case aside), then as written. */
export const byName = (x: string, y: string): number =>
  x.localeCompare(y, undefined, { sensitivity: "base" }) || (x < y ? -1 : x > y ? 1 : 0);

export const treeOf = (ctx: Ctx, gname: string): Tree =>
  (gname === GF ? ctx.home.gatherer_folders : (ctx.home.folders || {})[gname]) || { folders: [], filed: {} };
export const folderById = (ctx: Ctx, gname: string, id: number | null | undefined): Folder | null =>
  id === null || id === undefined ? null : treeOf(ctx, gname).folders.find((f) => f.id === id) || null;
/** The folder a folder is in: its id, or null for the group's top (one gone: the top). */
export const parentOf = (ctx: Ctx, gname: string, f: Folder): number | null =>
  folderById(ctx, gname, f.parent) ? f.parent : null;
/** The folders in folder `id` (null: the group's top), as the tree has them. */
export const kidFolders = (ctx: Ctx, gname: string, id: number | null): Folder[] =>
  treeOf(ctx, gname).folders.filter((f) => parentOf(ctx, gname, f) === id);
/** The channel the actor is filed as (its own, or the one it was started under); null: in none. */
export function filedAs(ctx: Ctx, gname: string, a: Actor): string | null {
  const filed = treeOf(ctx, gname).filed;
  return a.channel in filed
    ? a.channel
    : a.session && a.session.started_as && a.session.started_as in filed
      ? a.session.started_as
      : null;
}
/** The folder the actor is in: its id, or null for its group's top. */
export function folderOf(ctx: Ctx, gname: string, a: Actor): number | null {
  const at = filedAs(ctx, gname, a),
    id = at ? treeOf(ctx, gname).filed[at] : null;
  return folderById(ctx, gname, id) ? id : null;
}
/** The folder an app's instance is filed in (by its item); null: its group's top. */
export function appFolder(ctx: Ctx, gname: string, id: string): number | null {
  const f = treeOf(ctx, gname).filed[appItem(id)];
  return folderById(ctx, gname, f) ? f : null;
}
/** Whether folder `id` is folder `inside`, or in it at any depth. */
export function within(ctx: Ctx, gname: string, id: number | null, inside: number | null): boolean {
  for (let f = folderById(ctx, gname, id), n = 0; f && n < 500; f = folderById(ctx, gname, f.parent), n++)
    if (f.id === inside) return true;
  return false;
}
/** The actors (not a coordinator agent) in folder `id`, or in a folder in it. */
export const actorsWithin = (ctx: Ctx, g: Gatherer, id: number | null): Actor[] =>
  g.agents.filter((a) => {
    if (isCoordinator(a)) return false;
    const at = folderOf(ctx, g.name, a);
    return at !== null && within(ctx, g.name, at, id);
  });

// ---------------------------------------------------------------- status

export const isCoordinator = (a: Actor | null | undefined): boolean => !!a && a.role === "coordinator";
/** What a session the dashboard started says first (starting, a message waiting, failed); null: none of those. */
const sessionStatus = (a: Actor): string | null => {
  const s = a.session;
  if (!s) return null;
  if (s.status === "starting") return "Starting";
  if (s.status === "running" || (s.queued && s.queued.length)) return "Running";
  return s.status === "failed" ? "Failed" : null;
};
/** Stopped, with something since the user last looked at it (home.seen): finished, not yet seen. */
const unseen = (ctx: Ctx, g: Gatherer, a: Actor): boolean =>
  !!a.last && a.last > (((ctx.home.seen || {})[g.name] || {})[a.channel] || 0);
/** An actor's status word, as the list says it. */
export const statusOf = (ctx: Ctx, g: Gatherer, a: Actor): string =>
  sessionStatus(a) ||
  (a.status === "asking"
    ? "Waiting for you"
    : a.status === "error"
      ? "Error"
      : a.building
        ? "Building"
        : (a.status ? a.status === "running" : a.running)
          ? "Running"
          : a.status === "background"
            ? "Background"
            : unseen(ctx, g, a)
              ? "Finished"
              : a.status === "closed"
                ? "Closed"
                : "Idle");
/** The channel the actor was saved as (home.saved: its own, or the one it was started under); null: not saved. */
export function savedAs(ctx: Ctx, gname: string, a: Actor): string | null {
  const kept = (ctx.home.saved || {})[gname] || {};
  return a.channel in kept
    ? a.channel
    : a.session && a.session.started_as && a.session.started_as in kept
      ? a.session.started_as
      : null;
}
export type Group = "Waiting for you" | "Error" | "Saved" | "Running" | "Background" | "Finished" | "Idle" | "Closed";
const BY_STATUS: Record<string, Group> = {
  "Waiting for you": "Waiting for you",
  Error: "Error",
  Failed: "Error",
  Building: "Running",
  Running: "Running",
  Starting: "Running",
  Background: "Background",
  Finished: "Finished",
  Closed: "Closed",
};
/** The group of the list's rows an actor is under. */
export function groupOf(ctx: Ctx, g: Gatherer, a: Actor): Group {
  const by = BY_STATUS[statusOf(ctx, g, a)] || "Idle";
  return by === "Closed" && savedAs(ctx, g.name, a) ? "Saved" : by;
}

// ---------------------------------------------------------------- groups

/** A week with nothing done: a group so long idle is hidden, unless the user kept it in view. */
export const STALE_SECONDS = 7 * 86400;
const choiceOf = (ctx: Ctx, g: Gatherer): string => (ctx.home.hiding || {})[g.name] || "";
const lastOf = (g: Gatherer): number | null => (g.last ? Math.max(g.last, g.changed || 0) : null);
const stale = (ctx: Ctx, g: Gatherer): boolean =>
  !!lastOf(g) && (ctx.home.now || ctx.now()) - lastOf(g)! > STALE_SECONDS;
/** Hidden in the list (an actor on its own never): the user hid it, or it is long idle and not kept in view. */
export const isHidden = (ctx: Ctx, g: Gatherer): boolean =>
  !g.alone &&
  (choiceOf(ctx, g) === "hidden" ||
    (stale(ctx, g) && choiceOf(ctx, g) !== "shown" && !g.agents.some((a) => savedAs(ctx, g.name, a))));
/** The user's name for a group (home.titles), shown in place of its own; an actor on its own's. */
export const titleOf = (ctx: Ctx, g: Gatherer): string =>
  g.alone ? "On its own" : (ctx.home.titles || {})[g.name] || g.name;
export const gathererNamed = (ctx: Ctx, name: string): Gatherer | null =>
  ctx.home.gatherers.find((x) => x.name === name) || null;
/** The folder of groups a group is kept in: its id, or null for the list's top. */
export function gfOf(ctx: Ctx, name: string): number | null {
  const id = treeOf(ctx, GF).filed[name];
  return folderById(ctx, GF, id) ? id : null;
}
/** An actor on its own's group ("self:<channel>"). */
export const isAloneName = (name: string | null | undefined): boolean => String(name || "").startsWith("self:");
export const aloneActor = (g: Gatherer): Actor | undefined => g.agents.find((x) => !isCoordinator(x));
/** A group of one that holds a coordinator agent above groups: drawn at its node, not as a group. */
export const isCrewHome = (g: Gatherer): boolean => !!g.alone && g.agents.some(isCoordinator);
/** The coordinator agent over a group itself (none: the group has none). */
export const groupCrew = (g: Gatherer): Actor | null => g.agents.find((a) => isCoordinator(a) && !a.over) || null;

const placesOf = (ctx: Ctx): Record<string, Place> => ctx.home.places || {};
/** Where group `name` is drawn: {in, folder} -- a folder of a group drawn (null: its top; that folder gone: its top)
 * -- or null, at the list's top: placed nowhere, in a group hidden or gone, or in a ring of groups each in the next. */
export function placeOf(ctx: Ctx, name: string): Place | null {
  const p = placesOf(ctx)[name];
  if (!p || !p.in || !ctx.home.merged) return null;
  const seen = new Set([name]);
  for (let at: string | undefined = p.in; at; at = (placesOf(ctx)[at] || ({} as Partial<Place>)).in) {
    if (seen.has(at)) return null;
    seen.add(at);
  }
  const outer = gathererNamed(ctx, p.in);
  if (!outer || outer.alone || isHidden(ctx, outer) || isCrewHome(outer)) return null;
  return {
    in: p.in,
    folder: p.folder !== null && p.folder !== undefined && folderById(ctx, p.in, p.folder) ? p.folder : null,
  };
}
/** Whether group `name` is `outer`, or drawn inside it, at any depth. */
export function insideOf(ctx: Ctx, name: string, outer: string): boolean {
  for (let at: string | undefined = name, n = 0; at && n < 64; at = placeOf(ctx, at)?.in, n++)
    if (at === outer) return true;
  return false;
}
/** The group a group is drawn inside; null: none. */
export const nestedIn = (ctx: Ctx, g: Gatherer): Gatherer | null => {
  const p = placeOf(ctx, g.name);
  return p ? gathererNamed(ctx, p.in) : null;
};
/** The groups drawn in folder `id` of group `gname` (null: its top): groups, by their titles, then actors on their own. */
export const placedIn = (ctx: Ctx, gname: string, id: number | null): Gatherer[] =>
  ctx.home.gatherers
    .filter((x) => {
      if (isHidden(ctx, x) || isCrewHome(x)) return false;
      const p = placeOf(ctx, x.name);
      return !!p && p.in === gname && p.folder === id;
    })
    .sort((x, y) => (x.alone ? 1 : 0) - (y.alone ? 1 : 0) || byName(titleOf(ctx, x), titleOf(ctx, y)));

// ---------------------------------------------------------------- tasks

const tasksOf = (ctx: Ctx, gname: string): Tasks => (ctx.home.tasks || {})[gname] || { tasks: [], tasked: {} };
/** The channel the actor is in its task as (its own, or the one it was started under); null: none. */
function taskedAs(ctx: Ctx, gname: string, a: Actor): string | null {
  const t = tasksOf(ctx, gname).tasked;
  return a.channel in t
    ? a.channel
    : a.session && a.session.started_as && a.session.started_as in t
      ? a.session.started_as
      : null;
}
const taskById = (ctx: Ctx, gname: string, id: number | null | undefined): Task | null =>
  tasksOf(ctx, gname).tasks.find((t) => t.id === id) || null;
/** The task an actor is in; null: none (a task of its own). */
export function taskOf(ctx: Ctx, gname: string, a: Actor): number | null {
  const at = taskedAs(ctx, gname, a),
    id = at ? tasksOf(ctx, gname).tasked[at] : null;
  return taskById(ctx, gname, id) ? id : null;
}
function appTaskOf(ctx: Ctx, gname: string, id: string): number | null {
  const t = tasksOf(ctx, gname).tasked[appItem(id)];
  return t !== undefined && taskById(ctx, gname, t) ? t : null;
}
export const actorOf = (g: Gatherer, c: string): Actor | null => g.agents.find((x) => x.channel === c) || null;
/** An open instance of a group's app, by its id; null: none open. */
export const appInfo = (ctx: Ctx, gname: string, id: string): AppItem | null =>
  ctx.apps(gname).find((o) => o.id === id) || null;
/** The task an item (an actor's channel, or an app's "app:<id>") is in; null: none. */
export function itemTaskOf(ctx: Ctx, g: Gatherer, k: string): number | null {
  if (isApp(k)) return appTaskOf(ctx, g.name, k.slice(APP.length));
  const a = actorOf(g, k);
  return a ? taskOf(ctx, g.name, a) : null;
}
/** A task's items: its actors' channels, then its apps' (those open). */
export const taskItems = (ctx: Ctx, g: Gatherer, id: number): string[] => [
  ...g.agents.filter((a) => taskOf(ctx, g.name, a) === id).map((a) => a.channel),
  ...ctx
    .apps(g.name)
    .filter((o) => appTaskOf(ctx, g.name, o.id) === id)
    .map((o) => appItem(o.id)),
];
/** What is dragged, with every item of the tasks it is of: no task is split. */
export const withTasks = (ctx: Ctx, g: Gatherer, cs: string[]): string[] => [
  ...new Set(
    cs.flatMap((c) => {
      const t = itemTaskOf(ctx, g, c);
      return t === null ? [c] : taskItems(ctx, g, t);
    }),
  ),
];
/** The folder an item is in (null: its group's top). */
export function itemFolder(ctx: Ctx, g: Gatherer, c: string): number | null {
  if (isApp(c)) return appFolder(ctx, g.name, c.slice(APP.length));
  const a = actorOf(g, c);
  return a ? folderOf(ctx, g.name, a) : null;
}
/** An actor as named: its name, else its last request's first line, else that it has none. */
export const actorTitle = (a: Actor): string =>
  (a.name && a.name.text) || (a.last_user_message ? firstLine(a.last_user_message, 120) : "No message yet");
/** The app and instance an actor's role names, if it is an app's own agent (all it reads of the actor: its role). */
export function roleOf(raw: string | null | undefined): { app: string; key: string } | null {
  if (!raw || raw[0] !== "{") return null;
  try {
    const r = JSON.parse(raw);
    if (r && typeof r.app === "string" && typeof r.key === "string") return { app: r.app, key: r.key };
    const ks = r ? Object.keys(r) : [];
    return ks.length === 1 && typeof r[ks[0]] === "string" ? { app: ks[0], key: r[ks[0]] } : null;
  } catch {
    return null;
  }
}
