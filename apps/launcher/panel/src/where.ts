// WHERE A NEW TAB STARTS THINGS, worked out from the home (@galaxia/ui/start-rules: the rules the page's own start boxes
// and the list's form share) and what this browser keeps. To start with: the place the reader picked on a new tab here,
// or last started in from one here -- whatever starts elsewhere since (an agent, another browser) -- else the latest
// start the home has (the list's, a tab's, anywhere), else the group of the actor the list has selected, else the latest
// active group. The harness: the one last started on from a new tab here, else the latest start's. The directory: the
// place's latest active actor's. Each changed on the tab's page, from its chip.
//
// What the Launcher keeps is this browser's own: in its own origin's storage (its frame's origin is its own; the page's
// storage is not its to read).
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
import type { LauncherState } from "./store";

const KEPT = "launcher-start";

interface Kept {
  place?: Place;
  harness?: string;
}
/** (one kept before as {value, after}: its value) */
const valueOf = <T>(v: unknown): T | undefined =>
  v && typeof v === "object" && "value" in v ? ((v as { value: T }).value as T) : (v as T | undefined);
function readKept(): Kept {
  try {
    const v = JSON.parse(localStorage.getItem(KEPT) || "{}") as Record<string, unknown> | null;
    return v && typeof v === "object" ? { place: valueOf<Place>(v.place), harness: valueOf<string>(v.harness) } : {};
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
/** A choice kept in this browser: `place` picked on a new tab (or started in from one), `harness` started on. */
export function keep(what: { place?: Place; harness?: string }): void {
  const k = readKept();
  if (what.place) k.place = what.place;
  if (what.harness) k.harness = what.harness;
  writeKept(k);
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
  const kept = placeNow(h, readKept().place, sel) ?? latestStart(h)?.place ?? null; // (this browser's, else the home's)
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
  const kept = readKept().harness,
    last = kept && hs.includes(kept) ? kept : h ? (latestStart(h)?.harness ?? null) : null;
  return last && hs.includes(last) ? last : hs[0] || null;
}
/** The directory: the one typed on this tab's page, else the place's. */
export const cwdOf = (s: LauncherState, p: Place | null): string =>
  s.cwd !== null ? s.cwd : s.home ? placeCwd(s.home, p, under(s)) : "";
