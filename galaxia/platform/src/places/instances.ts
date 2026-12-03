// The apps' instances and the agents attached to them (application_layer/server/app_host.py's instances, attachments
// and records; home_instances.py): where each instance is -- opened, named, moved to another group, closed -- and who
// is attached, places/' own; what runs for an instance and what is written of it, apps/' (AppsHost, step 15.5: its
// backend's open, close, sleep, folded; its panels told; the host's records written in order).
//
// What it keeps, as the host's records of the group an instance is in (written through apps/' `record`):
//
//     app_opened    {instance}: the instance (its id, folder, title, data), no channel -- its group's
//     app_named     {name, by}: what the user called it ("": its own title again) -- the page shows it over its title
//     app_regrouped {group, was}: it moved to another group with its task's or folder's actors (groups.ts): listed,
//                   reached and heard there from then on, as if opened there
//     app_closed    {}
//     app_attached  {by}: in the agent's channel
//     app_detached  {by}
//
// A group's are read once, the first time it is asked about (`load`: AgentAPI's `app_events` of those kinds, in
// order), and kept in memory after; what is done is kept in memory at once and written behind (apps/' writer: a read
// waits for what was handed it before -- `flush`). An instance of an app no longer found waits for it, unless an app
// whose manifest `replaces` it takes it over (`takenOver`).
//
// The HOME's own instances (group ""): an instance of an app that comes with Galaxia (first party: Settings, the
// slots' apps) in no group -- opened, kept and closed as a group's are, but kept in galaxia.db's `home_instances`, not
// in a group's records: a group's merge, move or discard never reaches it, and a home with no group has it. Table
// `home_instances`, one row per instance open: {id, app, instance (its JSON, as listed), at}. No agent is attached to
// one, no event of its kept.
import { AsyncLocalStorage } from "node:async_hooks";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import os from "node:os";
import type { AppsHost, Instance } from "../protocols/places.ts";
import { AppError } from "../protocols/gate.ts";
import { cut, isoNow, oneLine, strip } from "../shared/habits.ts";
import { has, type Store } from "../shared/store.ts";
import type { Agents } from "./agents.ts";
import type { AppSeen, Host } from "./host.ts";

export const HOME = ""; // the group of an instance of the home's own
export const NAME_CHARS = 120; // the longest name the user gives an instance
export const LOADED = ["app_opened", "app_named", "app_regrouped", "app_closed", "app_attached", "app_detached"];
const OWNER = "places";
const SCHEMA = `CREATE TABLE IF NOT EXISTS home_instances (
    id       TEXT PRIMARY KEY,
    app      TEXT NOT NULL,
    instance TEXT NOT NULL,
    at       TEXT NOT NULL
)`;
const SYSTEM_SLOTS = ["side", "overlay", "corner", "new_tab", "agent"];
/** the groups whose read's follow-up runs now (`load`) */
const READING = new AsyncLocalStorage<Set<string>>();

/** An instance as listed (Instance.to_dict). */
export function instanceDict(i: Instance): Record<string, unknown> {
  return { id: i.id, app: i.app, gatherer: i.gatherer, folder: i.folder, title: i.title, data: i.data, name: i.name };
}

/** An instance read back from its JSON (Instance.from_dict); TypeError: no id, app or gatherer. */
export function instanceOf(d: Record<string, unknown>): Instance {
  for (const k of ["id", "app", "gatherer"]) if (!(k in d)) throw new TypeError(`an instance's ${k}`);
  return {
    id: String(d.id),
    app: String(d.app),
    gatherer: String(d.gatherer),
    folder: (d.folder as string | null | undefined) ?? null,
    title: (d.title as string) || "",
    data: d.data && typeof d.data === "object" ? { ...(d.data as Record<string, unknown>) } : {},
    name: (d.name as string) || "",
  };
}

/** An instance's folder as given -- a path shown with ~, or relative -- made absolute, its links followed; none
 * given, null. */
export function folderOf(folder: string | null | undefined): string | null {
  if (!folder) return null;
  const expanded = folder === "~" || folder.startsWith("~/") ? path.join(os.homedir(), folder.slice(1)) : folder;
  return realpath(path.resolve(expanded));
}

/** os.path.realpath: the path with every link followed (one not there: as far as there is). */
function realpath(p: string): string {
  try {
    return fs.realpathSync(p);
  } catch {
    const parent = path.dirname(p);
    return parent === p ? p : path.join(realpath(parent), path.basename(p));
  }
}

