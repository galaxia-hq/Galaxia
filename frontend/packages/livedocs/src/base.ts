// A room's document and the file it is of (room.ts's Room is this and the settling of conflicts, an actor's change):
// the pages that join and leave it, their edits and cursors, the conflict zone and the conflicts moved with each edit,
// the file's change on disk merged in (`check`), the document saved (`save`) or an accepted change written onto what
// the file has (`putDiskSteps`). Positions are Yjs's, UTF-16 units. An operation that merges is Steps too (asks.ts:
// `checkSteps`, `saveSteps`, `putDiskSteps`), each merge and diff it needs an Ask its caller may answer elsewhere (the
// platform's docs/: a worker thread, for a large file); its method runs it, every ask answered at once.
import * as Y from "yjs";
import { apply } from "./change.ts";
import { changes, inline, merged as merging, type Steps } from "./asks.ts";
import {
  Changing,
  Conflict,
  Conn,
  DocError,
  HOLDS,
  lineRanges,
  type Disk,
  type Mark,
  type Signature,
} from "./conflict.ts";
import type { Range } from "./merge.ts";
import { lines as splitLines, repr } from "./text.ts";

/** The document's one shared type: the file's text. */
export const ROOT = "text";

export interface RoomOptions {
  /** seconds since the epoch (time.time) */
  now?: () => number;
  /** a new id, 32 hex digits (uuid4().hex) */
  id?: () => string;
}

export class RoomBase {
  readonly path: string;
  readonly file: Disk;
  /** this document: a page that had another (the platform restarted) starts again from this one */
  readonly epoch: string;
  readonly doc: Y.Doc;
  readonly text: Y.Text;
  /** the file as last read or written here */
  disk: string;
  sig: Signature;
  missing = false;
  error = "";
  dirty = false;
  /** when the file last changed on disk while open */
  changed: number | null = null;
  /** when it was last saved from here */
  saved: number | null = null;
  /** the conflict zone: [start, end] of the document */
  zone: number[][] = [];
  /** an edit being applied is a page's: put in the zone */
  protected fromPage = false;
  conflicts = new Map<string, Conflict>();
  /** the lines actors put in live (`put`): [start, end, gatherer, channel] */
  marks: Mark[] = [];
  conns = new Map<string, Conn>();
  /** when its last page went (none came yet: when it opened) */
  idleSince: number | null;
  readonly now: () => number;
  protected readonly newId: () => string;

  /** The file at `path` opened: read through `file` (Changing, DocError thrown as it throws them). */
  constructor(path: string, file: Disk, o: RoomOptions = {}) {
    this.now = o.now ?? (() => Date.now() / 1000);
    this.newId = o.id ?? (() => globalThis.crypto.randomUUID().replace(/-/g, ""));
    const { text, sig } = file.read();
    this.path = path;
    this.file = file;
    this.epoch = this.newId();
    this.doc = new Y.Doc();
    this.text = this.doc.getText(ROOT);
    if (text) this.text.insert(0, text);
    this.disk = text;
    this.sig = sig;
    this.idleSince = this.now();
    this.text.observe((event) => this.moved(event));
  }

  /** Each conflict's lines, the conflict zone and the actors' marks, moved with an edit to the document, any page's or
   * this one's (Yjs's delta): what is put in a conflict's lines, or at their edges, theirs; what is put inside the
   * zone's ranges, or a mark's, not at their edges, theirs. A page's edit is put in the zone: what it put in, and where
   * it took something out (an empty range). */
  protected moved(event: Y.YTextEvent): void {
    if (!this.conflicts.size && !this.zone.length && !this.marks.length && !this.fromPage) return;
    let at = 0;
    for (const op of event.delta) {
      if (op.retain !== undefined) at += op.retain;
      else if (op.insert !== undefined) {
        const n = typeof op.insert === "string" ? op.insert.length : 1;
        for (const c of this.conflicts.values()) {
          if (at < c.start) {
            c.start += n;
            c.end += n;
          } else if (at <= c.end) c.end += n;
        }
        for (const z of [...this.zone, ...this.marks]) {
          if (at <= (z[0] as number)) {
            z[0] = (z[0] as number) + n;
            z[1] = (z[1] as number) + n;
          } else if (at < (z[1] as number)) z[1] = (z[1] as number) + n;
        }
        if (this.fromPage) this.zone.push([at, at + n]);
        at += n;
      } else if (op.delete !== undefined) {
        const n = op.delete;
        for (const c of this.conflicts.values()) {
          c.start = c.start <= at ? c.start : Math.max(at, c.start - n);
          c.end = c.end <= at ? c.end : Math.max(at, c.end - n);
        }
        for (const z of [...this.zone, ...this.marks]) {
          const z0 = z[0] as number;
          const z1 = z[1] as number;
          z[0] = z0 <= at ? z0 : Math.max(at, z0 - n);
          z[1] = z1 <= at ? z1 : Math.max(at, z1 - n);
        }
        if (this.fromPage) this.zone.push([at, at]);
      }
    }
    if (this.fromPage) this.joinZone();
  }

