// TASK LINKS (application_layer/server/task_links.py): attachment follows a task's membership (tasks.ts). Within a
// task every agent is attached to every app -- given its tools, told what the reader does in it (the host's
// `attach`) -- so an item joining a task attaches it to the task's others, and one leaving it detaches it from them.
// Each change of the tasks goes through here (`change`), which attaches and detaches what the change asks, and has the
// page told (`ring`).
//
// What else puts an app and an agent together, here too:
//
//     link(g, instance, channel, move)   an agent to be attached to an app's instance: the app, in no task, put in the
//                                        agent's -- a task of the two, the agent in none -- else the agent, in none,
//                                        put in the app's; both in tasks already, the agent moved to the app's only
//                                        when `move` (the reader's own attaching, from the app's panel), else nothing:
//                                        an agent is attached only to the apps of its task (access.ts) -> whether the
//                                        two are in one task now, attached. Its task changed first, so whoever hears
//                                        of the attaching finds it there
//     unlink(g, instance, channel)       an agent detached from an app by the reader: in its task, taken out of it (and
//                                        so detached from every app of it), else only detached
//     closed(g, instance)                an app's instance closed: out of its task
//     onLoad(g)                          the host's records of a gatherer read: a gatherer agent's attachments dropped
//                                        (kept before it was attached to none); once, the items sharing an app made
//                                        one task (tasks.ts's `group`), what was kept before apps were items; and
//                                        every attachment of an agent to an app outside its task dropped -- what
//                                        `link` once made of an agent using an app another task held -- the agent
//                                        told, when it could use it only so (access.ts)
//
// Each change of the tasks has what the agents may use through them settled after (access.ts's `settle`): an agent
// gaining or losing an app's instance is told.
//
// AN AGENT'S OWN EXECUTOR GOES WITH IT (step 25: the executor's window opened for one agent alone, its `agent`): after
// every change of the tasks (`change`), each own executor whose agent or itself changed task is put where its agent
// is -- in its agent's task; its agent in none, the two a task of their own again, where its agent is filed (as it
// started) -- but a coordinator agent's, its agent in none, in none (`follow`). So it follows its agent
// whatever moved it: the list's "+" and drags (relationships.ts's taskChange), an app attaching or detaching it
// (`link`, `unlink`), a group's items made one task. As its group's records are read (`onLoad`), each one left apart
// from its agent -- before this rule -- is put back so. And a task of an agent and its own executors alone is as none
// for `link`: the agent joins the app's task, as one in none does.
//
// An instance of an app every agent of its group may use (its manifest's `access = "group"`) is in no task either
// (`taskable`): a task would mean nothing for it. One found in a task -- put there before this rule -- is taken out of
// it as its group is read (`onLoad`).
//
// An app the user adds to an actor or a task is put in its task only when that is what adding it does (app_policy:
// "join"; not "folder", opened at the actor's directory beside the task, nor "no"): the tasks route refuses one that
// isn't (`keptOut`), and an app opened for an actor is only opened. An app starting its own agent is one task with it
// (`link`, from apps' own agents) whatever it says.
//
// A gatherer's own agent (a coordinator: AgentAPI's COORDINATOR role) is attached to no app (`attachable`, the host's
// check): it reaches every app without. It may share a task with apps -- shown together, as the reader added them to
// it -- but never with another agent (relationships.ts's `taskChange` refuses that); in one, it is attached to none of
// its apps all the same (`sync` passes it by). Not a lead (step 26, leads.ts: an actor made the coordinator agent of
// its subagents' folder while it ran, its session's row marked so: `coordinatesGroup`), which keeps its task, and its
// place in the list, as the actor it was.
import type { Access } from "./access.ts";
import { channelsOf, coordinatesGroup, GROUP } from "./access.ts";
import type { Agents, Row } from "../agent_calls.ts";
import type { AppPolicy } from "./placing.ts";
import type { Host } from "../apps_seen.ts";
import { appItem, appOf, type Tasks } from "../tasks.ts";
import { textOf } from "../../shared/text.ts";

/** (step 25) An agent's own executor window, as `follow` takes it with its agent: its item ("app:<id>"), its agent's
 * channels (the one it was opened for first, then the other its session is known by), and whether that agent is its
 * group's coordinator agent. */
type OwnExecutor = { item: string; channels: string[]; coordinator: boolean };

export class TaskLinks {
  private host: () => Host | null;
  private tasks: Tasks;
  private access: Access;
  private policy: AppPolicy;
  private agents: Agents;
  private ring: () => void;

