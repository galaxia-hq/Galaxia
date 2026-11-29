// A turn's files and commands (agent_layer/log/files.py's `_pass` for one turn, ported: DESIGN.md "Step 11b: the plan",
// phase 3): for each file the turn's calls touched, the calls that touched it and what each did -- the lines it read,
// the matches it found, what it changed, at the lines where -- and every call it made, in order, with the files it
// touched. Made of the turn's events as the agent layer reads them (agents.events with the session's directory, `cwd`):
// each call's and result's `files` (events.py's `_read`: readings.py's call_reading, result_reading -- what a command,
// a patch or a script says, read by harness_kit), and each file touch's record with its `reading` (what git did then).
// What the turn's files show is made here: which lines were seen of a file, where an edit not checked on disk falls
// among them, how a change is counted, what is cut.
//
//   filesOf(evs, touches, want, ask)   {files, commands}: of the turn `want`'s events, as files.py's `files` gives a
//                                      turn's (its doc)
//
// What it knows of a file's lines (for an edit ag's hook did not check: placed among them) is what the turn's own
// events read and wrote of it, and the notes stored just ahead of its message -- not the whole session's, as files.py
// carried them (a 140 MB pickle on a long session): an edit of a file seen only in an earlier turn is shown not
// placed (its `at` null).
import { callView, COMMAND_OUTPUT, type Ev } from "./heads.ts";
import { pyLen, pySlice, strip } from "./text.ts";
import type { Obj, Part } from "./types.ts";
import os from "node:os";
import fs from "node:fs";
import path from "node:path";

export const MAX_ROWS = 4000; // the most lines one file shows in a turn
export const LINE_CHARS = 400; // the most of one line's text sent
export const CONTEXT = 2; // the lines known around a change shown with it
export const GIT_WINDOW = 600.0; // seconds: how long ag's watcher keeps a change it saw
export const SAME_ANSWER = 1.0; // seconds: calls of one session stored this close were made in one answer
const TOUCH_KINDS: Record<string, string> = {
  read: "read",
  hit: "hit",
  created: "write",
  modified: "edit",
  deleted: "delete",
};
const CHANGING = new Set(["created", "modified", "deleted"]);
const SHAPE = { READ: "read", WRITE: "write", EDIT: "edit", PATCH: "patch", SHELL: "shell", SEARCH: "search" };

/** A call's reading of files (readings.py's call_reading). */
export interface CallFiles {
  label?: string;
  read?: string;
  edits?: [string, string | null, string, boolean][];
  search?: string;
  shell?: { here: string; changes: [string, string, unknown][]; reads: Found[] };
  git?: boolean;
  trees?: string[];
  writes?: string[];
  inner?: { id: string | null; name: string; input: unknown; view: Obj; action: unknown; files: CallFiles }[];
}
type Found = [string, string, number | null, unknown];
/** A result's (readings.py's result_reading). */
export interface ResultFiles {
  lines?: [number, string][];
  reads?: Found[];
  hits?: [string, number | null, string | null][];
  inner?: {
    id: string | null;
    name: string;
    input: unknown;
    view: Obj;
    action: unknown;
    files: CallFiles;
    result: { text: string; error: boolean; printed: string } | null;
    found: ResultFiles;
  }[];
}
/** What ag's hook found a call did to a file (a file_touched record), with what git did then (its `reading`). */
export interface Touch {
  row: number;
  call: string;
  path: string | null;
  how: string | null;
  checked: number | null;
  named: number | null;
  detail: Obj;
  reading: { ags?: boolean; changed?: [number | null, boolean][]; trees?: [string, number | null, boolean, boolean][] };
}

const flag = (v: unknown): number | null => (v === null || v === undefined ? null : v ? 1 : 0);

/** A file_touched event's record as the pass reads it (files.py's `_touch_rows`): null for one of no call. */
export function touchOf(e: { row: number; payload: unknown; reading?: unknown }): Touch | null {
  const t = (e.payload && typeof e.payload === "object" ? e.payload : {}) as Obj;
  if (!t.call) return null;
  return {
    row: e.row,
    call: String(t.call),
    path: typeof t.path === "string" ? t.path : ((t.path ?? null) as string | null),
    how: (t.how ?? null) as string | null,
    checked: flag(t.checked),
    named: flag(t.named),
    detail: t.detail && typeof t.detail === "object" && !Array.isArray(t.detail) ? (t.detail as Obj) : {},
    reading: (e.reading && typeof e.reading === "object" ? e.reading : {}) as Touch["reading"],
  };
}

// ------------------------------------------------------------------ the temporary folders, as readings.py has them

function temporaryRoots(): string[] {
  const roots = new Set<string>();
  for (const r of ["/tmp", "/private/tmp", "/var/tmp", "/var/folders", os.tmpdir(), process.env.TMPDIR || ""])
    if (r) {
      roots.add(path.normalize(r).replace(/(.)\/+$/, "$1"));
      try {
        roots.add(fs.realpathSync(r));
      } catch {
        roots.add(path.resolve(r));
      }
    }
  return [...roots].sort();
}
let TEMPORARY: string[] | null = null;
export const under = (p: string, roots: string[]): boolean =>
  roots.some((r) => p === r || p.startsWith(r.replace(/\/+$/, "") + "/"));
