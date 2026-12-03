// A file open for editing (livedocs.py's Room, rule by rule): its document -- a Yjs one, of which every page editing
// it holds a copy -- the pages editing it, and the file as last read or written here; what the file on disk changes
// merged in as it lands, three ways, as version control merges (merge.ts), around what the pages typed and did not
// save. No I/O: the file is a Disk the caller gives (the platform's docs/: node:fs), as are the clock and the ids.
//
//   a page opens the file      `join`: the file's document, every other page's cursor, and then -- through its stream
//                              (`Conn.queue`) -- the others' edits and cursors, and the disk's changes, as they come
//   a page edits               `edit`: its update applied here, and sent on to the other pages; what it changed put in
//                              the conflict zone (`zone`: ranges of the document, moved with each edit, until a page
//                              clears it, or the last page goes -- the service's ZONE_GRACE after)
//   a page's cursor moves      `aware`: kept (a page that opens the file later is sent it), and sent on (y-protocols'
//                              awareness updates, passed through unread)
//   the file changes on disk   `check`, as the service looks: `merge` of the file as last read or written here
//                              (`disk`), the document, and the file now; the merged text made the document's (an edit
//                              here, sent to every page), and each conflict kept (`Conflict`: where the pages' lines
//                              are, moved with each edit, and the file's)
//   a page settles a conflict  `settle`: the pages' lines kept, the file's taken in their place, or both -- or lines the
//                              page made of the file's in its box (Edit), in place of the pages' (`edited`)
//   a page saves               `save`: the document written to the file, in place of it -- the file's own change taken
//                              in first, and not saved over where it is a conflict found then; a conflict shown before
//                              is settled as the pages' lines. Saved, the zone's lines are still its: a change on disk
//                              to them is a conflict (`Conflict.zone`), the pages say which
//   a page holds it            `hold`: how a page takes the file's changes on disk (HOLDS), the strictest of the pages'
//                              counting -- "zone" (the default: merged, but for the conflict zone), "ask" (every change
//                              asked about, not merged in: `Conflict.asked`; Reject writes the document's lines over the
//                              file's), or "never" (every change merged in, the zone too; lines the pages changed
//                              differently, and did not save, take the file's)
//   an actor changes it        `put`: the whole text as the actor wants it (from what it read: `view`) -- "live", its
//   through an app             changes in the document at once, marked in its hue (`marks`), and written to the file
//                              (its lines only); those to the conflict zone's lines held for the pages (a Conflict with
//                              `agent`, why "zone"). Or "propose": none of it in, each change held for the pages to
//                              accept or reject (why "approve") -- the actor reading the text with its own proposals in
//                              (`view`), its next change building on them; accepted, written to the file
//
// Positions are Yjs's, UTF-16 units -- the page's, JavaScript's -- where pycrdt's were UTF-8 bytes (and the Python
// server's state converted them to UTF-16 as it answered): the same places, counted as the page counts them.
//
// An operation that merges or diffs is Steps too (asks.ts: `settleSteps`, `putSteps`, and base.ts's `checkSteps`,
// `saveSteps`), its method the same run with every ask answered at once.
import * as Y from "yjs";
import { apply } from "./change.ts";
import { changes, inline, merged as merging, opcodes, type Steps } from "./asks.ts";
import { RoomBase } from "./base.ts";
import { Conflict, DocError, equal, lineRanges, PUTS, putBy, TAKES, truthy } from "./conflict.ts";
import { meets, guarded } from "./merge.ts";
import { lines as splitLines, repr } from "./text.ts";

export { ROOT, RoomBase, type RoomOptions } from "./base.ts";
export { answer, answered, inline, size, type Answer, type Ask, type Steps } from "./asks.ts";
export {
  Changing,
  Conflict,
  Conn,
  DocError,
  HOLDS,
  lineRanges,
  PUTS,
  putBy,
  Queue,
  TAKES,
  type Disk,
  type Mark,
  type Signature,
} from "./conflict.ts";

export class Room extends RoomBase {
  /** A conflict settled: the pages' lines kept (`mine`), the file's in their place (`theirs`), or the file's after
   * them (`both`) -- or `text`, which a page made of the file's lines in its box, in their place (`edited`; `theirs`
   * and `mine`: the file's lines and the pages' it began from, as `settling` says). */
  settle(
    conflict: string,
    take: string,
    text: string | null = null,
    theirs: string | null = null,
    mine: string | null = null,
  ): Record<string, unknown> {
    return inline(this.settleSteps(conflict, take, text, theirs, mine));
  }

