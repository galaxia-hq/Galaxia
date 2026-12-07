// WHAT STARTS WHERE, worked out from the home alone (pure; Vitest: start-rules.test.ts) -- shared by whatever starts
// things: the Launcher's new-tab page (apps/launcher), the page's start boxes and the list's form for a new actor (the
// Sidebar's, once it is an app). The directory a new actor starts in, the folders a box offers a click away, what a start
// button's value names, which apps open with an agent of their own, the harnesses that can start one here; and the
// PLACES things start in -- a group (a folder of one), or on its own -- where one starts to begin with, and its name.
import { listViews } from "./home/list";
import { tildePath } from "./highlight/command";
import type { Actor, AppManifest, Folder, Group, Home } from "./home/types";

/** An actor as the home lists it (the server's: home/types.ts's), as far as a caller has it. */
export type StartActor = Actor;
/** A group (gatherer) and its actors. */
export type StartGroup = Group<StartActor>;
/** A folder of a group's (folders.py): its id, the folder it is in, its name, when it was closed. */
export type StartFolder = Folder;
/** The home as these rules read it: its groups, their folders, the reader's names for them, the harnesses -- as far as
 * a caller has it (a panel's home.watch of some topics). */
export type StartHome = Home<StartGroup>;
/** An app found (apps.list's), as far as a caller has it. */
export type StartApp = AppManifest;

/** An app's with an agent of its own ([agent] offered): app:<name>:<harness>. */
export const APP_START = "app:";

/** An actor's directory: its own, else (a session started here, before any call names one) its session's. */
export const cwdOf = (a: StartActor): string => a.cwd || a.session?.cwd || "";
/** (32.3d1) Whether an actor runs on the home -- its directory one here -- not on a client of it (its session's
 * `machine`), whose directory is a path there. */
export const onHome = (a: StartActor): boolean => !a.session?.machine;
/** Where a gatherer's new actor starts: the directory of its most recently active actor that has one here ("": none) --
 * a client's actor's is a path there (a pick of that client takes its last part: @galaxia/ui's folderNamedOn). */
export const startCwd = (g: { agents: StartActor[] }): string => {
  const a = g.agents.filter((x) => cwdOf(x) && onHome(x)).sort((x, y) => (y.last || 0) - (x.last || 0))[0];
  return a ? cwdOf(a) : "";
};
/** The directories `g`'s actors work in here, newest first, each once, from the home folder `home`. */
export function foldersOf(g: { agents: StartActor[] }, home: string | undefined): string[] {
  const seen = new Set<string>(),
    out: string[] = [];
  for (const a of [...g.agents].sort((x, y) => (y.last || 0) - (x.last || 0))) {
    const d = onHome(a) ? cwdOf(a) : "";
    if (d && !seen.has(d)) {
      seen.add(d);
      out.push(tildePath(d, home));
    }
  }
  return out;
}
/** The folders a box offers a click away under its folder box (holding `dir` to start with): up to five, none if `dir`
 * is the only one. */
export const folderPicks = (folders: string[], dir: string): string[] =>
  folders.length > 1 || (folders.length === 1 && folders[0] !== dir) ? folders.slice(0, 5) : [];
/** A folder's last part, for its line in the picks (the whole under it). */
export const lastPart = (d: string): string => d.replace(/\/+$/, "").split("/").pop() || d;

/** What a start button's value names: an app with its agent on a harness, or an actor on a harness. */
export type StartKind = { kind: "app"; app: string; harness: string } | { kind: "actor"; harness: string };
export function startKind(value: string): StartKind {
  if (value.startsWith(APP_START)) {
    const [app, ...h] = value.slice(APP_START.length).split(":");
    return { kind: "app", app, harness: h.join(":") };
  }
  return { kind: "actor", harness: value };
}

// THE APPS OFFERED, one order wherever they are listed (a group's "+ ⋯" menu, the new-tab page): each app once, by its
// name -- "…" only on an entry that opens a box to fill in first. A terminal is the Terminal app's. An app that can have
// an agent of its own opens the way the reader chose on the Apps page (app_settings.py's `opens_with_agent`, yes until
// they say not): with a new actor attached to it (opensWithAgent), or on its own -- on its own also when no harness here
// can give an agent its tools (`tooled`).
export const byLabel = (x: StartApp, y: StartApp): number => x.label.localeCompare(y.label);
export const withAgentChosen = (a: StartApp): boolean => !!(a.agent && a.agent.offered && a.opens_with_agent !== false);
export const opensWithAgent = (a: StartApp, tooled: string[]): boolean => withAgentChosen(a) && tooled.length > 0;
/** A long directory by its last two folders (the whole in its chip's title). */
export function shortDir(d: string | null | undefined): string {
  const all = String(d || ""),
    parts = all.replace(/\/+$/, "").split("/");
  return all.length > 40 && parts.length > 3 ? `…/${parts.slice(-2).join("/")}` : all;
}