export const temporary = (p: string): boolean => under(p, (TEMPORARY ||= temporaryRoots()));

// ------------------------------------------------------------------ a file's lines, as known

class Sheet {
  rows = new Map<number, string>();
  text(n: number): string | null {
    return this.rows.has(n) ? this.rows.get(n)! : null;
  }
  /** Lines at..at+old.length-1 replaced by `next`; the lines after moved along (files.py's Sheet.replace). */
  replace(at: number, old: string[], next: string[]): void {
    const shift = next.length - old.length,
      end = at + old.length;
    const rows = new Map<number, string>();
    for (const [n, t] of this.rows) if (n < at || n >= end) rows.set(n < at ? n : n + shift, t);
    next.forEach((t, i) => rows.set(at + i, t));
    this.rows = rows;
  }
}

/** Where `old` is among the lines known of a file (files.py's `place`): [first line, the whole lines it lies in, those
 * lines with `next` in its place], or null where it is not there in full. */
function place(known: Sheet, old: string, next: string): [number, string[], string[]] | null {
  if (!old) return null;
  const k = old.split("\n").length;
  const head = old.split("\n")[0];
  for (const a of [...known.rows.keys()].sort((x, y) => x - y)) {
    const first = known.rows.get(a)!;
    if (!first.includes(head)) continue;
    const span: string[] = [];
    let whole = true;
    for (let i = 0; i < k; i++) {
      const t = known.text(a + i);
      if (t === null) {
        whole = false;
        break;
      }
      span.push(t);
    }
    if (!whole) continue;
    const joined = span.join("\n");
    const i = joined.indexOf(old);
    if (i < 0 || i > span[0].length || i + old.length < joined.length - span[span.length - 1].length) continue;
    return [a, span, (joined.slice(0, i) + next + joined.slice(i + old.length)).split("\n")];
  }
  return null;
}

/** Numbered lines as runs of consecutive lines (files.py's `_runs`). */
function runs(numbered: [number, string][]): [number, string[]][] {
  const out: [number, string[]][] = [];
  for (const [n, t] of numbered) {
    const last = out[out.length - 1];
    if (last && last[0] + last[1].length === n) last[1].push(t);
    else out.push([n, [t]]);
  }
  return out;
}

// ------------------------------------------------------------------ how a change is counted: as difflib counts it

/** How many of `a` and `b` difflib's SequenceMatcher (no junk, no autojunk) matches: its matching blocks' sizes. */
export function matched(a: unknown[], b: unknown[]): number {
  const b2j = new Map<unknown, number[]>();
  b.forEach((x, j) => {
    const k = key(x);
    let got = b2j.get(k);
    if (!got) b2j.set(k, (got = []));
    got.push(j);
  });
  const ka = a.map(key),
    kb = b.map(key);
  const longest = (alo: number, ahi: number, blo: number, bhi: number): [number, number, number] => {
    let besti = alo,
      bestj = blo,
      bestsize = 0;
    let j2len = new Map<number, number>();
    for (let i = alo; i < ahi; i++) {
      const next = new Map<number, number>();
      for (const j of b2j.get(ka[i]) || []) {
        if (j < blo) continue;
        if (j >= bhi) break;
        const k = (j2len.get(j - 1) || 0) + 1;
        next.set(j, k);
        if (k > bestsize) {
          besti = i - k + 1;
          bestj = j - k + 1;
          bestsize = k;
        }
      }
      j2len = next;
    }
    while (besti > alo && bestj > blo && ka[besti - 1] === kb[bestj - 1]) {
      besti--;
      bestj--;
      bestsize++;
    }
    while (besti + bestsize < ahi && bestj + bestsize < bhi && ka[besti + bestsize] === kb[bestj + bestsize])
      bestsize++;
    return [besti, bestj, bestsize];
  };
  let total = 0;
  const queue: [number, number, number, number][] = [[0, a.length, 0, b.length]];
  while (queue.length) {
    const [alo, ahi, blo, bhi] = queue.pop()!;
    const [i, j, k] = longest(alo, ahi, blo, bhi);
    if (k) {
      total += k;
      if (alo < i && blo < j) queue.push([alo, i, blo, j]);
      if (i + k < ahi && j + k < bhi) queue.push([i + k, ahi, j + k, bhi]);
    }
  }
  return total;
}
const key = (x: unknown): unknown => (typeof x === "string" ? x : JSON.stringify(x));

/** The lines a call's changes to a file added and removed, [added, removed] (files.py's `_changed`); null for none. */
function changed(blocks: Obj[]): [number, number] | null {
  let added = 0,
    removed = 0,
    counted = false;
  for (const b of blocks) {
    if (b.t === "diff") {
      const old = b.old as unknown[],
        next = b.new as unknown[];
      const m = matched(old, next);
      removed += old.length - m;
      added += next.length - m;
      counted = true;
    } else if (b.t === "append" || (b.t === "write" && b.created)) {
      const lines = b.lines as unknown[];
      const ends = !b.cut && lines.length > 0 && lines[lines.length - 1] === "" ? 1 : 0;
      added += lines.length + ((b.cut as number) || 0) - ends;
      counted = true;
    }
  }
  return counted ? [added, removed] : null;
}

const plus = (a: [number, number] | null, b: [number, number] | null): [number, number] | null =>
  b === null ? a : a === null ? b : [a[0] + b[0], a[1] + b[1]];

