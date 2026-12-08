// ACCESS (application_layer/server/access.py): which app instances an agent may use, checked at every call (the
// gateway's, an app's call) -- not by what the agent was given when it started, which is only what it was told then.
//
// Two ways in, as each app's manifest says (`access`), and a third for a coordinator agent:
//
//     task     the agent and the instance are in the same task (tasks.ts): an item each, of one task
//     group    the instance is of the agent's group (an app all of whose agents share, as Notes' one notebook)
//     lead     the agent is its group's coordinator agent: every instance of its group -- one the user started
//              (`coordinatesGroup`), not a lead (step 26: an actor made the coordinator agent of its subagents' folder,
//              its row marked `lead` by relationships.ts's `marked`), which keeps the ordinary actor's access
//
// And one for an executor's window (the [executor] role, step 23): the window that runs the agent's machine tools, as
// serving.ts's executor rule picks it (`executorOf`, handed in) -- its own executor (step 25) or its Local executor,
// in no task of its.
//
// Nothing else gives access: an agent attached to an instance outside its task (what `task_links.link` once made when
// an agent used an app another task held) is detached when its group is read (task_links.ts's `onLoad`).
//
//     why(row, instance)          why the session `row` may use `instance` -- "your task 'Trip plan'", "your group",
//                                 "you coordinate this group" -- else null
//     usable(row, app)            the instances it may use now (of `app`), each with why: [[Instance, why]]
//     holders(gatherer, app)      the tasks of the group holding an instance of a "task" app: for a refusal to name
//     taskLabel(gatherer, tid)    what a task is called, for an agent to read: its name, else "task:<id>"
//
// What an agent was told of changes to these is SETTLED here too (`settle`): the instances each agent of a group may
// use through its task, kept per group since last settled; each one gained or lost, or renamed, told to the agent in
// its conversation -- a message from "Apps" it reads before its next call -- and kept as an `app_access` record in its
// channel. A group's app is never told: every agent of the group may use it, always; nor is an agent that has had no
// model call yet (`started`), which is given what it may use as it starts -- nor an app for every agent (access "all"). The first settle of a group after the
// platform starts only takes note.
import { ALL, NO_TASK } from "@galaxia/protocol";
import { HOME_GROUP as HOME } from "../../interfaces/apps.ts";
import { sortedStrings } from "../../shared/order.ts";
import { channelsOf, coordinatesGroup } from "../../interfaces/agents.ts";
import type { Agents, Row } from "../agent_calls.ts";
import type { Host, Instance } from "../apps_seen.ts";
import { appItem, appOf, type GroupTasks, type Tasks } from "../tasks.ts";

export const GROUP = "group";
export const TASK = "task";
export const LEAD_WHY = "you coordinate this group";
export const GROUP_WHY = "your group";
/** (1.13) Why an agent may use an app for every agent (access "all"): it is one. */
export const ALL_WHY = "every agent";
/** Why an agent may use the window that runs its machine tools (serving.ts's executor rule), where nothing else lets
 * it: its own executor or its Local executor, in no task of its. */
export const EXECUTOR_WHY = "your executor";
export const STREAM = "Apps"; // the stream an access change is told in, as the agent reads it
export const AUTHOR = "ag";
// The channels a session is known by (its own, and the one it was started under: a codex session's), and whether it
// is its group's coordinator agent (every instance of its group): interfaces/agents.ts's, as agents/' tools read them.
export { channelsOf, coordinatesGroup };

type Told = Map<string, [string, string, string]>; // instance id -> [app, its name, as shown]

export class Access {
  /** group -> channel -> what it was told it may use */
  private told = new Map<string, Map<string, Told>>();

  private host: () => Host | null;
  private tasks: Tasks;
  private agents: Agents;
  private executorOf: (row: Row, known: GroupTasks) => Instance | null;

  /** `executorOf`: the window that runs the machine tools of the agent of a row, as held (serving.ts's rule). */
  constructor(
    host: () => Host | null,
    tasks: Tasks,
    agents: Agents,
    executorOf: (row: Row, known: GroupTasks) => Instance | null = () => null,
  ) {
    this.host = host;
    this.tasks = tasks;
    this.agents = agents;
    this.executorOf = executorOf;
  }

  private manifest(app: string) {
    return this.host()?.app(app) ?? null;
  }

