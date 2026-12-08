// Which app window serves an agent's tool call, and which apps' tools an agent is given by name when it starts
// (moved from the tool gateway; agents/tools.ts carries the call): both read off access.ts -- who may use
// which window -- and the "+" rule (placing.ts), and a "group" app's window opened for the agent's group and folder on
// its first use. `on` is every app on (the tool gateway's list: installed, but the page's own and those that give
// agents nothing, and the executors).
//
// And THE EXECUTOR RULE (DESIGN.md, step 23, 6; step 25): an agent's machine tools -- its harness's own shell and file
// tools, translated by the agent layer into an executor's tools -- run in its executor: the executor window that is
// its own (an instance whose `agent` is it: opened as it started), else its task's executor window (one that is no
// agent's own), else its own Local executor, the Local executor's window at its folder (`executorOf`). So two agents of
// one task each keep their own. An executor's tools are offered to no agent by name; its translations call them
// (`machine`). An agent has an executor (its Contributions' `executor`: `executorApp`) when it has its own or its task
// has one: every agent started from step 25 on whose harness has a machine part (AgentAPI's Started `machine`) has its
// own, which agents/starts.ts and the other starts open as it starts (`openOwn`) -- at its folder, on this machine, in
// its task (a task of the two where it is in none). No record of its own: read off the windows held and the tasks.
import fs from "node:fs";
import path from "node:path";
import { ALL, findTool, INSTANCE_ARG, splitToolName, toolOf, type Manifest } from "@galaxia/protocol";
import { HOME_GROUP } from "../../interfaces/apps.ts";
import type { Instance } from "../../interfaces/apps.ts";
import { AppError } from "../../interfaces/dispatch.ts";
import { LOCAL } from "../../interfaces/machines.ts";
import { asText, textOf } from "../../shared/text.ts";
import { sortedStrings } from "../../shared/order.ts";
import { truthy } from "../../shared/arguments.ts";
import type { Host } from "../apps_seen.ts";
import { appOf, type GroupTasks } from "../tasks.ts";
import { channelsOf, coordinatesGroup, GROUP, GROUP_WHY, LEAD_WHY } from "./access.ts";

type Row = Record<string, unknown>;

/** Where an agent's own executor opens (`openOwn`): on `machine` (none: this one), at `folder` (none: the agent's). */
export type OwnWhere = { machine?: string | null; folder?: string | null };

/** What serving reads of the rest of relationships/ (as the tool gateway read it through its parts). */
export interface ServingParts {
  usable(row: Row, app?: string | null): Promise<[Instance, string][]>;
  holders(gatherer: string, app: string): Promise<string[]>;
  shown(instance: Instance): string;
  instancesOf(gatherer: string, app: string | null): Promise<Instance[]>;
  open(
    app: string,
    gatherer: string,
    folder: string | null,
    args: Record<string, unknown>,
    by: string,
    agent?: string | null,
    machine?: string | null,
  ): Promise<Instance>;
  reusable(gatherer: string, app: string, folder: string | null): Promise<Instance | null>;
  onTask(m: Manifest): string;
  /** the windows as held and the apps found, as access reads them (apps/instances.ts's) */
  host(): Host | null;
  /** a group's tasks (tasks.ts's `of`) */
  tasksOf(group: string): GroupTasks;
  /** an app's instance and an agent put in one task, where either is in none (task_links.ts's `link`) */
  link(gatherer: string, instance: string, channel: string): Promise<boolean>;
}

// ---- the executor rule (DESIGN.md, step 23, 6): which window runs an agent's machine tools

/** The app an agent's own executor and its Local executor are windows of: the executor that comes with Galaxia, at the
 * agent's folder, on this computer (its instances one per folder -- and, one agent's own, per agent). */
export const LOCAL_EXECUTOR = "executor";

/** THE EXECUTOR RULE: the agent's own executor window (`own`: one whose `agent` is it); else, of the windows of its
 * task (`windows`: the tree's windowsOf(taskOf(agent))), the one whose app has the [executor] role and that is no
 * agent's own; else its own Local executor (`local`: the Local executor's window at its folder; null: none open). */
export function executorOf(
  own: Instance | null,
  windows: readonly Instance[],
  isExecutor: (app: string) => boolean,
  local: Instance | null,
): Instance | null {
  return own ?? windows.find((w) => isExecutor(w.app) && !w.agent) ?? local;
}

/** A folder as an instance keeps it (apps/instances.ts's `folderOf`: its links followed), to compare an agent's with
 * a window's. */
function realFolder(folder: string): string {
  try {
    return fs.realpathSync(path.resolve(folder));
  } catch {
    return path.resolve(folder);
  }
}

