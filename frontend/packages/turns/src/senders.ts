// Who a message not stored yet is from -- an opening, what waits -- where another agent sent it or a watch's news told
// it, as a stored one's parts say it (the agent layer's `sender`): the runtime's records of what it delivered.
import type { Ev } from "./heads.ts";
import { RECORD_READ } from "./sends.ts";
import type { Store, UserMessage } from "./store.ts";
import { said } from "./text.ts";
import type { AgentNow, Obj, Sender } from "./types.ts";

/** Who each message another agent sent (or a watch's news) is from, as the runtime recorded it as it delivered it (its
 * `delivered` records, and what it holds of one not stored yet): by its send's id, and by its words -- what a message
 * not stored yet (an opening, what waits) says it is from, as a stored one's parts do. A prompt the agent scheduled for
 * itself, as it fired (a `delivered` record its harness's record wrote, from a SCHEDULE): by its words (`fired`), for a
 * message sent from no box of Chat's alone (none of the user's sends: one of theirs of the same words is theirs). */
export interface FromWhom {
  byCid: Map<string, Sender>;
  byWords: Map<string, Sender>;
  fired: Map<string, Sender>;
  /** Those of `fired` whose record may hold their words cut (FIRED_CUT): [their words, Sender], known by a start. */
  firedCut: [string, Sender][];
}

/** model/sender.py's SCHEDULE: a prompt the agent scheduled for itself (Claude Code's ScheduleWakeup, CronCreate, a
 * /loop's), given to it as it fired -- no one's message, though its harness sends it as the user's. */
export const SCHEDULE = "schedule";
/** senders.py's FIRED_SECONDS and FIRED_EARLY: how long after such a prompt fired the message it became is stored, at
 * most (its harness sends it the moment it fires); and its clock's slack. */
export const FIRED_SECONDS = 120;
export const FIRED_EARLY = 5;
/** Whether a message stored at `stored` is one a prompt that fired at `fired` became (its words the same). */
export const firedAs = (fired: number, stored: number): boolean =>
  stored - fired >= -FIRED_EARLY && stored - fired <= FIRED_SECONDS;
/** senders.py's FIRED_CUT: how much of a prompt the agent scheduled for itself Claude Code's record holds as it
 * fires -- its first 200 characters (UTF-16's, as `length` counts) alone, so a firing's text this long may be cut. */
export const FIRED_CUT = 200;
/** Whether a message of the words `words` (`said`'s) may be the one a prompt whose firing's record says `prompt`
 * became: its words, or -- `prompt` at Claude Code's cap (FIRED_CUT) -- words that start with them. */
export function firedWords(prompt: string, words: string): boolean {
  const p = said(prompt);
  return words === p || (prompt.length >= FIRED_CUT && p !== "" && words.startsWith(p));
}

/** A prompt the agent scheduled for itself, as it fired (`payload`: a `delivered` record's, from a SCHEDULE), read after
 * the message it became -- its harness's record is followed apart from its calls, so the message may be stored, and read
 * (agent.ts), before it: that message of `users` (its words, stored as it fired: `firedAs`) from it now, and its part in
 * `conv` too, as the agent layer reads it once the record is there. */
export function relabelFired(payload: Obj, users: UserMessage[], conv: Ev[]): void {
  const sender = payload.sender as Sender | undefined;
  if (sender?.from !== SCHEDULE || typeof payload.text !== "string" || typeof payload.at !== "number") return;
  const prompt = payload.text,
    at = payload.at;
  for (let k = users.length - 1; k >= 0; k--) {
    const u = users[k];
    if (u.at !== null && u.at < at - FIRED_EARLY) break; // (older: stored before it fired)
    if (u.sender || u.at === null || !firedAs(at, u.at) || !firedWords(prompt, said(u.words ?? u.said[0]))) continue;
    u.sender = sender;
    const part = conv.find((e) => e.row === u.row)?.parts.find((p) => p.kind === "text" && p.role === "user");
    if (part && !part.sender) part.sender = sender;
  }
}

export function fromWhom(s: Store, now: AgentNow | null): FromWhom {
  const out: FromWhom = { byCid: new Map(), byWords: new Map(), fired: new Map(), firedCut: [] };
  const take = (cid: unknown, text: unknown, sender: unknown) => {
    if (!sender || typeof sender !== "object") return;
    if ((sender as Sender).from === SCHEDULE) {
      if (typeof text === "string" && text) out.fired.set(said(text), sender as Sender);
      if (typeof text === "string" && text.length >= FIRED_CUT) out.firedCut.push([said(text), sender as Sender]);
      return;
    }
    if (typeof cid === "string" && cid) out.byCid.set(cid, sender as Sender);
    if (typeof text === "string" && text) out.byWords.set(said(text), sender as Sender);
  };
  for (const f of s.newest(["delivered"], RECORD_READ)) take(f.payload.cid, f.payload.text, f.payload.sender);
  for (const x of now?.sent || []) take(x.cid, x.text, x.sender);
  return out;
}

/** {sender} of a message not stored yet (`fromWhom`'s, by its send's id or its words -- a scheduled prompt's by its
 * words, where no send of Chat's is it), to spread into what shows it; {} for the user's own. */
export function whose(w: FromWhom, cid: unknown, text: unknown): { sender?: Sender } {
  const words = said(String(text ?? ""));
  const sender =
    (typeof cid === "string" && w.byCid.get(cid)) || w.byWords.get(words) || (!cid ? firedFor(w, words) : undefined);
  return sender ? { sender } : {};
}

/** The firing (`fromWhom`'s) a message of the words `words` not sent from Chat may be: of its words, else the newest
 * one cut (FIRED_CUT) its words start with. */
function firedFor(w: FromWhom, words: string): Sender | undefined {
  const exact = w.fired.get(words);
  if (exact) return exact;
  for (let k = w.firedCut.length - 1; k >= 0; k--) {
    const [prompt, sender] = w.firedCut[k];
    if (prompt !== "" && words.startsWith(prompt)) return sender;
  }
  return undefined;
}

/** {sender} of a send the runtime holds (AgentNow's `sent`: its own, as it was given), {} for the user's. */
export const ownSender = (x: { sender?: Sender | null }): { sender?: Sender } => (x.sender ? { sender: x.sender } : {});
