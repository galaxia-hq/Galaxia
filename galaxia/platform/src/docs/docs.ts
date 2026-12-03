// Every file open for editing (livedocs.py's LiveDocs, rule by rule): one room each (@galaxia/livedocs' Room), whatever
// app or page opened it, each looked at on disk every POLL seconds while it is open -- its change on disk taken in;
// with no page left, its conflict zone cleared ZONE_GRACE seconds after (a page's stream may come back), and the file
// closed LINGER seconds after if nothing in it is unsaved and no actor's change put in through an app waits in it (its
// proposals, or lines the pages were editing). An app may put an actor's change into a file no page has open (`view`,
// `put`): the file is opened for it, and closed as one its last page left. Only a regular file of UTF-8 text, at most
// MAX_BYTES, opens, and only under the root the page names.
//
// And a folder's listing as the Editor shows it: its entries -- folders first, then files, by name -- each with whether
// pages edit it now, whether it has changes no one saved, how many actors' proposals wait in it, the actors that
// changed it lately (AgentAPI's `writers`) and those whose changes to it wait for the reader.
import { Room, putBy, DocError, Changing, type Conn } from "@galaxia/livedocs/room";
import fs from "node:fs";
import type { AgentCalls } from "../protocols/link.ts";
import { cmpKeys, lower } from "../shared/habits.ts";
import {
  abspath,
  diskOf,
  home,
  MAX_BYTES,
  MAX_ENTRIES,
  mtimeOf,
  osError,
  realpath,
  resolve,
  SKIPPED,
  TEMP,
  user,
} from "./files.ts";

export const POLL = 0.4; // seconds between looks at each open file
export const LINGER = 30.0; // seconds a file with nothing unsaved stays open after its last page goes
export const RECENT = 1800.0; // seconds an actor's change to a file counts in a listing's `writers`
export const CREDIT = 3.0; // seconds an actor's recorded change may come before the change on disk it made
export const ZONE_GRACE = 5.0; // seconds the conflict zone stays after the last page with the file open goes

/** An agent that changed a file lately (AgentAPI's Writer). */
export interface Writer {
  gatherer: string;
  channel: string;
  at: number;
  how: string;
}

/** `ms` milliseconds, waited without letting anything else run (time.sleep in a request's own thread, the Python
 * server's: here only while a file being opened is written meanwhile, at most five times 50 ms). */
function sleepSync(ms: number): void {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}

/** Writers, each actor's latest kept, the latest first. */
function latest(found: Writer[]): Writer[] {
  const kept = new Map<string, Writer>();
  for (const w of found) {
    const key = JSON.stringify([w.gatherer, w.channel]);
    const had = kept.get(key);
    if (!had || w.at > had.at) kept.set(key, w);
  }
  return [...kept.values()]
    .map((w, i) => ({ w, i }))
    .sort((p, q) => q.w.at - p.w.at || p.i - q.i)
    .map((p) => p.w);
}

export class LiveDocs {
  readonly rooms = new Map<string, Room>();
  /** AgentAPI, when the platform reaches it: who changed which files */
  agents: AgentCalls | null;
  readonly now: () => number;
  poll: number;
  /** the largest file opened (MAX_BYTES; a test's less) */
  maxBytes = MAX_BYTES;
  lingerS = LINGER;
  #timer: ReturnType<typeof setInterval> | null = null;

  constructor(o: { agents?: AgentCalls | null; now?: () => number; poll?: number | null; watch?: boolean } = {}) {
    this.agents = o.agents ?? null;
    this.now = o.now ?? (() => Date.now() / 1000);
    this.poll = o.poll ?? POLL;
    if (o.watch !== false) this.watch();
  }

