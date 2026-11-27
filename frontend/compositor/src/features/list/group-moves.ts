// ------------------------------------------------------------------ moves between groups
// In the home's one database (state.home.merged: `ag home merge`'s), what is dragged in the list may be dropped into
// another group -- actors, each with its task (which moves whole), or a folder with all in it -- and is moved there at
// once, by the default rule (the Notes design "Groups: design", section 2): the server moves them (/api/groups,
// groups.py), and a pane showing one of them follows it. Asked first only in Manage groups (Groups, features/groups/:
// its question says who moves, from which group to which, who rebuilds its context), whose changes the page follows
// so too (`follow`). An app of a task or a folder that moves goes with it, its actors keeping it -- one with many
// instances (Browser, DocWriter, Editor). An app's own agent (one it started: features/apps/app-actors.js's appRole)
// and its window go together, as a task does (drag-rules.ts's withOwn): so a group's only one of its app (Notes, Slack,
// Paper news) goes too when its own agent does -- into a group with one of its own, it closes, and its agent works
// with that one -- and otherwise stays with its group, a drag that would take it staying in its group.
import { post } from "../../core/api/client";
import { appItem } from "../../core/model/keys";
import * as prefs from "../../core/prefs";
import { appInfo, readApps } from "./apps";
import { withOwn } from "./drag-rules";
import { RULES } from "./drag";
import { folderById, showFolder } from "./folders";
import { ALONE_NEW } from "./Head";
import type { AloneNewInfo } from "./host";
import { L, S, inPane, snap } from "./link";
import { collapsed, COLLAPSED_KEY, renderAgents, titleOf } from "./list";
import { select } from "./modes";
import { actorTitle } from "./tasks";
import type { Drag } from "./drag-rules";
import type { Gatherer } from "./types";

const named = (gname: string): Gatherer | null => S().home!.gatherers.find((x) => x.name === gname) || null;
const isAppItem = (c: string) => c.startsWith("app:");
/** What came of a change: the group it went to, the actors and apps that moved, the apps closed for the other group's
 * own, and what to say of it. */
interface Moved {
  to: string;
  actors: string[];
  apps: string[];
  joined?: Record<string, string>;
  said: string;
}
type Movement = { actors?: string[]; apps?: string[]; joined?: Record<string, string> };

// What is dragged (`d`, drag.ts's listDrag), dropped into folder `id` of group `g` (null: its top): moved -- into that
// folder's group, as the default rule has it (an actor on its own: it joins) -- at once
export async function askMove(d: Drag, g: Gatherer, id: number | null): Promise<void> {
  const from = named(d.g);
  if (!from) return;
  const body = {
    gatherer: d.g,
    to: g.name,
    ...(d.folder !== null ? { folder: d.folder } : { channels: withOwn(RULES, from, d.cs || []) }),
  };
  await mvNow(
    async () => {
      const m = (await post<{ moved?: Movement }>("/api/groups", { ...body, do: "move", into: id })).moved || {};
      return {
        to: g.name,
        actors: m.actors || [],
        apps: m.apps || [],
        joined: m.joined || {},
        said: `Moved to the ${titleOf(g)} group`,
      };
    },
    "Not moved",
    d.g,
  );
}
// A folder dropped outside every group (`d`, drag.ts's listDrag): made a group of its own at the list's top
// (groups.py's `split`), named after it, at once
export function askSplit(d: Drag): void {
  const from = named(d.g),
    f = from && folderById(d.g, d.folder);
  if (!from || !f) return;
  void mvNow(
    async () => {
      type Made = { group: string; actors: string[]; apps?: string[] };
      const made = (await post<{ split: Made }>("/api/groups", { gatherer: from.name, do: "split", folder: f.id }))
        .split;
      return { to: made.group, actors: made.actors, apps: made.apps || [], said: `${f.name} is a group of its own` };
    },
    "Not made",
    from.name,
  );
}
// ---- a group dropped into another (groups.py's `merge`): made a folder of it, named after it, everything in it
// The group `name` dropped into folder `id` of group `g` (null: its top): merged at once, as the default rule has it --
// a folder of `g` takes `g`'s group (kept a group of its own there: Manage groups, `ag groups merge --keep`). The group
// it went into shown open, and the folder it became.
export async function askMerge(name: string, g: Gatherer, id: number | null): Promise<void> {
  const from = named(name);
  if (!from) return;
  await mvNow(
    async () => {
      type Merged = { folder: number; actors: string[]; apps?: string[]; joined?: Record<string, string> };
      const got = await post<{ merged: Merged }>("/api/groups", { gatherer: name, to: g.name, into: id, do: "merge" });
      const m = got.merged;
      if (collapsed.delete(g.name)) prefs.keep(COLLAPSED_KEY, [...collapsed]);
      showFolder(g.name, id, true);
      showFolder(g.name, m.folder, true);
      return {
        to: g.name,
        actors: m.actors,
        apps: m.apps || [],
        joined: m.joined || {},
        said: `${titleOf(from)} is a folder of ${titleOf(g)} now`,
      };
    },
    "Not merged",
    name,
  );
}
// A change made at once, with no dialog -- a drop in the list, by the default rule: `act()` (-> what came of it), then
// the home read again and the panes following what moved; refused, said so
async function mvNow(act: () => Promise<Moved>, failed: string, from: string): Promise<void> {
  let got: Moved;
  try {
    got = await act();
  } catch (err) {
    L.data.setLive(`${failed}: ${(err as Error).message}`);
    return;
  }
  await L.data.loadHome();
  await followMoved(from, got.to, got.actors, got.apps || [], got.joined || {});
  renderAgents();
  L.data.setLive(got.said);
}
/** What a change of groups made elsewhere took -- Manage groups' (Groups, features/groups/: in a frame, the system
 * tier's layout.follow) -- followed as the list's own are: the group `to` open in the list with its folders `open`
 * (each with those it is in), the home read again, the panes and panels showing what moved from `group` shown in `to`
 * (and an app closed for `to`'s own, as that one), the list drawn again. */
