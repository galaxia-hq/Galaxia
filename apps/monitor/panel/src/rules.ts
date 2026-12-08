// The list's rules, as far as the Monitor reads them -- each the same as the page's list has it (its
// features/list/status.ts, groups.ts and tree.ts; core/model/session.ts), so a card is put where the list puts its row:
// an actor's status and the group of the list it is in; whether it is saved, its group hidden, its group's name; the
// folder it is filed in. Read from the home the Monitor follows (MonCtx), not the page's.
import { guestsOf } from "@galaxia/ui/home/folder-groups";
import { listViews } from "@galaxia/ui/home/list";
import { userTurnLast } from "@galaxia/ui/home/status";
import type { Actor, Folder, Gatherer, Home, Session, Status, Tree } from "./types";

/** What the rules read: the home, when the reader last looked at each actor (by its key), the time now (seconds). */
export interface MonCtx {
  readonly home: Home;
  readonly seenAt: Readonly<Record<string, number>>;
  now(): number;
}

/** The key the page keys an actor by: its group and its channel. */
export const key = (group: string, id: string): string => `${group}\u0000${id}`;

/** When the reader last looked at each actor, by its key: the home's `seen` -- before any platform kept a look
 * (null), every actor taken as seen, as of its latest activity. */
export function seenOf(home: Home): Record<string, number> {
  const at: Record<string, number> = {};
  for (const [g, chs] of Object.entries(home.seen || {}))
    for (const [c, last] of Object.entries(chs)) at[key(g, c)] = last;
  if (home.seen === null)
    for (const g of home.gatherers)
      for (const a of g.agents) if (a.last && !at[key(g.name, a.channel)]) at[key(g.name, a.channel)] = a.last;
  return at;
}

/** A session started from the platform says first what its agent is doing: starting, a message waiting, failed; null:
 * none of those (or no session), what data.py decided then. */
export const sessionStatus = (s: Session | null | undefined): Status | null =>
  !s
    ? null
    : s.status === "starting"
      ? ["building", "Starting"]
      : s.status === "running" || (s.queued && s.queued.length)
        ? ["running", "Running"]
        : s.status === "failed"
          ? ["failed", "Failed"]
          : null;

/** An actor that has stopped with activity of the reader's since the reader last looked at it: finished, not yet seen
 * -- never for a turn the reader did not open (the page's `userTurnLast`). */
export const unseen = (ctx: MonCtx, a: Actor): boolean => {
  const at = userTurnLast(a);
  return !!a.key && !!at && at > (ctx.seenAt[a.key] || 0);
};

/** What the platform started says first (starting, a message waiting, failed); then what data.py decided: waiting for
 * the reader, an error, a build, running, something in the background, finished (not yet seen), closed, idle. */
export const statusOf = (ctx: MonCtx, a: Actor): Status =>
  sessionStatus(a.session) ||
  (a.status === "asking"
    ? ["asking", "Waiting for you"]
    : a.status === "error"
      ? ["error", "Error"]
      : a.building
        ? ["building", "Building"]
        : (a.status ? a.status === "running" : a.running)
          ? ["running", "Running"]
          : a.status === "background"
            ? ["background", "Background"]
            : unseen(ctx, a)
              ? ["finished", "Finished"]
              : a.status === "closed"
                ? ["closed", "Closed"]
                : ["idle", "Idle"]);

export const isCoordinator = (a: Actor | null | undefined): boolean => !!a && a.role === "coordinator";

/** The channel the actor was saved as (its own, or the one it was started under); null: not saved. */
export function savedAs(ctx: MonCtx, gname: string, a: Actor): string | null {
  const kept = (ctx.home.saved || {})[gname] || {};
  return a.channel in kept
    ? a.channel
    : a.session && a.session.started_as && a.session.started_as in kept
      ? a.session.started_as
      : null;
}