  /** The conflict zone's ranges that meet, one. */
  protected joinZone(): void {
    const kept: number[][] = [];
    for (const z of [...this.zone].sort((p, q) => p[0] - q[0] || p[1] - q[1])) {
      const last = kept[kept.length - 1];
      if (last && z[0] <= last[1]) last[1] = Math.max(last[1], z[1]);
      else kept.push(z);
    }
    this.zone = kept;
  }

  /** The conflict zone without what it has from `a` to `b`, an empty range there too: lines about to be put in place
   * of others, not left marking the line after them. */
  protected unzone(a: number, b: number): void {
    const kept: number[][] = [];
    for (const [z0, z1] of this.zone) {
      if (z1 < a || z0 > b || (z1 === a && z0 < a) || (z0 === b && z1 > b)) {
        kept.push([z0, z1]);
        continue;
      }
      if (z0 < a) kept.push([z0, a]);
      if (z1 > b) kept.push([b, z1]);
    }
    this.zone = kept;
  }

  /** The conflict zone cleared: its lines the file's to change, as any other. */
  clearZone(): Record<string, unknown> {
    this.zone = [];
    this.restate();
    return this.state();
  }

  state(): Record<string, unknown> {
    const hold = this.holdNow();
    return {
      dirty: this.dirty,
      missing: this.missing,
      error: this.error,
      changed: this.changed,
      saved: this.saved,
      pages: this.conns.size,
      now: this.now(),
      conflicts: [...this.conflicts.values()]
        .sort((p, q) => p.start - q.start)
        .map((c) => ({
          id: c.id,
          from: c.start,
          to: c.end,
          base: c.base,
          theirs: c.theirs,
          at: c.at,
          since: c.since,
          zone: c.zone,
          agent: c.agent,
          asked: c.asked,
        })),
      hold,
      asking: hold === "ask",
      zone: this.zone.map(([a, b]) => [a, b]),
      marks: this.marks
        .filter(([a, b]) => b > a)
        .map(([a, b, g, c]) => ({ from: a, to: b, gatherer: g ?? null, channel: c ?? null })),
    };
  }

  protected send(name: string, value: Record<string, unknown>, but: string | null = null): void {
    for (const conn of [...this.conns.values()]) if (conn.id !== but) conn.queue.put([name, value]);
  }

  protected restate(): void {
    const text = this.text.toString();
    for (const c of [...this.conflicts.values()])
      // made the file's by hand: settled
      if (text.slice(c.start, c.end) === c.theirs) this.conflicts.delete(c.id);
    this.dirty = text !== this.disk;
    this.send("state", this.state());
  }

  /** How the file's changes on disk are taken: the strictest of its pages' holds (HOLDS), "zone" with none. */
  protected holdNow(): string {
    let best: string | null = null;
    for (const c of this.conns.values())
      if (best === null || HOLDS.indexOf(c.hold as never) > HOLDS.indexOf(best as never)) best = c.hold;
    return best ?? "zone";
  }

  /** How the page `cid` takes the file's changes on disk from now: HOLDS. */
  hold(cid: string, how: string): Record<string, unknown> {
    if (!(HOLDS as readonly string[]).includes(how)) throw new DocError(`hold ${repr(how)}: ${HOLDS.join(", ")}`);
    const conn = this.conns.get(cid);
    if (!conn) throw new DocError("the file is no longer open here. Open it again.");
    conn.hold = how;
    this.restate();
    return this.state();
  }

  join(cid: string, client: number, hold = "zone"): Conn {
    if (!(HOLDS as readonly string[]).includes(hold)) throw new DocError(`hold ${repr(hold)}: ${HOLDS.join(", ")}`);
    const old = this.conns.get(cid);
    this.conns.delete(cid);
    if (old) old.queue.put(null); // the page's stream again (it reconnected): the old one ends
    const conn = new Conn(cid, client, hold);
    conn.queue.put([
      "init",
      {
        epoch: this.epoch,
        update: Y.encodeStateAsUpdate(this.doc),
        sv: Y.encodeStateVector(this.doc),
        state: null,
        aware: [...this.conns.values()].filter((c) => c.aware && c.aware.length).map((c) => c.aware),
      },
    ]);
    this.conns.set(cid, conn);
    this.idleSince = null;
    this.restate();
    return conn;
  }

  leave(conn: Conn): void {
    if (this.conns.get(conn.id) !== conn) return;
    this.conns.delete(conn.id);
    this.send("left", { client: conn.client });
    this.restate();
    if (!this.conns.size) this.idleSince = this.now();
  }

  edit(cid: string, update: Uint8Array): Record<string, unknown> {
    this.fromPage = true;
    try {
      Y.applyUpdate(this.doc, update);
    } finally {
      this.fromPage = false;
    }
    this.send("update", { update }, cid);
    this.restate();
    return this.state();
  }

