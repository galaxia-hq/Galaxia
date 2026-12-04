// WHAT MANAGE GROUPS DOES (the Notes design "Groups: design" and "Groups: folders, defaults and Manage groups"): each
// change of who shares context with whom asked first -- a move into another group (askMove), a folder given a group of
// its own (askOwn) or made one at the top (split), a group merged into another (askMerge), an actor on its own
// (askAlone) -- its question saying who moves, from which group to which, how many others each has, how many of those
// moving are working now and rebuild their context at their next call (model/words.ts), worked out with the server's
// plan (groups.move_plan, groups.merge_plan); then the change made (groups.*) and followed by the page (the host's
// follow: its panes and panels showing what moved shown in their new group, the list opened where it went). What
// changes no one's context is done at once: a group or an actor on its own put in a folder keeping its own group
// (groups.place), a folder moved or actors filed within their group (folders.move, folders.file), a new folder
// (folders.create; at the top, a group of its own: groups.create). The list does the same changes at once, by the
// default rule (the page's features/list/group-moves.ts, the Sidebar's): only Manage groups asks.
import { listViews, type ListNode } from "@galaxia/ui/home/list";
import { host, type Follow } from "./host";
import { CTX } from "./ctx";
import * as H from "./model/home";
import * as R from "./model/rules";
import * as W from "./model/words";
import type { Actor, Folder, Gatherer } from "./model/types";
import { askBusy, askClose, askDraw, askOpen, namingTaken, toggle, type MoveAsk } from "./store";

/** The words' context (an app's name by its manifest, and what it does with a group's instance in a merge). */
/** The tree's node for folder `id` of group `gname` (null: the group itself, its top). */
const nodeAt = (gname: string, id: number | null): string => (id !== null ? `folder:${id}` : `group:${gname}`);
/** Actors (`channels`) or a folder with every actor in it (`folder`) of group `from` moved into folder `id` of group
 * `to` (null: its top) -- `plan`: what it would do, for the reader to be asked first (tree.move). */
function moveCall(
  from: string,
  to: string,
  which: { folder: number } | { channels: string[] },
  id: number | null,
  plan = false,
): Promise<unknown> {
  const options = "folder" in which ? { nodes: [`folder:${which.folder}`] } : { items: which.channels, group: from };
  return calls().tree.move(nodeAt(to, id), { ...options, ...(plan ? { plan: true } : {}) });
}

export const WORDS: W.Words = {
  get ctx() {
    return CTX;
  },
  label: (app) => host().manifest(app)?.label || app,
  folded: (app) => host().manifest(app)?.folded || "",
};
/** The rules' context: an app's own agent known by its role ({app, key}: the instance it is the agent of). */
export const RULES: R.Rules = {
  get ctx() {
    return CTX;
  },
  ownKey: (a) => H.roleOf(a.role)?.key ?? null,
};
const named = (gname: string): Gatherer | null => H.gathererNamed(CTX, gname);
const calls = () => host().calls;
/** A call's options, those given (`undefined` and null left out: none). */
const given = <T extends Record<string, unknown>>(o: T): { [K in keyof T]?: Exclude<T[K], null> } =>
  Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== null)) as {
    [K in keyof T]?: Exclude<T[K], null>;
  };
const why = (err: unknown) => (err as Error).message || String(err);
type Shown = Omit<MoveAsk, "label" | "busy" | "note" | "go">;

/** What came of a change: what the page follows, and what to say of it. */
interface Done extends Follow {
  said: string;
}
type Moved = { actors?: string[]; apps?: string[]; joined?: Record<string, string> };

/** The question's button: `act()` made (-> what came of it), the question busy meanwhile; then the page told to follow
 * it, and what was done said. Refused: said in the question, its button there to press again. */
function goOf(shown: Shown, doing: string, failed: string, act: () => Promise<Done>): () => Promise<void> {
  const go = async () => {
    askBusy(true);
    askDraw({ ...shown, note: doing });
    let got: Done;
    try {
      got = await act();
    } catch (err) {
      askBusy(false);
      askDraw({ ...shown, note: `${failed}: ${why(err)}`, go });
      return;
    }
    askClose(true);
    await followed(got);
  };
  return go;
}
/** A change made at once, with no question: `act()`, then followed as goOf's; refused, said so. */
async function now(act: () => Promise<Done>, failed: string): Promise<void> {
  let got: Done;
  try {
    got = await act();
  } catch (err) {
    host().say(`${failed}: ${why(err)}`);
    return;
  }
  await followed(got);
}
async function followed(got: Done): Promise<void> {
  const { said, ...follow } = got;
  try {
    await host().follow(follow);
  } finally {
    if (said) host().say(said);
  }
}