  constructor(
    host: () => Host | null,
    tasks: Tasks,
    access: Access,
    policy: AppPolicy,
    agents: Agents,
    ring: () => void,
  ) {
    this.host = host;
    this.tasks = tasks;
    this.access = access;
    this.policy = policy;
    this.agents = agents;
    this.ring = ring;
  }

  private rows(): Promise<Row[]> {
    return this.agents.sessions();
  }

  /** Whether `channel` is a gatherer's own agent's (a lead's is not: its row marked). */
  async coordinator(channel: string): Promise<boolean> {
    return (await this.rows()).some(
      (r) => coordinatesGroup(r) && (channel === r.session_id || channel === r.started_as),
    );
  }

  /** Whether the agent `channel` may be attached to an app (the host's `attachable`): any but a gatherer's own. */
  async attachable(_gatherer: string, channel: string): Promise<boolean> {
    return !(await this.coordinator(channel));
  }

  /** The attachments made to follow the change from `before` to `after` ({item: task id}): each agent and app now in
   * one task attached, each that were in one and are no longer detached -> {channel: [instance ids attached]}. Those
   * whose task did not change are left as they are. No apps hosted: nothing. */
  async sync(
    gatherer: string,
    before: Record<string, number>,
    after: Record<string, number>,
  ): Promise<Record<string, string[]>> {
    const host = this.host();
    if (!host) return {};
    const keys = new Set([...Object.keys(before), ...Object.keys(after)]);
    const changed = new Set([...keys].filter((x) => before[x] !== after[x]));
    const near = new Set(changed);
    for (const x of changed)
      for (const m of [before, after])
        if (m[x] !== undefined) for (const [y, t] of Object.entries(m)) if (t === m[x]) near.add(y);
    const attached: Record<string, string[]> = {};
    const agents = [...near].filter((y) => appOf(y) === null).sort(cmpStr);
    const apps = [...near].filter((y) => appOf(y) !== null).sort(cmpStr);
    for (const c of agents) {
      if (await this.coordinator(c)) continue; // it reaches every app without being attached (module doc)
      for (const a of apps) {
        if (!changed.has(c) && !changed.has(a)) continue;
        const now = after[c] !== undefined && after[c] === after[a];
        const was = before[c] !== undefined && before[c] === before[a];
        const iid = appOf(a) as string;
        try {
          if (now && !was) {
            await host.attach(gatherer, iid, c, "task");
            (attached[c] ??= []).push(iid);
          } else if (was && !now) await host.detach(gatherer, iid, c, "task");
        } catch (err) {
          if ((err as Error)?.name === "AppError") continue; // its instance closed meanwhile: nothing to attach
          throw err;
        }
      }
    }
    return attached;
  }

  /** `fn()`, a change of the gatherer's tasks (tasks.ts), each agent's own executor put where its agent is then
   * (`follow`), the attachments made to follow it (`sync`), the page told -> [what `fn` returned, the attachments
   * made]. */
  async change<T>(gatherer: string, fn: () => T): Promise<[T, Record<string, string[]>]> {
    const host = this.host();
    if (host) await host.instancesOf(gatherer); // its records read first: what its agents may use, noted
    const owned = await this.ownExecutors(gatherer);
    const before = { ...this.tasks.of(gatherer).tasked };
    const got = fn();
    this.follow(gatherer, owned, before);
    const attached = await this.sync(gatherer, before, { ...this.tasks.of(gatherer).tasked });
    this.ring();
    await this.access.settle(gatherer);
    return [got, attached];
  }

  /** Whether `item` may be put in a task: an actor (a gatherer's own agent too, with apps alone: module doc), or an
   * instance of an app whose manifest says `access = "task"` -- not one every agent of its group may use (module doc).
   * An instance this host doesn't know, or of an app it can't find: as a task app's. */
  async taskable(_gatherer: string, item: string): Promise<boolean> {
    const iid = appOf(item);
    if (iid === null) return true;
    const host = this.host();
    if (!host) return true;
    const inst = host.held(iid);
    const hosted = inst ? host.app(inst.app) : null;
    return hosted === null || hosted.access !== GROUP;
  }

  /** Of `items`, those that may not be put in a task (`taskable`). */
  async untaskable(gatherer: string, items: Iterable<unknown>): Promise<string[]> {
    const out: string[] = [];
    for (const x of items) if (!(await this.taskable(gatherer, String(x)))) out.push(String(x));
    return out;
  }