// ------------------------------------------------------------------ the turn

interface Source extends Obj {
  via: string;
  kind: string;
  kinds: string[];
  error: boolean;
  call: Obj | null;
  blocks: Obj[];
  at: number | null;
}
interface File {
  path: string;
  sources: Source[];
  kinds: Set<string>;
  git: Set<string>;
  created: boolean;
  changed?: [number, number] | null;
}

class Rec {
  files = new Map<string, File>();
  commands: Obj[] = [];
  current: Obj | null = null;
  atCall: number | null = null;
  file(p: string): File {
    let f = this.files.get(p);
    if (!f) this.files.set(p, (f = { path: p, sources: [], kinds: new Set(), git: new Set(), created: false }));
    return f;
  }
  /** A call that touched `f` (files.py's _Turn.source): the same call again is one -- git's as it ran one apart. */
  source(f: File, via: string, kind: string, call: Obj | null, error: boolean, git = false): number {
    const last = f.sources.length ? f.sources[f.sources.length - 1] : null;
    (git ? f.git : f.kinds).add(kind);
    if (this.current !== null && !(this.current.files as string[]).includes(f.path))
      (this.current.files as string[]).push(f.path);
    if (last && last.call === call && !!last.git === git) {
      last.kinds = [...new Set([...last.kinds, kind])].sort();
      return f.sources.length - 1;
    }
    f.sources.push({
      via,
      kind,
      kinds: [kind],
      error,
      call,
      blocks: [],
      at: this.atCall,
      ...(git ? { git: true } : {}),
    });
    return f.sources.length - 1;
  }
  checked(f: File, src: number, checked: boolean | null, named: boolean): void {
    const s = f.sources[src];
    if (checked !== null) s.checked = s.checked === null || s.checked === undefined ? checked : !!s.checked && checked;
    else if (!("checked" in s)) s.checked = null;
    if (!named) s.unnamed = true;
  }
  static block(f: File, src: number, b: Obj): void {
    const blocks = f.sources[src].blocks;
    const last = blocks[blocks.length - 1];
    if (b.t === "hits" && last && last.t === "hits") (last.rows as unknown[]).push(...(b.rows as unknown[]));
    else blocks.push(b);
  }
}

/** A file a call read whose lines can't be told apart from the rest of its output (files.py's `_unsplit`). */
function unsplit(shell: boolean, text: string): Obj {
  const t = (text || "").replace(/\n+$/, "");
  if (!t) return { t: "note", text: "read, but the output was empty" };
  const note = shell
    ? "the command's full output, with this file's lines somewhere in it"
    : "the call's full output, without line numbers";
  return { t: "output", note, lines: t.split("\n") };
}

const viewOf = (p: Obj): Obj => {
  const v = p.view;
  return v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {};
};
const commandOf = (p: Obj): string => {
  const v = viewOf(p);
  return v.shape === SHAPE.SHELL ? String(v.command || "") : "";
};
const shownOf = (r: Obj | null): string => String((r ? ("shown" in r ? r.shown : r.text) : "") || "");
const firstLine = (command: string): string => command.split("\n")[0].replace(/^cd \S+ && /, "");
const cut = (s: string, n: number): string => pySlice(s, n);

/** The files a harness's note gives the agent the lines of (files.py's `_loaded`): [[path, [[n, line]], how]]. */
const loadedOf = (p: Part): [string, [number, string][], string][] =>
  ((((p.said || {}).detail || {}) as Obj).loaded as [string, [number, string][], string][]) || [];

export interface FilesAsk {
  /** the events of the turn wanted: the notes stored just ahead of its message, its own, the next turn's message (its
   * notes ahead are that turn's), and the results of its calls that came later -- `wanted` its first event's index */
  evs: Ev[];
  start: number;
  /** where the next turn begins among `evs` (its message), if they hold it */
  next: number | null;
  touches: Touch[];
  /** filled with the files whose lines known were looked at for a change of the turn's (one ag's hook did not check,
   * its call over): known better from the turns before (`turnFiles`) */
  needs?: Set<string>;
}

