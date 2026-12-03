// Merging lines (livedocs.py's "merging lines", rule by rule): three ways, by line, as version control merges -- a
// base, and what "mine" (the document: the pages' lines) and "theirs" (the file on disk, or an actor's change) each
// made of it. Lines are str.splitlines(True)'s (text.ts), compared whole; what changed where is difflib's
// SequenceMatcher's (difflib.ts, ported exactly, never its junk heuristic: autojunk off), so a conflict falls where the
// Python server drew it. Positions in the merged text are JavaScript's (UTF-16 units), where Python counted code
// points; ranges of lines, (start, end) line numbers.
import { SequenceMatcher } from "./difflib.ts";
import { lines as splitLines, size } from "./text.ts";

/** A change `new` made of `base`'s lines: [start, end, its lines there]. */
export type Hunk = [i1: number, i2: number, lines: string[]];
/** A range of lines [start, end): an empty one is a place between two lines. */
export type Range = readonly [number, number];
/** A conflict a merge found: [start, end] of mine's lines kept in the merged text (UTF-16 units), base's and theirs'
 * lines there, and whether it is one for `guard` (the conflict zone). */
export type Found = [start: number, end: number, base: string, theirs: string, zone: boolean];

/** `out += items`, however many (a spread's arguments are not). */
function extend(out: string[], items: readonly string[]): void {
  for (const x of items) out.push(x);
}

function same(x: readonly string[], y: readonly string[]): boolean {
  if (x.length !== y.length) return false;
  for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return false;
  return true;
}

/** What `now` changed of `base`'s lines: [start, end, its lines there] of each change. */
export function hunks(base: readonly string[], now: readonly string[]): Hunk[] {
  const out: Hunk[] = [];
  for (const [t, i1, i2, j1, j2] of new SequenceMatcher(null, base, now, false).getOpcodes())
    if (t !== "equal") out.push([i1, i2, now.slice(j1, j2)]);
  return out;
}

/** `base`'s lines with `mine`'s changes and `theirs`', if they change different lines of it (side by side is
 * different); null if one changes a line the other does, or both put lines in at the same place. */
export function both(base: readonly string[], mine: readonly string[], theirs: readonly string[]): string[] | null {
  const ours = hunks(base, mine);
  const others = hunks(base, theirs);
  for (const [a1, a2] of ours)
    for (const [b1, b2] of others)
      if (
        (a1 < b2 && b1 < a2) ||
        (a1 === a2 && a2 === b1 && b1 === b2) ||
        (a1 === a2 && b1 < a1 && a1 < b2) ||
        (b1 === b2 && a1 < b1 && b1 < a2)
      )
        return null;
  const out: string[] = [];
  let at = 0;
  const all = [...ours, ...others].sort((p, q) => p[0] - q[0] || p[1] - q[1]); // (stable, as Python's sorted)
  for (const [i1, i2, now] of all) {
    extend(out, base.slice(at, i1));
    extend(out, now);
    at = i2;
  }
  extend(out, base.slice(at));
  return out;
}

/** Whether `mine`'s lines a1..a2 are in `guard`'s ranges (start, end) -- an empty range, a place between lines:
 * whether it is inside one, not at its edge. */
export function guarded(a1: number, a2: number, guard: readonly Range[]): boolean {
  return guard.some(([g1, g2]) => (a1 < a2 ? a1 < g2 && g1 < a2 : g1 < a1 && a1 < g2));
}

/** Whether a change of `others`' to `was`'s lines is in `guard` -- `mine`'s lines, `ours` from line `at` of it: each
 * of `was`'s lines where `ours` has it, after what `ours` changed before it. */
export function theirsGuarded(
  was: readonly string[],
  ours: readonly string[],
  others: readonly string[],
  at: number,
  guard: readonly Range[],
): boolean {
  const mine = hunks(was, ours);
  for (const [i1, i2] of hunks(was, others)) {
    let shift = 0;
    for (const [h1, h2, now] of mine) if (h2 <= i1) shift += now.length - (h2 - h1);
    if (guarded(at + i1 + shift, at + i2 + shift, guard)) return true;
  }
  return false;
}

/** Where `a` and `b`, each a change of `o`'s lines, both have `o`'s lines as they were: [start, end] of `o`'s, and
 * where they start in `a` and in `b` -- in order, the last (the end of all three) empty. What lies between two is a
 * place one or both changed. */
