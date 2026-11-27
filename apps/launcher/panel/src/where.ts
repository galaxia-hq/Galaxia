// WHERE A NEW TAB STARTS THINGS, worked out from the home (@galaxia/ui/start-rules: the rules the page's own start boxes
// and the list's form share) and this browser's start pick. To start with: the place the reader picked or last started
// in from this browser -- on a new tab, or from the list's or the rail's start -- whatever starts elsewhere since (an
// agent, another browser); else (none kept, or that place gone) the latest start the home has (anywhere), else the
// group of the actor the list has selected, else the latest active group. The harness: the one last started on from
// this browser, else the latest start's. The directory: the place's latest active actor's. Each changed on the tab's
// page, from its chip.
//
// The pick is the page's, kept in its storage for every start box of it, the Launcher's among them: given in
// layout.new_tab's `start`, set with layout.set_start (the Launcher's frame has its own origin's storage, no other box's).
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
import { galaxia } from "./galaxia";
import { useLauncher, type LauncherState, type NewTab } from "./store";

/** A choice kept as this browser's start pick (the page's: layout.set_start): `place` picked on a new tab or started in
 * from one, `harness` started on. Kept in the tab's word of it at once, as the page's next item will say. */
export function keep(what: { place?: Place; harness?: string }): void {
  const s = useLauncher.getState(),
    start = {
      ...s.tab.start,
      ...(what.place ? { place: what.place } : {}),
      ...(what.harness ? { harness: what.harness } : {}),
    };
  useLauncher.setState({ tab: { ...s.tab, start } });
  void galaxia()
    .system.layout.setStart(what as { place?: Record<string, unknown>; harness?: string })
    .catch(() => {});
}

/** What an earlier Launcher kept in its own origin's storage ("launcher-start": {place, harness}, each maybe as
 * {value, after}): moved, once, into the page's pick where the page keeps none -- then dropped. */
const OLD = "launcher-start";
export function movedOnce(given: NewTab["start"] | undefined): void {
  let old: Record<string, unknown> | null;
  try {
    old = JSON.parse(localStorage.getItem(OLD) || "null") as Record<string, unknown> | null;
    localStorage.removeItem(OLD);
  } catch {
    return; // (no storage here)
  }
  if (!old || typeof old !== "object") return;
  const valueOf = (v: unknown): unknown =>
    v && typeof v === "object" && "value" in v ? (v as { value: unknown }).value : v;
  const place = valueOf(old.place) as Place | undefined,
    harness = valueOf(old.harness);
  const what = {
    ...(!given?.place && place && typeof place === "object" ? { place } : {}),
    ...(!given?.harness && typeof harness === "string" && harness ? { harness } : {}),
  };
  if (what.place || what.harness) keep(what);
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
  const kept = placeNow(h, s.tab.start.place, sel) ?? latestStart(h)?.place ?? null; // (this browser's, else the home's)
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
  const kept = s.tab.start.harness,
    last = kept && hs.includes(kept) ? kept : h ? (latestStart(h)?.harness ?? null) : null;
  return last && hs.includes(last) ? last : hs[0] || null;
}
/** The directory: the one typed on this tab's page, else the place's. */
export const cwdOf = (s: LauncherState, p: Place | null): string =>
  s.cwd !== null ? s.cwd : s.home ? placeCwd(s.home, p, under(s)) : "";