/** git's answer for a folder as `git rev-parse` gives it, read from the checkout's own files (a part starts no
 * process: DESIGN.md, step 15, section 2, rule 3): its top (`--show-toplevel`), or its repository's (`--git-common-dir`:
 * a worktree's, its main checkout's) -- "" for a folder in no checkout. */
export function gitDir(folder: string, ask: "toplevel" | "common"): string {
  let at = folder;
  for (;;) {
    const dot = path.join(at, ".git");
    const stat = fs.statSync(dot, { throwIfNoEntry: false }) ?? null;
    if (stat) {
      if (ask === "toplevel") return at;
      if (stat.isDirectory()) return dot;
      const said = /^gitdir:\s*(.*)$/m.exec(fs.readFileSync(dot, "utf8"));
      if (!said) return "";
      const gitdir = path.resolve(at, said[1].trim());
      try {
        return path.resolve(gitdir, fs.readFileSync(path.join(gitdir, "commondir"), "utf8").trim());
      } catch {
        return gitdir;
      }
    }
    const up = path.dirname(at);
    if (up === at) return "";
    at = up;
  }
}

/** What an instance of an app with `instances` ("one", "per-folder", "per-checkout", "per-repository") at `folder` is
 * one of: none, the folder, its checkout's top, or its repository's (a worktree's: as its other worktrees'). */
export function instanceKey(instances: string, folder: string | null): string | null {
  if (instances === "one" || !folder) return null;
  const real = realpath(folder);
  let kind = instances;
  if (kind === "per-repository") {
    const got = gitDir(real, "common");
    if (got) return realpath(path.basename(got) === ".git" ? path.dirname(got) : got);
    kind = "per-checkout";
  }
  if (kind === "per-checkout") {
    const got = gitDir(real, "toplevel");
    if (got) return realpath(got);
  }
  return real;
}

export type Hooks = {
  /** told each group read: task_links.ts's `onLoad` */
  loaded: (group: string) => Promise<void>;
  /** told a group's instances changed (one opened, closed, renamed or moved): access.ts's `settle` */
  changed: (group: string) => Promise<unknown>;
  /** the page told a group's instances' word changed (the home read again) */
  told: (group: string) => void;
  /** whether an agent may be attached (task_links.ts's `attachable`: not a coordinator agent) */
  attachable: (group: string, channel: string) => Promise<boolean>;
};

export class Instances implements Host {
  /** each open instance held, by its id */
  readonly byId = new Map<string, Instance>();
  readonly attached = new Map<string, Set<string>>();
  private loaded = new Set<string>();
  private loading = new Map<string, Promise<void>>();
  private store: Store;
  private agents: Agents;
  apps: AppsHost;
  hooks: Hooks;

  constructor(store: Store, agents: Agents, apps: AppsHost, hooks: Hooks) {
    this.store = store;
    this.agents = agents;
    this.apps = apps;
    this.hooks = hooks;
    store.declare({ name: "home_instances", owner: OWNER, statements: [SCHEMA] }); // (in no group)
  }

  // -- the Host task_links.ts and access.ts read

  async instancesOf(group: string, app: string | null = null): Promise<Instance[]> {
    await this.load(group);
    return [...this.byId.values()].filter((i) => i.gatherer === group && (app === null || i.app === app));
  }

  heldOf(group: string): [Instance, string[]][] {
    return [...this.byId.values()].filter((i) => i.gatherer === group).map((i) => [i, this.agentsOf(i.id)]);
  }

  agentsOf(id: string): string[] {
    return [...(this.attached.get(id) ?? [])].sort();
  }

  app(name: string): AppSeen | null {
    return this.apps.hosted(name)?.manifest ?? null;
  }

  /** An agent told of a change of the instances it may use (access.ts's `settle`): a message in its conversation from
   * the stream "Apps" and its `app_access` record beside it, both in its channel -- apps/' writes (its `tellAgent`). */
  async tellAgent(group: string, channel: string, text: string, record: Record<string, unknown>): Promise<void> {
    await this.apps.tellAgent?.(group, channel, text, record);
  }

  /** every open instance of the groups read so far */
  all(): Instance[] {
    return [...this.byId.values()];
  }

  /** the instance open now by its id, wherever its group is (null: none) */
  get(id: string): Instance | null {
    return this.byId.get(id) ?? null;
  }

