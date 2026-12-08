// ------------------------------------------------------------------ moves between groups
// In the home's one database (state.home.merged: `ag home merge`'s), what is dragged in the list may be dropped into
// another group -- actors, each with its task (which moves whole), or a folder with all in it -- and is moved there at
// once, by the default rule (the Notes design "Groups: design", section 2): the server moves them (groups.move, split, merge, alone, place:
// groups.py), and a pane showing one of them follows it (the page's: layout.follow). Asked first only in Manage groups
// (Groups: its question says who moves, from which group to which, who rebuilds its context), whose changes the page
// follows so too, the folders they went into shown open here (`openFollowed`). An app of a task or a folder that moves
// goes with it, its actors keeping it -- one with many instances (Browser, DocWriter, Editor). An app's own agent (one it started: features/apps/app-actors.js's appRole)
// and its window go together, as a task does (drag-rules.ts's withOwn): so a group's only one of its app (Notes, Slack,
// Paper news) goes too when its own agent does -- into a group with one of its own, it closes, and its agent works
// with that one -- and otherwise stays with its group, a drag that would take it staying in its group.
import { appItem } from "@galaxia/ui/home/keys";
import * as prefs from "../page/prefs";
import { readApps } from "./apps";
import { as, sys } from "./calls";
import { withOwn } from "./drag-rules";
import { RULES } from "./drag";
import { folderById, showFolder } from "./folders";
import type { AgentPicked } from "./card-wire";
import { ALONE_NEW } from "./Head";
import type { MenuItem, StartMenu } from "./host";
import { L, S, inPane, snap } from "./link";
import { collapsed, COLLAPSED_KEY, CTX, renderAgents, titleOf } from "./list";
import { startOf } from "./folder-groups";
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
  if (from.alone && d.folder === null) return placeGroup(d.g, g.name, id); // (step 35) still on its own, placed there
  const which = d.folder !== null ? { folder: d.folder } : { channels: withOwn(RULES, from, d.cs || []) };
  await mvNow(
    async () => {
      const to = id !== null ? `folder:${id}` : `group:${g.name}`;
      const asked =
        "folder" in which
          ? sys().tree.move(to, { nodes: [`folder:${which.folder}`], keep: true })
          : sys().tree.move(to, { items: which.channels, group: d.g, keep: true }); // (step 35: filed there, its group kept)
      const m = as<{ moved?: Movement }>(await asked).moved || {};
      return {
        to: g.name,
        actors: m.actors || [],
        apps: m.apps || [],
        joined: m.joined || {},
        said: `Put in ${titleOf(g)}${id !== null ? "'s folder" : ""}: each keeps its own group`,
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
  const start = startOf(CTX, S().home!.gatherers); // (step 35) the list's top: the start group's own folder
  if (start) {
    void mvNow(
      async () => {
        await sys().tree.move(`group:${start.name}`, { nodes: [`folder:${f.id}`], keep: true });
        return { to: start.name, actors: [], apps: [], said: `${f.name} is at the top, keeping its group` };
      },
      "Not moved",
      from.name,
    );
    return;
  }
  void mvNow(
    async () => {
      type Made = { group: string; actors: string[]; apps?: string[] };
      const made = as<{ split: Made }>(await sys().tree.makeGroup(`folder:${f.id}`, { top: true })).split;
      return { to: made.group, actors: made.actors, apps: made.apps || [], said: `${f.name} is a group of its own` };
    },
    "Not made",
    from.name,
  );
}
// ---- a group dropped into another (groups.py's `merge`): made a folder of it, named after it, everything in it
// The group `name` dropped into folder `id` of group `g` (null: its top): merged at once, as the default rule has it --
// a folder of `g` takes `g`'s group (kept a group of its own there: Manage groups, `galaxia groups merge --keep`). The group
// it went into shown open, and the folder it became.
export async function askMerge(name: string, g: Gatherer, id: number | null): Promise<void> {
  const from = named(name);
  if (!from) return;
  return placeGroup(name, g.name, id); // (step 35) put there keeping its own group: no group changes on a drop
}
/** (Before step 35: the group made a folder of `g`'s, all in it joining `g`. Manage groups and `galaxia groups merge`
 * still do it.) */
export async function mergeInto(name: string, g: Gatherer, id: number | null): Promise<void> {
  const from = named(name);
  if (!from) return;
  await mvNow(
    async () => {
      type Merged = { folder: number; actors: string[]; apps?: string[]; joined?: Record<string, string> };
      const got = as<{ merged: Merged }>(
        await sys().tree.merge(`group:${name}`, id !== null ? `folder:${id}` : `group:${g.name}`),
      );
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
/** What a change of groups made elsewhere -- Manage groups' (Groups: the system tier's layout.follow, which the page
 * follows) -- said to show open, as the list's own changes show it: the group `to` open in the list with its folders
 * `open` (each with those it is in). The page says so as it follows the change (layout.watch's `open_folders`). */
export function openFollowed(to: string, open: number[]): void {
  for (const id of open) openWhere(to, id);
}
// After a move: the apps of both groups read again here (their rows), and what the page shows of what moved follows it --
// a pane showing an actor that moved shows it in its new group, an app's that moved (`apps`, their ids) is opened again
// there, one closed for the new group's own one (`joined`, {its id: that one's}) shows that one, the actor selected
// selected there: the page's to do, as it follows Manage groups' moves (the system tier's layout.follow)
async function followMoved(
  from: string,
  to: string,
  moved: string[],
  apps: string[] = [],
  joined: Record<string, string> = {},
) {
  if (apps.length || Object.keys(joined).length) await Promise.all([readApps(from, true), readApps(to, true)]);
  await sys()
    .layout.follow({ group: from, to, actors: moved, apps, joined })
    .catch((e: unknown) => L.data.setLive(`Not followed: ${String((e as Error).message || e)}`));
}

// ---- an actor on its own from its start (groups.py's `start_alone`): the list head's "+" beside its folder button, a
// group's "+" in look and use (Menus.tsx's StartPlus): its menu's "Agent" line, the harness and the machine picked on it,
// opens the box (frame/starts.ts's railNewBox, `alone`) asking the directory it works in -- the latest active actor's to
// start with -- as a group's with no directory known opens the list's form. It runs under a group of the home's (ag runs
// every session in one): the shown actor's, else the latest active -- and shares with no one. Only on the home's one
// database, as every group of one: none with a database per gatherer, as no drop outside every group.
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
/** The list head's "+", as a group's "+" is (startMenu): what starts outside every group -- "Agent", an actor on its
 * own, its harness's and its machine's drop-downs opening the box with what they picked; then the coordinator agent
 * over everything while none is open (crewItems: the one over a group or a folder is in that one's "+"); then the apps,
 * each on its own (step 31, provisional: frame/starts.ts's aloneStarts) -- headed "New outside every group"; its
 * button's key (the boxes' too), one of them starting (busy), something starting anywhere (off). No items: none can
 * start (`title` says why). None: no such "+" here. Its lines' faces: the avatar one on its own is given (the home's
 * `next_avatar_alone`), not the group it runs under's. */
export function aloneMenu(): StartMenu | null {
  const state = S();
  if (snap() || inPane() || !state.home!.merged) return null;
  const start = startOf(CTX, state.home!.gatherers); // (step 35) the list's top is the start group's own folder
  if (start) return L.panes.startMenu(start, null, "all");
  const P = L.panes,
    hs = P.startable();
  const lone: MenuItem[] = !aloneUnder()
    ? []
    : P.agentItems(hs, null, P.nextFace(null)).map(({ h, ...it }) => ({
        ...it,
        run: (button: HTMLElement, picked?: AgentPicked) =>
          P.openPop(
            ALONE_NEW,
            button,
            P.railNewBox(aloneUnder(), hs, picked?.harness || h, P.startCwd(everyActor()), "", true, picked?.machine),
          ),
      }));
  const under = aloneUnder(),
    apps = under ? P.aloneStarts(under, hs) : [];
  const agents = [...lone, ...P.crewItems(null, "all", hs)];
  const items = [...agents, ...(agents.length && apps.length ? [{ sep: true, text: "", run: () => {} }] : []), ...apps];
  const s = state.starting;
  return {
    key: ALONE_NEW,
    busy: !!s && (s.gatherer === ALONE_NEW || (s.harness === "crew" && s.node === "all")),
    off: !!s,
    title: items.length ? "New outside every group" : !hs.length ? P.noHarness() : "Make a group first",
    label: "New outside every group",
    head: "New outside every group",
    items,
  };
}
/** Its "+" pressed: any drop-down or box of the page's open, closed (a group's "+": startOpening). */
export const aloneOpening = (): void => L.panes.closePops();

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
  const start = startOf(CTX, S().home!.gatherers); // (step 35) the list's top: the start group's own folder
  if (start) {
    void mvNow(
      async () => {
        await sys().tree.move(`group:${start.name}`, { items, group: d.g, keep: true });
        return { to: d.g, actors: [], apps: [], said: `${name} is at the top, in its own group still` };
      },
      "Not moved",
      d.g,
    );
    return;
  }
  void mvNow(
    async () => {
      type Alone = { group: string; actors: string[]; apps?: string[] };
      const got = as<{ alone: Alone }>(await sys().tree.alone(d.g, c!));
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
    await sys().tree.move(!to ? "all" : id !== null ? `folder:${id}` : `group:${to}`, { nodes: [`group:${name}`] });
  } catch (err) {
    L.data.setLive(`Not moved: ${(err as Error).message}`);
    return;
  }
  if (to) openWhere(to, id);
  await L.data.loadHome();
  renderAgents();
}
export { appItem };
