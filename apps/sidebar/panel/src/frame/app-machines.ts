// WHERE AN APP OPENS (step 27.3), picked in the "+": an app's line of the menu (frame/starts.ts's moreStarts) has the
// machine it opens on picked beside it, as a new agent's line has (list/AgentLine.tsx draws both) -- This Mac first,
// then Settings -> Machines', as the executor picker lists them -- where the home lists a machine besides its own. An
// app opened alone goes to apps.open with that machine, and no folder: the home's folders are not there; one with an
// agent of its own carries the pick into its start box and on to apps.start, its agent running here, in its folder.
import { ago } from "@galaxia/ui/format";
import { LOCAL, machineLabel, machinesOffered } from "@galaxia/ui/home/executors";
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

/** The machines app `a` may run on (32.4a, DESIGN.md "Step 32"): any for an app with no panel; for one with a panel,
 * where Galaxia's platform runs alone -- this home, and its full clients (machines.list's `client`), never a
 * backend-only client (the platform refuses it there, saying why: its shared/panels_there.ts's `panelRefusal`). */
export function machinesFor(a: AppManifest): { name: string; label: string; trouble: string }[] {
  if (!state.home) return [];
  const offered = machinesOffered(state.home, ago);
  if (!a.panel) return offered;
  const clients = new Set((state.home.machines ?? []).filter((m) => m.client === true).map((m) => m.name));
  return offered.filter((m) => m.name === LOCAL || clients.has(m.name));
}

/** An app's line, where it may run on a machine besides the home's own (machinesFor): the machine it opens on, picked
 * beside it -- {picks}, else nothing to pick. */
export function machinePicks(a: AppManifest): { picks?: AgentPicks } {
  const machines = machinesFor(a);
  if (machines.length < 2) return {};
  return {
    picks: {
      harnesses: [],
      machines: machines.map((m) => ({ value: m.name, label: m.label, trouble: m.trouble })),
      harness: "",
      machine: LOCAL,
      mark: a.mark ? htmlOf(appMarkImg(a)) : "",
      machineLabel: `${a.label}'s machine`,
      machineTitle: "The machine it runs on",
    },
  };
}