  held(id: string): Instance | undefined {
    return this.byId.get(id);
  }

  /** {instance id: its group now} of the open instances held */
  groups(): Map<string, string> {
    return new Map([...this.byId].map(([id, i]) => [id, i.gatherer]));
  }

  /** The group's instance `id` (of `app`), its records read first; AppError 404 for none. */
  async instance(group: string, id: string, app: string | null = null): Promise<Instance> {
    await this.load(group);
    const i = this.byId.get(id);
    if (!i || i.gatherer !== group || (app !== null && i.app !== app))
      throw new AppError(`${id}: no such instance${app ? " of " + app : ""} in ${group}`, 404);
    return i;
  }

  /** (AppPlaces') find: the same */
  find(group: string, id: string, app?: string): Promise<Instance> {
    return this.instance(group, id, app ?? null);
  }

  /** The app found by its name: AppError 404 for none. */
  private hosted(name: string) {
    const h = this.apps.hosted(name);
    if (!h) throw new AppError(`${name}: no such app`, 404);
    return h;
  }

  /** Whether an app comes with Galaxia, opened by the page's own controls. */
  private firstParty(name: string): boolean {
    return this.firstPartyOf(name);
  }

  /** (set by main.ts: the installer's word) */
  firstPartyOf: (name: string) => boolean = () => false;

  /** The app's instance for `group` and `folder`, as its manifest's `instances` says: the open one where there is one
   * to be (one per group, folder or checkout), else a new one, opened by its backend (when it has one) and kept
   * (`app_opened`). */
  async open(
    name: string,
    group: string,
    folder: string | null = null,
    args: Record<string, unknown> = {},
    by = "user",
  ) {
    const m = this.hosted(name).manifest;
    if (group === HOME && !this.firstParty(name))
      throw new AppError(
        `${m.label}: only an app that comes with Galaxia has an instance of the home's own (no group)`,
        403,
      );
    await this.load(group);
    const where = folderOf(folder);
    if (m.instances !== "many") {
      const key = instanceKey(m.instances, where);
      for (const i of [...this.byId.values()].filter((x) => x.app === name && x.gatherer === group))
        if (instanceKey(m.instances, i.folder) === key) return i;
    }
    let made: Instance = {
      id: crypto.randomBytes(8).toString("hex"),
      app: name,
      gatherer: group,
      folder: where,
      title: "",
      data: {},
      name: "",
    };
    if (this.apps.hasBackend(name)) {
      const got = await this.apps.opened(made, { ...args });
      made = { ...made, title: got.title, data: { ...got.data } }; // the app's title and data; the rest the host's
    }
    this.byId.set(made.id, made);
    if (!this.attached.has(made.id)) this.attached.set(made.id, new Set());
    this.record(made, "app_opened", { instance: instanceDict(made), by });
    this.ring(made);
    await this.changed(group);
    return made;
  }

  /** An instance the app had before it was an app here -- its actor's stored role -- kept as one whose id is that key,
   * the actor attached. Once: the instance open already, only the attachment is made, if it is not. */
  async adopt(name: string, group: string, id: string, folder: string | null, channel: string): Promise<Instance> {
    await this.load(group);
    let i = this.byId.get(id);
    if (!i) {
      if (!/^[0-9a-f]{16}$/.test(id || "")) throw new AppError(`'${id}': not an instance's id`);
      this.hosted(name);
      let made: Instance = { id, app: name, gatherer: group, folder: folderOf(folder), title: "", data: {}, name: "" };
      if (this.apps.hasBackend(name)) {
        const got = await this.apps.opened(made, { adopted: true });
        made = { ...made, title: got.title, data: { ...got.data } };
      }
      this.byId.set(made.id, made);
      if (!this.attached.has(made.id)) this.attached.set(made.id, new Set());
      this.record(made, "app_opened", { instance: instanceDict(made), by: "adopted" });
      i = made;
    } else if (i.app !== name || i.gatherer !== group)
      throw new AppError(`${id}: an instance of ${i.app} in ${i.gatherer}`, 409);
    if (channel) await this.attach(group, i.id, channel, "adopted");
    return i;
  }

