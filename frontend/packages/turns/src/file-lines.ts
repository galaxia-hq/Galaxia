// A file's lines as a turn's calls saw them, and how a change is counted (galaxia/agents/view/files.py's Sheet, `place`,
// `_runs`, `_changed`, ported): the lines known of each file, an edit placed among them; the lines a change added and
// removed, as difflib counts them; and the temporary folders, as readings.py has them.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { Obj } from "./types.ts";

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

export class Sheet {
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
export function place(known: Sheet, old: string, next: string): [number, string[], string[]] | null {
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
export function runs(numbered: [number, string][]): [number, string[]][] {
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
export function changed(blocks: Obj[]): [number, number] | null {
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

export const plus = (a: [number, number] | null, b: [number, number] | null): [number, number] | null =>
  b === null ? a : a === null ? b : [a[0] + b[0], a[1] + b[1]];