// THE HARNESSES a new actor can run on here: those the home lists (ag's config.toml, and installed) that the platform
// runs (harness_kit's `runs`), the one a new agent starts on first (`defaultHarness`); those that can give an app's
// agent its tools (`mcp`).
const runsHere = (home: StartHome | null | undefined): string[] =>
  (home?.harnesses || []).filter((h) => !!home?.harness_info?.[h]?.runs);
/** The harness a new agent starts on (step 25): the home's (`start_harness`: Settings -> General's [start] harness, else
 * Claude Code, where each runs), else the home's default harness (`harness_default`), else the first that runs -- of
 * those that run here; null: none does. */
export function defaultHarness(home: StartHome | null | undefined): string | null {
  const hs = runsHere(home);
  return [home?.start_harness, home?.harness_default, ...hs].find((h): h is string => !!h && hs.includes(h)) ?? null;
}
export const startable = (home: StartHome | null | undefined): string[] => {
  const hs = runsHere(home),
    first = defaultHarness(home);
  return first ? [first, ...hs.filter((h) => h !== first)] : hs;
};
export const tooledOf = (home: StartHome | null | undefined, hs: string[]): string[] =>
  hs.filter((h) => !!home?.harness_info?.[h]?.mcp);
/** A harness's name for a person. */
export const harnessLabel = (home: StartHome | null | undefined, h: string | null | undefined): string =>
  home?.harness_info?.[h || ""]?.label || "Unknown harness";
/** The harnesses the platform runs, by their names: "Claude Code, Codex or Antigravity". */
export function runnableNames(home: StartHome | null | undefined, join: string): string {
  const names = Object.keys(home?.harness_info ?? {})
    .filter((h) => !!home?.harness_info?.[h]?.runs)
    .map((h) => harnessLabel(home, h));
  return names.length > 1
    ? `${names.slice(0, -1).join(", ")} ${join} ${names[names.length - 1]}`
    : names[0] || "no harness";
}
/** Why no actor can start here: no harness set up. */
export const noHarness = (home: StartHome | null | undefined): string =>
  `None of ${runnableNames(home, "or")} is set up. Install one, or set its command under [cli.harnesses] in config.toml.`;

// PLACES. A place things start in: a group (and a folder of it), or on its own -- an actor sharing context with no group
// (groups.py's `start_alone`: on the home's one database only), run under a group of the home's.
export type Place = { alone: true } | { alone?: false; g: string; folder: number | null };

/** The groups that are a group (not an actor on its own). */
export const realGroups = (home: StartHome | null | undefined): StartGroup[] =>
  home ? home.gatherers.filter((g) => !g.alone) : [];
/** The group a place is in: its own, or, on its own, the one it runs under (`under`). */
export const groupOfPlace = (home: StartHome, p: Place | null, under: StartGroup | null): StartGroup | null =>
  !p ? null : p.alone ? under : realGroups(home).find((g) => g.name === p.g) || null;
/** The group an actor on its own runs under: that of the actor selected (`selected`, its group's name), else the latest
 * active. */
export function aloneUnder(home: StartHome, selected: string | null): StartGroup | null {
  const real = realGroups(home);
  const shown = selected ? real.find((g) => g.name === selected) : undefined;
  return shown || [...real].sort((x, y) => (y.last || 0) - (x.last || 0))[0] || null;
}
/** Whether an actor can start on its own here: the home's one database, a harness, a group to run under. */
export const canAlone = (home: StartHome, selected: string | null): boolean =>
  !!(home.merged && startable(home).length && aloneUnder(home, selected));
/** Every actor of the home, as one group (the folders any actor works in: on its own's box). */
export const everyActor = (home: StartHome): { agents: StartActor[] } => ({
  agents: home.gatherers.flatMap((g) => g.agents),
});

const treeOf = (home: StartHome, gname: string) => listViews(home).folders[gname] || { folders: [], filed: {} };
export const folderById = (home: StartHome, gname: string, id: number | null | undefined): StartFolder | null =>
  id === null || id === undefined ? null : treeOf(home, gname).folders.find((f) => f.id === id) || null;
/** The folders in folder `id` of group `gname` (null: its top). */
export const kidFolders = (home: StartHome, gname: string, id: number | null): StartFolder[] =>
  treeOf(home, gname).folders.filter((f) => (folderById(home, gname, f.parent) ? f.parent : null) === id);
/** The folder an actor is filed in (its own channel's, or the one it was started under): its id, or null (the top). */
export function folderOfActor(home: StartHome, gname: string, a: StartActor): number | null {
  const filed = treeOf(home, gname).filed;
  const id = a.channel in filed ? filed[a.channel] : a.session?.started_as ? filed[a.session.started_as] : undefined;
  return folderById(home, gname, id) ? (id as number) : null;
}
/** Whether folder `id` is folder `inside`, or in it at any depth. */
function within(home: StartHome, gname: string, id: number | null, inside: number): boolean {
  for (let f = folderById(home, gname, id), n = 0; f && n < 500; f = folderById(home, gname, f.parent), n++)
    if (f.id === inside) return true;
  return false;
}
/** A folder CLOSED (folders.py's `close`), shown so while nothing in it is open again: no actor in it open and used
 * since it was closed (messaged: active; or its process started, since). */
