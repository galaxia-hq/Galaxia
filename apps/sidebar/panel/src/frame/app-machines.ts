// WHERE AN APP OPENS (step 27.3), picked in the "+": an app's line of the menu (frame/starts.ts's moreStarts) has the
// machine it opens on picked beside it, as a new agent's line has (list/AgentLine.tsx draws both) -- This Mac first,
// then Settings -> Machines', as the executor picker lists them -- where the home lists a machine besides its own. An
// app opened alone goes to apps.open with that machine, and no folder: the home's folders are not there; one with an
// agent of its own carries the pick into its start box and on to apps.start, its agent running here, in its folder.
import { ago } from "@galaxia/ui/format";
import { LOCAL, machineLabel, machinesOf, machinesOffered } from "@galaxia/ui/home/executors";
import type { AgentPicks } from "../list/card-wire";
import { htmlOf } from "../list/menu-popup";
import type { AppManifest } from "../list/types";
import { state } from "../page/state";
import { appMarkImg } from "./apps";

/** How an app is opened or started (openAppTab, appStartBox, startWithApp): `machine`, where it runs -- none, or This
 * Mac: where the home is. */
export interface AppOpening {
  machine?: string;
  /** (step 31, provisional: the list head's "+") on its own: an app's agent an actor on its own, the app in its group
   * of one; one with no agent in a group of one of its own */
  alone?: boolean;
}

/** The machine an opening names besides the home's own, else null. */
export const elsewhere = (opening: AppOpening): string | null =>
  opening.machine && opening.machine !== LOCAL ? opening.machine : null;

/** apps.open's and apps.start's `machine` for an opening: {machine}, or nothing where it is the home's own. */
export function onMachine(opening: AppOpening): { machine?: string } {
  const there = elsewhere(opening);
  return there ? { machine: there } : {};
}

/** The folder an app opens in: a folder of the home's, here; none on another machine, where the home's folders are
 * not. */
export function folderOn(folder: string | null, opening: AppOpening): string | null {
  return elsewhere(opening) ? null : folder;
}

/** What a start box's head says of where the app starts: " · on <machine>", or nothing for the home's own. */
export function onWords(opening: AppOpening): string {
  const there = elsewhere(opening);
  return there ? ` · on ${machineLabel(state.home, there)}` : "";
}

/** An app's line, where the home lists a machine besides its own: the machine it opens on, picked beside it -- {picks},
 * else nothing to pick. */
export function machinePicks(a: AppManifest): { picks?: AgentPicks } {
  if (!state.home || machinesOf(state.home).length < 2) return {};
  return {
    picks: {
      harnesses: [],
      machines: machinesOffered(state.home, ago).map((m) => ({ value: m.name, label: m.label, trouble: m.trouble })),
      harness: "",
      machine: LOCAL,
      mark: a.mark ? htmlOf(appMarkImg(a)) : "",
      machineLabel: `${a.label}'s machine`,
      machineTitle: "The machine it runs on",
    },
  };
}
