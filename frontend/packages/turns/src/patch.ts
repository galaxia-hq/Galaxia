// A view's stream, after its first view, as what changed (step 36's 3a): Chat's backend's `chat/<agent>/watch` sends
// the view whole once, then each change as a patch on the view before it -- its fields that changed, and its turns from
// the first that changed, the first of those, where its replies only grew, by its replies from the first that changed
// (a working agent's latest turn: a few KB where the view is MBs -- bfa7e4ca's 3.8 MB at every change). Every frame
// has its `seq`, a patch the `base` it changes; the pane takes a patch only on the view of its base, else it reads the
// view whole again (its stream opened again: watch.ts) -- a patch never shows what a whole view would not.
//
//   new Patches().next(view)   the frame to send for a view: {view, seq} (the first, or where its window moved),
//                              {patch} (what changed), or null (nothing did)
//   patched(view, patch)       the view a patch makes of the view of its base; PatchError where it does not fit
import type { Obj } from "./types.ts";

/** What changed of a view since the one of `base` (module doc). */
export interface Patch {
  base: number;
  seq: number;
  /** its fields but its turns that changed, and those it no longer has */
  set: Obj;
  unset: string[];
  /** the index of its first turn that changed (its turns' length: none), and its turns from there on, whole -- but the
   * first, where `grew` says: its replies the first `keep` of the one before's, then `more` */
  from: number;
  turns: Obj[];
  grew?: { keep: number; more: unknown[] };
}

export type Frame = { view: Obj; seq: number } | { patch: Patch };

/** A patch that does not fit the view it is taken on. */
export class PatchError extends Error {}

const str = (x: unknown) => JSON.stringify(x) ?? "null";

interface Seen {
  fields: Map<string, string>;
  from: unknown;
  heads: string[];
  replies: string[][];
}

/** The frames of one stream of a view (module doc): what it sent last, by field, turn and reply. */
export class Patches {
  #seq = 0;
  #seen: Seen | null = null;

  next(view: Obj): Frame | null {
    const turns = (Array.isArray(view.turns) ? view.turns : []) as Obj[];
    const fields = new Map<string, string>();
    for (const [k, v] of Object.entries(view)) if (k !== "turns") fields.set(k, str(v));
    const heads = turns.map((t) => str({ ...t, replies: undefined }));
    const replies = turns.map((t) => (Array.isArray(t.replies) ? t.replies.map(str) : []));
    const was = this.#seen;
    this.#seen = { fields, from: view.turns_from, heads, replies };
    if (!was || was.from !== view.turns_from) return { view, seq: ++this.#seq }; // (its window moved: whole)
    const set: Obj = {};
    for (const [k, v] of fields) if (was.fields.get(k) !== v) set[k] = view[k];
    const unset = [...was.fields.keys()].filter((k) => !fields.has(k));
    let from = 0;
    while (from < turns.length && from < was.heads.length && sameTurn(was, from, heads[from], replies[from])) from++;
    if (from === turns.length && turns.length === was.heads.length && !Object.keys(set).length && !unset.length)
      return null;
    const patch: Patch = { base: this.#seq, seq: ++this.#seq, set, unset, from, turns: turns.slice(from) };
    if (from < turns.length && from < was.heads.length) {
      const before = was.replies[from],
        now = replies[from];
      let keep = 0;
      while (keep < before.length && keep < now.length && before[keep] === now[keep]) keep++;
      const t = turns[from];
      patch.turns[0] = { ...t, replies: undefined };
      patch.grew = { keep, more: ((t.replies as unknown[]) || []).slice(keep) };
    }
    return { patch };
  }
}

function sameTurn(was: Seen, i: number, head: string, replies: string[]): boolean {
  const before = was.replies[i];
  return was.heads[i] === head && before.length === replies.length && before.every((r, k) => r === replies[k]);
}

/** The view `patch` makes of `view`, the view of its base (module doc) -- `view` itself not changed. PatchError where it
 * does not fit: a turn it keeps that the view has not, replies it keeps that the turn has not. */
export function patched(view: Obj, patch: Patch): Obj {
  const turns = (Array.isArray(view.turns) ? view.turns : []) as Obj[];
  if (!Number.isInteger(patch.from) || patch.from < 0 || patch.from > turns.length)
    throw new PatchError(`its turns from ${patch.from}, of a view of ${turns.length}`);
  const changed = patch.turns.map((t, i) => {
    if (i > 0 || !patch.grew) return t;
    const old = turns[patch.from];
    const had = old && Array.isArray(old.replies) ? (old.replies as unknown[]) : null;
    if (!had || had.length < patch.grew.keep)
      throw new PatchError(
        `turn ${patch.from}'s first ${patch.grew.keep} replies kept, of ${had ? had.length : "none"}`,
      );
    const turn: Obj = { ...t, replies: [...had.slice(0, patch.grew.keep), ...patch.grew.more] };
    return turn;
  });
  const out: Obj = {}; // (its fields in their order: those it had, then those new)
  for (const [k, v] of Object.entries(view))
    if (k === "turns") out.turns = [...turns.slice(0, patch.from), ...changed];
    else if (!patch.unset.includes(k)) out[k] = k in patch.set ? patch.set[k] : v;
  for (const [k, v] of Object.entries(patch.set)) if (!(k in out)) out[k] = v;
  if (!("turns" in out)) out.turns = [...turns.slice(0, patch.from), ...changed];
  return out;
}
