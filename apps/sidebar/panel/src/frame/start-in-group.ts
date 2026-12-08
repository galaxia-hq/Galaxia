// (Step 35) A new actor from a "+" started in another group than its place gives -- the line's "…" form's Group: another
// group, on its own, or a new group made first -- filed where the "+" was all the same (the list's startIn: starts.ts's
// startSession files it), whatever group it is in.
import { nodeOf } from "@galaxia/ui/home/list";
import { startCwd } from "@galaxia/ui/start-rules";
import { as } from "../list/calls";
import type { AgentPicked } from "../list/card-wire";
import { L } from "../list/link";
import type { MenuItem } from "../list/host";
import type { Folder, Gatherer } from "../list/types";
import { ALONE, startGroupOf } from "@galaxia/ui/home/folder-groups";
import { folderById, startIn } from "../list/folders";
import { crewItems, groupPicks, pickedOr, type agentItems } from "./agent-line";
import { titleOf } from "../list/list";
import { state } from "../page/state";
import { galaxia } from "./features";
import { startSession } from "./starts";

const said = (e: unknown): string => String((e as Error)?.message || e);
const say = (text: string) => void galaxia.system.notify.say(text).catch(() => {});
const sys = () => galaxia.system;

/** (Step 35) A new actor from a "+" (in `folder`; none: the list's top) started in another group than its place gives --
 * `group` ("self:" on its own; "new:" a new group named `named`, made first) -- in `g`'s latest directory, filed where
 * the "+" was. */
export async function startInGroup(g: Gatherer, p: AgentPicked, group: string, named = "") {
  const cwd = startCwd(g);
  try {
    let into = group;
    if (group === "new:") {
      if (!named.trim()) throw new Error("name the new group");
      const made = as<{ made: string }>(await sys().tree.make(named.trim(), { kind: "group" })).made;
      into = made.slice("group:".length);
    }
    const alone = into === "self:";
    await startSession(alone ? g.name : into, cwd, p.harness, null, alone, p);
    void L.data.loadHome();
  } catch (e) {
    say(`Not started: ${said(e)}`);
  }
}

/** A "+" line (in `folder`; none: the list's top; `g` the group it starts in to begin with) given its "…" form's Group --
 * the place's group picked to begin with -- and what it starts: there as before (`there`), or in the group picked
 * (startInGroup). */
export function inGroupLine(
  { h, picks, ...it }: ReturnType<typeof agentItems>[number],
  g: Gatherer,
  folder: Folder | null,
  there: (p: AgentPicked) => unknown,
): MenuItem {
  const node = nodeOf(folder ? folder.id : null);
  const home = state.home as unknown as Parameters<typeof startGroupOf>[0];
  const def = startGroupOf(home, node);
  return {
    ...it,
    picks: { ...picks, ...groupPicks(def) },
    run: (_b: HTMLElement, picked?: AgentPicked) => {
      const p = pickedOr(h, picked);
      // (the place's own group not `g` -- on its own there, or one not made yet: started in it all the same)
      const into = picked?.group ?? (def !== g.name ? def : null);
      void (into ? startInGroup(g, p, into, picked?.newGroup) : there(p));
    },
  };
}

/** (Step 35) A "+"'s coordinator agents' lines (crewItems: each while it has none open): over its folder -- and over the
 * folder's own group where it has a group setting, each line named so; the list head's (`over` "all"), over everything,
 * and over the start group `g`. */
export function crewLines(g: Gatherer, folder: Folder | null, over: "all" | null, hs: string[]): MenuItem[] {
  const own = folder ? (folder as { group?: string }).group : over ? g.name : undefined;
  const ownGroup = (own && state.home?.gatherers.find((x) => x.name === own && !x.alone)) || null;
  const named = (text: string) => (it: MenuItem) => ({ ...it, text });
  return [
    ...(over
      ? crewItems(null, over, hs).map(named("Coordinator agent over everything"))
      : crewItems(g, `folder:${folder ? folder.id : ""}`, hs).map(
          named(ownGroup ? "Coordinator agent over this folder" : "Coordinator agent"),
        )),
    ...(ownGroup
      ? crewItems(ownGroup, `group:${ownGroup.name}`, hs).map(named(`Coordinator agent over ${titleOf(ownGroup)}`))
      : []),
  ];
}

/** Where something started in group `gname` (on its own: `alone`) is kept as started in (@galaxia/ui/start-rules'
 * Place): the folder aimed at (the list's startIn), else the list's top -- and its group, where it is not the one that
 * folder gives. */
export function placeKept(gname: string, alone: boolean): Record<string, unknown> {
  const folder = folderById(startIn.folder) ? startIn.folder : null;
  const group = alone ? ALONE : gname;
  return group === startGroupOf(state.home as unknown as Parameters<typeof startGroupOf>[0], nodeOf(folder))
    ? { folder }
    : { folder, group };
}
/** This browser's start pick set (the page's: layout.set_start). */
