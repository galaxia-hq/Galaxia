// Who a message not stored yet is from -- an opening, what waits -- where another agent sent it or a watch's news told
// it, as a stored one's parts say it (the agent layer's `sender`): the runtime's records of what it delivered.
import { RECORD_READ } from "./sends.ts";
import type { Store } from "./store.ts";
import { said } from "./text.ts";
import type { AgentNow, Sender } from "./types.ts";

/** Who each message another agent sent (or a watch's news) is from, as the runtime recorded it as it delivered it (its
 * `delivered` records, and what it holds of one not stored yet): by its send's id, and by its words -- what a message
 * not stored yet (an opening, what waits) says it is from, as a stored one's parts do. */
export interface FromWhom {
  byCid: Map<string, Sender>;
  byWords: Map<string, Sender>;
}

export function fromWhom(s: Store, now: AgentNow | null): FromWhom {
  const out: FromWhom = { byCid: new Map(), byWords: new Map() };
  const take = (cid: unknown, text: unknown, sender: unknown) => {
    if (!sender || typeof sender !== "object") return;
    if (typeof cid === "string" && cid) out.byCid.set(cid, sender as Sender);
    if (typeof text === "string" && text) out.byWords.set(said(text), sender as Sender);
  };
  for (const f of s.newest(["delivered"], RECORD_READ)) take(f.payload.cid, f.payload.text, f.payload.sender);
  for (const x of now?.sent || []) take(x.cid, x.text, x.sender);
  return out;
}

/** {sender} of a message not stored yet (`fromWhom`'s, by its send's id or its words), to spread into what shows it;
 * {} for the user's own. */
export function whose(w: FromWhom, cid: unknown, text: unknown): { sender?: Sender } {
  const sender = (typeof cid === "string" && w.byCid.get(cid)) || w.byWords.get(said(String(text ?? "")));
  return sender ? { sender } : {};
}

/** {sender} of a send the runtime holds (AgentNow's `sent`: its own, as it was given), {} for the user's. */
export const ownSender = (x: { sender?: Sender | null }): { sender?: Sender } => (x.sender ? { sender: x.sender } : {});