/** The window that runs the machine tools of the agent of `row`, as held now (no read: its group's records read
 * before), by the executor rule: its own executor window, open in its group; its task's windows (the tasks' table, as
 * the tree's taskOf and windowsOf read it); and -- `withLocal` -- its Local executor, the Local executor's window open in
 * its group at its folder that is no agent's own. Null: none. */
export function heldExecutor(host: Host | null, row: Row, known: GroupTasks, withLocal = true): Instance | null {
  const group = String(row.gatherer ?? "");
  if (host === null || !group) return null;
  const isExecutor = (app: string) => !!host.app(app)?.executor;
  const channels = channelsOf(row);
  const held = host.heldOf(group).map(([i]) => i);
  const own = held.find((i) => !!i.agent && channels.includes(i.agent) && isExecutor(i.app)) ?? null;
  const tid = channels.map((c) => known.tasked[c]).find((t) => t !== undefined);
  const windows: Instance[] = [];
  if (tid !== undefined)
    for (const [item, t] of Object.entries(known.tasked)) {
      const id = t === tid ? appOf(item) : null;
      const held = id === null ? undefined : host.held(id);
      if (held !== undefined && held.gatherer === group) windows.push(held);
    }
  const cwd = withLocal && typeof row.cwd === "string" && row.cwd ? realFolder(row.cwd) : null;
  const local =
    cwd === null
      ? null
      : (held.find((i) => i.app === LOCAL_EXECUTOR && !i.agent && i.folder !== null && realFolder(i.folder) === cwd) ??
        null);
  return executorOf(own, windows, isExecutor, local);
}

/** The most instances a refusal names (`resolve`'s of a call that names none of several, `notYours`, `noneYours`): the
 * rest only counted -- a coordinator agent of a group with 86 Browsers was once read all 86. */
export const NAMED_MOST = 5;

/** `lines`, at most NAMED_MOST of them, "; " between, the rest counted (`all`: what lists them all). */
export function few(lines: readonly string[], all = ""): string {
  if (lines.length <= NAMED_MOST) return lines.join("; ");
  return `${lines.slice(0, NAMED_MOST).join("; ")}; and ${lines.length - NAMED_MOST} more${all ? `: ${all}` : ""}`;
}

export class Serving {
  private p: ServingParts;

  constructor(parts: ServingParts) {
    this.p = parts;
  }

  /** The apps whose tools an agent of `gatherer` (any of `channels`) is given by name: each "group" app and each app
   * for every agent ("all", 1.13), and each "task" app it may use an instance of now. `head`, the gatherer's own agent
   * (`coordinatesGroup`): every one on. */
  async offered(on: Manifest[], gatherer: string, channels: readonly string[] = [], head = false): Promise<Manifest[]> {
    if (head) return on;
    const mine = new Set<string>();
    if (channels.length) {
      const row: Row = { gatherer, session_id: channels[0] ?? "", started_as: channels[1] ?? null };
      for (const [i] of await this.p.usable(row)) mine.add(i.app);
    }
    return on.filter((m) => m.access === GROUP || m.access === ALL || mine.has(m.name));
  }

  private instanceLine(i: Instance, why: string | null = null): string {
    const where = i.folder ? ` in ${i.folder}` : "";
    return `${this.p.shown(i)}${where}` + (why ? `: ${why}` : "");
  }

  /** [app, tool, instance, the tool's own arguments] of a call by the actor of `row` (relationships/' access, asked
   * now):
   *
   * - the app one installed, the tool one of its;
   * - the instance the one it names (`instance`), if it may use it;
   * - else the one it may use, if one; several: refused, each named;
   * - none: a "group" app's (or, for the coordinator agent, any app's) opened for its group and folder, as the app's
   *   `instances` says; a "task" app's refused, saying which tasks hold one and how one comes to be in its task.
   *
   * A "group" app's instance is every agent's of the group, so for one (but the coordinator agent's) it is the one it
   * may use through its task, if one; else the one for its group and folder (`groupS`) -- never refused for several. */
  async resolve(
    on: Manifest[],
    row: Row,
    name: string,
    given: Record<string, unknown>,
  ): Promise<[string, string, Instance, Record<string, unknown>]> {
    const gatherer = String(row.gatherer);
    const head = coordinatesGroup(row);
    const found = findTool(on, name); // (1.14: an app's whose tools are named as written first)
    if (found === null)
      throw new AppError(
        `${name}: no such tool of the apps installed (${sortedStrings(on.map((x) => x.name)).join(", ") || "none"})`,
        404,
      );
    const [m, t] = found;
    const [app, tool] = [m.name, t.name];
    // (1.14) an app for every agent: its one instance, for the whole Galaxia; `instance`, if given, its tool's own
    if (m.access === ALL) return [app, tool, await this.homeS(m, row), { ...given }];
    const args = { ...given };
    const named = args[INSTANCE_ARG];
    delete args[INSTANCE_ARG];
    const mine = await this.p.usable(row, app);
    if (truthy(named)) {
      const inst = mine.find(([i]) => i.id === named)?.[0];
      if (inst === undefined) throw new AppError(await this.notYours(row, m, asText(named), mine), 403);
      return [app, tool, inst, args];
    }
    const through = mine.filter(([, w]) => w !== GROUP_WHY).map(([i]) => i);
    if (m.access === GROUP && !head)
      return [app, tool, through.length === 1 ? through[0] : await this.groupS(row, m, mine), args];
    if (mine.length === 1) return [app, tool, mine[0][0], args];
    if (mine.length) throw new AppError(this.several(m, mine));
    if (head)
      return [app, tool, await this.p.open(app, gatherer, textOf(row.cwd) || null, {}, String(row.session_id)), args];
    throw new AppError(await this.noneYours(gatherer, m), 403);
  }

