// (step 28) The apps that connected: processes Galaxia did not start, each saying who it is in its hello (DESIGN.md,
// "Step 28"; protocols/README.md, "A connected app"). What the host knows of one is what it knows of an installed app
// -- its manifest -- and its backend is the connection it has now (backends/dialed.ts).
//
//   new Connected(store, logs, config)   the apps kept, read once (galaxia.db's `connected_apps`); `config` the agent
//                                layer's, for `[start] group`
//   .over(installed)             the installed apps with these beside them (an installed app's name its own): what the
//                                host finds its apps by (apps.ts's `installed`), and the gate its principals by
//   .attach(host)                the host it serves them through (apps.ts's Apps, as it is made)
//   .socket(transport)           a socket an app connected on (connections/http/'s `/apps/connect`): `connect` over it
//   .connect(ends, host)         an app connecting on `ends`: its hellos said -- refused, saying why, as `check` says
//                                -- its manifest kept and found; then the connection its backend's (one it had before
//                                closed), and its instance opened as apps.open would: the group's open one where there
//                                is one to be, else a new one (its `open` handler asked) -- filed in the folder its
//                                hello's `place` names, made if new -- or the one its hello names
//   .check(hello, installed)     the app's hello read -> {name, manifest, data}, or why it is refused (a string)
//   .keep(name, data)            its manifest kept, as its hello said it (the last one wins)
//   .manifests()                 every app kept, by name: as its manifest says, with no panel of Galaxia's (its UI
//                                is its own) and no folder (it is installed nowhere)
//   .holds(name), .dialed(name)  whether `name` is one of these (no installed app of its name); its process, else null
//   .listing()                   these, each its manifest and whether it runs: the Apps page's (the installer's catalog)
//   .forget(name, data)          one of these forgotten (the catalog's uninstall): refused while it runs, else its
//                                windows closed, its manifest dropped and its tools with it, its log deleted (`data`:
//                                its data folder too)
//   .process(name)               its DialedProcess, made once: connected or not
//
// Kept so an app not running now is still known: its instances stay open, its tools are still listed to agents, a
// call to one answers that it isn't running.
import fs from "node:fs";
import path from "node:path";
import { checkedOf, installRefusal, parseManifest, tooNew, type Manifest } from "@galaxia/protocol";
import type { AppPlaces } from "../interfaces/apps.ts";
import type { Connection as SocketSide, Transport } from "../interfaces/dispatch.ts";
import type { InstalledApps } from "../interfaces/installer.ts";
import type { Clock } from "../shared/clock.ts";
import type { Store } from "../shared/store.ts";
import { Connection, refusal, type MessageEnds, type Serve } from "./backends/connection.ts";
import { DialedProcess, overSocket } from "./backends/dialed.ts";
import { Log, VERSION } from "./backends/process.ts";
import { servedCall, type ServeAs } from "./backends/streamed.ts";

export const OWNER = "apps";
export const TABLE = "connected_apps";
export const SCHEMA = `CREATE TABLE IF NOT EXISTS ${TABLE} (
    name     TEXT PRIMARY KEY,
    manifest TEXT NOT NULL,
    seen     REAL NOT NULL
)`;
/** where a connected app's log is kept: <home>/apps/<name>/log, as a hosted app's (a folder with no app.toml, which
 * the installer passes over) */
export const LOG = "log";
/** the command a connected app's manifest is read with where it names none: it is its own backend (its connection),
 * which nothing runs -- so its tools may be its backend's, as an installed app's with a [backend] are */
export const CONNECTED = "(connected: its own process)";
/** the group a connected app's instance goes in when its hello names none and [start] names none: the one `galaxia
 * claude` starts in then (galaxia/cli/config.py's DEFAULT_GROUP) */
export const DEFAULT_GROUP = "default";

/** A connected app's manifest's data, as Galaxia reads it: its [backend] the connection where it says none. */
export function asConnected(data: object): object {
  return "backend" in data ? data : { ...data, backend: { command: [CONNECTED] } };
}

/** A connected app's hello, read: its name, its manifest as Galaxia holds it, and the data it was read from. */
export interface Said {
  name: string;
  manifest: Manifest;
  data: Record<string, unknown>;
}