/** The turn's files and commands (module doc; files.py's `_pass` with its turn kept in full): {files, commands}. */
export function filesOf(ask: FilesAsk): { files: Obj[]; commands: Obj[] } {
  const { evs, start, next } = ask;
  const known = new Map<string, Sheet>();
  const knows = (p: string): Sheet => {
    let s = known.get(p);
    if (!s) known.set(p, (s = new Sheet()));
    return s;
  };
  const touched = new Map<string, Touch[]>();
  for (const t of ask.touches) {
    if (!touched.has(t.call)) touched.set(t.call, []);
    touched.get(t.call)!.push(t);
  }
  const rec = new Rec();
  const want = (i: number) => i >= start && (next === null || i < next);
  const calls = new Map<string, Part>();
  const results = new Map<string, Obj>();
  type Item = {
    turn: boolean;
    part?: Obj;
    skill?: Obj;
    loaded?: { path: string; rows: [number, string][]; via: string };
  };
  const order: Item[] = [];
  // the notes stored just before a user's message came with it: the files they give the agent are that turn's
  const ahead: (boolean | null)[] = new Array(evs.length).fill(null);
  let nxt: boolean | null = null;
  for (let i = evs.length - 1; i >= 0; i--) {
    if (i === start) nxt = true;
    else if (i === next) nxt = false;
    else if (evs[i].parts.some((p) => p.kind !== "note")) nxt = null;
    ahead[i] = nxt;
  }
  evs.forEach((e, i) => {
    const mine = want(i);
    for (const p of e.parts) {
      if (p.kind === "call") {
        const q = { ...(p as unknown as Obj), _at: e.at };
        order.push({ turn: mine, part: q });
        if (p.id) calls.set(p.id, q as unknown as Part);
      } else if (p.kind === "result" && p.id) {
        results.set(p.id, { ...(p as unknown as Obj), row_id: e.row });
      } else if (p.kind === "note") {
        const n = skillNote(p, calls);
        if (n) order.push({ turn: mine, skill: n });
        for (const [file, rows, how] of loadedOf(p))
          order.push({ turn: ahead[i] ?? mine, loaded: { path: file, rows, via: how } });
      }
    }
  });

  const change = (
    r: Rec | null,
    view: Obj | null,
    via: string,
    file: string,
    old: string | null,
    next: string,
    whole: boolean,
    error: boolean,
  ): void => {
    const k = knows(file);
    let f: File | null = null,
      src = -1;
    if (r) {
      f = r.file(file);
      src = r.source(f, via, whole ? "write" : "edit", view, error);
    }
    if (error) return;
    if (r && over) ask.needs?.add(file);
    if (whole) {
      const lines = next.split("\n");
      if (r && f) {
        f.created = f.created || k.rows.size === 0;
        Rec.block(f, src, {
          t: "write",
          lines: lines.slice(0, MAX_ROWS).map((l) => cut(l, LINE_CHARS)),
          cut: Math.max(0, lines.length - MAX_ROWS),
          created: k.rows.size === 0,
        });
      }
      const s = new Sheet();
      lines.forEach((t, i) => s.rows.set(i + 1, t));
      known.set(file, s);
      return;
    }
    const spot = place(k, old || "", next);
    if (spot === null) {
      if (r && f)
        Rec.block(f, src, {
          t: "diff",
          at: null,
          old: cut(old || "", COMMAND_OUTPUT).split("\n"),
          new: cut(next, COMMAND_OUTPUT).split("\n"),
        });
      return;
    }
    const [at, before, after] = spot;
    if (r && f) {
      const above: [number, string][] = [];
      for (let n = at - CONTEXT; n < at; n++) if (k.text(n) !== null) above.push([n, k.text(n)!]);
      const below: [number, string][] = [];
      for (let n = at + before.length; n < at + before.length + CONTEXT; n++)
        if (k.text(n) !== null) below.push([n + after.length - before.length, k.text(n)!]);
      Rec.block(f, src, { t: "diff", at, old: before, new: after, above, below });
    }
    k.replace(at, before, after);
  };

  /** Whether git made the change ag's hook found the call made (files.py's `by_git`): "ran", "meanwhile" or null. */
  const byGit = (part: Obj, t: Touch, says: (p: string) => boolean, ran: boolean): string | null => {
    const at = part._at as number | null | undefined;
    const near = (when: number | null, same: boolean) =>
      at !== null && at !== undefined && when !== null && Math.abs(at - when) <= (same ? SAME_ANSWER : GIT_WINDOW);
    const trees = t.reading.trees || [];
    let whose: string | null;
    if (ran || trees.some((w) => w[2])) whose = "ran";
    else if (
      t.named === 0 &&
      ((t.reading.changed || []).some(([when, same]) => near(when, same)) ||
        (t.how === "created" && trees.some((w) => !w[3] && near(w[1], false))))
    )
      whose = "meanwhile";
    else return null;
    return says(t.path!) ? null : whose;
  };

  const fromDisk = (
    r: Rec | null,
    view: Obj | null,
    via: string,
    part: Obj,
    own: CallFiles,
    result: Obj,
    rows: Touch[],
    error: boolean,
  ): void => {
    const writes = new Set(own.writes || []);
    const says = (p: string) => writes.has(p);
    const ran = !!own.git;
    for (const t of rows) {
      const file = t.path,
        how = t.how,
        d = t.detail;
      if (file === null || !how || !(how in TOUCH_KINDS)) continue;
      if (how === "read") {
        for (const [first, lines] of (d.lines as [number | null, string[]][]) || [])
          if (first !== null) lines.forEach((line, i) => knows(file).rows.set(first + i, line));
      } else if (how === "created" && !d.cut) {
        const s = new Sheet();
        ((d.lines as string[]) || []).forEach((line, i) => s.rows.set(i + 1, line));
        known.set(file, s);
      } else if (how === "modified" || how === "deleted") known.delete(file);
      const changing = CHANGING.has(how);
      if (changing && t.reading.ags && !says(file)) continue; // ag's own write
      if (!r) continue;
      const gits = changing ? byGit(part, t, says, ran) : null;
      const f = r.file(file);
      const src = r.source(f, via, TOUCH_KINDS[how], view, error, !!gits);
      const unnamed = changing && t.named === 0;
      r.checked(f, src, t.checked === null ? null : !!t.checked, !unnamed);
      if (gits === "meanwhile") Rec.block(f, src, { t: "note", text: "changed by git in another call while this ran" });
      else if (unnamed)
        Rec.block(f, src, { t: "note", text: "changed while this ran, though the call doesn't name it" });
      if (how === "read") {
        if (d.image && result.row_id !== null && result.row_id !== undefined)
          Rec.block(f, src, { t: "image", row_id: result.row_id, id: part.id ?? null });
        else if (d.unsplit) Rec.block(f, src, unsplit(viewOf(part).shape === SHAPE.SHELL, shownOf(result)));
        for (const [first, lines] of (d.lines as [number | null, string[]][]) || [])
          Rec.block(f, src, { t: "lines", start: first, lines });
      } else if (how === "hit") {
        if (d.listed) Rec.block(f, src, { t: "note", text: "listed by name" });
        if (d.hits && (d.hits as unknown[]).length) Rec.block(f, src, { t: "hits", rows: d.hits });
      } else if (how === "created") {
        f.created = f.created || !gits;
        Rec.block(f, src, { t: "write", lines: d.lines || [], cut: "cut" in d ? d.cut : 0, created: true });
      } else if (how === "modified") {
        const hunks = (d.hunks as Obj[]) || [];
        for (const h of hunks) {
          if (h.more) Rec.block(f, src, { t: "note", text: "more changes not shown" });
          else
            Rec.block(f, src, {
              t: "diff",
              at: h.at ?? null,
              old: h.old || [],
              new: h.new || [],
              above: h.above || [],
              below: h.below || [],
            });
        }
        if (!hunks.length)
          Rec.block(f, src, { t: "note", text: "changed at unknown lines. It wasn't seen before or isn't text." });
      } else Rec.block(f, src, { t: "note", text: "deleted" });
    }
  };

  const loaded = (r: Rec | null, l: NonNullable<Item["loaded"]>): void => {
    for (const [n, line] of l.rows) knows(l.path).rows.set(n, line);
    if (!r) return;
    r.current = null;
    const f = r.file(l.path);
    const src = r.source(f, l.via, "read", null, false);
    for (const [first, lines] of runs(l.rows)) Rec.block(f, src, { t: "lines", start: first, lines });
  };

  const skilled = (r: Rec | null, n: Obj): void => {
    if (!r) return;
    r.current = null;
    const last = r.commands.length ? r.commands[r.commands.length - 1] : null;
    const v = (((last || {}).call as Obj | undefined)?.view || {}) as Obj;
    const asked = v.shape === "skill" ? String(v.name || "") : "";
    const name = n.name as string;
    if (asked && (asked === name || asked.endsWith(`:${name}`)) && !last!.loaded) {
      Object.assign(last!, { output: cut(n.text as string, COMMAND_OUTPUT), loaded: true });
      return;
    }
    const args = n.args as string;
    r.commands.push({
      text: cut(`Load skill ${name}${args ? " " + args : ""}`, 200),
      error: false,
      running: false,
      call: { name: "skill", input: { skill: name, args }, view: { shape: "skill", title: "Skill", name, args } },
      output: cut(n.text as string, COMMAND_OUTPUT),
      files: [],
      loaded: true,
    });
  };

  let over = false; // (the call `apply` reads has its result)
  const apply = (r: Rec | null, part: Obj, own: CallFiles, result: Obj | null, found: ResultFiles): void => {
    over = result !== null;
    const name = String(part.name || ""),
      v = viewOf(part);
    const shape = v.shape;
    const error = !!(result && result.error);
    const text = String((result || {}).text || "");
    const shown = shownOf(result);
    const view = r ? callView(part as unknown as Part, undefined, 0) : null;
    if (r) {
      r.current =
        shape === "todo"
          ? null
          : {
              text: own.label ?? "",
              error,
              running: result === null,
              call: view,
              output: cut(String(result && "printed" in result ? result.printed : shown), COMMAND_OUTPUT),
              exit: (result || {}).exit ?? null,
              took: (result || {}).took ?? null,
              files: [],
            };
      if (r.current) r.commands.push(r.current);
    }
    const rows = part.id && result !== null ? touched.get(String(part.id)) : undefined;
    if (rows !== undefined) {
      const desc = typeof v.description === "string" ? v.description : "";
      const command = commandOf(part);
      const via = cut(strip(desc), 200) || (command ? cut(firstLine(command), 200) : name);
      fromDisk(r, view, via, part, own, result!, rows, error);
      return;
    }
    if (shape === SHAPE.READ && own.read) {
      const file = own.read;
      const got = error ? [] : found.lines || [];
      for (const [n, line] of got) knows(file).rows.set(n, line);
      if (r) {
        const f = r.file(file);
        const image = strip(text) === "[image]";
        const src = r.source(f, name, "read", view, error);
        if (image && result!.row_id !== null && result!.row_id !== undefined)
          Rec.block(f, src, { t: "image", row_id: result!.row_id, id: part.id ?? null });
        for (const [first, lines] of runs(got)) Rec.block(f, src, { t: "lines", start: first, lines });
      }
      return;
    }
    if (shape === SHAPE.WRITE || shape === SHAPE.EDIT || shape === SHAPE.PATCH) {
      for (const [file, old, next, whole] of own.edits || []) change(r, view, name, file, old, next, whole, error);
      return;
    }
    if (shape === SHAPE.SHELL) {
      const command = commandOf(part);
      const reads = (result === null ? own.shell?.reads : found.reads) || [];
      for (const [file, how, n, got] of reads) {
        if (how === "lines" && n !== null) (got as string[]).forEach((line, i) => knows(file).rows.set(n + i, line));
        else if (how === "hit" && !knows(file).rows.has(n as number)) knows(file).rows.set(n as number, got as string);
      }
      const desc = typeof v.description === "string" ? v.description : "";
      const via = desc || cut(firstLine(command), 200);
      for (const [file, how, what] of own.shell?.changes || []) {
        if (how === "write") change(r, view, via, file, null, what as string, true, error);
        else if (how === "pairs")
          for (const [old, next] of what as [string, string][]) change(r, view, via, file, old, next, false, error);
        else {
          if (r) {
            const f = r.file(file);
            const src = r.source(f, via, "edit", view, error);
            Rec.block(
              f,
              src,
              how === "append"
                ? { t: "append", lines: cut(what as string, COMMAND_OUTPUT).split("\n") }
                : { t: "note", text: `changed by ${what as string} at unknown lines` },
            );
          }
          if (how === "changed" && !error) known.delete(file);
        }
      }
      if (r) {
        const noted = new Set<string>();
        for (const [file, how, n, got] of reads) {
          const f = r.file(file);
          if (how === "hit")
            Rec.block(f, r.source(f, via, "hit", view, error), {
              t: "hits",
              rows: [[n, cut(got as string, LINE_CHARS)]],
            });
          else if (how === "maybe") {
            const src = r.source(f, via, "hit", view, error);
            if (!noted.has(file)) {
              noted.add(file);
              Rec.block(f, src, {
                t: "note",
                text: "searched together with other files, so its matches can't be told apart",
              });
            }
          } else {
            const src = r.source(f, via, "read", view, error);
            if (how === "lines") Rec.block(f, src, { t: "lines", start: n, lines: got });
            else Rec.block(f, src, unsplit(true, shown));
          }
        }
      }
      return;
    }
    if (shape === SHAPE.SEARCH && r) {
      const via = `${name} ${(v.pattern as string) || ""}`;
      for (const [file, n, line] of found.hits || []) {
        const f = r.file(file);
        if (n !== null) {
          const src = r.source(f, via, "hit", view, error);
          Rec.block(f, src, { t: "hits", rows: [[n, cut(line || "", LINE_CHARS)]] });
        } else Rec.block(f, r.source(f, via, "hit", view, error), { t: "note", text: "listed by name" });
      }
    }
  };

  for (const item of order) {
    const r = item.turn ? rec : null;
    if (item.part && r) r.atCall = (item.part._at as number | null) ?? null;
    else if (r) r.atCall = null;
    if (item.loaded) loaded(r, item.loaded);
    else if (item.skill) skilled(r, item.skill);
    else {
      const p = item.part!;
      const own = (p.files || {}) as CallFiles;
      const result = p.id ? (results.get(String(p.id)) ?? null) : null;
      const found = ((result && result.files) || {}) as ResultFiles;
      if (own.inner) {
        // a codex script: the calls it makes, each with its own result
        const inner = result && found.inner ? found.inner : own.inner.map((q) => ({ ...q, result: null, found: {} }));
        for (const q of inner) {
          const call: Obj = { ...p, id: q.id, name: q.name, input: q.input, view: q.view || {}, action: q.action };
          delete call.calls;
          delete call.files;
          const res =
            q.result === null || q.result === undefined || !result
              ? null
              : (() => {
                  const out: Obj = {
                    ...result,
                    text: q.result!.text,
                    error: q.result!.error,
                    printed: q.result!.printed,
                  };
                  for (const k of ["shown", "exit", "took", "files", "spawned"]) delete out[k];
                  return out;
                })();
          apply(r, call, q.files || {}, res, (q as { found?: ResultFiles }).found || {});
        }
      } else apply(r, p, own, result, found);
    }
  }
  return made(rec);
}