export function folderClosed(home: StartHome, g: StartGroup, f: StartFolder): boolean {
  if (!f.closed) return false;
  const at = Date.parse(f.closed) / 1000;
  return !g.agents.some((a) => {
    if (a.role === "coordinator" || a.status === "closed") return false;
    const in_ = folderOfActor(home, g.name, a);
    return in_ !== null && within(home, g.name, in_, f.id) && ((a.last || 0) > at || (a.session?.since || 0) > at);
  });
}
/** The reader's name for a group (titles.py), shown in place of its own. */
export const groupTitle = (home: StartHome, g: StartGroup): string =>
  g.alone ? "On its own" : listViews(home).titles[g.name] || g.name;
/** A name for a person, by name (case aside), then as written. */
export const byName = (x: string, y: string): number =>
  x.localeCompare(y, undefined, { sensitivity: "base" }) || (x < y ? -1 : x > y ? 1 : 0);

/** A place as it is now: its group still there, its folder still in it and not closed (else the group's top); on its
 * own, while an actor can be started so. null: none. */
export function placeNow(home: StartHome, p: unknown, selected: string | null): Place | null {
  if (!p || typeof p !== "object") return null;
  const q = p as { alone?: boolean; g?: string; folder?: number | null };
  if (q.alone) return canAlone(home, selected) ? { alone: true } : null;
  const g = realGroups(home).find((x) => x.name === q.g);
  if (!g) return null;
  const f = folderById(home, g.name, q.folder);
  return { g: g.name, folder: f && !folderClosed(home, g, f) ? f.id : null };
}
/** The latest start the home has -- of the actors the platform started (a session), the one made last, neither a
 * coordinator agent nor an app's own: where it started (its group, the folder it was filed in; on its own) and on what
 * harness, and its channel. null: none. */
export function latestStart(home: StartHome): { place: Place; harness: string; channel: string } | null {
  let best: { at: number; g: StartGroup; a: StartActor } | null = null;
  for (const g of home.gatherers)
    for (const a of g.agents) {
      const s = a.session;
      const at = s?.created_at ? Date.parse(s.created_at) : NaN;
      if (!s || Number.isNaN(at) || a.role || s.role) continue;
      if (!best || at > best.at) best = { at, g, a };
    }
  if (!best) return null;
  const place: Place = best.g.alone
    ? { alone: true }
    : { g: best.g.name, folder: folderOfActor(home, best.g.name, best.a) };
  return { place, harness: String(best.a.session?.harness || ""), channel: best.a.channel };
}
/** Where things start to begin with: the place `kept` (the reader's pick, or what was started there last), else the
 * group of the actor selected (`selected`, its group's name), else the latest active group. */
export function startPlace(home: StartHome, kept: unknown, selected: string | null): Place | null {
  const was = placeNow(home, kept, selected);
  if (was) return was;
  const gs = realGroups(home),
    shown = selected ? gs.find((g) => g.name === selected) : undefined;
  const g = shown || [...gs].sort((x, y) => (y.last || 0) - (x.last || 0))[0];
  return g ? { g: g.name, folder: null } : null;
}
/** A place's name: its group's (the reader's name for it) and its folder's; on its own. */
export function placeName(home: StartHome, p: Place | null): string {
  if (!p) return "No group yet";
  if (p.alone) return "On its own";
  const g = realGroups(home).find((x) => x.name === p.g);
  const title = g ? groupTitle(home, g) : p.g;
  return title + (p.folder !== null ? ` › ${folderById(home, p.g, p.folder)?.name || ""}` : "");
}
/** The places a menu offers, in order: each group, its open folders under it (each at its depth), by name. */
export function placesOf(home: StartHome): { place: Place; name: string; depth: number; folder: boolean }[] {
  const out: { place: Place; name: string; depth: number; folder: boolean }[] = [];
  const folders = (g: StartGroup, id: number | null, depth: number) => {
    for (const f of kidFolders(home, g.name, id)
      .filter((x) => !folderClosed(home, g, x))
      .sort((x, y) => byName(x.name, y.name))) {
      out.push({ place: { g: g.name, folder: f.id }, name: f.name, depth, folder: true });
      folders(g, f.id, depth + 1);
    }
  };
  for (const g of realGroups(home)) {
    out.push({ place: { g: g.name, folder: null }, name: groupTitle(home, g), depth: 0, folder: false });
    folders(g, null, 1);
  }
  return out;
}
/** The directory a new actor at place `p` starts in: its group's latest active actor's (on its own: any actor's), else
 * the platform's own; from the home folder. */
export function placeCwd(home: StartHome, p: Place | null, under: StartGroup | null): string {
  const g = p && (p.alone ? everyActor(home) : groupOfPlace(home, p, under));
  return tildePath((g && startCwd(g)) || home.cwd || "", home.home_dir);
}