  /** `settle`, step by step (asks.ts). */
  *settleSteps(
    conflict: string,
    take: string,
    text: string | null = null,
    theirs: string | null = null,
    mine: string | null = null,
  ): Steps<Record<string, unknown>> {
    const c = this.settling(conflict, take, text, theirs, mine);
    const raw = this.text.toString();
    const here = raw.slice(c.start, c.end);
    if (putBy(c, undefined, "approve") && (take === "theirs" || take === "both") && here !== c.base)
      throw new DocError("these lines changed since it was proposed. Reject it or edit it in its box.");
    // what the file on disk has here now: the file's lines, where it asked; else the document's
    const before = c.asked ? raw.slice(0, c.start) + c.theirs + raw.slice(c.end) : raw;
    this.conflicts.delete(c.id);
    this.take(c, take, text);
    if (c.asked || putBy(c)) yield* this.putDiskSteps(before, this.text.toString()); // the lines it settles as, written
    this.restate();
    return this.state();
  }

  /** The conflict `take` may settle. Edited (`text`), only if the file's lines are still those the page began from
   * (`theirs`) -- not changed again on disk, or by its actor, meanwhile -- and the pages' lines too (`mine`): else the
   * page is to look again, not to put its lines over what it did not see. */
  settling(
    conflict: string,
    take: string,
    text: string | null = null,
    theirs: string | null = null,
    mine: string | null = null,
  ): Conflict {
    if (!(TAKES as readonly string[]).includes(take)) throw new DocError(`take ${repr(take)}: ${TAKES.join(", ")}`);
    const c = this.conflicts.get(conflict);
    if (!c) throw new DocError("that conflict is settled already");
    if (take === "edited") {
      if (typeof text !== "string") throw new DocError("edited: the lines, please");
      if (theirs !== null && theirs !== c.theirs)
        throw new DocError("the proposed lines changed since you started editing. Check them again.");
      if (mine !== null && mine !== this.text.toString().slice(c.start, c.end))
        throw new DocError("your lines changed since you started editing. Check them again.");
    }
    return c;
  }

  /** `c`'s lines in the document made `text` -- sent to every page -- the other conflicts where they were (one at
   * either edge is not this one's to grow). */
  protected replaceLines(c: Conflict, text: string): void {
    const start = c.start;
    const end = c.end;
    const n = text.length;
    const others = new Map<string, [number, number]>();
    for (const o of this.conflicts.values()) if (o !== c) others.set(o.id, [o.start, o.end]);
    const before = Y.encodeStateVector(this.doc);
    if (end > start) this.text.delete(start, end - start);
    if (text) this.text.insert(start, text);
    c.start = start;
    c.end = start + n;
    const shift = n - (end - start);
    for (const o of this.conflicts.values()) {
      const was = others.get(o.id);
      if (!was) continue;
      const [a, b] = was;
      if (b <= start) [o.start, o.end] = [a, b];
      else if (a >= end) [o.start, o.end] = [a + shift, b + shift];
    }
    this.send("update", { update: Y.encodeStateAsUpdate(this.doc, before) });
  }

  /** What settling `c` puts in the document: nothing (`mine`), its lines in place of the pages' (`theirs`), or after
   * them (`both`), or `text` in place of the pages' (`edited`: the pages' lines now, the conflict zone's) -- sent to
   * every page. */
  take(c: Conflict, take: string, text: string | null = null): void {
    if (take === "edited") {
      this.unzone(c.start, c.end);
      this.replaceLines(c, text || "");
      this.zone.push([c.start, c.end]);
      this.joinZone();
      return;
    }
    if (take === "mine") return;
    const before = Y.encodeStateVector(this.doc);
    if (take === "theirs") {
      if (c.end > c.start) this.text.delete(c.start, c.end - c.start);
      if (c.theirs) this.text.insert(c.start, c.theirs);
    } else if (c.theirs) {
      const mine = this.text.toString().slice(c.start, c.end);
      this.text.insert(c.end, (mine && !mine.endsWith("\n") ? "\n" : "") + c.theirs);
    }
    this.send("update", { update: Y.encodeStateAsUpdate(this.doc, before) });
  }

  /** The text as the actor `channel` would have it: its proposals (`put`'s) in, each in place of its lines. */
  view(channel: unknown = null): string {
    const raw = this.text.toString();
    const out: string[] = [];
    let at = 0;
    if (truthy(channel)) {
      const mine = [...this.conflicts.values()]
        .filter((c) => putBy(c, channel, "approve"))
        .sort((p, q) => p.start - q.start);
      for (const c of mine) {
        if (c.start < at) continue; // (they never overlap: one actor's are made together)
        out.push(raw.slice(at, c.start), c.theirs);
        at = c.end;
      }
    }
    out.push(raw.slice(at));
    return out.join("");
  }

  /** An actor's change, `wanted` -- the whole text as it wants it -- made of `seen` (what it read: `view`, its
   * proposals in, for "propose"), put in as `how` says (PUTS; module doc). Where the text changed meanwhile, its change
   * is merged onto it; where they meet, refused. `by`: who it is, as the app says ({gatherer, channel, ...}), kept on
   * what is held. -> {landed: lines changed, held: [conflict ids], proposed: [ids], state}. */
  put(seen: string, wanted: string, by: unknown, how: string): Record<string, unknown> {
    return inline(this.putSteps(seen, wanted, by, how));
  }

