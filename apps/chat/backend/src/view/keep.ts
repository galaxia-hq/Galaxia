// Chat's views of the agents it shows, kept (DESIGN.md "Step 11b: the plan", phase 2): for each agent asked for, its
// AgentView (agent.ts) read in through the system tier -- agents.events, agents.event_body -- and kept fresh from its
// cursor by agents.watch_events, with what is its own now from agents.now (the home's record: its status, its
// runtime's queue and sends, its terminal); on disk in Chat's data folder (<data>/chats/<group>/<agent>.json), so
// that a restart reads on from the cursor kept. Every change to an agent's kept view is made in turn (one lock each):
// a page taken in, the first read, a view made; the earlier turns are read once a view of the latest was made (`fill`),
// apart, and taken in in turn.
//
//   view(agent, group, from?, to?)   its view now: of its turns `from` to `to` (none: the latest WINDOW)
//   watch(agent, group)              its view at once and each time it changes -- its events, its own now, or the time
//                                    alone (an opening the harness has not had UNSEEN_SECONDS, a take-back's wait)
//
// An agent no one has watched or asked for for IDLE_MS has its streams closed (its view kept, in memory while among
// the KEPT latest, on disk); asked for again, it is read on from its cursor.
import fs from "node:fs";
import path from "node:path";
import type { GalaxiaStream } from "@galaxia/app";
import type { SystemAgents } from "@galaxia/app/system";
import os from "node:os";
/** A path followed through its links, as Python's os.path.realpath: the part that exists resolved, the rest as given. */
function real(p: string): string {
  const abs = path.resolve(p);
  for (let at = abs, rest = ""; ;) {
    try {
      return path.join(fs.realpathSync(at), rest);
    } catch {
      const up = path.dirname(at);
      if (up === at) return abs;
      rest = path.join(path.basename(at), rest);
      at = up;
    }
  }
}
const CHANGED = new Set(["edit", "write", "delete"]);
import { AgentView, SKIP_FOLLOW } from "./agent.ts";
import { windowed } from "./chat.ts";
import { turnFiles, type Read } from "./files.ts";
import type { AgentNow, Obj, Page, Source } from "./types.ts";

export const FOLDER = "chats";
export const IDLE_MS = 120_000;
export const SAVE_MS = 1000;
export const KEPT = 32;
export const ON_DISK = 64;

export interface ChatsOptions {
  /** Seconds since the epoch, now. */
  now?: () => number;
  idleMs?: number;
  saveMs?: number;
}

class Entry {
  readonly key: string;
  readonly agent: string;
  readonly group: string;
  view: AgentView | null = null;
  now: AgentNow | null = null;
  /** The first of agents.now's items come (or the stream ended). */
  nowSeen: Promise<void>;
  sawNow!: () => void;
  #lock: Promise<unknown> = Promise.resolve();
  events: GalaxiaStream<unknown> | null = null;
  nowStream: GalaxiaStream<unknown> | null = null;
  opened: Promise<void> | null = null;
  readonly listeners = new Set<() => void>();
  watching = 0;
  filling = false;
  used = Date.now();
  saveTimer: ReturnType<typeof setTimeout> | null = null;
  wakeTimer: ReturnType<typeof setTimeout> | null = null;
  constructor(agent: string, group: string) {
    this.agent = agent;
    this.group = group;
    this.key = JSON.stringify([group, agent]);
    this.nowSeen = new Promise((ok) => (this.sawNow = ok));
  }
  /** `fn` run once every change before it is made. */
  locked<T>(fn: () => Promise<T>): Promise<T> {
    const got = this.#lock.then(fn);
    this.#lock = got.catch(() => {});
    return got;
  }
  changed(): void {
    for (const fn of this.listeners) fn();
  }
}