/** A skill's instructions loaded (files.py's `_note` of kind "skill"): {name, args, text}; null for any other note. */
function skillNote(p: Part, calls: Map<string, Part>): Obj | null {
  const read = p.said || {};
  if (read.kind !== "skill") return null;
  const said = (read.detail || {}) as Obj;
  if (!("instructions" in said)) return null;
  const by = p.loaded_by ? calls.get(p.loaded_by) : undefined;
  const given = by?.input;
  const inp = given && typeof given === "object" && !Array.isArray(given) ? (given as Obj) : {};
  const text = (k: string) => String((said[k] as string) || "");
  return {
    kind: "skill",
    name: text("name") || String((inp.skill as string) || ""),
    args: text("args") || String((inp.args as string) || ""),
    text: text("instructions"),
  };
}

/** The turn's files and commands as `files` gives them (files.py's `_pass`'s end): each source's lines counted, each
 * command's, each file's; the lines one file shows cut to MAX_ROWS. */
function made(want: Rec): { files: Obj[]; commands: Obj[] } {
  const byCall = new Map<Obj, Obj>();
  for (const c of want.commands) if (c.call) byCall.set(c.call as Obj, c);
  const files: Obj[] = [];
  for (const f of want.files.values()) {
    for (const src of f.sources) {
      src.changed = changed(src.blocks);
      if (!src.git) f.changed = plus(f.changed ?? null, src.changed as [number, number] | null);
      const c = src.call !== null ? byCall.get(src.call) : undefined;
      if (c) {
        if (!src.git)
          c.changed = plus((c.changed as [number, number] | null | undefined) ?? null, src.changed as never);
        const key = src.git ? "git" : "did";
        const did = (c[key] ||= {}) as Record<string, string[]>;
        did[f.path] = [...new Set([...(did[f.path] || []), ...src.kinds])].sort();
      }
    }
    let room = MAX_ROWS;
    for (const src of f.sources)
      for (const b of src.blocks) {
        const key = b.t === "hits" ? "rows" : b.t === "lines" || b.t === "append" || b.t === "output" ? "lines" : null;
        if (key) {
          const list = b[key] as unknown[];
          b.cut = Math.max(0, list.length - room);
          b[key] = list.slice(0, room).map((x) => (typeof x === "string" ? cut(x, LINE_CHARS) : x));
          room = Math.max(0, room - (b[key] as unknown[]).length);
        }
      }
    files.push({
      path: f.path,
      kinds: [...f.kinds].sort(),
      git: [...f.git].sort(),
      created: f.created,
      changed: f.changed ?? null,
      temporary: temporary(f.path),
      sources: f.sources,
    });
  }
  return { files, commands: want.commands };
}

