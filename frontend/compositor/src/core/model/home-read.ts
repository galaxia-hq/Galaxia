// What the page has read of the home besides the home itself, kept once for every module that reads it: each group's
// open apps as the apps' host last listed them (its instances, the agents attached to each) and when, and when each
// group's tasks were last read on the server -- a home, the apps' list and a change's answer each carry tasks, read at
// their `now`: those read before the ones the page has not taken (newerTasks).
import type { Instance, Tasks } from "../api/types";

/** What the page knows of a group's apps: its instances, and the agents attached to each. */
export interface Known {
  instances: Instance[];
  attached: Record<string, string[]>;
}
/** Each group's apps, by its name; and when each was last read (Date.now()). */
export const appsKnown = new Map<string, Known>();
export const appsRead = new Map<string, number>();

/** When each group's tasks were last read on the server (its clock). */
const tasksRead = new Map<string, number>();
/** The tasks the page has (`had`) with those just read (`got`, read on the server at `at`) taken in: a group's from
 * `got` unless the page's were read later -- a home read before a change can come after the change's own answer -- and
 * a group none of `got` has, gone (`only`: that group's alone). */
export function newerTasks(
  had: Record<string, Tasks> | undefined,
  got: Record<string, Tasks> | undefined,
  at: number | undefined,
  only: string | null = null,
): Record<string, Tasks> {
  const next = { ...(had || {}) };
  for (const g of only ? [only] : new Set([...Object.keys(next), ...Object.keys(got || {})])) {
    if ((at || 0) < (tasksRead.get(g) || 0)) continue;
    tasksRead.set(g, at || 0);
    if (got && got[g]) next[g] = got[g];
    else delete next[g];
  }
  return next;
}