  /** The instance closed -- by the user (`by`), its app itself, its group's merge: its backend told, its agents
   * detached; and the pages told at once. */
  async closeInstance(group: string, id: string, by = "user"): Promise<void> {
    const i = await this.instance(group, id);
    await this.apps.closed(i, by);
    this.byId.delete(i.id);
    const channels = this.attached.get(i.id) ?? new Set<string>();
    this.attached.delete(i.id);
    for (const c of [...channels].sort()) this.record(i, "app_detached", { by }, c);
    this.record(i, "app_closed", { by });
    this.ring(i);
    await this.changed(group);
  }

  /** The instance called `name` by the user -- its spaces made one, NAME_CHARS at most; "": not named, its own title
   * shown again (`app_named`) -> it, renamed. Its panels told. */
  async rename(group: string, id: string, name: unknown, by = "user"): Promise<Instance> {
    let i = await this.instance(group, id);
    const text = strip(cut(oneLine(typeof name === "string" ? name : name ? String(name) : ""), NAME_CHARS));
    if (text === i.name) return i;
    i = { ...(this.byId.get(i.id) ?? i), name: text };
    this.byId.set(i.id, i);
    this.record(i, "app_named", { name: text, by });
    this.ring(i);
    await this.changed(group);
    return i;
  }

  /** The instance moved from group `group` to `to`, with its task's or folder's actors (groups.ts): listed, reached
   * by its agents and heard by its group's there from now on (`app_regrouped`) -> it, moved. */
  async regroup(group: string, id: string, to: string): Promise<Instance> {
    let i = await this.instance(group, id);
    if (!to || to === group) return i;
    if (group === HOME) throw new AppError(`${id}: the home's own, in no group to move from`, 409);
    i = { ...(this.byId.get(i.id) ?? i), gatherer: to };
    this.byId.set(i.id, i);
    this.record(i, "app_regrouped", { group: to, was: group });
    this.ring(i);
    await this.changed(group);
    await this.changed(to);
    return i;
  }

  /** What the app keeps for the group `was` carried into `instance`'s (groups.ts's `merge`). */
  folded(was: string, instance: Instance, title: string): Promise<void> {
    return this.apps.folded(instance, was, title);
  }

  /** The instance put to sleep (its task closed): its backend lets go of what runs for it, the instance kept open,
   * its agents attached. */
  async sleep(group: string, id: string): Promise<void> {
    const i = await this.instance(group, id);
    if (this.apps.hasBackend(i.app)) await this.apps.sleep(i);
  }

  /** An agent attached to the instance: its tool calls go to it, and the app may tell it what it does. Kept and its
   * panels told at once; its backend told after. */
  async attach(group: string, id: string, channel: string, by = "user"): Promise<void> {
    const i = await this.instance(group, id);
    if (!channel) throw new AppError("attach: which agent (its channel)?");
    if (group === HOME) throw new AppError(`${id}: the home's own -- no agent is attached to it`, 409);
    if (!(await this.hooks.attachable(group, channel)))
      throw new AppError(`${channel} is the coordinator agent, which can use every app without being attached`, 403);
    const mine = this.attached.get(i.id) ?? new Set<string>();
    this.attached.set(i.id, mine);
    if (mine.has(channel)) return;
    mine.add(channel);
    this.record(i, "app_attached", { by }, channel);
    this.ring(i); // its panels told first; then its backend, after
    if (this.apps.hasBackend(i.app)) this.apps.tellBackend(i, channel, true);
  }

  async detach(group: string, id: string, channel: string, by = "user"): Promise<void> {
    const i = await this.instance(group, id);
    const mine = this.attached.get(i.id);
    if (!mine || !mine.has(channel)) return;
    mine.delete(channel);
    this.record(i, "app_detached", { by }, channel);
    this.apps.tellBackend(i, channel, false);
    this.ring(i);
  }

  /** The instances an agent is attached to. */
  async attachedTo(group: string, channel: string): Promise<Instance[]> {
    await this.load(group);
    return [...this.attached]
      .filter(([i, cs]) => cs.has(channel) && this.byId.get(i)?.gatherer === group)
      .map(([i]) => this.byId.get(i) as Instance);
  }

  /** The app the instance is now, once its group is read (another, if an app took it over); null, none open. */
  async moved(group: string, id: string): Promise<string | null> {
    await this.load(group);
    return this.byId.get(id)?.app ?? null;
  }

  private async changed(group: string): Promise<void> {
    if (group === HOME) return; // (the home's own: no agent's access to settle)
    try {
      await this.hooks.changed(group);
    } catch (err) {
      process.stderr.write(`platform: apps' access in ${group} not settled: ${(err as Error).message}\n`);
    }
  }