  /** `put`, step by step (asks.ts). */
  *putSteps(seen: string, wanted: string, by: unknown, how: string): Steps<Record<string, unknown>> {
    if (!(PUTS as readonly string[]).includes(how)) throw new DocError(`how ${repr(how)}: ${PUTS.join(", ")}`);
    if (!by || typeof by !== "object" || Array.isArray(by) || !truthy((by as Record<string, unknown>).channel))
      throw new DocError("who is changing it? (by: {channel, ...})");
    const who = by as Record<string, unknown>;
    const channel = who.channel;
    yield* this.checkSteps(); // the file's own change first
    const now = how === "propose" ? this.view(channel) : this.text.toString();
    if (now !== seen) {
      const merged = yield* merging(seen, now, wanted);
      if (merged.conflicts.length)
        throw new DocError("the file changed where you are changing it, since you read it: read it again");
      wanted = merged.text;
    }
    const doc = this.text.toString();
    if (how === "propose") return yield* this.proposeSteps(doc, wanted, who);
    const lines = splitLines(doc);
    const want = splitLines(wanted);
    const guard = lineRanges(doc, this.zone as [number, number][]);
    const heldAt = lineRanges(
      doc,
      [...this.conflicts.values()].map((c) => [c.start, c.end] as const),
    );
    const out: string[] = [];
    const spots: [boolean, number, number, string, string][] = []; // [landed?, start, end line in out, base, theirs]
    let at = 0;
    for (const [tag, i1, i2, j1, j2] of yield* opcodes(lines, want)) {
      if (tag === "equal") continue;
      for (const line of lines.slice(at, i1)) out.push(line);
      const base = lines.slice(i1, i2);
      const put = want.slice(j1, j2);
      if (guarded(i1, i2, guard) || meets(i1, i2, heldAt)) {
        // lines the pages are editing: theirs to say
        spots.push([false, out.length, out.length + base.length, base.join(""), put.join("")]);
        for (const line of base) out.push(line);
      } else {
        spots.push([true, out.length, out.length + put.length, base.join(""), put.join("")]);
        for (const line of put) out.push(line);
      }
      at = i2;
    }
    for (const line of lines.slice(at)) out.push(line);
    const landed = out.join("");
    const starts = [0];
    for (const line of out) starts.push(starts[starts.length - 1] + line.length);
    if (landed !== doc) {
      const ops = yield* changes(doc, landed);
      const before = Y.encodeStateVector(this.doc);
      apply(this.text, ops);
      this.send("update", { update: Y.encodeStateAsUpdate(this.doc, before), by: channel });
    }
    const gatherer = who.gatherer === undefined ? null : who.gatherer;
    this.marks = this.marks.filter((m) => !(equal(m[2], gatherer) && equal(m[3], channel)));
    const held: string[] = [];
    for (const [ok, a, b, base, theirs] of spots) {
      if (ok) {
        if (b > a) this.marks.push([starts[a], starts[b], gatherer, channel]); // what it put in, in its hue
        continue;
      }
      const c = new Conflict(starts[a], starts[b], base, theirs, {
        zone: true,
        agent: { ...who, put: true, why: "zone" },
        id: this.newId().slice(0, 12),
        now: this.now(),
      });
      this.conflicts.set(c.id, c);
      held.push(c.id);
    }
    if (landed !== doc) yield* this.putDiskSteps(doc, landed);
    this.restate();
    return { landed: spots.filter((s) => s[0]).length, held, proposed: [], state: this.state() };
  }

  /** `wanted`, the actor's text, as its proposals: each change from the document, its lines whole -- in place of those
   * it had (one alike to one before keeps its id). Step by step (asks.ts). */
  protected *proposeSteps(doc: string, wanted: string, by: Record<string, unknown>): Steps<Record<string, unknown>> {
    const channel = by.channel;
    const old = new Map<string, Conflict>();
    for (const c of this.conflicts.values())
      if (putBy(c, channel, "approve")) old.set(JSON.stringify([c.base, c.theirs, c.start]), c);
    const lines = splitLines(doc);
    const want = splitLines(wanted);
    const starts = [0];
    for (const line of lines) starts.push(starts[starts.length - 1] + line.length);
    const made: Conflict[] = [];
    for (const [tag, i1, i2, j1, j2] of yield* opcodes(lines, want)) {
      if (tag === "equal") continue;
      const base = lines.slice(i1, i2).join("");
      const theirs = want.slice(j1, j2).join("");
      const key = JSON.stringify([base, theirs, starts[i1]]);
      const was = old.get(key);
      old.delete(key);
      made.push(
        was ??
          new Conflict(starts[i1], starts[i2], base, theirs, {
            agent: { ...by, put: true, why: "approve" },
            id: this.newId().slice(0, 12),
            now: this.now(),
          }),
      );
    }
    for (const c of old.values()) this.conflicts.delete(c.id);
    for (const c of made) this.conflicts.set(c.id, c);
    this.restate();
    return { landed: 0, held: [], proposed: made.map((c) => c.id), state: this.state() };
  }
}