export async function follow(f: {
  group?: string;
  to?: string;
  actors?: string[];
  apps?: string[];
  joined?: Record<string, string>;
  open?: number[];
}): Promise<void> {
  if (f.to && f.open && f.open.length) for (const id of f.open) openWhere(f.to, id);
  await L.data.loadHome();
  const moved = (f.actors || []).length + (f.apps || []).length + Object.keys(f.joined || {}).length;
  if (f.group && f.to && moved) await followMoved(f.group, f.to, f.actors || [], f.apps || [], f.joined || {});
  renderAgents();
}
// After a move: a pane showing an actor that moved shows it in its new group, and an app's that moved (`apps`, their
// ids) is opened again there -- its panel was opened for its old group -- and one closed for the new group's own one
// (`joined`, {its id: that one's}) shows that one
async function followMoved(
  from: string,
  to: string,
  moved: string[],
  apps: string[] = [],
  joined: Record<string, string> = {},
) {
  const gone = new Set(moved),
    P = L.panes;
  for (const p of P.actorPanes())
    if (p.g === from && p.c !== null && gone.has(p.c)) {
      P.retarget(p, to, p.c);
      void P.paneGiven(p); // drawn for it there (its calls and view loaded again)
    }
  P.savePanes();
  L.panel.connect();
  if (apps.length || Object.keys(joined).length) {
    await Promise.all([readApps(from, true), readApps(to, true)]);
    for (const p of L.page.panes.apps.filter((q) => apps.includes(q.instance.id) && q.instance.gatherer === from))
      P.swapAppPane(p, { ...p.instance, gatherer: to });
    for (const p of L.page.panes.apps.filter((q) => q.instance.id in joined && q.instance.gatherer === from)) {
      const there = appInfo(to, joined[p.instance.id]);
      if (there && L.page.panes.apps.some((q) => q.instance.id === there.id))
        P.closeAppPane(p); // shown already
      else if (there) P.swapAppPane(p, there.inst);
    }
  }
  const sel = S().selected;
  if (sel && sel[0] === from && gone.has(sel[1])) await select(to, sel[1]);
}