  /** The instance's word -- its name, its agents -- told its pages' panels at once, and the home read again for its
   * streams. */
  private ring(instance: Instance): void {
    const now = this.byId.get(instance.id) ?? instance;
    this.apps.tell(instance, { ag: "instance", attached: this.agentsOf(instance.id), name: now.name });
    try {
      this.hooks.told(now.gatherer);
    } catch {
      // the home has it with its record's write all the same
    }
  }

  // -- the host's records

  private record(instance: Instance, kind: string, payload: Record<string, unknown>, channel: string | null = null) {
    if (instance.gatherer === HOME) return this.recordHome(instance, kind); // the home's own: kept in galaxia.db
    this.apps.record(instance, kind, payload, channel);
  }

  /** An instance of the home's own kept as it opens or is named, forgotten as it closes; nothing else of it is kept.
   * A failure is said, never the change's. */
  private recordHome(instance: Instance, kind: string): void {
    try {
      if (kind === "app_opened" || kind === "app_named") {
        const now = this.byId.get(instance.id) ?? instance;
        this.store.transaction(OWNER, ["home_instances"], (db) =>
          db
            .prepare(
              "INSERT INTO home_instances (id, app, instance, at) VALUES (?, ?, ?, ?) " +
                "ON CONFLICT (id) DO UPDATE SET instance = excluded.instance",
            )
            .run(String(now.id), String(now.app), JSON.stringify(instanceDict(now)), isoNow()),
        );
      } else if (kind === "app_closed")
        this.store.transaction(OWNER, ["home_instances"], (db) =>
          db.prepare("DELETE FROM home_instances WHERE id = ?").run(instance.id),
        );
    } catch (err) {
      process.stderr.write(`platform: the home's own ${instance.app} not kept (${(err as Error).message})\n`);
    }
  }

  /** Each group's records read, once (`load`), the home's streams told of each group whose open instances the read
   * brought. One group's trouble is not the others'. */
  async loadGroups(groups: readonly string[]): Promise<void> {
    const before = this.groups();
    for (const g of groups)
      try {
        await this.load(g);
      } catch (err) {
        process.stderr.write(`platform: ${g}'s apps not read now: ${(err as Error).message}\n`);
      }
    const brought = new Set([...this.groups()].filter(([i, g]) => before.get(i) !== g).map(([, g]) => g));
    for (const g of [...brought].sort())
      try {
        this.hooks.told(g);
      } catch {
        // the home has them at its next read all the same
      }
  }

  /** (AppPlaces') load: the same */
  loadAll(groups: readonly string[]): Promise<void> {
    return this.loadGroups(groups);
  }

  /** The group's apps' records read, once: its open instances and their agents. What was handed apps/' writer is
   * written first: what is read is added to what is held -- a detach or a close not yet written would come back. The
   * home's own: those kept in galaxia.db, of apps found now. */
  load(group: string): Promise<void> {
    if (this.loaded.has(group)) {
      // what follows a group's read (`loaded`: task_links.ts's onLoad) reads it again, as the Python host's did: at
      // once, its instances held by then; any other caller waits for the read and what follows it
      if (READING.getStore()?.has(group)) return Promise.resolve();
      return this.loading.get(group) ?? Promise.resolve();
    }
    this.loaded.add(group);
    const reading = this.read(group);
    this.loading.set(group, reading);
    return reading;
  }

