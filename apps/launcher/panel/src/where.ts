// WHERE A NEW TAB STARTS THINGS, worked out from the home (@galaxia/ui/start-rules: the rules the page's own start boxes
// and the list's form share) and what the Launcher keeps. To start with: the place last started in -- the latest start
// the home has (an actor started from the list, a tab, anywhere), unless a place was picked on a new tab since, or the
// Launcher started there itself -- else the group of the actor the list has selected, else the latest active group.
// The harness: the one the latest start ran on (or the Launcher's own last start's). The directory: the place's latest
// active actor's. Each changed on the tab's page, from its chip.
//
// What the Launcher keeps is its own (its origin's storage: the page's is not its to read), each choice with the latest
// start the home had as it was made (`after`): a start made since, anywhere, takes its place.
import {
  aloneUnder,
  canAlone,
  groupOfPlace,
  latestStart,
  placeCwd,
  placeNow,
  startable,
  startPlace,
  type Place,
  type StartGroup,
} from "@galaxia/ui/start-rules";
import type { LauncherHome, LauncherState } from "./store";

const KEPT = "launcher-start";

interface Kept {
  place?: { value: Place; after: string | null };
  harness?: { value: string; after: string | null };
}
function readKept(): Kept {
  try {
    const v = JSON.parse(localStorage.getItem(KEPT) || "{}") as unknown;
    return v && typeof v === "object" ? (v as Kept) : {};
  } catch {
    return {};
  }
}
function writeKept(k: Kept): void {
  try {
    localStorage.setItem(KEPT, JSON.stringify(k));
  } catch {
    /* not kept: a private window */
  }
}
/** A choice kept now: `place` picked (or started in), `harness` started on -- with the latest start the home has now,
 * or, a start of the Launcher's own, that start (`after`: its channel). */
export function keep(home: LauncherHome, what: { place?: Place; harness?: string }, after?: string): void {
  const k = readKept(),
    since = after ?? latestStart(home)?.channel ?? null;
  if (what.place) k.place = { value: what.place, after: since };
  if (what.harness) k.harness = { value: what.harness, after: since };
  writeKept(k);
}
/** A choice kept, unless the home has started something since it was made. */
function keptNow<T>(home: LauncherHome, k: { value: T; after: string | null } | undefined): T | null {
  if (!k) return null;
  const latest = latestStart(home);
  return !latest || latest.channel === k.after ? k.value : null;
}

/** The name of the group of the actor the list has selected. */
const selectedGroup = (s: LauncherState): string | null => s.tab.selected?.group || null;

/** The group an actor on its own runs under. */
export const under = (s: LauncherState): StartGroup | null => (s.home ? aloneUnder(s.home, selectedGroup(s)) : null);
/** Whether an actor can start on its own here. */
export const aloneOk = (s: LauncherState): boolean => !!s.home && canAlone(s.home, selectedGroup(s));

/** The place things start in: the one picked on this tab's page, else where things start. */
export function placeOf(s: LauncherState): Place | null {
  const h = s.home;
  if (!h) return null;
  const sel = selectedGroup(s);
  const picked = placeNow(h, s.place, sel);
  if (picked) return picked;
  const kept = keptNow(h, readKept().place) ?? latestStart(h)?.place ?? null;
  return startPlace(h, kept, sel);
}
/** The place's group (on its own: the one it runs under). */
export const groupOf = (s: LauncherState, p: Place | null): StartGroup | null =>
  s.home ? groupOfPlace(s.home, p, under(s)) : null;
/** The harnesses a new actor can run on here. */
export const harnesses = (s: LauncherState): string[] => startable(s.home);
/** The harness: the one picked on this tab's page, else the one last started on, else the first. */
export function harnessOf(s: LauncherState): string | null {
  const hs = harnesses(s);
  if (s.harness && hs.includes(s.harness)) return s.harness;
  const h = s.home;
  const last = h ? (keptNow(h, readKept().harness) ?? latestStart(h)?.harness ?? null) : null;
  return last && hs.includes(last) ? last : hs[0] || null;
}
/** The directory: the one typed on this tab's page, else the place's. */
export const cwdOf = (s: LauncherState, p: Place | null): string =>
  s.cwd !== null ? s.cwd : s.home ? placeCwd(s.home, p, under(s)) : "";