/** What connecting an app needs of the host. */
export interface ConnectHost {
  /** what the app's backend asks, served as its app's */
  serve(name: string): Serve;
  /** the calls the platform serves it: its hello lists them */
  calls(name: string): string[];
  /** whether an installed app has that name */
  installed(name: string): boolean;
  /** the apps found again (the one just kept among them) */
  found(): void;
  now(): number;
  places(): AppPlaces;
  /** `[start] group`, else DEFAULT_GROUP: where `galaxia claude` starts */
  defaultGroup(): Promise<string>;
  say(line: string): void;
}

/** The host as `attach` takes it: apps.ts's Apps. */
export interface AppsHost {
  readonly o: { serve: ServeAs; callsServed(app: string): string[]; clock: Clock };
  places: AppPlaces;
  find(): unknown;
  say(line: string): void;
}

/** The installed apps' list, as the host reads it (apps.ts's AppsOptions' `installed`). */
export type Listed = InstalledApps & { dataFolder?(name: string): string };
/** `over`'s: the installed apps' list with these beside it, and the Connected that keeps them. */
export type ListedWith = Listed & { connected: Connected };

export class Connected {
  private store: Store;
  private appsFolder: string;
  private config: () => Promise<Record<string, unknown>>;
  private kept: Map<string, Record<string, unknown>> | null = null;
  private parsed = new Map<string, Manifest>();
  private processes = new Map<string, DialedProcess>();
  private installed: Listed | null = null;
  private host: ConnectHost | null = null;

  constructor(store: Store, appsFolder: string, config: () => Promise<Record<string, unknown>>) {
    this.store = store;
    this.appsFolder = appsFolder;
    this.config = config;
    store.declare({ name: TABLE, owner: OWNER, statements: [SCHEMA] });
  }

  /** The installed apps with these beside them (module doc): an installed app's name its own; one of these never first
   * party. */
  over(installed: Listed): ListedWith {
    this.installed = installed;
    const view: ListedWith = {
      connected: this,
      found: () => {
        const got = installed.found();
        const apps = new Map(got.apps);
        for (const [n, m] of this.manifests()) if (!apps.has(n)) apps.set(n, m);
        return { ...got, apps };
      },
      firstParty: (m) => !this.holds(m.name) && installed.firstParty(m),
      origin: (folder) => installed.origin(folder),
    };
    if (installed.dataFolder) view.dataFolder = (name) => (installed.dataFolder as (n: string) => string)(name);
    return view;
  }

  /** The host its apps are served through, as it is made (apps.ts's Apps). */
  attach(apps: AppsHost): void {
    this.host = {
      serve: (name) => (call, args, incoming, serial) =>
        servedCall(apps.o.serve, name, call, args, incoming.whenCancelled, serial),
      calls: (name) => apps.o.callsServed(name),
      installed: (name) => !!this.installed?.found().apps.has(name),
      found: () => void apps.find(),
      now: () => apps.o.clock.now(),
      places: () => apps.places,
      defaultGroup: async () => {
        const cli = (await this.config()).cli as Record<string, unknown> | undefined;
        return (typeof cli?.gatherer === "string" ? cli.gatherer.trim() : "") || DEFAULT_GROUP;
      },
      say: (line) => apps.say(line),
    };
  }

  /** A socket an app connected on (module doc) -> the side the socket hands its messages and its end. */
  socket(t: Transport): SocketSide {
    const { ends, side } = overSocket(t);
    if (this.host) this.connect(ends, this.host);
    else ends.close(); // (no host yet: none to serve it)
    return side;
  }

  /** Whether `name` is one of these: kept, and no installed app has its name. */
  holds(name: string): boolean {
    return this.rows().has(name) && !this.installed?.found().apps.has(name);
  }

  /** App `name`'s process if it is one of these (`holds`), else null. */
  dialed(name: string): DialedProcess | null {
    return this.holds(name) ? this.process(name) : null;
  }