export { pyLen };

// ------------------------------------------------------------------ a turn's events, read for its files

/** What a turn's files are read by, taken from what the backend keeps of the agent (agent.ts's `filesPlan`): the turn
 * picked, where it and the turns after it begin, the rows left out (withdrawn), and the conversation's newest row. */
export interface FilesPlan {
  pick: number;
  starts: (number | null)[];
  leftOut: Set<number>;
  agentsOwn: Set<string>;
  isRecord: (type: string) => boolean;
}

/** How many turns before a turn are read for what was seen of a file one of its changes ag's hook did not check is
 * placed in (files.py read the session from its start for it). */
export const KNOWN_TURNS = 8;
/** How many turns after a turn its calls' results are looked for, where they came after its end. */
export const LATE_TURNS = 2;
/** The rows (of every channel) before a turn's message first looked through for the notes stored ahead of it. */
export const AHEAD_ROWS = 256;
const READ_LIMIT = 5000;
const SKIP = ["task_activity", "model_call"];
const REPLIES = ["reply_part", "reply_end", "model_call"];
const TOLD = new Set(["environment_update", "context_stream"]); // (agent.ts's: what the agent is told)

interface PageEvent {
  row: number;
  type: string;
  at: number | null;
  parts: Part[];
  properties: Obj;
  payload: unknown;
  reading?: unknown;
}
export type Read = (ask: Obj) => Promise<{ events: PageEvent[]; more: boolean; next: number }>;

