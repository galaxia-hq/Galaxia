// AN ITEM'S STATUS, as the list says it: an actor's (statusOf), worked out by the server from what was recorded of it
// (data.py's status_of), what the platform started (session.ts) and what the reader has seen of it; an app's from the
// notifications its app sent and the reader has not seen (appStatusOf). Each said as [its class, its word]; an actor's
// then put in a GROUP of the list's rows (groupOf), as the counts, a task's lead and the Monitor's columns rank them.
import { appItem, key } from "./keys";
import { closable, sessionStatus } from "./session";
import type { Actor, Ctx, Group, Status } from "./types";

/** When the reader last looked at an item (its key: `${group}\0${id}`): the caller's looks (ctx.seenAt), else the home's
 * `seen`; 0, never. */
export function seenOf(ctx: Ctx, k: string): number {
  if (ctx.seenAt) return ctx.seenAt[k] || 0;
  const at = k.indexOf("\u0000");
  return ((ctx.home.seen || {})[k.slice(0, at)] || {})[k.slice(at + 1)] || 0;
}
/** A subagent the reader never touched (step 26: messaged, answered, renamed, saved, moved -- not its Chat opened): its
 * replies are its starter's to read, so it is never finished -- once its turn is over, idle or closed as it is. */
export const startersToRead = (a: Pick<Actor, "subagent" | "touched">): boolean => !!a.subagent && !a.touched;

/** An actor that has stopped with activity since the reader last looked at it: finished, not yet seen -- by its key
 * (its own, else of group `gname`'s). Never a subagent the reader did not touch (`startersToRead`). */
export function unseen(ctx: Ctx, a: Actor, gname?: string): boolean {
  const k = a.key ?? (gname === undefined ? null : key(gname, a.channel));
  return !!k && !!a.last && !startersToRead(a) && a.last > seenOf(ctx, k);
}

/** What the platform started says first (starting, a message waiting, failed); then a turn a pane saw its harness
 * open before ag stored it; then what data.py decided: waiting for the reader, an error, a build, running, something
 * in the background, finished (not yet seen), closed, idle. `gname`: its group's name, for an actor its home gave no
 * key. */
export const statusOf = (ctx: Ctx, a: Actor, gname?: string): Status =>
  sessionStatus(a.session) ||
  (ctx.opened?.(a)
    ? ["running", "Running"]
    : a.status === "asking"
      ? ["asking", "Waiting for you"]
      : a.status === "error"
        ? ["error", "Error"]
        : a.building
          ? ["building", "Building"]
          : (a.status ? a.status === "running" : a.running)
            ? ["running", "Running"]
            : a.status === "background"
              ? ["background", "Background"]
              : unseen(ctx, a, gname)
                ? ["finished", "Finished"]
                : a.status === "closed"
                  ? ["closed", "Closed"]
                  : ["idle", "Idle"]);

/** A session made here that never started -- no process of it now, none starting, nothing of it in its group (no
 * events, no calls): its × discards it (sessions.py's `discard`). */
export const discardable = (ctx: Ctx, a: Actor): boolean =>
  !ctx.snapshot &&
  !!a.session &&
  !a.events &&
  !a.reads &&
  !closable(a, !!ctx.snapshot) &&
  a.chattable !== false &&
  !["starting", "running", "idle", "terminal"].includes(a.session.status || "") &&
  !(a.session.queued || []).length &&
  !ctx.opened?.(a);

/** What an actor's × does: its process closed, it discarded (one that never started), or nothing. */
export const closeHow = (ctx: Ctx, a: Actor): "close" | "discard" | null =>
  closable(a, !!ctx.snapshot) ? "close" : discardable(ctx, a) ? "discard" : null;

/** A coordinator agent, as the list draws one: at the top of the node it is over, apart from the actors. Not a LEAD
 * (step 26: an actor made the coordinator agent of its subagents' folder while it ran, the home's `lead`), which stays
 * where it is filed, an actor among the others -- its folder's line showing it as the folder's coordinator agent
 * (`coordinates`). */