  /** Of `items`, the apps' instances that adding to an actor or a task doesn't put in it ("folder" or "no"), by their
   * apps' labels. */
  keptOut(gatherer: string, items: Iterable<unknown>): string[] {
    const host = this.host();
    const out: string[] = [];
    for (const raw of items) {
      const x = String(raw);
      const iid = appOf(x);
      if (iid !== null && ![null, "join"].includes(this.policy.ofItem(host, gatherer, x))) {
        const inst = host?.held(iid);
        const app = inst ? host?.app(inst.app) : null;
        out.push(app ? app.label : x);
      }
    }
    return out;
  }

  /** An agent to be attached to an app's instance (module doc) -> whether they are in one task now, attached. An app
   * every agent of the group may use: never (it is in no task), whoever asks. */
  async link(gatherer: string, instance: string, channel: string, move = false): Promise<boolean> {
    if (!channel || (await this.coordinator(channel)) || !(await this.taskable(gatherer, appItem(instance))))
      return false;
    const item = appItem(instance);
    const has = this.tasks.of(gatherer).tasked;
    let mine = await this.taskOf(has, channel);
    const its = has[item] ?? null;
    if (mine !== null && mine !== its && (await this.withOwnAlone(gatherer, has, mine, channel))) mine = null; // none
    if (its !== null && mine === its) {
      await this.host()?.attach(gatherer, instance, channel, "task");
      return true;
    }
    if (its === null) await this.change(gatherer, () => this.tasks.add(gatherer, channel, [item]));
    else if (mine === null || move) await this.change(gatherer, () => this.tasks.add(gatherer, item, [channel]));
    else return false;
    return true;
  }

  /** (step 25) The agents' own executor windows held in `gatherer` -- each an [executor] app's instance opened for one
   * agent, its `agent` -- with its agent's channels and whether it is the group's coordinator agent. One whose agent no
   * session of the group is (another group's now, or none) is left out: it has no agent here to go with. */
  private async ownExecutors(gatherer: string): Promise<OwnExecutor[]> {
    const host = this.host();
    if (!host) return [];
    const held = host
      .heldOf(gatherer)
      .map(([i]) => i)
      .filter((i) => !!i.agent && !!host.app(i.app)?.executor);
    if (!held.length) return [];
    const rows = await this.rows().catch(() => [] as Row[]);
    const owned: OwnExecutor[] = [];
    for (const i of held) {
      const agent = String(i.agent);
      const row = rows.find((r) => channelsOf(r).includes(agent));
      if (row === undefined || textOf(row.gatherer) !== gatherer) continue;
      const channels = [agent, ...channelsOf(row).filter((c) => c !== agent)];
      owned.push({ item: appItem(i.id), channels, coordinator: coordinatesGroup(row) });
    }
    return owned;
  }

  /** (step 25) Each agent's own executor of `owned` put where its agent is (module doc): in its agent's task (a
   * coordinator agent's too, in a task of apps); its agent in none, the two a task of their own again, where its agent
   * is filed -- a coordinator agent's, in none. Those whose agent or itself changed task since `before` (`change`'s: the tasks before the change just made);
   * `before` null: every one (`onLoad`'s) -> how many were put. */
  private follow(gatherer: string, owned: readonly OwnExecutor[], before: Record<string, number> | null): number {
    const taskOfAgent = (tasked: Record<string, number>, o: OwnExecutor) =>
      o.channels.map((c) => tasked[c]).find((t) => t !== undefined);
    let now = this.tasks.of(gatherer).tasked;
    let put = 0;
    for (const o of owned) {
      const its = now[o.item];
      if (before !== null && before[o.item] === its && taskOfAgent(before, o) === taskOfAgent(now, o)) continue;
      const lead = o.channels.find((c) => now[c] !== undefined);
      if (lead !== undefined ? now[lead] === its : o.coordinator && its === undefined) continue; // where it belongs
      if (lead === undefined && o.coordinator) this.tasks.takeOut(gatherer, [o.item]);
      else this.tasks.add(gatherer, lead ?? this.tasks.keptAs(o.channels), [o.item]);
      now = this.tasks.of(gatherer).tasked;
      put++;
    }
    return put;
  }

  /** (step 25) Whether task `tid` (of `has`, the group's tasks) holds the agent `channel` and its own executors alone
   * -- the task of the two it started in: as none, for `link`. */
  private async withOwnAlone(
    gatherer: string,
    has: Record<string, number>,
    tid: number,
    channel: string,
  ): Promise<boolean> {
    const own = (await this.ownExecutors(gatherer)).filter((o) => o.channels.includes(channel));
    if (!own.length) return false;
    const its = new Set([...own[0].channels, ...own.map((o) => o.item)]);
    return Object.entries(has).every(([x, t]) => t !== tid || its.has(x));
  }