async function all(read: Read, ask: Obj): Promise<PageEvent[]> {
  const out: PageEvent[] = [];
  for (let after = (ask.after as number) || 0; ;) {
    const page = await read({ ...ask, after, limit: READ_LIMIT, preview: 0 });
    out.push(...page.events);
    if (!page.more) return out;
    after = page.next;
  }
}

/** A conversation's event as the files pass reads it: its parts whole, a skill's instructions with the call that
 * loaded them (its `call_id` property). */
function evOf(e: PageEvent): Ev {
  const parts = e.parts.map((p) => ({ ...p }));
  const p = e.properties || {};
  if (p.kind === "skill" && p.call_id) for (const x of parts) if (x.kind === "note") x.loaded_by = String(p.call_id);
  return { row: e.row, type: e.type, at: e.at, parts, stored: null };
}

/** The pending answer's pieces (agent.ts's `#pending`, data.py's `replies`): recorded as they came, after the
 * conversation's newest event, that no call carried back yet. */
function pendingOf(replies: PageEvent[]): Ev[] {
  const ends = new Set<unknown>();
  const lastPart = new Map<unknown, number>();
  let turned = 0;
  for (const r of replies) {
    const answer = r.properties?.answer_id ?? null;
    const p = (r.payload && typeof r.payload === "object" ? r.payload : {}) as Obj;
    if (r.type === "reply_end") ends.add(answer);
    else if (r.type === "model_call" && p.kind === "turn") turned = Math.max(turned, r.row);
    else if (r.type === "reply_part") lastPart.set(answer, r.row);
  }
  const out: Ev[] = [];
  for (const r of replies) {
    const answer = r.properties?.answer_id ?? null;
    if (r.type !== "reply_part" || (!ends.has(answer) && turned > lastPart.get(answer)!)) continue;
    const p = (r.payload && typeof r.payload === "object" ? r.payload : {}) as Obj;
    out.push({ row: null, type: typeof p.type === "string" ? p.type : "?", at: r.at, parts: r.parts, stored: null });
  }
  return out;
}

