// What Chat's backend's tests of its views of agents (chat.test.ts) read from: an agent's log of the test's own, paged
// as the agent layer's events.py pages it, and the agent's status as the home lists it.
import assert from "node:assert/strict";
import type { Event, Page, PageAsk, Read } from "@galaxia/turns/types";
import { patched, type Frame } from "@galaxia/turns/patch";

export const AGENT = "c1";
export const T = 1_800_000_000;

/** An agent's log, paged as events.py pages it (after, before, types, skip, turns, user_turns, limit, reads_after). */
export class Log {
  events: Event[] = [];
  reads: Read[] = [];
  asked: PageAsk[] = [];
  /** Whether `user_turns` is heard (the agent layer's since step 36's 2c): `turns` counted over the user's own messages,
   * beside the first. False: as an agent service before it, every message counted. */
  userTurns = true;
  add(type: string, parts: Event["parts"] = [], extra: Partial<Event> = {}): Event {
    const row = this.events.length + 1;
    const e: Event = {
      row,
      type,
      at: T + row,
      agent: AGENT,
      text: null,
      payload: null,
      properties: {},
      parts,
      cut: [],
      reading: {},
      ...extra,
    } as Event;
    this.events.push(e);
    return e;
  }
  user(text: string): Event {
    return this.add("user_message", [{ kind: "text", role: "user", text }], {
      properties: { kind: "user", words: text },
    });
  }
  /** A message a coordinator agent sent the agent, stored as it was given it (its first part saying who it is from). */
  given(text: string): Event {
    const sender = { from: "coordinator", id: "c-1", name: null, text };
    return this.add("user_message", [{ kind: "text", role: "user", text, sender }], {
      properties: { kind: "user", words: text },
    });
  }
  page(a: PageAsk): Page {
    this.asked.push(a);
    const newest = this.events.length;
    let first = (a.after || 0) + 1;
    if (a.turns !== undefined) {
      const own = (e: Event, k: number) => k === 0 || !(a.user_turns && this.userTurns) || !e.parts[0]?.sender;
      const opens = this.events
        .filter((e) => e.type === "user_message")
        .filter(own)
        .map((e) => e.row);
      if (opens.length >= a.turns) first = Math.max(first, opens[opens.length - a.turns]);
    }
    const upper = a.before !== undefined ? Math.min(newest, a.before - 1) : newest;
    const limit = a.limit || 2000;
    const rows = this.events.filter(
      (e) =>
        e.row >= first && e.row <= upper && (!a.types || a.types.includes(e.type)) && !(a.skip || []).includes(e.type),
    );
    const more = rows.length > limit;
    // of each type `newest` names, its newest n alone, up to the page's bound (the agent layer's `_floors`)
    const floors = new Map<string, number>();
    for (const [type, n] of Object.entries(a.newest || {})) {
      const of = this.events.filter((e) => e.type === type && e.row >= first && e.row <= upper);
      if (of.length >= n) floors.set(type, of[of.length - n].row);
    }
    const got = rows.slice(0, limit).filter((e) => !floors.has(e.type) || e.row >= floors.get(e.type)!);
    let reads: Read[] = [];
    let readsNext = Math.max(a.reads_after || 0, 0);
    if (a.reads_after !== undefined) {
      let after = a.reads_after;
      if (after < 0) after = Math.max(0, ...this.reads.filter((r) => (r.row || 0) < first).map((r) => r.id)) - 1;
      reads = this.reads.filter((r) => r.id > after);
      readsNext = reads.length ? reads[reads.length - 1].id : after;
    }
    return {
      events: structuredClone(got),
      first,
      next: more ? rows[limit - 1].row : Math.max(a.after || 0, upper),
      more,
      newest,
      remade: false,
      withdrawn: [],
      reads,
      reads_next: readsNext,
      reads_more: false,
      spans: [],
      // (a tail and the turns' starts: none asked of the fixture -- step 36, part A)
      outline: [],
      senders: [],
      tail_from: null,
      turn_count: null,
      openings: null,
    };
  }
}

export const NOW = {
  agent: AGENT,
  group: "g",
  status: "idle",
  code: "idle",
  turn_over: true,
  running: false,
  stopped: null,
  cut_off: null,
  cut: null,
  stop: null,
  failing: null,
  asking: null,
  background: [],
  taken_back: null,
  queued: [],
  sent: [],
  ended: 0,
  terminal: { open: false, shown: null, box: null, stopped_at: null, typed: null },
  harness: "claude",
  esc_takes_back: true,
  queue_ends_with_process: true,
};

/** The frames a watch sent, as they came. */
export const frames: Frame[] = [];
/** A watch's views, each as its pane takes it: the first whole, each after a patch on the one before (patch.ts). */
export function viewsOf<V>(items: AsyncIterator<unknown>): () => Promise<V> {
  let at: { seq: number; view: Record<string, unknown> } | null = null;
  return async () => {
    const frame = ((await items.next()).value as [Frame])[0];
    frames.push(frame);
    if ("view" in frame) at = { seq: frame.seq, view: frame.view };
    else {
      assert.equal(frame.patch.base, at!.seq, "a patch on the view before it");
      at = { seq: frame.patch.seq, view: patched(at!.view, frame.patch) };
    }
    return at.view as V;
  };
}