/** The groups of the list an actor is listed under, in the list's order. */
export const GROUPS = [
  "Waiting for you",
  "Error",
  "Saved",
  "Running",
  "Background",
  "Finished",
  "Idle",
  "Closed",
] as const;
export type Group = (typeof GROUPS)[number];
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
/** The group of the list an actor is listed under: by its status -- closed and saved, Saved. */
export function groupOf(ctx: MonCtx, g: Gatherer, a: Actor): Group {
  const by = BY_STATUS[statusOf(ctx, a)[1]] || "Idle";
  return by === "Closed" && savedAs(ctx, g.name, a) ? "Saved" : by;
}
/** Each group's mark, as the list marks its actors. */
export const GROUP_CLS: Partial<Record<Group, string>> = {
  "Waiting for you": "asking",
  Error: "error",
  Running: "running",
  Background: "background",
  Finished: "finished",
  Idle: "idle",
  Closed: "closed",
};

// HIDDEN groups (hiding.py, the home's `hiding`): those the reader hid, and those with nothing for a week unless the
// reader kept them in view -- nothing: no actor's work (`last`), and no change made to what it holds (`changed`).
const STALE_SECONDS = 7 * 86400;
const lastOf = (g: Gatherer): number | null => (g.last ? Math.max(g.last, g.changed || 0) : null);
const stale = (ctx: MonCtx, g: Gatherer): boolean =>
  !!lastOf(g) && (ctx.home.now || ctx.now()) - lastOf(g)! > STALE_SECONDS;
/** Whether the list hides the group: never an actor on its own. */
export const isHidden = (ctx: MonCtx, g: Gatherer): boolean => {
  const choice = listViews(ctx.home).hiding[g.name] || "";
  return (
    !g.alone &&
    (choice === "hidden" || (stale(ctx, g) && choice !== "shown" && !g.agents.some((a) => savedAs(ctx, g.name, a))))
  );
};
/** The reader's name for a group (titles.py, the home's `titles`), shown in place of its own; an actor on its own's. */
export const titleOf = (ctx: MonCtx, g: Gatherer): string =>
  g.alone ? "On its own" : listViews(ctx.home).titles[g.name] || g.name;

// FOLDERS (folders.py's): a group's tree, and where its actors are filed.
export const byName = (x: string, y: string): number =>
  x.localeCompare(y, undefined, { sensitivity: "base" }) || (x < y ? -1 : x > y ? 1 : 0);
const treeOf = (ctx: MonCtx, gname: string): Tree => listViews(ctx.home).folders[gname] || { folders: [], filed: {} };
const folderById = (ctx: MonCtx, gname: string, id: number | null | undefined): Folder | null =>
  id === null || id === undefined ? null : treeOf(ctx, gname).folders.find((f) => f.id === id) || null;
/** The folder the actor is filed in (by its own channel, or the one it was started under); null: its group's top. */
export function folderOf(ctx: MonCtx, gname: string, a: Actor): number | null {
  const filed = treeOf(ctx, gname).filed;
  const at =
    a.channel in filed
      ? a.channel
      : a.session && a.session.started_as && a.session.started_as in filed
        ? a.session.started_as
        : null;
  const id = at ? filed[at] : null;
  return folderById(ctx, gname, id) ? id : null;
}
/** Where the actor is filed, as the list draws it: a folder of its own group's -- or (step 35) filed under another
 * group's node, a guest there, that group's folder (null: its top). */
export function filedAt(ctx: MonCtx, g: Gatherer, a: Actor): { group: string; id: number | null } {
  const id = folderOf(ctx, g.name, a);
  if (id !== null) return { group: g.name, id };
  for (const [host, guests] of guestsOf(ctx.home as Parameters<typeof guestsOf>[0]).of)
    for (const x of guests)
      if (x.own === g.name && x.item === a.channel)
        return { group: host, id: folderById(ctx, host, x.folder) ? x.folder : null };
  return { group: g.name, id: null };
}
/** A folder's path from its group's top: its names, `sep` apart. */
export function folderPath(ctx: MonCtx, gname: string, id: number | null, sep = " / "): string {
  const names: string[] = [],
    seen = new Set<number>();
  for (let f = folderById(ctx, gname, id); f && !seen.has(f.id); f = folderById(ctx, gname, f.parent)) {
    seen.add(f.id);
    names.unshift(f.name);
  }
  return names.join(sep);
}

/** A harness's name for a person (the home's harness_info). */
export const harnessName = (home: Home, h: string | null | undefined): string =>
  (home.harness_info || {})[h ?? ""]?.label || "Unknown harness";
