// A NEW AGENT'S LINE of a "+" (step 25): what it offers -- "Agent", with two drop-downs beside it (list/AgentLine.tsx
// draws them): the harness it runs on, the default picked to begin with (Settings -> General's), and the machine it runs
// its commands on, This Mac picked to begin with (Settings -> Machines', as the executor picker lists them: @galaxia/ui's
// machinesOffered; 32.3d1: each said by what picking it does -- a client of this home takes the agent itself, "runs
// there", any other machine its commands alone, "its commands there") -- and what was picked on it as it was chosen. The list's "+", the hover card's "+ actor" and a task's
// "+" each offer it (frame/starts.ts, list/task-acts.ts). Its face: the avatar the next actor of its group is given (the
// home's `next_avatar`), the picked harness's badge at its corner -- as the list draws an actor -- else the harness's
// mark. And the coordinator agent's line of a group's or a folder's "+" (crewItems): the harness's drop-down alone, the
// next avatar in a coordinator agent's hexagon.
import { ago } from "@galaxia/ui/format";
import { avatarSrc as pictureOf } from "@galaxia/ui/stage/model";
import { LOCAL, machinesOf, machinesOffered, THIS_MAC } from "@galaxia/ui/home/executors";
import type { AgentPicked, AgentPicks } from "../list/card-wire";
import type { MenuItem } from "../list/host";
import { L, snap } from "../list/link";
import { crewAt, crewFace, CTX, titleOf as titleOfGroup } from "../list/list";
import { crewShut } from "../list/status";
import type { Gatherer } from "../list/types";
import { htmlOf } from "../list/menu-popup";
import { harnessBadge, harnessName } from "../page/harness";
import { state } from "../page/state";

/** Where the avatar the next actor started in `g` is given is (the home's `next_avatar`), in its frame -- a coordinator
 * agent's (`crew`) in a hexagon; `g` none: one started on its own, in a new group of one (the home's
 * `next_avatar_alone`: the list head's "+", the coordinator agent over everything). Null: none to show (no pictures). */
export function nextFace(g: Gatherer | null | undefined, crew = false): string | null {
  const avatar = g ? g.next_avatar : state.home?.next_avatar_alone;
  return avatar ? pictureOf({ avatar, role: crew ? "coordinator" : null }) : null;
}

/** The line, of the harnesses `hs` (startable's: the default first) -- `note` under it; `h`: the harness picked to
 * begin with; `face`, the avatar it shows (nextFace). None: no harness runs here. */
export function agentItems(
  hs: string[],
  note: string | null = null,
  face: string | null = null,
): { h: string; mark: SVGSVGElement; text: string; note?: string; picks: AgentPicks }[] {
  const [first] = hs;
  if (!first) return [];
  const machines = state.home ? machinesOffered(state.home, ago) : [{ name: LOCAL, label: THIS_MAC, trouble: "" }];
  const clients = new Set((state.home?.machines ?? []).filter((m) => m.client === true).map((m) => m.name));
  const does = (name: string) => (name === LOCAL ? "" : clients.has(name) ? " (runs there)" : " (its commands there)");
  const picks: AgentPicks = {
    harnesses: hs.map((h) => ({ value: h, label: harnessName(h), html: htmlOf(harnessBadge(h)) })),
    machines: machines.map((m) => ({ value: m.name, label: m.label + does(m.name), trouble: m.trouble })),
    machineTitle: "Where it runs: on a client of this home, the agent itself; on another machine, its commands alone",
    harness: first,
    machine: LOCAL,
    ...(face ? { face } : {}),
  };
  return [{ h: first, mark: harnessBadge(first), text: "Agent", ...(note ? { note } : {}), picks }];
}

/** What the line said as it was chosen, or, said nothing: harness `h`, on This Mac. */
export const pickedOr = (h: string, picked?: AgentPicked): AgentPicked => ({
  harness: picked?.harness || h,
  machine: picked?.machine || LOCAL,
});

/** Whether a new agent has something to pick on its line: more than one harness, or a machine besides This Mac. */
export const choices = (hs: string[]): boolean => hs.length > 1 || (!!state.home && machinesOf(state.home).length > 1);

/** The "+" menu's line for the coordinator agent over `node` (a group's top, a folder; everything, `g` none: the list
 * head's "+"), while the node has none open:
 * with none, "Coordinator agent" starting one on the harness picked on its line (it runs here: no machine to pick);
 * closed (saved too), that one opened as a click on its row in the closed line opens it -- never a second. Open, none:
 * its row is at the node's top. */
export function crewItems(g: Gatherer | null, node: string, hs: string[]): MenuItem[] {
  if (snap()) return [];
  const [cg, there] = crewAt(node, g);
  if (cg && there)
    return crewShut(CTX, cg, there)
      ? [
          {
            mark: crewFace(there),
            text: "Coordinator agent",
            note: "closed · opens it",
            run: () => L.panes.openCoordinator(g, node),
          },
        ]
      : [];
  return agentItems(hs, null, nextFace(g, true)).map(({ h, picks, ...it }) => ({
    ...it,
    text: "Coordinator agent",
    picks: { ...picks, machines: [], harnessLabel: "Coordinator agent's harness" },
    run: (_b: HTMLElement, picked?: AgentPicked) => L.panes.openCoordinator(g, node, picked?.harness || h),
  }));
}

/** (Step 35) What a line's "…" form offers of groups: every group shown (not on its own) by its title, "On its own"
 * and "New group…" -- and `def`, the group its place gives, picked to begin with. */
export function groupPicks(def: string): Pick<AgentPicks, "groups" | "group"> {
  const gs = (state.home?.gatherers ?? []).filter((g) => !g.alone) as Gatherer[];
  const title = (g: Gatherer) => titleOfGroup(g);
  return {
    groups: [
      ...gs.map((g) => ({ value: g.name, label: title(g) })).sort((a, b) => a.label.localeCompare(b.label)),
      { value: "self:", label: "On its own" },
      { value: "new:", label: "New group…" },
    ],
    group: def,
  };
}