  /** A channel and the other its session is known by (its own id, the one it was started under). */
  private async aliases(channel: string): Promise<string[]> {
    const row = (await this.rows()).find((r) => channel === r.session_id || channel === r.started_as);
    return row ? channelsOf(row) : [channel];
  }

  private async taskOf(has: Record<string, number>, channel: string): Promise<number | null> {
    for (const c of await this.aliases(channel)) if (c in has) return has[c];
    return null;
  }

  /** An agent detached from an app by the reader (module doc). */
  async unlink(gatherer: string, instance: string, channel: string): Promise<void> {
    const has = this.tasks.of(gatherer).tasked;
    const tid = has[channel];
    if (tid !== undefined && has[appItem(instance)] === tid) {
      await this.change(gatherer, () => this.tasks.takeOut(gatherer, [channel]));
      return;
    }
    await this.host()?.detach(gatherer, instance, channel);
  }

  /** An app's instance closed: out of its task (its agents detached already, by the host). */
  closed(gatherer: string, instance: string): void {
    const item = appItem(instance);
    if (this.tasks.taskOf(gatherer, item) !== null) {
      this.tasks.takeOut(gatherer, [item]);
      this.ring();
    }
  }

  /** A gatherer's records read: its own agent's attachments dropped; once, the items sharing an app made one task;
   * every attachment outside a task dropped (module doc). */
  async onLoad(gatherer: string): Promise<void> {
    const host = this.host();
    if (!host) return;
    const lead: [string, string][] = [];
    for (const [i, cs] of host.heldOf(gatherer))
      for (const c of [...cs].sort(cmpStr)) if (await this.coordinator(c)) lead.push([i.id, c]);
    for (const [i, c] of lead)
      try {
        await host.detach(gatherer, i, c, "platform");
      } catch (err) {
        if ((err as Error)?.name !== "AppError") throw err;
      }
    if (!this.tasks.grouped(gatherer)) {
      const links: string[][] = [];
      for (const [i, cs] of host.heldOf(gatherer)) {
        if (!(await this.taskable(gatherer, appItem(i.id)))) continue; // a group's app ties no one together
        const agents: string[] = [];
        for (const c of [...cs].sort(cmpStr)) if (!(await this.coordinator(c))) agents.push(c);
        links.push([appItem(i.id), ...agents]);
      }
      await this.change(gatherer, () => this.tasks.group(gatherer, links));
    }
    const loose = await this.untaskable(
      gatherer,
      Object.keys(this.tasks.of(gatherer).tasked).filter((x) => appOf(x) !== null),
    );
    if (loose.length) await this.change(gatherer, () => this.tasks.takeOut(gatherer, loose)); // a group's app, in a
    //                                                                                          task from before: out
    const before = { ...this.tasks.of(gatherer).tasked };
    if (this.follow(gatherer, await this.ownExecutors(gatherer), null) > 0) {
      await this.sync(gatherer, before, { ...this.tasks.of(gatherer).tasked }); // (an own executor left apart: back)
      this.ring();
    }
    await this.strays(gatherer);
    await this.access.settle(gatherer); // what its agents may use, noted: changes after are told
  }

  /** Each attachment of an agent to an app's instance outside its task dropped (module doc); the agent told, where it
   * could use the instance only so -> [[instance id, channel]] dropped. */
  async strays(gatherer: string): Promise<[string, string][]> {
    const host = this.host();
    if (!host) return [];
    const has = this.tasks.of(gatherer).tasked;
    const dropped: [string, string][] = [];
    for (const [inst, cs] of host.heldOf(gatherer)) {
      const its = has[appItem(inst.id)];
      for (const c of [...cs].sort(cmpStr)) {
        if (its !== undefined && (await this.taskOf(has, c)) === its) continue;
        try {
          await host.detach(gatherer, inst.id, c, "access");
        } catch (err) {
          if ((err as Error)?.name === "AppError") continue;
          throw err;
        }
        dropped.push([inst.id, c]);
        if (
          this.access.why(await this.access.rowOf(gatherer, c), inst) === null &&
          (await this.access.started(gatherer, c))
        )
          await host.tellAgent(
            gatherer,
            c,
            `You can no longer use ${this.access.shown(inst)}: it is not in your task.`,
            { can: false, group: gatherer, app: inst.app, instance: inst.id },
          );
      }
    }
    return dropped;
  }
}

function cmpStr(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}