export class Chats {
  readonly #agents: SystemAgents;
  readonly #folder: Promise<string>;
  readonly #entries = new Map<string, Entry>();
  readonly #now: () => number;
  readonly #idle: number;
  readonly #save: number;
  #sweep: ReturnType<typeof setInterval> | null = null;

  /** `agents`: the system tier's (system.of(galaxia).agents: bound to no instance, as Chat's panels are). */
  constructor(agents: SystemAgents, folder: Promise<string>, o: ChatsOptions = {}) {
    this.#agents = agents;
    this.#folder = folder;
    this.#now = o.now || (() => Date.now() / 1000);
    this.#idle = o.idleMs ?? IDLE_MS;
    this.#save = o.saveMs ?? SAVE_MS;
  }

  source(agent: string, group: string): Source {
    const agents = this.#agents;
    return {
      events: async (ask) => (await agents.events(agent, { group, ...ask })) as unknown as Page,
      body: async (row, at) => ((await agents.eventBody(agent, row, at, { group })) as { value?: unknown }).value,
    };
  }

  async #file(e: Entry): Promise<string> {
    const name = (s: string) => encodeURIComponent(s).slice(0, 200) || "_";
    return path.join(await this.#folder, FOLDER, name(e.group), `${name(e.agent)}.json`);
  }