// ---------------------------------------------------------------- moves between groups

/** What is dragged (`d`) dropped into folder `id` of group `g` (null: its top), from another group: the question, then
 * the move -- into that folder's group, as the default rule has it (an actor on its own: it joins). */
export async function askMove(d: R.Drag, g: Gatherer, id: number | null): Promise<void> {
  const from = named(d.g);
  if (!from) return;
  const which = d.folder !== null ? { folder: d.folder } : { channels: R.withOwn(RULES, from, d.cs || []) };
  const title = `Move to the ${H.titleOf(CTX, g)} group?`;
  askOpen("Move to another group");
  askDraw({ title, note: "Working out who moves…" });
  let plan: W.Plan;
  try {
    plan = (await moveCall(d.g, g.name, which, id, true)) as unknown as W.Plan;
  } catch (err) {
    askDraw({ title, note: `Can't move: ${why(err)}` });
    return;
  }
  const crews = d.folder !== null ? W.crewsWithin(CTX, from, d.folder) : [];
  const said = W.crewsSaid(crews, false);
  const shown: Shown = {
    title: from.alone ? `Join the ${H.titleOf(CTX, g)} group?` : title,
    lines: [...W.moveLines(WORDS, from, g, plan), ...(said ? [said] : [])],
    names: W.moveNames(
      from,
      plan.actors.filter((c) => !crews.some((a) => a.channel === c)),
    ),
    goLabel: from.alone ? "Join" : "Move",
  };
  const go = goOf(shown, "Moving…", "Not moved", async () => {
    const got = (await moveCall(d.g, g.name, which, id)) as { moved?: Moved };
    return {
      group: d.g,
      to: g.name,
      actors: plan.actors,
      apps: got.moved?.apps || [],
      joined: got.moved?.joined || {},
      said: `Moved to the ${H.titleOf(CTX, g)} group`,
    };
  });
  askDraw({ ...shown, go });
}

/** Folder `f` of group `g` given a group of its own: where it is (`here`, its row's switch: groups.own), or -- dropped
 * outside every group -- at the list's top (groups.split). The question, then the group, named after it. */
export function askOwn(g: Gatherer, f: Pick<Folder, "id" | "name">, here = true): void {
  const inGroup = H.withTasks(
    CTX,
    g,
    H.actorsWithin(CTX, g, f.id).map((a) => a.channel),
  );
  const inside = inGroup.filter((c) => !H.isApp(c));
  const going = [
    ...new Set([
      ...inGroup.filter(H.isApp).map((c) => c.slice(H.APP.length)),
      ...CTX.apps(g.name)
        .filter((o) => ((x) => x !== null && H.within(CTX, g.name, x, f.id))(H.appFolder(CTX, g.name, o.id)))
        .map((o) => o.id),
    ]),
  ]
    .map((i) => H.appInfo(CTX, g.name, i))
    .filter((o): o is NonNullable<typeof o> => !!o)
    .map((o) => ({ id: o.id, app: o.app.name, title: o.name || o.title }));
  const shown: Shown = {
    title: here ? `Give ${f.name} a group of its own?` : `Make ${f.name} a group of its own?`,
    lines: W.ownLines(WORDS, g, f, here, inside, going),
    names: W.moveNames(g, inside),
    goLabel: "Make a group",
  };
  askOpen("A folder made a group of its own");
  const go = goOf(shown, "Making the group…", "Not made", async () => {
    type Made = { group: string; actors: string[]; apps?: string[] };
    const got = (await calls().tree.makeGroup(`folder:${f.id}`, given({ top: !here || undefined }))) as {
      own?: Made;
      split?: Made;
    };
    const made = (here ? got.own : got.split)!;
    return {
      group: g.name,
      to: made.group,
      actors: made.actors,
      apps: made.apps || [],
      said: `${f.name} is a group of its own`,
    };
  });
  askDraw({ ...shown, go });
}

