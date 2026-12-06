// Settings' Machines' state (MachinesPage.tsx draws it): the machines (the public machines.list: the home first, each
// reachable or not), what is known of each and the adds and removes under way (the system tier's machines.details and
// machines.jobs, `manage_apps`: the machines service's own work, passed through by the platform), the agents running on
// each (step 25.3: the home's open instances and groups, home.read, and the apps found, apps.list) -- read when the page
// is shown, and again each second while a job runs, until none does. Adding, removing and answering what a job asks
// are the system tier's machines.create, delete and answer. (Step 25's "Trouble") A machine that is down: read again
// every TROUBLE_WATCH ms while shown, tried again now (machines.retry), or handed to a new actor to diagnose
// (diagnose.ts's brief, given as Settings' own message).
import { create } from "zustand";
import { galaxia } from "../galaxia";
import { brief, DIAGNOSE, fieldsOf, startOf, type HomeRead } from "./diagnose";
import { createArgs, machinesOf, runningOn, troubled, type Kind } from "./model";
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
  /** (Step 25's "Trouble") the machines being tried again now, and the one whose diagnosing actor is starting */
  retrying: string[];
  diagnosing: string | null;
}

export const useMachines = create<MachinesState>()(() => ({
  machines: null,
  jobs: [],
  servers: {},
  error: "",
  adding: false,
  opened: null,
  retrying: [],
  diagnosing: null,
}));
const set = useMachines.setState;

/** How often the page reads again while a job runs, in ms. */
export const WATCH = 1000;
/** (Step 25's "Trouble") and while a machine is down: its state, and when it is tried next, kept current */
export const TROUBLE_WATCH = 5000;
/** how long a machine tried again now is read again for, until that try has ended, in ms */
export const RETRY_WAIT = 20000;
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
    const machines = machinesOf(listed || [], details || [], running);
    set({ machines, jobs: jobs || [] });
    if ((jobs || []).some((j) => j.state === "running")) watch();
    else if (machines.some(troubled)) watch(TROUBLE_WATCH);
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

// read again in `ms`, once (the next load sets it again while a job still runs, or a machine is down)
function watch(ms = WATCH): void {
  if (watching || !shown) return;
  watching = window.setTimeout(() => {
    watching = 0;
    void load();
  }, ms);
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

/** (Step 25's "Trouble") Machine `name`'s link tried again now (machines.retry), then read again until that try has
 * ended -- its tries counted on and its next try set, or it is up -- or RETRY_WAIT ms on. Refused: said. */
export async function retry(name: string): Promise<void> {
  const of = () => useMachines.getState().machines?.find((m) => m.name === name);
  const before = of()?.tries ?? 0;
  set({ retrying: [...useMachines.getState().retrying, name], error: "" });
  try {
    await galaxia().system.machines.retry(name);
    const end = Date.now() + RETRY_WAIT;
    while (Date.now() < end) {
      await load();
      const m = of();
      if (!m || m.state === "reachable" || (m.next && (m.tries ?? 0) > before)) break;
      await new Promise((ok) => setTimeout(ok, 500));
    }
  } catch (e) {
    set({ error: `Couldn't try ${name} again: ${said(e)}` });
  } finally {
    set({ retrying: useMachines.getState().retrying.filter((x) => x !== name) });
  }
}

/** (Step 25's "Trouble") Machine `name` handed to a new actor to find what's wrong and fix it: an actor on its own (in
 * no folder) under the group the list head's "+" would pick, in Galaxia's home folder, on the default harness --
 * agents.create -- given diagnose.ts's brief as Settings' own message (agents.send's `said`: its kind "diagnose",
 * not the user's words), and shown. Refused, or none can start on its own here: said. */
export async function diagnose(name: string): Promise<void> {
  const all = useMachines.getState().machines || [];
  const m = all.find((x) => x.name === name);
  if (!m) return;
  const g = galaxia().system;
  set({ diagnosing: name, error: "" });
  try {
    const here = all.find((x) => x.local)?.home || null; // (Galaxia's home folder: This Mac's `home`)
    const where = startOf((await g.home.read()) as unknown as HomeRead, here);
    if (!where) {
      set({ error: `Couldn't start an actor to diagnose ${name}: this home can't start an actor on its own.` });
      return;
    }
    const s = (await g.agents.create(where.group, { cwd: where.cwd, alone: true })) as unknown as {
      session_id: string;
      gatherer: string;
    };
    // (the system tier's send, a first party app's with `chat`, takes the app's own message as `said`)
    const said = { kind: DIAGNOSE, fields: fieldsOf(m), by_user: false };
    await g.agents.send(s.session_id, brief(m, all), { said, group: s.gatherer });
    await g.layout.show(s.gatherer, s.session_id, { focus: true });
  } catch (e) {
    set({ error: `Couldn't start an actor to diagnose ${name}: ${said(e)}` });
  } finally {
    set({ diagnosing: null });
  }
}

/** The add form shown, or closed. */
export const openForm = (on: boolean): void => set({ adding: on, error: "" });