  private rows(): Map<string, Record<string, unknown>> {
    if (this.kept) return this.kept;
    const got = new Map<string, Record<string, unknown>>();
    const db = this.store.read();
    if (db) {
      try {
        const has = db.prepare("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?").get(TABLE);
        if (has)
          for (const r of db.prepare(`SELECT name, manifest FROM ${TABLE}`).all() as {
            name: string;
            manifest: string;
          }[]) {
            try {
              const data = JSON.parse(r.manifest) as unknown;
              if (data && typeof data === "object" && !Array.isArray(data))
                got.set(r.name, data as Record<string, unknown>);
            } catch {
              // (a row that no longer reads: the app says it again when it connects)
            }
          }
      } finally {
        db.close();
      }
    }
    this.kept = got;
    return got;
  }

  /** Whether `name` is an app that connected (now or before). */
  has(name: string): boolean {
    return this.rows().has(name);
  }

  /** An app connecting on `ends` (module doc). */
  connect(ends: MessageEnds, host: ConnectHost): void {
    let name = "";
    const conn = new Connection(ends, "a connected app", (call, args, incoming, serial) =>
      host.serve(name)(call, args, incoming, serial),
    );
    void conn
      .exchange(
        () => ({ protocol: VERSION, calls: host.calls(name), pid: process.pid }),
        (theirs) => {
          const said = this.check(theirs, (n) => host.installed(n));
          if (typeof said === "string") return said;
          name = said.name;
          this.keep(said.name, said.data, host.now());
          host.found(); // (found now, its calls known for Galaxia's hello)
          return null;
        },
      )
      .then(
        async (theirs) => {
          this.process(name).take(conn, typeof theirs.pid === "number" ? theirs.pid : null);
          try {
            await this.open(name, theirs, host);
          } catch (err) {
            host.say(`platform: ${name} connected, its instance not opened: ${(err as Error).message}`);
          }
        },
        (err: Error) => host.say(`platform: an app that connected was refused: ${err.message}`),
      );
  }

  /** A connected app's instance, as its hello says where (`connect`). */
  private async open(name: string, hello: Record<string, unknown>, host: ConnectHost): Promise<void> {
    const text = (k: string) => (typeof hello[k] === "string" ? (hello[k] as string).trim() : "");
    const group = text("group") || (await host.defaultGroup());
    const log = this.process(name).log;
    if (!group) {
      log.say("no group to open its instance in: its hello names none");
      return;
    }
    const was = text("instance");
    if (was) {
      try {
        await host.places().find(group, was, name);
        log.say(`its instance ${was} in ${group}, as before`);
        return;
      } catch {
        // (closed since: the one apps.open gives)
      }
    }
    const places = host.places();
    await places.load([group]); // (what is open there known: an instance opened before is no new one)
    const had = new Set(places.all().filter((x) => x.app === name && x.gatherer === group).map((x) => x.id));
    const i = await places.open(name, group, text("folder") || null, {}, "user");
    const where = text("place");
    if (where && !had.has(i.id) && places.file) {
      places.file(group, i.id, where); // (filed where it asks as it first opens: after that, where the user puts it)
      log.say(`its instance ${i.id} in ${group}, filed in ${where}`);
    } else log.say(`its instance ${i.id} in ${group}`);
  }

  /** The app's hello read (module doc): {name, manifest, data}, or why Galaxia refuses it. `installed`: whether an
   * installed app has that name. */
  check(hello: Record<string, unknown>, installed: (name: string) => boolean): Said | string {
    const versions = refusal(
      VERSION,
      hello.protocol,
      `${String(hello.app || "the app")} (its galaxia_app)`,
      "this Galaxia",
    );
    if (versions) return versions;
    const data = hello.manifest;
    if (!data || typeof data !== "object" || Array.isArray(data))
      return (
        "its hello carries no manifest: an app Galaxia did not start says who it is -- its app.toml's data, as " +
        "`manifest` (DESIGN.md, step 28)"
      );
    let m: Manifest;
    try {
      m = parseManifest(asConnected(data), null, { where: "its hello's manifest" });
    } catch (err) {
      return (err as Error).message;
    }
    const why = tooNew(m) || installRefusal(checkedOf(m), false);
    if (why) return why;
    if (installed(m.name))
      return (
        `an app named ${m.name} is installed here: a connected app may not take its name (uninstall it, or name ` +
        "this one otherwise)"
      );
    return { name: m.name, manifest: this.held(m), data: data as Record<string, unknown> };
  }