/** The group `name` dropped into folder `id` of group `g` (null: its top): the question, then the merge -- a folder of
 * `g`, named after it, everything in it with it. `back`: a group inside `g`'s folder made part of `g` again (its
 * switch). The page shows where it went: `g` open, and the folder it became. */
export async function askMerge(name: string, g: Gatherer, id: number | null, back = false): Promise<void> {
  const from = named(name);
  if (!from) return;
  const title = back
    ? `Make ${H.titleOf(CTX, from)} part of ${H.titleOf(CTX, g)} again?`
    : `Merge ${H.titleOf(CTX, from)} into ${H.titleOf(CTX, g)}?`;
  askOpen("A group merged into another");
  askDraw({ title, note: "Working out what moves…" });
  let plan: { folder: string; apps: W.PlanApp[] };
  try {
    plan = (await calls().tree.merge(`group:${name}`, nodeAt(g.name, id), { plan: true })) as unknown as typeof plan;
  } catch (err) {
    askDraw({ title, note: `Can't merge: ${why(err)}` });
    return;
  }
  const inside = id === null ? null : H.folderById(CTX, g.name, id);
  const actors = from.agents.filter((a) => !H.isCoordinator(a));
  const shown: Shown = {
    title,
    lines: W.mergeLines(WORDS, from, g, inside, plan),
    names: W.moveNames(
      from,
      actors.map((a) => a.channel),
    ),
    goLabel: "Merge",
  };
  const go = goOf(shown, "Merging…", "Not merged", async () => {
    type Merged = { folder: number; actors: string[]; apps?: string[]; joined?: Record<string, string> };
    const m = ((await calls().tree.merge(`group:${name}`, nodeAt(g.name, id))) as { merged: Merged }).merged;
    return {
      group: name,
      to: g.name,
      actors: m.actors,
      apps: m.apps || [],
      joined: m.joined || {},
      open: [...(id === null ? [] : [id]), m.folder],
      said: `${H.titleOf(CTX, from)} is a folder of ${H.titleOf(CTX, g)} now`,
    };
  });
  askDraw({ ...shown, go });
}

/** One actor (`d`) taken out of every group (dropped outside every group), or -- `here`, its switch -- on its own
 * staying in its folder: the question, then it on its own, with its task's apps and its window if it is an app's own
 * agent (R.withOwn). */
export function askAlone(d: Pick<R.Drag, "g" | "cs">, here = false): void {
  const from = named(d.g),
    items = from ? R.withOwn(RULES, from, d.cs || []) : [];
  const c = items.find((k) => !H.isApp(k)),
    a = c && from ? from.agents.find((x) => x.channel === c) : null;
  if (!from || !a || !c) return;
  const going = items
    .filter(H.isApp)
    .map((k) => H.appInfo(CTX, d.g, k.slice(H.APP.length)))
    .filter((o): o is NonNullable<typeof o> => !!o)
    .map((o) => ({ id: o.id, app: o.app.name, title: o.name || o.title }));
  const name = H.actorTitle(a);
  const f = here ? H.folderById(CTX, d.g, H.folderOf(CTX, d.g, a)) : null,
    where = f ? f.name : `the top of ${H.titleOf(CTX, from)}`;
  const shown: Shown = {
    title: here ? "Put it on its own?" : "Take it out of every group?",
    lines: W.aloneLines(WORDS, from, a, here, where, going),
    names: null,
    goLabel: here ? "On its own" : "Take it out",
  };
  askOpen("An actor on its own");
  const go = goOf(shown, "Taking it out…", "Not taken out", async () => {
    type Alone = { group: string; actors: string[]; apps?: string[] };
    const got = (await calls().tree.alone(d.g, c, given({ here: here || undefined }))) as { alone: Alone };
    return {
      group: d.g,
      to: got.alone.group,
      actors: got.alone.actors,
      apps: got.alone.apps || [],
      said: `${name} is on its own`,
    };
  });
  askDraw({ ...shown, go });
}

// ---------------------------------------------------------------- the switches

/** A group inside another's folder: made part of that group again, a folder of it where it is (the merge's question). */
export function askAbove(g: Gatherer): void {
  const p = H.placeOf(CTX, g.name),
    outer = H.nestedIn(CTX, g);
  if (outer && p) void askMerge(g.name, outer, p.folder, true);
}
/** An actor on its own in a folder, back in that folder's group (the move's question). */
export function askJoin(x: Gatherer): void {
  const p = H.placeOf(CTX, x.name),
    g = H.nestedIn(CTX, x),
    a = H.aloneActor(x);
  if (g && a && p) void askMove({ g: x.name, cs: [a.channel], gs: null, folder: null }, g, p.folder);
}
/** An actor of group `g` on its own, staying in its folder. */
export const askAloneHere = (g: Gatherer, a: Actor): void => askAlone({ g: g.name, cs: [a.channel] }, true);

