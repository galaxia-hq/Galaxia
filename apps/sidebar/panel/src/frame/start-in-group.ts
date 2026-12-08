// (Step 35) A new actor from a "+" started in another group than its place gives -- the line's "…" form's Group: another
// group, on its own, or a new group made first -- then filed where the "+" was, staying in its own group.
import { startCwd } from "@galaxia/ui/start-rules";
import { as } from "../list/calls";
import type { AgentPicked } from "../list/card-wire";
import { L } from "../list/link";
import type { MenuItem } from "../list/host";
import type { Folder, Gatherer } from "../list/types";
import { startGroupOf } from "@galaxia/ui/home/folder-groups";
import { groupPicks, pickedOr, type agentItems } from "./agent-line";
import { state } from "../page/state";
import { galaxia } from "./features";
import { startSession } from "./starts";

const said = (e: unknown): string => String((e as Error)?.message || e);
const say = (text: string) => void galaxia.system.notify.say(text).catch(() => {});
const sys = () => galaxia.system;

/** (Step 35) A new actor from `g`'s "+" (in `folder`; none: its top) started in another group than its place gives --
 * `group` ("self:" on its own; "new:" a new group named `named`, made first) -- in `g`'s latest directory, then filed
 * where the "+" was, staying in its own group (tree.move's `keep`; on its own, its group of one put there). */
export async function startInGroup(g: Gatherer, folder: Folder | null, p: AgentPicked, group: string, named = "") {
  const cwd = startCwd(g);
  const node = folder ? `folder:${folder.id}` : `group:${g.name}`;
  try {
    let into = group;
    if (group === "new:") {
      if (!named.trim()) throw new Error("name the new group");
      const made = as<{ made: string }>(await sys().tree.make(named.trim(), { kind: "group" })).made;
      into = made.slice("group:".length);
    }
    const alone = into === "self:";
    const s = await startSession(alone ? g.name : into, cwd, p.harness, null, alone, p.machine);
    if (alone) await sys().tree.move(node, { nodes: [`group:${s.gatherer}`] });
    else if (into !== g.name || folder) await sys().tree.move(node, { items: [s.session_id], group: into, keep: true });
    void L.data.loadHome();
  } catch (e) {
    say(`Not started: ${said(e)}`);
  }
}

/** A "+" line of `g` (in `folder`; none: its top) given its "…" form's Group -- the place's group picked to begin with
 * -- and what it starts: there as before (`there`), or in the group picked (startInGroup). */
export function inGroupLine(
  { h, picks, ...it }: ReturnType<typeof agentItems>[number],
  g: Gatherer,
  folder: Folder | null,
  there: (p: AgentPicked) => unknown,
): MenuItem {
  const node = folder ? `folder:${folder.id}` : `group:${g.name}`;
  const home = state.home as unknown as Parameters<typeof startGroupOf>[0];
  return {
    ...it,
    picks: { ...picks, ...groupPicks(startGroupOf(home, node)) },
    run: (_b: HTMLElement, picked?: AgentPicked) => {
      const p = pickedOr(h, picked);
      void (picked?.group ? startInGroup(g, folder, p, picked.group, picked.newGroup) : there(p));
    },
  };
}
