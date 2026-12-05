// Settings' Machines' state (MachinesPage.tsx draws it): the machines (the public machines.list: the home first, each
// reachable or not), what is known of each and the adds and removes under way (the system tier's machines.details and
// machines.jobs, `manage_apps`: the machines service's own work, passed through by the platform), the agents running on
// each (step 25.3: the home's open instances and groups, home.read, and the apps found, apps.list) -- read when the page
// is shown, and again each second while a job runs, until none does. Adding, removing and answering what a job asks
// are the system tier's machines.create, delete and answer.
import { create } from "zustand";
import { galaxia } from "../galaxia";
import { createArgs, machinesOf, runningOn, type Kind } from "./model";
import type { Details, Job, Listed, Machine, Server } from "./types";

interface MachinesState {
  machines: Machine[] | null;
  jobs: Job[];
  /** (step 27) the Galaxia homes started on machines, by machine: read apart (each asked there), never waited on */
  servers: Record<string, Server>;
  /** why they couldn't be read, or what was just refused */
  error: string;
  /** the add form shown */
  adding: boolean;
  /** (step 27.2) a window opened that the browser would not show as a tab: its address, shown as a link */
  opened: { machine: string; url: string } | null;
}

export const useMachines = create<MachinesState>()(() => ({
  machines: null,
  jobs: [],
  servers: {},
  error: "",
  adding: false,
  opened: null,
}));
const set = useMachines.setState;

/** How often the page reads again while a job runs, in ms. */
export const WATCH = 1000;
let watching = 0;
let shown = false;

const said = (e: unknown): string => String((e as Error)?.message || e);

/** Everything read again: the machines, what is known of each, the jobs -- and again in WATCH ms while one runs. */
export async function load(): Promise<void> {
  const g = galaxia();
  void loadServers();
  try {
    const [listed, details, jobs, running] = await Promise.all([
      g.machines.list() as Promise<unknown> as Promise<Listed[]>,
      g.system.machines.details() as Promise<unknown> as Promise<Details[]>,
      g.system.machines.jobs() as Promise<unknown> as Promise<Job[]>,
      agentsRunning(),
    ]);
    set({ machines: machinesOf(listed || [], details || [], running), jobs: jobs || [] });
    if ((jobs || []).some((j) => j.state === "running")) watch();
  } catch (e) {
    set({ error: `Couldn't read the machines: ${said(e)}` });
  }
}

/** The agents running on each machine (model.ts's runningOn), read now; none known where they can't be read. */
async function agentsRunning(): Promise<Record<string, string[]>> {
  const g = galaxia();
  try {
    const [home, found] = await Promise.all([
      g.system.home.read({ topics: ["instances", "gatherers"] }) as Promise<unknown> as Promise<
        Parameters<typeof runningOn>[0]
      >,
      g.system.apps.list() as Promise<unknown> as Promise<{ apps?: Parameters<typeof runningOn>[1] }>,
    ]);
    return runningOn(home || {}, found?.apps || []);
  } catch {
    return {};
  }
}

// read again in WATCH ms, once (the next load sets it again while a job still runs)
function watch(): void {
  if (watching || !shown) return;
  watching = window.setTimeout(() => {
    watching = 0;
    void load();
  }, WATCH);
}

/** The page shown (read, and followed while a job runs) or not (no longer read). */
export function showing(on: boolean): void {
  shown = on;
  if (on) void load();
  else if (watching) {
    window.clearTimeout(watching);
    watching = 0;
  }
}

/** Everything read again, if the page is shown (Settings shown again: its tab come back to). */
export function again(): void {
  if (shown) void load();
}

/** The Galaxia homes started on machines (step 27), read apart: each is asked on its machine, which may take seconds,
 * and nothing else waits for it. Not read: none shown (an older platform has no such call). */
async function loadServers(): Promise<void> {
  try {
    const got = (await galaxia().system.machines.servers()) as unknown as Server[];
    set({ servers: Object.fromEntries((got || []).map((s) => [s.machine, s])) });
  } catch {
    // (none shown)
  }
}

/** A window onto the Galaxia home on machine `name` (step 27.2): opened (machines.connect), then shown -- in the
 * desktop app a window of its own, in a browser a tab; the browser refusing a tab, its address kept to show as a
 * link. Refused: said. */
export async function connect(name: string): Promise<void> {
  try {
    const got = (await galaxia().system.machines.connect(name)) as unknown as { url: string };
    const shown = window.open(`${got.url}/`, "_blank");
    set({ error: "", opened: shown ? null : { machine: name, url: `${got.url}/` } });
  } catch (e) {
    set({ error: `Couldn't connect to Galaxia on ${name}: ${said(e)}` });
  }
}

/** A Galaxia home started on machine `name` (step 27): its job started, followed from then on. Refused: said. */
export async function serve(name: string): Promise<void> {
  try {
    await galaxia().system.machines.serve(name);
    set({ error: "" });
  } catch (e) {
    set({ error: `Couldn't start Galaxia on ${name}: ${said(e)}` });
  }
  await load();
}

/** The Galaxia home started on machine `name` stopped: its job started. */
export async function unserve(name: string): Promise<void> {
  try {
    await galaxia().system.machines.unserve(name);
    set({ error: "" });
  } catch (e) {
    set({ error: `Couldn't stop Galaxia on ${name}: ${said(e)}` });
  }
  await load();
}

/** (step 27.3) This machine lent to the Galaxia home on machine `name` (machines.lend): its job started, followed
 * from then on. Refused: said. */
export async function lend(name: string): Promise<void> {
  try {
    await galaxia().system.machines.lend(name);
    set({ error: "" });
  } catch (e) {
    set({ error: `Couldn't let Galaxia on ${name} run apps here: ${said(e)}` });
  }
  await load();
}

/** (step 27.3) This machine taken back from the Galaxia home on machine `name` (machines.unlend): what it ran here
 * ended at once, the rest a job. Refused: said. */
export async function unlend(name: string): Promise<void> {
  try {
    await galaxia().system.machines.unlend(name);
    set({ error: "" });
  } catch (e) {
    set({ error: `Couldn't take this machine back from Galaxia on ${name}: ${said(e)}` });
  }
  await load();
}

/** A machine added, as the form says: its job started (followed from then on), the form closed. Refused: said. */
export async function add(kind: Kind, values: Record<string, string>): Promise<boolean> {
  const [name, k, options] = createArgs(kind, values);
  try {
    await galaxia().system.machines.create(name, k, options);
    set({ error: "", adding: false });
    await load();
    return true;
  } catch (e) {
    set({ error: `Couldn't add ${name}: ${said(e)}` });
    return false;
  }
}

/** A machine Galaxia added removed, with what adding it made: its job started. */
export async function remove(name: string): Promise<void> {
  try {
    await galaxia().system.machines.delete(name);
    set({ error: "" });
  } catch (e) {
    set({ error: `Couldn't remove ${name}: ${said(e)}` });
  }
  await load();
}

/** What job `job` asks, answered: copy into the folder there, into another (`folder`, a full path there), or not. */
export async function answer(job: string, choice: "into" | "other" | "skip", folder?: string): Promise<void> {
  try {
    await galaxia().system.machines.answer(job, choice, folder ? { folder } : {});
    set({ error: "" });
  } catch (e) {
    set({ error: said(e) });
  }
  await load();
}

/** The add form shown, or closed. */
export const openForm = (on: boolean): void => set({ adding: on, error: "" });