  private async read(group: string): Promise<void> {
    if (group === HOME) {
      let kept: Record<string, unknown>[] = [];
      try {
        kept = this.homeStored();
      } catch (err) {
        process.stderr.write(`platform: the home's own instances not read (${(err as Error).message})\n`);
      }
      for (const d of kept) {
        let inst: Instance;
        try {
          inst = instanceOf(d);
        } catch {
          continue;
        }
        if (this.apps.hosted(inst.app) && inst.gatherer === HOME) {
          if (!this.byId.has(inst.id)) this.byId.set(inst.id, inst);
          if (!this.attached.has(inst.id)) this.attached.set(inst.id, new Set());
        }
      }
      return;
    }
    await this.apps.flush();
    const opened = new Map<string, Instance>();
    const attached = new Map<string, Set<string>>();
    const events = (await this.agents.calls.call("app_events", { group, types: LOADED, after: 0 })) as {
      type: string;
      properties?: Record<string, unknown>;
      payload?: unknown;
    }[];
    for (const e of events) {
      const p = e.payload as Record<string, unknown>;
      const inst = e.properties?.instance as string | undefined;
      if (!p || typeof p !== "object" || Array.isArray(p) || !inst) continue;
      const channel = e.properties?.channel as string | undefined;
      if (e.type === "app_opened" && p.instance && typeof p.instance === "object") {
        try {
          opened.set(inst, instanceOf(p.instance as Record<string, unknown>));
        } catch {
          continue;
        }
        if (!attached.has(inst)) attached.set(inst, new Set());
      } else if (e.type === "app_named" && opened.has(inst))
        opened.set(inst, { ...(opened.get(inst) as Instance), name: String(p.name || "") });
      else if (e.type === "app_regrouped" && opened.has(inst) && p.group)
        opened.set(inst, { ...(opened.get(inst) as Instance), gatherer: String(p.group) });
      else if (e.type === "app_closed") {
        opened.delete(inst);
        attached.delete(inst);
      } else if (e.type === "app_attached" && opened.has(inst) && channel) {
        if (!attached.has(inst)) attached.set(inst, new Set());
        (attached.get(inst) as Set<string>).add(channel);
      } else if (e.type === "app_detached" && channel) attached.get(inst)?.delete(channel);
    }
    for (const [i, inst] of opened)
      // an app no longer found: another that replaces it takes its instance, if one wants
      if (!this.apps.hosted(inst.app)) opened.set(i, (await this.takenOver(inst)) ?? inst);
    for (const [i, inst] of opened)
      if (this.apps.hosted(inst.app)) {
        // an app no longer found: its instances wait for it
        if (!this.byId.has(i)) this.byId.set(i, inst);
        const mine = this.attached.get(i) ?? new Set<string>();
        for (const c of attached.get(i) ?? []) mine.add(c);
        this.attached.set(i, mine);
      }
    try {
      const within = new Set([...(READING.getStore() ?? []), group]);
      await READING.run(within, () => this.hooks.loaded(group));
    } catch {
      // what is told of it is not what reads it
    }
  }

  /** Every instance of the home's own kept, as listed, in the order they were opened. */
  private homeStored(): Record<string, unknown>[] {
    return this.store.reading((db) => {
      if (!db || !has(db, "home_instances")) return [];
      const out: Record<string, unknown>[] = [];
      for (const r of db.prepare("SELECT instance FROM home_instances ORDER BY at, id").all() as {
        instance: string;
      }[]) {
        try {
          const got = JSON.parse(r.instance);
          if (got && typeof got === "object" && !Array.isArray(got)) out.push(got);
        } catch {
          continue;
        }
      }
      return out;
    });
  }

  /** An instance of an app no longer found, taken over by an app whose manifest `replaces` that app: the one whose
   * backend wants it most (ties, by name), as its own -- the same id, so its agents stay attached and its task, its
   * name and its group are kept -- opened again by it (args {"replaced": the app it was}) and kept so (`app_opened`,
   * by "replaced"). null: no app takes it. */
  private async takenOver(inst: Instance): Promise<Instance | null> {
    const heirs = [...this.apps.apps()]
      .filter(([, h]) => (h.manifest.replaces ?? []).includes(inst.app))
      .map(([n]) => n)
      .sort();
    let best: string | null = null;
    let most = 0;
    for (const n of heirs) {
      let want: number;
      try {
        want = Math.trunc(Number(await this.apps.takesOver(n, { ...inst, app: n })) || 0);
      } catch {
        continue;
      }
      if (want > most) [best, most] = [n, want];
    }
    if (best === null) return null;
    let got: { title: string; data: Record<string, unknown> };
    try {
      got = await this.apps.opened({ ...inst, app: best }, { replaced: inst.app });
    } catch {
      return null; // one it can't open waits, as its app's would
    }
    const made = { ...inst, app: best, title: got.title, data: { ...got.data } };
    this.record(made, "app_opened", { instance: instanceDict(made), by: "replaced", was: inst.app });
    return made;
  }

  /** Whether an app draws a place of the screen's own (a first party app's `[panel] slot`). */
  inSystemSlot(name: string): boolean {
    const m = this.apps.hosted(name)?.manifest;
    return !!m && SYSTEM_SLOTS.includes(m.slot) && this.firstParty(name);
  }
}