  /** (1.14) The instance of an app for every agent (access "all"): ONE for the whole Galaxia, the home's own (in no
   * group: apps/instances.ts's HOME) -- opened by the first call that needs it, kept after -- so what the app keeps (the
   * galaxia app's watches, step 37.4) is in one place, whichever agent calls. */
  private async homeS(m: Manifest, row: Row): Promise<Instance> {
    const held = await this.p.instancesOf(HOME_GROUP, m.name);
    if (held.length) return held[0];
    return this.p.open(m.name, HOME_GROUP, null, {}, String(row.session_id));
  }

  /** A "group" app's instance for the actor of `row`, which may use none through its task (`resolve`): the one the
   * app's `instances` finds for its group and folder (relationships/' `open`: the group's one, or its folder's or its
   * checkout's), opened if there is none -- and, for an app with any number, the one open at its folder and in no task
   * (`reusable`, as the page's `reuse` finds one), else the group's one if exactly one is open (`mine`: the instances
   * it may use, every one of the group's), before a new one is opened there. */
  private async groupS(row: Row, m: Manifest, mine: [Instance, string][]): Promise<Instance> {
    const gatherer = String(row.gatherer);
    const folder = textOf(row.cwd) || null;
    if (m.instances === "many") {
      const kept = (await this.p.reusable(gatherer, m.name, folder)) ?? (mine.length === 1 ? mine[0][0] : null);
      if (kept !== null) return kept;
    }
    return this.p.open(m.name, gatherer, folder, {}, String(row.session_id));
  }

  // ---- an agent's executor

  /** The app of the window that runs the machine tools of the agent of `row` -- its Contributions' executor, its
   * tools' prefix: its own executor window's (opened as it started: `openOwn`), else its task's executor window's;
   * null: none, its harness runs its own (an agent started before step 25 keeps what it had). `executors`: the apps
   * found with the [executor] role. */
  async executorApp(executors: readonly Manifest[], row: Row): Promise<string | null> {
    const group = typeof row.gatherer === "string" ? row.gatherer : "";
    if (!group || !executors.length) return null;
    await this.p.instancesOf(group, null);
    return heldExecutor(this.p.host(), row, this.p.tasksOf(group), false)?.app ?? null;
  }

  /** [app, tool, instance, the tool's own arguments] of a machine tool's call by the agent of `row` -- `name` an
   * executor's tool, `<app>_<tool>`, as its translation calls it: the tool the name's, the window the executor rule's
   * (`heldExecutor`), its own Local executor opened at its folder where none is open. AppError: no executor has a tool
   * of that name, or none can run it. */
  async machine(
    executors: readonly Manifest[],
    row: Row,
    name: string,
    given: Record<string, unknown>,
  ): Promise<[string, string, Instance, Record<string, unknown>]> {
    const apps = new Map(executors.map((m) => [m.name, m]));
    const split = splitToolName(name, apps.keys());
    if (split === null || toolOf(apps.get(split[0]) as Manifest, split[1]) === null)
      throw new AppError(`${name}: no such tool of an executor`, 404);
    const tool = split[1];
    const group = typeof row.gatherer === "string" ? row.gatherer : "";
    await this.p.instancesOf(group, null);
    let window = heldExecutor(this.p.host(), row, this.p.tasksOf(group));
    if (window === null) {
      const cwd = typeof row.cwd === "string" && row.cwd ? row.cwd : null;
      if (!apps.has(LOCAL_EXECUTOR) || cwd === null)
        throw new AppError(`${name}: no executor runs your machine tools (none in your task, and no Local one)`, 404);
      window = await this.p.open(LOCAL_EXECUTOR, group, cwd, {}, String(row.session_id));
    }
    const m = apps.get(window.app);
    if (m === undefined || toolOf(m, tool) === null)
      throw new AppError(`${name}: ${this.p.shown(window)}, your executor, has no tool ${tool}`, 404);
    const args = { ...given };
    delete args[INSTANCE_ARG];
    return [window.app, tool, window, args];
  }

