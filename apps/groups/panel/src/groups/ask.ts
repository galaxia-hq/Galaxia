// WHAT MANAGE GROUPS DOES (step 35: the groups alone): a group merged into another ("Merge into…": askMergeInto), its
// question saying first that the group goes, who joins whom and shares context from their next call, how many of them
// are working now, the apps that go, that nothing moves in the list, its coordinator agent (model/words.ts), worked out
// with the server's plan (tree.regroup's `from_group`, `plan`); then made, and followed by the page (the host's follow:
// its panes and panels showing what moved shown in their new group). A new group, and a group's title,
// named in place, made at once (tree.make, tree.rename): no one's context changes. Where an actor or a folder is filed,
// and an agent's group is changed in its Chat's Details; a folder's group setting -- what its "+" starts in -- here
// (setFolderGroup), and everything in a folder put in one group, asked first (askPutAll: tree.set_group's `move`).
import { host, type Follow } from "./host";
import { CTX } from "./ctx";
import * as F from "./model/folders";
import * as H from "./model/home";
import * as W from "./model/words";
import type { Gatherer } from "./model/types";
import { askBusy, askClose, askDraw, askOpen, namingTaken, type MoveAsk } from "./store";

/** The words' context (an app's name by its manifest, and what it does with a group's instance in a merge). */
export const WORDS: W.Words = {
  get ctx() {
    return CTX;
  },
  label: (app) => host().manifest(app)?.label || app,
  folded: (app) => host().manifest(app)?.folded || "",
};
const named = (gname: string): Gatherer | null => H.gathererNamed(CTX, gname);
const calls = () => host().calls;
const why = (err: unknown) => (err as Error).message || String(err);
type Shown = Omit<MoveAsk, "label" | "busy" | "note" | "go">;

/** What came of a change: what the page follows, and what to say of it. */
interface Done extends Follow {
  said: string;
}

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

// ---------------------------------------------------------------- a group merged into another

/** Group `from` merged into `to` ("Merge into…"): the plan asked, the question, then the merge (tree.regroup's
 * `from_group`) -- `from` gone, its actors and apps `to`'s, nothing moved in the list. The page follows what moved. */
export async function askMergeInto(from: Gatherer, to: Gatherer): Promise<void> {
  const title = `Merge ${H.titleOf(from)} into ${H.titleOf(to)}?`;
  askOpen("A group merged into another");
  askDraw({ title, note: "Working out what moves…" });
  let plan: W.MergePlan;
  try {
    plan = (
      (await calls().tree.regroup(to.name, { from_group: from.name, plan: true })) as unknown as { merge: W.MergePlan }
    ).merge;
  } catch (err) {
    askDraw({ title, note: `Can't merge: ${why(err)}` });
    return;
  }
  const actors = from.agents.filter((a) => !H.isCoordinator(a));
  const shown: Shown = {
    title,
    lines: W.mergeIntoLines(WORDS, from, to, plan),
    names: W.moveNames(
      from,
      actors.map((a) => a.channel),
    ),
    goLabel: "Merge",
  };
  const go = goOf(shown, "Merging…", "Not merged", async () => {
    type Merged = { actors: string[]; apps?: string[]; joined?: Record<string, string> };
    const got = (await calls().tree.regroup(to.name, { from_group: from.name })) as { merged: Merged };
    const m = got.merged;
    return {
      group: from.name,
      to: to.name,
      actors: m.actors,
      apps: m.apps || [],
      joined: m.joined || {},
      said: `${H.titleOf(from)} is merged into ${H.titleOf(to)}`,
    };
  });
  askDraw({ ...shown, go });
}

// ---------------------------------------------------------------- a folder's group setting (step 35)

/** Folder `f`'s setting changed (tree.set_group): what starts in it from now on goes into `to` (ALONE: on its own;
 * null: its parent's) -- no one moves, so made at once, no question. */
export function setFolderGroup(f: Pick<F.MgFolderRow, "node" | "name" | "parent">, to: string | null): void {
  void now(async () => {
    await calls().tree.setGroup(f.node, { group: to ?? "" });
    return { said: `What starts in ${f.name} goes into ${F.groupSaid(CTX, to ?? f.parent)}` };
  }, "Not changed");
}

/** "Put everything in `f` in `to`" (tree.set_group's `move`): the plan asked, the question -- who joins `to` from which
 * groups, that nothing moves in the list, what starts in it from then on -- then made, the page following what moved. */
export async function askPutAll(f: Pick<F.MgFolderRow, "node" | "name">, to: Gatherer): Promise<void> {
  const title = `Put everything in ${f.name} in ${H.titleOf(to)}?`;
  askOpen("Everything in a folder put in one group");
  askDraw({ title, note: "Working out what moves…" });
  let plan: F.PutPlan;
  try {
    plan = (await calls().tree.setGroup(f.node, { group: to.name, move: true, plan: true })) as unknown as F.PutPlan;
  } catch (err) {
    askDraw({ title, note: `Can't put them in ${H.titleOf(to)}: ${why(err)}` });
    return;
  }
  if (!plan.plans?.length) {
    askDraw({ title, note: `Everything in ${f.name} is in ${H.titleOf(to)} already.` });
    return;
  }
  const shown: Shown = {
    title,
    lines: F.putAllLines(WORDS, f, to, plan),
    names: F.putNames(CTX, plan),
    goLabel: `Put them in ${H.titleOf(to)}`,
  };
  const go = goOf(shown, "Moving…", "Not moved", async () => {
    const got = (await calls().tree.setGroup(f.node, { group: to.name, move: true })) as { moved?: string[] };
    const moved = got.moved || [];
    return {
      to: to.name,
      actors: moved.filter((i) => !i.startsWith("app:")),
      apps: moved.filter((i) => i.startsWith("app:")).map((i) => i.slice("app:".length)),
      said: `Everything in ${f.name} is in ${H.titleOf(to)}`,
    };
  });
  askDraw({ ...shown, go });
}

// ---------------------------------------------------------------- a new group, or a group's title, named in place

const NAME_CHARS = 60;
const tidyName = (text: unknown): string =>
  String(text || "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, NAME_CHARS);
/** Why a group can't be called `text` beside `others` (their titles); null: it can. */
function nameRefused(text: string, others: string[]): string | null {
  const other = others.find((x) => x.toLowerCase() === text.toLowerCase());
  if (other !== undefined) return `A group called "${other}" is already there`;
  if (text.includes("/")) return 'Group names can\'t contain "/"';
  return null;
}
/** The box named in left: `keep`, what it names made -- a new group (tree.make, kind "group"), or the title of the group
 * it renames (tree.rename; its own name typed: its title dropped). None typed, or the title it had, is nothing done; a
 * title another group has, or one with "/", refused, said why. */
export function endNaming(keep: boolean): void {
  const n = namingTaken();
  if (!n || !keep) return;
  const text = tidyName(n.value);
  if (!text) return;
  const renamed = n.rename ? named(n.rename) : null;
  const others = CTX.home.gatherers.filter((g) => !g.alone && g !== renamed).map((g) => H.titleOf(g));
  const refused = nameRefused(text, others);
  if (refused) return host().say(refused);
  if (renamed) {
    if (text === H.titleOf(renamed)) return;
    void now(async () => {
      await calls().tree.rename(`group:${renamed.name}`, text === renamed.name ? "" : text);
      return { said: "" };
    }, "Not renamed");
    return;
  }
  void now(async () => {
    await calls().tree.make(text, { kind: "group" });
    return { said: `Made the group ${text}` };
  }, "Not made");
}