  /** What task `tid` is called: its name, quoted, else "task:<id>", as platform_ls names it (`known`: the group's
   * tasks, read already). */
  taskLabel(gatherer: string, tid: number | null, known?: GroupTasks): string {
    const got = known ?? this.tasks.of(gatherer);
    const name = got.tasks.find((t) => t.id === tid)?.name ?? "";
    return name ? `'${name}'` : `task:${tid === null ? "None" : tid}`;
  }

  /** "your task 'Trip plan'", or "your task (task:3)" for one with no name. */
  yourTask(gatherer: string, tid: number | null, known?: GroupTasks): string {
    const label = this.taskLabel(gatherer, tid, known);
    return label.startsWith("'") ? `your task ${label}` : `your task (${label})`;
  }

  /** Why the session `row` may use `instance` (module doc), else null. `known`: its group's tasks, read already. */
  why(row: Row, instance: Instance, known?: GroupTasks): string | null {
    const g = row.gatherer as string;
    const m = this.manifest(instance.app);
    if (m !== null && m.access === ALL && instance.gatherer === HOME) return ALL_WHY; // (1.14: its one instance)
    if (!g || instance.gatherer !== g) return null;
    if (m === null) return null;
    if (coordinatesGroup(row)) return LEAD_WHY;
    const got = known ?? this.tasks.of(g);
    const mine = channelsOf(row)
      .map((c) => got.tasked[c])
      .find((t) => t !== undefined);
    if (mine !== undefined && got.tasked[appItem(instance.id)] === mine) return this.yourTask(g, mine, got);
    if (m.access === GROUP) return GROUP_WHY;
    if (m.executor && this.executorOf(row, got)?.id === instance.id) return EXECUTOR_WHY;
    return null;
  }

  /** The session a channel is (its own id, or the one it was started under), else one known only by its channel. */
  async rowOf(gatherer: string, channel: string): Promise<Row> {
    const rows = await this.agents.sessions();
    return rows.find((r) => channel && channelsOf(r).includes(channel)) ?? { gatherer, session_id: channel };
  }

  /** Whether the agent calling ({gatherer, channel}) may use `instance` (at every call). */
  async mayUse(instance: Instance, caller: { gatherer: string; channel: string | null }): Promise<boolean> {
    return !!caller.channel && this.why(await this.rowOf(caller.gatherer, caller.channel), instance) !== null;
  }

  /** The instances the session `row` may use now (of `app`), as they were opened, each with why. */
  async usable(row: Row, app: string | null = null): Promise<[Instance, string][]> {
    const host = this.host();
    if (!host || !row.gatherer) return [];
    const g = String(row.gatherer);
    const known = this.tasks.of(g);
    const out: [Instance, string][] = [];
    for (const i of await host.instancesOf(g, app)) {
      const w = this.why(row, i, known);
      if (w) out.push([i, w]);
    }
    return out;
  }

  /** The tasks of `gatherer` that hold an instance of `app`, as taskLabel words them; "on its own" for one in none. */
  async holders(gatherer: string, app: string): Promise<string[]> {
    const host = this.host();
    if (!host) return [];
    const known = this.tasks.of(gatherer);
    return (await host.instancesOf(gatherer, app)).map((i) => {
      const tid = known.tasked[appItem(i.id)];
      return tid !== undefined
        ? `${this.shown(i)} in ${this.taskLabel(gatherer, tid, known)}`
        : `${this.shown(i)} on its own`;
    });
  }

  /** An instance as an agent reads it: its app's label, its name (the user's, else its title), and its id. */
  shown(instance: Instance): string {
    const m = this.manifest(instance.app);
    const label = m !== null ? m.label : instance.app;
    const name = instance.name || instance.title;
    return name ? `${label} '${name}' (id ${instance.id})` : `${label} (id ${instance.id})`;
  }

  // ---- what agents were told: settled

  /** {channel: {instance id: [app, its name, as shown]}}: what each agent in a task of `gatherer` may use through its
   * task -- the instances of "task" apps in it. Its group's apps, which every agent may use anyway, are left out. */
  async throughTasks(gatherer: string): Promise<Map<string, Told>> {
    const host = this.host();
    if (!host) return new Map();
    const known = this.tasks.of(gatherer);
    const byTask = new Map<number, string[]>();
    for (const [item, tid] of Object.entries(known.tasked))
      if (appOf(item) === null) {
        if (!byTask.has(tid)) byTask.set(tid, []);
        (byTask.get(tid) as string[]).push(item);
      }
    const out = new Map<string, Told>();
    for (const cs of byTask.values()) for (const c of cs) out.set(c, new Map());
    for (const i of await host.instancesOf(gatherer)) {
      const m = this.manifest(i.app);
      const tid = known.tasked[appItem(i.id)];
      if (m === null || NO_TASK.includes(m.access) || m.executor || tid === undefined) continue; // (an executor: never told)
      for (const c of byTask.get(tid) ?? []) (out.get(c) as Told).set(i.id, [i.app, i.name, this.shown(i)]);
    }
    return out;
  }