  aware(cid: string, update: Uint8Array): void {
    const conn = this.conns.get(cid);
    if (!conn) throw new DocError("the file is no longer open here. Open it again.");
    conn.aware = update;
    this.send("aware", { update }, cid);
  }

  /** Take in the file's change on disk, if it has one. */
  check(): void {
    inline(this.checkSteps());
  }

  /** `check`, step by step (asks.ts). */
  *checkSteps(): Steps<void> {
    const sig = this.file.signature();
    if (sig === null) {
      if (!this.missing) {
        this.missing = true;
        this.restate();
      }
      return;
    }
    if (sig === this.sig && !this.missing) return;
    let text: string;
    let read: Signature;
    try {
      ({ text, sig: read } = this.file.read());
    } catch (err) {
      if (err instanceof Changing) return; // being written: the next look
      this.sig = sig; // no longer text, or too large: kept as it was here
      this.error = (err as Error).message;
      this.restate();
      return;
    }
    this.missing = false;
    this.error = "";
    this.sig = read;
    if (text === this.disk) return this.restate();
    const mine = this.text.toString();
    const ours = [...this.conflicts.values()].filter((c) => c.agent === null); // the disk's (not an actor's put)
    const hold = this.holdNow();
    const asking = hold === "ask"; // every line guarded: each change asked about
    const guard: Range[] = asking
      ? [[-1, splitLines(mine).length + 1]]
      : hold === "never"
        ? []
        : lineRanges(mine, this.zone as [number, number][]);
    const merged = yield* merging(
      this.disk,
      mine,
      text,
      guard,
      lineRanges(
        mine,
        ours.map((c) => [c.start, c.end] as const),
      ),
      hold === "never",
    );
    if (merged.text !== mine) {
      const ops = yield* changes(mine, merged.text);
      const before = Y.encodeStateVector(this.doc);
      apply(this.text, ops);
      this.send("update", { update: Y.encodeStateAsUpdate(this.doc, before), disk: true });
    }
    for (const [start, end, was, theirs, zone] of merged.conflicts) {
      let since = this.now();
      for (const old of [...this.conflicts.values()].filter((c) => c.agent === null)) {
        // the same lines' conflict before: this one in its place
        if (old.start <= end && start <= old.end) {
          since = Math.min(since, old.since);
          this.conflicts.delete(old.id);
        }
      }
      const c = new Conflict(start, end, was, theirs, {
        zone: zone && !asking,
        since,
        asked: asking,
        id: this.newId().slice(0, 12),
        now: this.now(),
      });
      if (merged.text.slice(start, end) !== theirs) this.conflicts.set(c.id, c);
    }
    this.disk = text;
    this.changed = this.now();
    this.restate();
  }

  /** The change from `before` to `after` (the document's) written to the file, onto what it has -- the lines the pages
   * typed and did not save left out. False, nothing written, where the change meets those: the next save writes it.
   * Step by step (asks.ts). */
  protected *putDiskSteps(before: string, after: string): Steps<boolean> {
    for (let n = 0; n < 3; n++) {
      const merged = yield* merging(before, this.disk, after);
      if (merged.conflicts.length) return false;
      if (merged.text === this.disk) return true;
      const sig = this.write(merged.text);
      if (sig !== null) {
        this.disk = merged.text;
        this.sig = sig;
        this.missing = false;
        return true;
      }
      yield* this.checkSteps(); // changed on disk meanwhile: taken in, and again
    }
    return false;
  }

  save(): Record<string, unknown> {
    return inline(this.saveSteps());
  }

  /** `save`, step by step (asks.ts). */
  *saveSteps(): Steps<Record<string, unknown>> {
    const shown = new Set(this.conflicts.keys());
    let text = "";
    let sig: Signature | null = null;
    for (let n = 0; n < 3; n++) {
      yield* this.checkSteps(); // the file's own change first, merged in
      for (const id of this.conflicts.keys())
        if (!shown.has(id))
          // where it was edited here too: shown, not saved over
          throw new DocError("The file changed on disk in lines edited here. Resolve the conflicts, then save.");
      text = this.text.toString();
      sig = this.write(text);
      if (sig !== null) break;
    }
    if (sig === null) throw new DocError("the file keeps changing on disk. Try saving again in a moment.");
    this.disk = text;
    this.sig = sig;
    for (const c of [...this.conflicts.values()]) if (c.agent === null) this.conflicts.delete(c.id); // those shown: settled as the lines kept here
    this.missing = false;
    this.error = "";
    this.saved = this.now();
    this.restate();
    return this.state();
  }

  /** `text` written in place of the file; null, and nothing written, if the file changed since it was last looked at. */
  protected write(text: string): Signature | null {
    return this.file.write(text, this.missing ? null : this.sig);
  }
}
