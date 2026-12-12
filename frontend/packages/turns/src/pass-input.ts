// What the turns' pass (heads.ts's `pass`) is given of an agent's kept events, besides the events themselves: what the
// store says of them (stops, messages held, reports, rows left out), which events are the conversation's, the messages
// the agent sent, and the answers no call carried back yet. Apart from agent.ts, which keeps an agent's events and view.
import { leftOutRows, recordOf, stops as stopsOf, AGENTS_OWN, HUNG_UP, STOPS_READ } from "./esc.ts";
import { meanwhile } from "./chat.ts";
import { HELD_SECONDS, type Carry, type Ev, type Held } from "./heads.ts";
import { strip } from "./text.ts";
import { Kind } from "./types.ts";
import type { Reply } from "./kinds.ts";
import type { Store } from "./store.ts";
import type { Obj } from "./types.ts";

/** Seconds before the next prompt at which an interruption stored after it is placed. */
const STOP_BEFORE_NEXT = 0.001;

/** What the store says the pass reads by: its stops, the messages the harness held, the reports, the rows left out. */
export function contextOf(store: Store) {
  const stops = stopsOf(store);
  const leftOut = leftOutRows(store, stops);
  // A harness can cancel a call with visible text and start the next prompt without writing a native stop.
  // Only use that failure for display. Native stop records still govern what Esc took back.
  // The relay often stores the failure after that next prompt, so place it by the call's read: the newest row it
  // carried belongs to the interrupted turn.
  const native = store.newest(["turn_stopped"], STOPS_READ);
  for (const { at, read, payload } of store.of("call_failed")) {
    if (at === null || read === null || payload.status !== HUNG_UP || payload.reached !== "text") continue;
    if (payload.withdrawn !== false) continue;
    const k = store.readIndex(read);
    const carried = k >= 0 ? store.readRows[k] : null;
    if (carried == null) continue;
    const prior = store.users.findLast((u) => u.row <= carried && u.at !== null && u.kind === Kind.USER);
    const next = store.users.find((u) => u.row > carried && u.at !== null && u.kind === Kind.USER);
    if (prior?.at == null || next?.at == null || leftOut.has(prior.row) || leftOut.has(next.row)) continue;
    const start = prior.at,
      end = next.at;
    if (native.some((f) => typeof f.payload.at === "number" && f.payload.at >= start && f.payload.at < end)) continue;
    // inside the interrupted turn: when the failure was stored, or just before the next prompt if it came after
    const inTurn = Math.max(start, Math.min(at, end - STOP_BEFORE_NEXT));
    stops.push({ kind: "interrupted", at: inTurn, text: null, status: null, reason: null });
  }
  return {
    stops,
    held: meanwhile(store),
    reports: recordOf(store).reports(),
    leftOut,
  };
}

/** Whether an event of row `row` and type `type` is the conversation's (files.py's `_kept`): not left out, or the
 * agent's own. */
export function keptBy(leftOut: Set<number>) {
  return (row: number | null, type: string) => row === null || !leftOut.has(row) || AGENTS_OWN.has(type);
}

/** The messages the agent sent to other agents from row `from` on, by row. */
export function sentOf(store: Store, from: number): [number, Obj][] {
  const out: [number, Obj][] = [];
  for (const f of store.of("actor_message")) {
    if (f.row < from || typeof f.payload.text !== "string") continue;
    const m: Obj = {};
    for (const k of ["kind", "to", "to_name", "text", "at"]) m[k] = f.payload[k] ?? null;
    out.push([f.row, m]);
  }
  return out;
}

/** The answers recorded as they came that no call carried back yet (data.py's `replies`), as events. */
export function pendingOf(replies: Reply[]): Ev[] {
  const ends = new Map<unknown, unknown>();
  let turned = 0;
  const lastPart = new Map<unknown, number>();
  for (const r of replies) {
    if (r.type === "reply_end") ends.set(r.answer, r.stop);
    else if (r.type === "model_call" && r.turn) turned = Math.max(turned, r.row);
    else if (r.type === "reply_part") lastPart.set(r.answer, r.row);
  }
  const out: Ev[] = [];
  for (const r of replies) {
    if (r.type !== "reply_part" || (!ends.has(r.answer) && turned > lastPart.get(r.answer)!)) continue;
    out.push({
      row: null,
      sourceRow: r.row,
      type: r.piece || "?",
      at: r.at,
      parts: (r.parts || []).map((p) => (r.preview && p.kind === "text" ? { ...p, preview: r.preview } : { ...p })),
      stored: null,
    });
  }
  return out;
}

/** Whether a message the harness held (`held`, those no earlier message was matched with) is one of the earlier turns'
 * first messages (files.py's `_held_earlier`): read from the start, that turn would be part of the one before. */
export function heldEarlier(carry: Carry, held: Held[]): boolean {
  for (const q of held) {
    const since = q.sent !== null && q.sent !== undefined ? q.sent - HELD_SECONDS : q.joins_after;
    if (since === null || since === undefined) continue;
    for (let k = carry.asked.length - 1; k >= 0; k--) {
      const [at, text] = carry.asked[k];
      if (at !== null && at < since - 86400) break;
      if (
        at !== null &&
        strip(q.text) === text &&
        (q.sent !== null && q.sent !== undefined
          ? Math.abs(at - q.sent) <= HELD_SECONDS
          : at >= (q.joins_after as number))
      )
        return true;
    }
  }
  return false;
}