  /** What the agents of `gatherer` may use through their tasks compared with what they were last told (module doc):
   * each change told (`tell(channel, text, record)`; none: the host's `tellAgent`) -> [[channel, text]] told. The
   * first settle of a group only takes note. */
  async settle(
    gatherer: string,
    tell?: (channel: string, text: string, record: Row) => Promise<void> | void,
  ): Promise<[string, string][]> {
    if (!this.host() || !gatherer) return [];
    const now = await this.throughTasks(gatherer); // read first: a group's first read settles it too
    const was = this.told.get(gatherer);
    this.told.set(gatherer, now);
    if (was === undefined) return [];
    const known = this.tasks.of(gatherer);
    const told: [string, string][] = [];
    for (const c of sortedStrings(new Set([...now.keys(), ...was.keys()]))) {
      const before = was.get(c) ?? new Map();
      const after = now.get(c) ?? new Map();
      if (!same(before, after) && !(await this.started(gatherer, c))) continue;
      const tid = known.tasked[c];
      const where = tid !== undefined ? this.yourTask(gatherer, tid, known) : "your task";
      for (const iid of sortedStrings(new Set([...before.keys(), ...after.keys()]))) {
        let text: string;
        let record: Row;
        let app: string;
        if (after.has(iid) && !before.has(iid)) {
          const [a, , said] = after.get(iid) as [string, string, string];
          app = a;
          text =
            `You can now use ${said}: it is in ${where}. Its tools and instructions: apps_help ${a}; call ` +
            `its tools with apps_call (instance ${iid}) until your next start lists them by name.`;
          record = { can: true, why: where };
        } else if (before.has(iid) && !after.has(iid)) {
          const [a, , said] = before.get(iid) as [string, string, string];
          app = a;
          text = `You can no longer use ${said}: it is not in your task now.`;
          record = { can: false };
        } else if ((before.get(iid) as string[])[1] !== (after.get(iid) as string[])[1]) {
          const [a, , said] = after.get(iid) as [string, string, string];
          app = a;
          text = `${(before.get(iid) as string[])[2]} is now called: ${said}.`;
          record = { can: true, renamed: true };
        } else continue;
        const full = { ...record, group: gatherer, app, instance: iid };
        if (tell) await tell(c, text, full);
        else await this.host()?.tellAgent(gatherer, c, text, full);
        told.push([c, text]);
      }
    }
    return told;
  }

  /** Whether an agent has had a model call (AgentAPI's `has_calls`): one that has not is given what it may use when
   * it starts, and told nothing before -- a message in its channel would make it a conversation before its first. */
  async started(gatherer: string, channel: string): Promise<boolean> {
    try {
      return !!(await this.agents.hasCalls(channel, gatherer));
    } catch {
      return false;
    }
  }

  /** The agents `channels` moved from the group `gatherer` to `to`, their tasks with them (application.ts): what each
   * was told it may use carried along -- `to`'s from now on, where `to` has been settled (its first settle only takes
   * note) -- so a settle of either group after tells each only what changed for it, not the instances of its task,
   * which moved with it, lost and found again. Each by every channel its session is known by. */
  async moved(gatherer: string, to: string, channels: Iterable<string>): Promise<void> {
    const gone = new Set(channels);
    for (const row of await this.agents.sessions().catch(() => [] as Row[]))
      if (channelsOf(row).some((c) => gone.has(c))) for (const c of channelsOf(row)) gone.add(c);
    const was = this.told.get(gatherer);
    const now = this.told.get(to);
    if (was === undefined) return;
    for (const c of sortedStrings(gone)) {
      const mine = was.get(c);
      was.delete(c);
      if (mine !== undefined && now !== undefined) now.set(c, mine);
    }
  }

  /** What was told, forgotten (tests). */
  forget(): void {
    this.told.clear();
  }
}

function same(a: Told, b: Told): boolean {
  if (a.size !== b.size) return false;
  for (const [k, v] of a) if (JSON.stringify(b.get(k)) !== JSON.stringify(v)) return false;
  return true;
}