export function syncs(
  o: readonly string[],
  a: readonly string[],
  b: readonly string[],
): [lo: number, hi: number, sa: number, sb: number][] {
  const ma = new SequenceMatcher(null, o, a, false).getMatchingBlocks();
  const mb = new SequenceMatcher(null, o, b, false).getMatchingBlocks();
  const out: [number, number, number, number][] = [];
  let i = 0;
  let j = 0;
  while (i < ma.length && j < mb.length) {
    const [oa, aa, na] = ma[i];
    const [ob, bb, nb] = mb[j];
    const lo = Math.max(oa, ob);
    const hi = Math.min(oa + na, ob + nb);
    if (lo < hi) out.push([lo, hi, aa + lo - oa, bb + lo - ob]);
    if (oa + na < ob + nb) i++;
    else j++;
  }
  out.push([o.length, o.length, a.length, b.length]);
  return out;
}

/** Whether `mine`'s lines a1..a2 meet any of `held`'s ranges (start, end) -- an empty range: at its edges too. */
export function meets(a1: number, a2: number, held: readonly Range[]): boolean {
  return held.some(([h1, h2]) => (a1 === a2 || h1 === h2 ? h1 <= a2 && a1 <= h2 : a1 < h2 && h1 < a2));
}

export interface Merged {
  /** the merged text */
  text: string;
  /** each conflict, in order */
  conflicts: Found[];
  /** how many of `mine`'s changes `theirs` lacks (kept from `mine` alone) */
  kept: number;
}

/** Three ways, by line, as version control merges: `base`, and what `mine` and `theirs` each made of it. The merged
 * text; each conflict -- lines both changed, differently, or that `theirs` changed among `guard`'s (ranges of `mine`'s
 * lines it may not change unasked: the conflict zone), or changed again where `held`'s are (`mine`'s lines of the
 * conflicts still open: what `theirs` does there is that conflict's, not merged around it) -- as [start, end] of
 * `mine`'s lines kept in the merged text (UTF-16 units), with `base`'s and `theirs`' lines there, and whether it is one
 * for `guard`; and how many of `mine`'s changes `theirs` lacks (kept from `mine` alone). `theirsWins`: lines both
 * changed, differently, take `theirs`' -- no conflict -- but where `held`'s are. */
export function merge(
  base: string,
  mine: string,
  theirs: string,
  guard: readonly Range[] = [],
  held: readonly Range[] = [],
  theirsWins = false,
): Merged {
  const o = splitLines(base);
  const a = splitLines(mine);
  const b = splitLines(theirs);
  const out: string[] = [];
  const conflicts: Found[] = [];
  let kept = 0;
  let at = 0;
  let zo = 0;
  let za = 0;
  let zb = 0;
  for (const [lo, hi, sa, sb] of syncs(o, a, b)) {
    const was = o.slice(zo, lo);
    const ours = a.slice(za, sa);
    const others = b.slice(zb, sb);
    let put = ours;
    let conflict: boolean | null = null;
    if (same(others, was) || same(ours, others)) {
      // only mine changed it, or both alike (or neither)
      if (same(others, was) && !same(ours, was)) kept += 1;
    } else if (same(ours, was)) {
      // only theirs: taken, but where it may not change mine unasked
      if (theirsGuarded(was, ours, others, za, guard)) conflict = true;
      else put = others;
    } else {
      const meet = meets(za, sa, held);
      const merged = meet ? null : both(was, ours, others);
      if (merged === null && theirsWins && !meet)
        put = others; // both, differently, and never asked: theirs taken
      else if (merged === null)
        conflict = guarded(za, sa, guard); // both, differently (or a conflict still open)
      else if (theirsGuarded(was, ours, others, za, guard)) conflict = true;
      else {
        put = merged;
        kept += 1;
      }
    }
    if (conflict !== null) {
      const n = size(ours);
      conflicts.push([at, at + n, was.join(""), others.join(""), conflict]);
    }
    const same_ = o.slice(lo, hi);
    extend(out, put);
    extend(out, same_);
    at += size(put) + size(same_);
    zo = hi;
    za = sa + hi - lo;
    zb = sb + hi - lo;
  }
  return { text: out.join(""), conflicts, kept };
}