  /** A new agent's own executor (step 25: agents/starts.ts and the other starts, for an agent whose harness has a
   * machine part -- AgentAPI's Started `machine`, the caller's to know): the Local executor's window on `where.machine`
   * (none: this one) at `where.folder` (none: the agent's folder), opened for it alone (its `agent`), and put in its
   * task -- a task of the two where it is in none (task_links.ts's `link`; a coordinator agent is in none, ever) -> it;
   * null: no Local executor found, or no group, folder or agent. */
  async openOwn(row: Row, where: OwnWhere = {}): Promise<Instance | null> {
    const group = typeof row.gatherer === "string" ? row.gatherer : "";
    const cwd = typeof row.cwd === "string" && row.cwd ? row.cwd : null;
    const folder = where.folder || cwd;
    const agent = typeof row.session_id === "string" ? row.session_id : "";
    if (!group || folder === null || !agent || !this.p.host()?.app(LOCAL_EXECUTOR)?.executor) return null;
    const window = await this.p.open(LOCAL_EXECUTOR, group, folder, {}, agent, agent, where.machine || null);
    await this.p.link(group, window.id, agent);
    return window;
  }

  /** (step 26) A subagent's own executor, where its starter's is: the agent of `row` (its session's row), started by
   * the agent of `starter` (its), given its own (`openOwn`) on the machine of its starter's executor window -- its own,
   * else its task's (`heldExecutor`) -- at that window's folder -> it; null: its starter has none (its harness runs its
   * own tools: so does the subagent's), or none could be opened. */
  async openAsStarter(row: Row, starter: Row): Promise<Instance | null> {
    const group = typeof starter.gatherer === "string" ? starter.gatherer : "";
    if (!group) return null;
    await this.p.instancesOf(group, null);
    const theirs = heldExecutor(this.p.host(), starter, this.p.tasksOf(group), false);
    if (theirs === null) return null;
    const machine = theirs.machine && theirs.machine !== LOCAL ? theirs.machine : null;
    return this.openOwn(row, { machine, folder: theirs.folder });
  }

  private async noneYours(gatherer: string, m: Manifest): Promise<string> {
    const held = await this.p.holders(gatherer, m.name);
    const joins = this.p.onTask(m) === "join";
    const how = joins
      ? 'One is yours to use once it is in your task: the user puts one in it from the platform ("+" on your ' +
        "row, or dragging it onto your row). "
      : "The user has set it not to be put in an actor's task, so none can be yours unless they change that on " +
        "the platform's Apps page. ";
    return (
      `${m.label}: you may use none of its instances. ` +
      how +
      (held.length ? `Open in your group: ${few(held)}.` : "None is open in your group.")
    );
  }

  /** A call that names none of the several instances it may use, refused (`resolve`): those through its task named
   * first, NAMED_MOST at most, the rest counted -- and, where its group's coordinator agent may use each, said why. */
  private several(m: Manifest, mine: [Instance, string][]): string {
    const anyOf = (w: string) => w === LEAD_WHY || w === GROUP_WHY;
    const first = [...mine.filter(([, w]) => !anyOf(w)), ...mine.filter(([, w]) => anyOf(w))];
    const why = mine.every(([, w]) => w === LEAD_WHY) ? ", as you coordinate this group" : "";
    return (
      `${mine.length} of ${m.label} you may use${why}: say which with \`instance\` (` +
      few(
        first.map(([i]) => this.instanceLine(i)),
        "apps_mine lists them all",
      ) +
      ")"
    );
  }

  private async notYours(row: Row, m: Manifest, named: string, mine: [Instance, string][]): Promise<string> {
    const there = (await this.p.instancesOf(String(row.gatherer), m.name)).find((i) => i.id === named);
    const yours =
      few(
        mine.map(([i, w]) => this.instanceLine(i, w)),
        "apps_mine lists them all",
      ) || "none";
    if (there === undefined) return `${named}: no ${m.label} of your group has that id. Yours: ${yours}.`;
    return (
      `${named}: you may not use ${this.p.shown(there)}: it is not in your task. Yours: ${yours}` +
      ". The user can put it in your task from the platform."
    );
  }
}