// ---- an actor on its own from its start (groups.py's `start_alone`): the list head's "+" beside its folder button. Its
// box (features/layout/StartBoxes.tsx's railNewBox, `alone`) asks the directory it works in -- the latest active actor's to
// start with -- and the harness, any that runs here. It runs under a group of the home's (ag runs every session in
// one): the shown actor's, else the latest active -- and shares with no one. Only on the home's one database, as every
// group of one: none with a database per gatherer, as no drop outside every group.
// its pop-up's key (Head.tsx's ALONE_NEW), and what `state.starting` names while it starts: no group's (a name holds no
// ":", a group of one's ends in an id)
export { ALONE_NEW };
export const everyActor = (): { agents: Gatherer["agents"] } => ({
  agents: S().home!.gatherers.flatMap((g) => g.agents),
});
export function aloneUnder(): Gatherer | null {
  const state = S(),
    real = state.home!.gatherers.filter((g) => !g.alone);
  const shown = state.selected && real.find((g) => g.name === state.selected![0]);
  return shown || [...real].sort((x, y) => (y.last || 0) - (x.last || 0))[0] || null;
}
export function aloneNewInfo(): AloneNewInfo | null {
  const state = S();
  if (snap() || inPane() || !state.home!.merged) return null;
  const hs = L.panes.startable(),
    g = aloneUnder();
  return {
    why: !g ? "Make a group first" : !hs.length ? L.panes.noHarness() : "",
    busy: !!state.starting && state.starting.gatherer === ALONE_NEW,
    off: !!state.starting,
    open: L.panes.rowPop.key === ALONE_NEW,
  };
}
export function aloneNewPress(button: HTMLElement): void {
  const P = L.panes;
  if (P.rowPop.key === ALONE_NEW) return P.closePop();
  const hs = P.startable();
  P.openPop(ALONE_NEW, button, P.railNewBox(aloneUnder(), hs, hs[0], P.startCwd(everyActor()), "", true));
}

// ---- an actor on its own: a group of one (groups.py's `alone`, `self:<channel>`), listed as its row alone (no head:
// its title says what it is); it has no coordinator agent. Dragged into a group, it is asked first, as any move between
// groups (askMove).
// One actor (`d`, drag.ts's listDrag) dropped outside every group: on its own at once, with its task's apps and its
// own window if it is an app's agent (withOwn)
export function askAlone(d: Pick<Drag, "g" | "cs">): void {
  const from = named(d.g),
    items = from ? withOwn(RULES, from, d.cs || []) : [];
  const c = items.find((k) => !isAppItem(k)),
    a = c && from ? from.agents.find((x) => x.channel === c) : null;
  if (!from || !a) return;
  const name = actorTitle(a);
  void mvNow(
    async () => {
      type Alone = { group: string; actors: string[]; apps?: string[] };
      const got = await post<{ alone: Alone }>("/api/groups", { gatherer: d.g, do: "alone", channel: c });
      return {
        to: got.alone.group,
        actors: got.alone.actors,
        apps: got.alone.apps || [],
        said: `${name} is on its own`,
      };
    },
    "Not taken out",
    d.g,
  );
}

// ---- groups inside another group's folder (groups.py's `place`, `own`, `above`; home.places: {group: {in, folder}}),
// the Notes design "Groups: folders, defaults and Manage groups": a folder takes its parent's group or has its own, an
// actor has its folder's group or is on its own. The list says nothing of groups: a group of its own inside another's
// folder is drawn there (model.ts's placed rows), its row set in as a folder's line is; an actor on its own there, as
// any actor. Who shares with whom is set in Manage groups alone (Groups, features/groups/): its own group, back in the
// group around it, on its own where it is. A drag follows the default rule -- what is dropped into a folder takes its
// group (askMerge, askMove) -- and one within the group it is in just moves (placeGroup), as a folder does.
// the group `gname` open, and its folder `id` with the folders it is in
function openWhere(gname: string, id: number | null) {
  if (collapsed.delete(gname)) prefs.keep(COLLAPSED_KEY, [...collapsed]);
  for (let f = id; f !== null && f !== undefined; f = (folderById(gname, f) || { parent: null }).parent ?? null)
    showFolder(gname, f, true);
}
// The group `name` put in folder `id` of group `to` ("": at the list's top), keeping its own group: nothing anyone
// shares changes, so no question -- moved within the group it is in, or an actor on its own taken back to the top
export async function placeGroup(name: string, to: string, id: number | null): Promise<void> {
  try {
    await post("/api/groups", { gatherer: name, to, into: id, do: "place" });
  } catch (err) {
    L.data.setLive(`Not moved: ${(err as Error).message}`);
    return;
  }
  if (to) openWhere(to, id);
  await L.data.loadHome();
  renderAgents();
}
export { appItem };
