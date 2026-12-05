// A NEW AGENT'S LINE of a "+" (step 25): what it offers -- "Agent", with two drop-downs beside it (list/AgentLine.tsx
// draws them): the harness it runs on, the default picked to begin with (Settings -> General's), and the machine it runs
// its commands on, This Mac picked to begin with (Settings -> Machines', as the executor picker lists them: @galaxia/ui's
// machinesOffered) -- and what was picked on it as it was chosen. The list's "+", the hover card's "+ actor" and a task's
// "+" each offer it (frame/starts.ts, list/task-acts.ts).
import { ago } from "@galaxia/ui/format";
import { LOCAL, machinesOf, machinesOffered, THIS_MAC } from "@galaxia/ui/home/executors";
import type { AgentPicked, AgentPicks } from "../list/card-wire";
import { htmlOf } from "../list/menu-popup";
import { harnessBadge, harnessName } from "../page/harness";
import { state } from "../page/state";

/** The line, of the harnesses `hs` (startable's: the default first) -- `note` under it; `h`: the harness picked to
 * begin with. None: no harness runs here. */
export function agentItems(
  hs: string[],
  note: string | null = null,
): { h: string; mark: SVGSVGElement; text: string; note?: string; picks: AgentPicks }[] {
  const [first] = hs;
  if (!first) return [];
  const machines = state.home ? machinesOffered(state.home, ago) : [{ name: LOCAL, label: THIS_MAC, trouble: "" }];
  const picks: AgentPicks = {
    harnesses: hs.map((h) => ({ value: h, label: harnessName(h), html: htmlOf(harnessBadge(h)) })),
    machines: machines.map((m) => ({ value: m.name, label: m.label, trouble: m.trouble })),
    harness: first,
    machine: LOCAL,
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