  /** Each open file looked at every `poll` seconds, until `close`. */
  watch(): void {
    if (this.#timer) clearInterval(this.#timer);
    this.#timer = setInterval(() => this.look(), this.poll * 1000);
    this.#timer.unref?.();
  }

  room(file: string, root: string, create = false): Room {
    const real = resolve(file, root);
    let room = this.rooms.get(real);
    if (!room) {
      if (!create) throw new DocError(`${file} is not open. Open it again.`);
      for (let n = 0; n < 5 && !room; n++) {
        try {
          room = new Room(
            real,
            diskOf(real, () => this.maxBytes),
            { now: this.now },
          );
          this.rooms.set(real, room);
        } catch (err) {
          if (!(err instanceof Changing)) throw err;
          sleepSync(50);
        }
      }
      if (!room) throw new DocError(`${file} keeps changing on disk. Try opening it again in a moment.`);
    }
    return room;
  }

  // -- the pages'

  join(file: string, root: string, cid: string, client: number, hold = "zone"): { room: Room; conn: Conn } {
    if (!cid) throw new DocError("a connection id, please");
    const room = this.room(file, root, true);
    return { room, conn: room.join(cid, client, hold) };
  }

  hold(file: string, root: string, cid: string, how: string): Record<string, unknown> {
    return this.room(file, root).hold(cid, how);
  }

  state(file: string, root: string): Record<string, unknown> {
    return this.room(file, root).state();
  }

  view(file: string, root: string, channel: unknown = null): string {
    return this.room(file, root, true).view(channel);
  }

  put(file: string, root: string, seen: string, wanted: string, by: unknown, how: string): Record<string, unknown> {
    return this.room(file, root, true).put(seen, wanted, by, how);
  }

  /** How many actors' proposals wait in the file `real` (a real path) -- or, a folder, in the files under it -- open by
   * a page or not. */
  proposed(real: string, folder: boolean): number {
    const top = real.replace(/\/+$/, "") + "/";
    let n = 0;
    for (const [p, room] of this.rooms)
      if (folder ? p.startsWith(top) : p === real)
        for (const c of room.conflicts.values()) if (putBy(c, undefined, "approve")) n++;
    return n;
  }

  edit(file: string, root: string, cid: string, update: Uint8Array): Record<string, unknown> {
    return this.room(file, root).edit(cid, update);
  }

  aware(file: string, root: string, cid: string, update: Uint8Array): void {
    this.room(file, root).aware(cid, update);
  }

  save(file: string, root: string): Record<string, unknown> {
    return this.room(file, root).save();
  }

  settle(
    file: string,
    root: string,
    conflict: string,
    take: string,
    text: string | null = null,
    theirs: string | null = null,
    mine: string | null = null,
  ): Record<string, unknown> {
    return this.room(file, root).settle(conflict, take, text, theirs, mine);
  }

  clearZone(file: string, root: string): Record<string, unknown> {
    return this.room(file, root).clearZone();
  }

  /** The directory's entries -- folders first, then files, by name -- each with whether pages edit it now, whether it
   * has changes no one saved, how many actors' proposals wait in it, open by a page or not (`proposed`: a folder's, in
   * the files in it), the actors that changed it since `since` (AgentAPI's `writers`, none without it; no `since`: in
   * the last RECENT seconds), and the actors whose changes to it wait for the reader (`waiting`: [{gatherer, channel}])
   * -- a folder's: of the files in it, all the way down. Its `pending` is 0: what agents' branches held (they were
   * removed), kept for the apps' protocol 1.x, which only adds to an answer. */
  async listing(directory: string, root: string, since: number | null = null): Promise<Record<string, unknown>> {
    const real = resolve(directory, root);
    const entries: Record<string, unknown>[] = [];
    let more = false;
    let found: fs.Dirent[];
    try {
      found = fs.readdirSync(real, { withFileTypes: true });
    } catch (err) {
      const code = (err as NodeJS.ErrnoException).code;
      if (code === "ENOENT" || code === "ENOTDIR") throw new DocError(`${directory} is not a directory`);
      if (code === "EACCES" || code === "EPERM") throw new DocError(`no permission to read ${directory}`);
      throw osError(err, real);
    }
    for (const entry of found) {
      if (SKIPPED.has(entry.name) || entry.name.endsWith(TEMP)) continue;
      if (entries.length >= MAX_ENTRIES) {
        more = true;
        break;
      }
      const p = real === "/" ? `/${entry.name}` : `${real}/${entry.name}`;
      let st: fs.BigIntStats;
      try {
        st = fs.statSync(p, { bigint: true });
      } catch {
        continue; // a link to nothing
      }
      const isDir = st.isDirectory();
      const room = this.rooms.get(entry.isSymbolicLink() ? realpath(p) : p);
      entries.push({
        name: entry.name,
        dir: isDir,
        size: Number(st.size),
        mtime: mtimeOf(st),
        pages: room ? room.conns.size : 0,
        dirty: !!(room && room.dirty),
        conflicts: room ? [...room.conflicts.values()].filter((c) => c.agent === null).length : 0,
        proposed: this.proposed(realpath(p), isDir),
        pending: 0,
      });
    }
    const byEntry = new Map<string, Writer[]>(); // by entry: its own writers, or those of what is in it
    const changed: Record<string, Writer[]> = this.agents
      ? ((await this.agents.call("writers", {
          directories: [real, abspath(directory)],
          since: since === null ? this.now() - RECENT : since,
        })) as Record<string, Writer[]>)
      : {};
    for (const [rel, ws] of Object.entries(changed)) {
      const top = rel.split("/")[0];
      const list = byEntry.get(top) ?? [];
      list.push(...ws);
      byEntry.set(top, list);
    }
    const waiting = this.waiting(real, changed);
    for (const e of entries) {
      e.writers = latest(byEntry.get(e.name as string) ?? []);
      e.waiting = [...(waiting.get(e.name as string) ?? new Map()).values()]
        .sort((p, q) => cmpKeys(p, q))
        .map(([g, c]) => ({ gatherer: g, channel: c }));
    }
    const sorted = entries
      .map((e) => ({ e, k: [!e.dir, lower(e.name as string)] }))
      .sort((p, q) => cmpKeys(p.k, q.k))
      .map((p) => p.e);
    return { dir: directory, entries: sorted, more, now: this.now(), user: user(), home: home() };
  }

  /** By entry of the directory `real`: the actors [gatherer, channel] with a change to a file open here (it, or one in
   * it) that waits for the reader -- put in through an app and not taken in yet (a proposal, or lines the pages are
   * editing: Room.put); or one to lines the pages changed too, a conflict not settled: every actor whose change to the
   * file (`changed`: `writers`, by its path from `real`) is recorded from the conflict's start on. */
  waiting(real: string, changed: Record<string, Writer[]>): Map<string, Map<string, [unknown, unknown]>> {
    const top = real.replace(/\/+$/, "") + "/";
    const out = new Map<string, Map<string, [unknown, unknown]>>();
    for (const [p, room] of this.rooms) {
      if (!p.startsWith(top)) continue;
      const rel = p.slice(top.length);
      for (const c of room.conflicts.values()) {
        const whose: [unknown, unknown][] =
          c.agent !== null
            ? [[c.agent.gatherer ?? null, c.agent.channel ?? null]]
            : (changed[rel] ?? []).filter((w) => w.at >= c.since - CREDIT).map((w) => [w.gatherer, w.channel]);
        const key = rel.split("/")[0];
        const set = out.get(key) ?? new Map<string, [unknown, unknown]>();
        for (const k of whose) if (k[0] && k[1]) set.set(JSON.stringify(k), k);
        out.set(key, set);
      }
    }
    return out;
  }

  /** Each open file looked at: its change on disk taken in; with no page left, its conflict zone cleared, and the file
   * closed if nothing in it is unsaved, and no actor's change put in through an app waits in it. */
  look(): void {
    for (const [real, room] of [...this.rooms]) {
      try {
        room.check();
      } catch {
        // the next look; the page keeps what it has
      }
      const idle = room.idleSince === null ? null : this.now() - room.idleSince;
      if (idle !== null && idle > ZONE_GRACE && room.zone.length) room.zone = []; // its pages closed it
      const held = [...room.conflicts.values()].some((c) => putBy(c)); // an actor's, waiting for the pages
      if (idle !== null && !room.dirty && !held && idle > this.lingerS) this.rooms.delete(real);
    }
  }

  /** No more looks, and every page's connection ended. */
  close(): void {
    if (this.#timer) clearInterval(this.#timer);
    this.#timer = null;
    for (const room of this.rooms.values()) for (const conn of room.conns.values()) conn.queue.put(null);
  }
}