  #entry(agent: string, group: string): Entry {
    const key = JSON.stringify([group, agent]);
    let e = this.#entries.get(key);
    if (!e) {
      e = new Entry(agent, group);
      this.#entries.set(key, e);
    }
    e.used = Date.now();
    this.#sweep ||= setInterval(() => this.#idleOut(), Math.max(1000, Math.min(this.#idle, 30_000)));
    this.#sweep.unref?.();
    return e;
  }

  /** The agent's kept view read in and followed (once). */
  #open(e: Entry): Promise<void> {
    return (e.opened ||= (async () => {
      e.nowStream = this.#agents.now(e.agent, { group: e.group }, (item) => {
        const got = (item as { now?: AgentNow | null }).now ?? null;
        e.now = got;
        e.sawNow();
        e.changed();
      });
      void e.nowStream!.done.then(() => e.sawNow());
      const source = this.source(e.agent, e.group);
      await e.locked(async () => {
        if (!e.view) e.view = await this.#load(e);
        await e.view.ready(source);
      });
      this.#follow(e, source);
      await e.nowSeen;
    })().catch((err) => {
      e.opened = null;
      this.#close(e);
      throw err;
    }));
  }

  /** The agent's pages as they are stored, from the kept cursor, taken in in turn. */
  /** The agent's pages as they are stored, from the kept cursor, taken in in turn -- one not taken in (a body not
   * read), followed again from the cursor kept (what was taken in of it is taken in once). */
  #follow(e: Entry, source: Source): void {
    const v = e.view!;
    const events = (e.events = this.#agents.watchEvents(
      e.agent,
      { group: e.group, after: v.next, skip: SKIP_FOLLOW, reads_after: v.readsNext },
      (item) => {
        const page = (item as { page?: Page }).page;
        if (!page) return;
        void e.locked(async () => {
          if (e.events !== events) return; // (a stream let go of: its pages are another's to read)
          try {
            if (page.remade) {
              events.close();
              await v.first(source); // (its database made again: read from its start, and followed from there)
              this.#follow(e, source);
            } else await v.follow(page, source);
          } catch {
            events.close();
            if (e.opened) this.#follow(e, source);
          }
          this.#saveSoon(e);
          e.changed();
        });
      },
    ));
  }

  async #load(e: Entry): Promise<AgentView> {
    try {
      const got = AgentView.fromJSON(JSON.parse(fs.readFileSync(await this.#file(e), "utf8")));
      if (got && got.agent === e.agent) return got;
    } catch {
      // (none kept, or not readable: read anew)
    }
    return new AgentView(e.agent);
  }

  #saveSoon(e: Entry): void {
    if (e.saveTimer) return;
    e.saveTimer = setTimeout(() => {
      e.saveTimer = null;
      void e.locked(() => this.#write(e));
    }, this.#save);
    e.saveTimer.unref?.();
  }

  async #write(e: Entry): Promise<void> {
    if (!e.view) return;
    const file = await this.#file(e);
    try {
      fs.mkdirSync(path.dirname(file), { recursive: true });
      const part = `${file}.${process.pid}.tmp`;
      const fresh = !fs.existsSync(file);
      fs.writeFileSync(part, JSON.stringify(e.view.toJSON()));
      fs.renameSync(part, file);
      if (fresh) this.#trim();
    } catch {
      // (only a cache: not kept where the folder can't be written)
    }
  }

  /** The least lately written of what is kept on disk let go of, past ON_DISK. */
  #trim(): void {
    void this.#folder.then((data) => {
      const root = path.join(data, FOLDER);
      const files: [string, number][] = [];
      for (const g of fs.readdirSync(root, { withFileTypes: true }))
        if (g.isDirectory())
          for (const f of fs.readdirSync(path.join(root, g.name)))
            if (f.endsWith(".json")) {
              const p = path.join(root, g.name, f);
              files.push([p, fs.statSync(p).mtimeMs]);
            }
      files.sort((a, b) => a[1] - b[1]);
      for (const [p] of files.slice(0, Math.max(0, files.length - ON_DISK))) fs.rmSync(p, { force: true });
    });
  }

  /** A turn's files and commands (files.ts; null: the latest), its paths read from `cwd`: {turns (the latest
   * WINDOW), turn, files, commands, home, turns_from, turns_count} -- as files.py's `files` gave them. */
  async files(agent: string, group: string, turn: number | null, cwd: string): Promise<Obj> {
    const e = this.#entry(agent, group);
    await this.#open(e);
    const source = this.source(agent, group);
    const got = await e.locked(() => e.view!.filesPlanOf(source, turn));
    const home = os.homedir();
    if (!got.plan) return { turns: [], turn: null, files: [], commands: [], home, turns_from: 0, turns_count: 0 };
    const read: Read = async (ask) => (await this.#agents.events(agent, { group, ...ask } as never)) as never;
    const made = await turnFiles(read, got.plan, cwd);
    return { ...windowed({ turns: got.turns }), turn: got.plan.pick, ...made, home };
  }

  /** What the agent did to the file `file` since `since` (seconds; files.py's `changes`): {path, changes, home} --
   * `changes` the calls that wrote, edited or deleted it since then, the oldest first, each a source of a turn's files
   * ({via, kinds, error, call, blocks, changed, checked, at}) with its turn's `turn` (n) and `asked` (what the user
   * asked in it). The file is the same by its path as given or followed through links (/tmp, /private/tmp). */
  async changes(agent: string, group: string, file: string, since: number, cwd: string): Promise<Obj> {
    const e = this.#entry(agent, group);
    await this.#open(e);
    const source = this.source(agent, group);
    if (e.view?.bare) {
      const got = await e.view.earlier(source); // (each turn's end known: its events read)
      await e.locked(async () => e.view!.takeEarlier(got));
    }
    const all = await e.locked(() => e.view!.filesPlanOf(source, null));
    const home = os.homedir();
    const out: Obj[] = [];
    if (!all.plan) return { path: file, changes: out, home };
    const same = new Set([path.resolve(file), real(file)]);
    const read: Read = async (ask) => (await this.#agents.events(agent, { group, ...ask } as never)) as never;
    for (const [n, t] of all.turns.entries()) {
      if (((t.end as number) || (t.at as number) || 0) < since) continue; // over before then
      const got = await turnFiles(read, { ...all.plan, pick: n }, cwd);
      for (const f of got.files) {
        if (!same.has(f.path as string) && !same.has(real(f.path as string))) continue;
        for (const src of f.sources as Obj[])
          if ((src.kinds as string[]).some((k) => CHANGED.has(k)) && ((src.at as number) || 0) >= since)
            out.push({ ...src, turn: t.n, asked: t.text });
      }
    }
    return { path: file, changes: out, home };
  }

  /** The agent's view now (module doc). */
  async view(agent: string, group: string, from?: number | null, to?: number | null): Promise<Obj> {
    const e = this.#entry(agent, group);
    await this.#open(e);
    return this.#made(e, from, to);
  }

  #made(e: Entry, from?: number | null, to?: number | null): Promise<Obj> {
    const got = e.locked(async () => {
      const at = this.#now();
      const got = await e.view!.viewOf(this.source(e.agent, e.group), { now: e.now, at, from, to });
      this.#wakeAt(e, (got.wake as number | null | undefined) ?? null, at);
      return got;
    });
    void got.then(
      () => this.#fill(e),
      () => {},
    );
    return got;
  }

  /** The earlier turns read, once a view of the latest was made (a first read's: its earlier turns by their messages
   * alone) -- read apart, the rest going on meanwhile, then taken in in turn. */
  #fill(e: Entry): void {
    const v = e.view;
    if (e.filling || !v?.bare) return;
    e.filling = true;
    void v
      .earlier(this.source(e.agent, e.group))
      .then((got) =>
        e.locked(async () => {
          v.takeEarlier(got);
          this.#saveSoon(e);
          e.changed();
        }),
      )
      .catch(() => {})
      .finally(() => (e.filling = false));
  }

  /** The time alone changes the view at `wake`: its watchers told then. */
  #wakeAt(e: Entry, wake: number | null, at: number): void {
    if (e.wakeTimer) clearTimeout(e.wakeTimer);
    e.wakeTimer = null;
    if (wake === null || wake === undefined || !e.watching) return;
    e.wakeTimer = setTimeout(() => e.changed(), Math.max(0, (wake - at) * 1000) + 5);
    e.wakeTimer.unref?.();
  }

  /** The agent's view at once and each time it changes (module doc): items ["view", view]. */
  async *watch(agent: string, group: string): AsyncGenerator<[string, unknown]> {
    const e = this.#entry(agent, group);
    let wake: () => void = () => {};
    let dirty = true;
    const ring = () => {
      dirty = true;
      wake();
    };
    e.listeners.add(ring);
    e.watching++;
    try {
      await this.#open(e);
      let sent = "";
      for (;;) {
        if (!dirty) await new Promise<void>((ok) => (wake = ok));
        dirty = false;
        e.used = Date.now();
        const v = await this.#made(e);
        const sig = JSON.stringify(v);
        if (sig !== sent) {
          sent = sig;
          yield ["view", v];
        }
      }
    } finally {
      e.listeners.delete(ring);
      e.watching--;
      e.used = Date.now();
    }
  }

  #idleOut(): void {
    const now = Date.now();
    for (const e of this.#entries.values()) if (!e.watching && e.opened && now - e.used > this.#idle) this.#close(e);
    const idle = [...this.#entries.values()].filter((e) => !e.opened && !e.watching).sort((a, b) => a.used - b.used);
    for (const e of idle.slice(0, Math.max(0, this.#entries.size - KEPT))) this.#entries.delete(e.key);
  }

  #close(e: Entry): void {
    e.events?.close();
    e.nowStream?.close();
    e.events = e.nowStream = null;
    e.opened = null;
    e.nowSeen = new Promise((ok) => (e.sawNow = ok));
    if (e.view) void e.locked(() => this.#write(e));
  }

  /** Every stream closed, what is kept written. */
  async close(): Promise<void> {
    if (this.#sweep) clearInterval(this.#sweep);
    for (const e of this.#entries.values()) {
      if (e.saveTimer) clearTimeout(e.saveTimer);
      if (e.wakeTimer) clearTimeout(e.wakeTimer);
      this.#close(e);
      await e.locked(async () => {});
    }
  }
}