// ---------------------------------------------------------------- at once: nothing anyone shares changes

/** The group `name` put in folder `id` of group `to` ("": at the list's top), keeping its own group. */
export const placeGroup = (name: string, to: string, id: number | null): Promise<void> =>
  now(async () => {
    await calls().tree.move(to ? nodeAt(to, id) : "all", { nodes: [`group:${name}`] });
    return { group: name, to, open: to && id !== null ? [id] : [], said: "" };
  }, "Not moved");
/** Folder `folder` of group `gname` put in its folder `id` (null: its top). */
export const moveFolder = (gname: string, folder: number, id: number | null): Promise<void> =>
  now(async () => {
    await calls().tree.move(nodeAt(gname, id), { nodes: [`folder:${folder}`] });
    return { group: gname, to: gname, open: id === null ? [] : [id], said: "" };
  }, "Not done");
/** Items of group `gname` put in its folder `id` (null: its top): an actor by the channel it is filed as, an app by its
 * item. */
export function fileItems(gname: string, items: string[], id: number | null): Promise<void> | null {
  const g = named(gname);
  if (!g) return null;
  const channels = items
    .map((c) => (H.isApp(c) ? c : ((a) => (a ? H.filedAs(CTX, gname, a) || a.channel : null))(H.actorOf(g, c))))
    .filter((c): c is string => !!c);
  if (!channels.length) return null;
  return now(async () => {
    await calls().tree.move(nodeAt(gname, id), { items: channels, group: gname });
    return { group: gname, to: gname, open: id === null ? [] : [id], said: "" };
  }, "Not done");
}

// ---------------------------------------------------------------- a new folder, named in place

const FOLDER_CHARS = 60;
const tidyName = (text: unknown): string =>
  String(text || "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, FOLDER_CHARS);
/** Why a folder (or a group: `what`) can't be named `text` beside `others` (their names); null: it can. */
function nameRefused(text: string, others: string[], what = "folder"): string | null {
  const other = others.find((x) => x.toLowerCase() === text.toLowerCase());
  if (other !== undefined) return `A ${what} named "${other}" is already there`;
  if (text.includes("/")) return `${what === "folder" ? "Folder" : "Group"} names can't contain "/"`;
  return null;
}
/** The box named in left: `keep`, what it names made -- in a group, a folder (folders.create); at the top, a group of
 * its own (groups.create). None typed is nothing made; a name one beside it has, or one with "/", refused, said why. */
export function endNaming(keep: boolean): void {
  const n = namingTaken();
  if (!n || !keep) return;
  const text = tidyName(n.value);
  if (!text) return;
  if (n.g === null) {
    const beside = CTX.home.gatherers
      .filter((g) => !g.alone && H.gfOf(CTX, g.name) === n.parent)
      .map((g) => H.titleOf(CTX, g));
    const refused = nameRefused(text, beside, "group");
    if (refused) return host().say(refused);
    void now(async () => {
      const got = (await calls().tree.make(
        text,
        given({ kind: "group", parent: n.parent === null ? undefined : `folder:${n.parent}` }),
      )) as { made: string; nodes: ListNode[] };
      const made = got.made.slice("group:".length);
      return { said: `Made the group ${listViews({ nodes: got.nodes }).titles[made] || made}` };
    }, "Not made");
    return;
  }
  const gname = n.g;
  const refused = nameRefused(
    text,
    H.kidFolders(CTX, gname, n.parent).map((x) => x.name),
  );
  if (refused) return host().say(refused);
  void now(async () => {
    const got = (await calls().tree.make(text, { parent: nodeAt(gname, n.parent) })) as { made?: string };
    const made = got.made ? Number(got.made.split(":")[1]) : null;
    if (made !== null) toggle(`f:${gname}:${made}`, true);
    return {
      group: gname,
      to: gname,
      open: [...(n.parent === null ? [] : [n.parent]), ...(made === null ? [] : [made])],
      said: "",
    };
  }, "Not done");
}