export const isCoordinator = (a: Actor | null | undefined): boolean => !!a && a.role === "coordinator" && !a.lead;
/** Whether it is a coordinator agent over a node of the list, a lead too: what a node's coordinator agent is looked for
 * by (groups.ts's `crewAt`). */
export const coordinates = (a: Actor | null | undefined): boolean => !!a && a.role === "coordinator";
/** A coordinator agent closed (saved too): listed where a closed actor is (tree.ts's `inBox`), no longer at its node's
 * top -- its node still has it: one started there opens it again, never a second. */
export const crewShut = (ctx: Ctx, g: Group, a: Actor | null | undefined): boolean =>
  !!a && isCoordinator(a) && !isOpen(groupOf(ctx, g, a));

/** The channel the actor was saved as (saved.py's `home.saved`: its own, or the one it was started under); null: not
 * saved. */
export function savedAs(ctx: Ctx, gname: string, a: Actor): string | null {
  const kept = (ctx.home.saved || {})[gname] || {};
  return a.channel in kept
    ? a.channel
    : a.session && a.session.started_as && a.session.started_as in kept
      ? a.session.started_as
      : null;
}

/** The groups of the list's rows an actor is listed under, in order: those waiting on the reader, stopped on an error,
 * saved for later (closed, saved: one saved but still open is listed by its status), running, their turn over but
 * something they started still running, finished (not yet looked at), idle, closed. */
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
export type RowGroup = (typeof GROUPS)[number];
const BY_STATUS: Record<string, RowGroup> = {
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
export function groupOf(ctx: Ctx, g: Group, a: Actor): RowGroup {
  const by = BY_STATUS[statusOf(ctx, a, g.name)[1]] || "Idle";
  return by === "Closed" && savedAs(ctx, g.name, a) ? "Saved" : by;
}
/** Neither saved nor closed: open. */
export const isOpen = (group: RowGroup): boolean => group !== "Saved" && group !== "Closed";
/** Each group's mark, as the list marks its actors. */
export const GROUP_CLS: Partial<Record<RowGroup, string>> = {
  "Waiting for you": "asking",
  Error: "error",
  Running: "running",
  Background: "background",
  Finished: "finished",
  Idle: "idle",
  Closed: "closed",
};
/** How pressing each group is, where an item of it leads (a task's lead, its row's state): the one waiting on the reader
 * first; closed and saved, never (9). */
export const LEAD_RANK: Readonly<Record<string, number>> = {
  "Waiting for you": 0,
  Error: 1,
  Notification: 2,
  Running: 3,
  Background: 4,
  Finished: 5,
  Idle: 6,
};
export const rankOf = (ctx: Ctx, g: Group, a: Actor): number => LEAD_RANK[groupOf(ctx, g, a)] ?? 9;

/** An app with a notification since the reader last looked: NOTIFIED, as an actor done since is finished. */
export const NOTIFIED: Status = ["notified", "Notification"];
const gathererNamed = <G extends Group>(ctx: Ctx<G>, name: string): G | null =>
  ctx.home.gatherers.find((x) => x.name === name) || null;
/** An app's key, as what the reader saw of it is kept. */
export const appKey = (gname: string, id: string): string => key(gname, appItem(id));
/** An app instance's notifications open, newest first: none, []. */
export function appNotices(ctx: Ctx, gname: string, id: string): unknown[] {
  const got = (gathererNamed(ctx, gname)?.apps || {})[id];
  return got ? [...(got.notices || [])].reverse() : [];
}
/** An app instance's status: notified, or none (null). */
export function appStatusOf(ctx: Ctx, gname: string, id: string): Status | null {
  const got = (gathererNamed(ctx, gname)?.apps || {})[id];
  return got && got.last && got.last > seenOf(ctx, appKey(gname, id)) ? NOTIFIED : null;
}

/** The app and instance an actor's role names, if it is an app's own agent (its role, the JSON {app, key}). */
export { roleOf } from "../asked";