/** The turn `plan.pick`'s events read (module doc of FilesAsk), from the directory `cwd`, and its files made. */
export async function turnFiles(read: Read, plan: FilesPlan, cwd: string): Promise<{ files: Obj[]; commands: Obj[] }> {
  const { pick, starts, leftOut, agentsOwn, isRecord } = plan;
  const start = starts[pick];
  if (start === null || start === undefined) return { files: [], commands: [] };
  const nextRow = pick + 1 < starts.length ? starts[pick + 1] : null;
  const kept = (e: PageEvent) => !leftOut.has(e.row) || agentsOwn.has(e.type);
  const conv = (e: PageEvent) => !isRecord(e.type) && kept(e);
  // the notes stored just ahead of its message: back from it until an event of another kind
  const ahead: PageEvent[] = [];
  const floor = pick > 0 && starts[pick - 1] !== null ? (starts[pick - 1] as number) : 0;
  for (let span = AHEAD_ROWS, before = start; before > floor + 1; span *= 4) {
    const after = Math.max(floor, before - span);
    const got = (await all(read, { after, before, skip: [...SKIP, "file_touched"], cwd })).filter(conv);
    let k = got.length;
    while (k > 0 && got[k - 1].parts.every((p) => p.kind === "note")) k--;
    ahead.unshift(...got.slice(k));
    if (k > 0 || after <= floor) break;
    before = after + 1;
  }
  const main = await all(read, {
    after: start - 1,
    ...(nextRow !== null ? { before: nextRow + 1 } : {}),
    skip: SKIP,
    cwd,
  });
  const evs: Ev[] = ahead.map(evOf);
  const first = evs.length;
  const touches: Touch[] = [];
  let next: number | null = null;
  let lastConv = start;
  const mine = new Set<string>(),
    answered = new Set<string>();
  for (const e of main) {
    if (e.type === "file_touched") {
      const t = touchOf(e);
      if (t) touches.push(t);
      continue;
    }
    if (!conv(e)) continue;
    if (e.row === nextRow) next = evs.length;
    else {
      if (!TOLD.has(e.type)) lastConv = Math.max(lastConv, e.row);
      for (const p of e.parts)
        if (p.kind === "call" && p.id) {
          mine.add(p.id);
          for (const q of ((p as unknown as Obj).files as CallFiles | undefined)?.inner || []) if (q.id) mine.add(q.id);
        } else if (p.kind === "result" && p.id) answered.add(p.id);
    }
    evs.push(evOf(e));
  }
  if (mine.size) {
    // its calls' file touches, wherever they were stored (an older gatherer's copied in after the rest)
    const seen = new Set(touches.map((t) => t.row));
    for (const e of (await read({ calls: [...mine], cwd, preview: 0 })).events) {
      const t = e.type === "file_touched" && !seen.has(e.row) ? touchOf(e) : null;
      if (t) touches.push(t);
    }
    touches.sort((a, b) => a.row - b.row);
  }
  if (nextRow !== null) {
    const missing = [...mine].filter((id) => !answered.has(id) && main.some((e) => callOf(e, id)));
    if (missing.length) {
      // results that came after the turn's end: looked for through the next LATE_TURNS turns
      const until = pick + 1 + LATE_TURNS < starts.length ? starts[pick + 1 + LATE_TURNS] : null;
      const late = await all(read, { after: nextRow, ...(until ? { before: until } : {}), skip: SKIP, cwd });
      for (const e of late) {
        if (e.type === "file_touched") {
          const t = touchOf(e);
          if (t && mine.has(t.call) && !touches.some((x) => x.row === t.row)) touches.push(t);
        } else if (conv(e)) {
          const parts = e.parts.filter((p) => p.kind === "result" && p.id && missing.includes(p.id));
          if (parts.length) evs.push({ ...evOf({ ...e, parts }) });
        }
      }
    }
  } else {
    // the latest turn: the answer's pieces after its newest event, not stored yet
    const replies = await all(read, { after: lastConv, types: REPLIES, cwd });
    evs.push(...pendingOf(replies));
  }
  const needs = new Set<string>();
  const got = filesOf({ evs, start: first, next, touches, needs });
  if (!needs.size || pick === 0) return got;
  // a change ag's hook did not check, placed among the lines seen of its file: those the turns before saw too
  const from = starts[Math.max(0, pick - KNOWN_TURNS)] ?? 0;
  const earlier = (
    await all(read, { after: Math.max(0, from - 1), before: aheadFirst(ahead, start), skip: SKIP, cwd })
  ).filter((e) => e.type === "file_touched" || conv(e));
  const before: Ev[] = [];
  for (const e of earlier) {
    if (e.type === "file_touched") {
      const t = touchOf(e);
      if (t) touches.push(t);
    } else before.push(evOf(e));
  }
  return filesOf({
    evs: [...before, ...evs],
    start: first + before.length,
    next: next === null ? null : next + before.length,
    touches,
  });
}

/** The row the notes stored ahead of a turn's message begin at (the earlier turns' read ends before it). */
const aheadFirst = (ahead: PageEvent[], start: number): number => (ahead.length ? ahead[0].row : start);

const callOf = (e: PageEvent, id: string): boolean => e.parts.some((p) => p.kind === "call" && p.id === id);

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

/** What the agent did to the file `file` since `since` (seconds; files.py's `changes`), of its turns (`all`: the plan
 * of its latest and the turns): the calls that wrote, edited or deleted it since then, the oldest first, each a source
 * of a turn's files with its turn's `turn` (n) and `asked` (what the user asked in it). The file is the same by its
 * path as given or followed through links (/tmp, /private/tmp). */
export async function fileChanges(
  read: Read,
  all: { plan: FilesPlan | null; turns: Obj[] },
  file: string,
  since: number,
  cwd: string,
): Promise<Obj[]> {
  const out: Obj[] = [];
  if (!all.plan) return out;
  const same = new Set([path.resolve(file), real(file)]);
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
  return out;
}
