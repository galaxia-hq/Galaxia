// What the page has read of the home besides the home itself, kept once for every module that reads it: each group's
// open apps as the apps' host last listed them, or the home had them (its instances, the agents attached to each), and
// when; and when the list's tree (`nodes`, `items`: its folders, groups, tasks) the page has was read on the server -- a
// home, the apps' list and a change's answer each carry it, read at their `now`: one read before the page's not taken
// (newerTree).
import type { Instance } from "./types";

/** What the page knows of a group's apps: its instances, and the agents attached to each. */
export interface Known {
  instances: Instance[];
  attached: Record<string, string[]>;
}
/** Each group's apps, by its name; and when each was last read (Date.now()). */
export const appsKnown = new Map<string, Known>();
export const appsRead = new Map<string, number>();
/** When each group's apps known were read on the server (a read's `now`, or the home's they were taken from). */
const appsAt = new Map<string, number>();
/** Group `gname`'s apps, read on the server at `at` (a read of them, or a home), taken -- unless those known were read
 * later: a home read before an act's read of them does not undo it -> whether they changed. */
export function tookApps(gname: string, known: Known, at: number): boolean {
  if (at < (appsAt.get(gname) || 0)) return false;
  appsAt.set(gname, at);
  const is = JSON.stringify(known);
  if (JSON.stringify(appsKnown.get(gname) || null) === is) return false;
  appsKnown.set(gname, JSON.parse(is) as Known);
  return true;
}

/** When the list's tree the page has was read on the server (its clock). */
let treeRead = 0;
/** Whether a tree just read (`got`, read on the server at its `now`) is to be taken: not if the page's was read later --
 * a home read before a change can come after the change's own answer. Taken, it is the page's from now on. */
export function newerTree(got: { nodes?: unknown; now?: number }): boolean {
  if (!Array.isArray(got.nodes) || (got.now || 0) < treeRead) return false;
  treeRead = got.now || 0;
  return true;
}