  /** App `name`'s manifest kept as `data` says it (its hello's): the last one wins. */
  keep(name: string, data: Record<string, unknown>, now: number): void {
    const text = JSON.stringify(data);
    const db = this.store.write(OWNER, TABLE);
    try {
      db.prepare(
        `INSERT INTO ${TABLE} (name, manifest, seen) VALUES (?, ?, ?) ` +
          "ON CONFLICT (name) DO UPDATE SET manifest = excluded.manifest, seen = excluded.seen",
      ).run(name, text, now);
    } finally {
      db.close();
    }
    this.rows().set(name, data);
    this.parsed.delete(name);
    const p = this.processes.get(name);
    if (p) p.label = this.manifests().get(name)?.label ?? name;
  }

  /** Every app kept, by name, as Galaxia holds it (module doc). One whose kept manifest no longer parses (an older
   * Galaxia's) is left out until it connects again. */
  manifests(): Map<string, Manifest> {
    const out = new Map<string, Manifest>();
    for (const [name, data] of this.rows()) {
      let m = this.parsed.get(name);
      if (!m) {
        try {
          m = this.held(parseManifest(asConnected(data), null, { where: `${name}'s manifest, as it connected` }));
        } catch {
          continue;
        }
        this.parsed.set(name, m);
      }
      out.set(name, m);
    }
    return out;
  }

  /** App `name`'s backend process, made once (connected or not). */
  process(name: string): DialedProcess {
    let p = this.processes.get(name);
    if (!p) {
      p = new DialedProcess(name, new Log(path.join(this.appsFolder, name, LOG)), this.manifests().get(name)?.label);
      this.processes.set(name, p);
    }
    return p;
  }

  /** These, each its manifest and whether it runs now (`listing`, module doc). */
  listing(): { manifest: Manifest; running: boolean }[] {
    return [...this.manifests()]
      .filter(([name]) => this.holds(name))
      .map(([name, manifest]) => ({ manifest, running: this.connected(name) }));
  }

  /** App `name` forgotten (module doc), every group's records read first (the caller's) -> "connected". Error: it is
   * none of these (an installed app's name is the installed app's: never touched here), or it runs now -- forgotten,
   * it would connect again as it is. */
  async forget(name: string, data: boolean): Promise<string> {
    if (!this.holds(name)) throw new Error(`${name} isn't an app that connected here`);
    const label = this.manifests().get(name)?.label ?? name;
    if (this.connected(name))
      throw new Error(`${label} is running: stop it first, or it connects again as soon as it is forgotten`);
    const host = this.host;
    if (!host) throw new Error(`${label}: nothing serves the apps yet`);
    const places = host.places();
    for (const i of places.all().filter((x) => x.app === name)) await places.close(i.gatherer, i.id, "user");
    const db = this.store.write(OWNER, TABLE);
    try {
      db.prepare(`DELETE FROM ${TABLE} WHERE name = ?`).run(name);
    } finally {
      db.close();
    }
    this.rows().delete(name);
    this.parsed.delete(name);
    this.processes.delete(name);
    const folder = path.join(this.appsFolder, name);
    for (const f of fs.existsSync(folder) ? fs.readdirSync(folder) : [])
      if (f === LOG || f.startsWith(`${LOG}.`) || (data && f === "data"))
        fs.rmSync(path.join(folder, f), { recursive: true, force: true });
    try {
      fs.rmdirSync(folder); // (empty now: nothing of it left)
    } catch {
      // (not there, or its data kept)
    }
    host.found(); // (its tools gone from what agents are given)
    return "connected";
  }

  /** Whether app `name` is connected now. */
  connected(name: string): boolean {
    return this.processes.get(name)?.connected ?? false;
  }

  /** Every process, the platform ending: each connection closed. */
  async close(): Promise<void> {
    await Promise.all([...this.processes.values()].map((p) => p.stop()));
  }

  /** A connected app's manifest as Galaxia holds it: no panel of Galaxia's to serve (C4: its UI is its own), installed
   * in no folder. */
  private held(m: Manifest): Manifest {
    return { ...m, panel: null, folder: null };
  }
}
