// A turn as the agent layer reads it for Chat to draw (step 36, "Chat reads what it shows": drawn.py's `tail`): its
// start, its newest events and what of the rest Chat draws, whole -- the rest outlined, each event its row, type, time,
// the properties the passes read and its parts as they tell steps apart, every text a digest (drawn.py's `digest`: the
// same for two texts the passes take for one). The outline comes compact (drawn.py's `_compact`, step 36's A2):
// {types, props, names, ids, senders, events}, each event [row (after the first, how far after the one before), its
// type's index, at, its properties' index (-1: none), its parts], a part's call name, call id and sender an index into
// the tables beside them. `fromOutline` makes one list of a page's events, oldest first, each outlined event said so
// (`outline`) and put back whole.
import { createHash } from "node:crypto";
import { said, strip } from "./text.ts";
import type { Event, Obj } from "./types.ts";

/** The type of a message the agent gave to stay shown (knowledge's parts.py): drawn where it came. */
const PERSISTENT = "persistent_message";

/** What a digest begins with (drawn.py's DIGEST): a text the agent layer left out, its digest in its place. */
export const DIGEST = "\u0000#";

/** How many hex digits of a text's SHA-1 a digest holds (drawn.py's DIGEST_HEX). */
export const DIGEST_HEX = 12;

/** Whether `v` is a text's digest, not the text. */
export const isDigest = (v: unknown): boolean => typeof v === "string" && v.startsWith(DIGEST);

/** A text's digest (drawn.py's `digest`): of it stripped; "" for one of nothing but white space. */
export function digest(text: string): string {
  const t = strip(text);
  return t ? DIGEST + createHash("sha1").update(t, "utf8").digest("hex").slice(0, DIGEST_HEX) : "";
}

/** Whether two messages' words are the same as they are matched (text.ts's `said`) -- either of them an outlined
 * message's, its words' digest (drawn.py's `said_digest`): the other's digest of its words as they are matched. */
export function sameSaid(a: string | null | undefined, b: string | null | undefined): boolean {
  const x = a || "",
    y = b || "";
  if (isDigest(x)) return isDigest(y) ? x === y : x === digest(said(y));
  if (isDigest(y)) return y === digest(said(x));
  return said(x) === said(y);
}

/** A page's outline, as the agent layer sends it. */
export interface Outline {
  types: string[];
  props: Obj[];
  names: string[];
  ids: string[];
  senders: Obj[];
  events: [number, number, number | null, number, Obj[]][];
}

/** One outlined event put back (its row, and its tables' indexes their values): an event, `outline` true. */
function eventOf(o: Outline, row: number, [, type, at, props, parts]: Outline["events"][number]): Event {
  return {
    row,
    type: o.types[type] ?? "?",
    at,
    agent: "",
    text: null,
    payload: null,
    properties: props >= 0 ? { ...o.props[props] } : {},
    cut: [],
    parts: parts.map((p) => ({
      ...p,
      ...(typeof p.name === "number" ? { name: o.names[p.name] } : {}),
      ...(typeof p.id === "number" ? { id: o.ids[p.id] } : {}),
      ...(typeof p.sender === "number" ? { sender: o.senders[p.sender] ?? null } : {}),
    })),
    outline: true,
  } as unknown as Event;
}

/** A tail page's events, whole and outlined, as one list by row. */
export function fromOutline(page: Obj): Event[] {
  const o = page.outline as Outline | null | undefined;
  let row = 0;
  const outlined = o ? o.events.map((e, k) => eventOf(o, (row = k ? row + e[0] : e[0]), e)) : [];
  return [...((page.events as Event[] | undefined) || []), ...outlined].sort((a, b) => a.row - b.row);
}

/** Whether `v` holds a digest anywhere (a reply made of an outlined event's parts). */
export function holdsDigest(v: unknown): boolean {
  if (typeof v === "string") return v.startsWith(DIGEST);
  if (Array.isArray(v)) return v.some(holdsDigest);
  if (v && typeof v === "object") return Object.values(v).some(holdsDigest);
  return false;
}

/** What Chat's panel tells an outlined reply's step by, beside its place: what decides whether it is drawn and under
 * which switch (its kind, the type its message gave it, who it is from -- its words left out -- a subagent's id). */
const STUB = ["kind", "message_type", "id"] as const;

function stubOf(r: Obj): Obj {
  const out: Obj = {};
  for (const k of STUB) if (r[k] !== undefined && r[k] !== null) out[k] = r[k];
  const s = r.sender as Obj | null | undefined;
  if (s && typeof s === "object") {
    const rest: Obj = { ...s };
    delete rest.text;
    out.sender = rest;
  }
  return out;
}

/** A turn's replies as the view sends them (step 36's (B): Chat's panel receives what it draws): each run of replies
 * made of outlined events (their words digests -- drawn.py's: never drawn) one `outlined` reply in their place --
 * {kind: "outlined", after (the first's), n (how many), steps: [[what each is (`stubOf`), how many]]} -- what the panel
 * folds them by and counts behind a +, put back as as many steps (its `unfold`), its turn read whole before any is
 * drawn. A turn with none, as it is. */
export function foldOutlined(replies: Obj[]): Obj[] {
  const marked = replies.map(holdsDigest);
  const first = marked.indexOf(true);
  if (first < 0) return replies;
  const last = marked.lastIndexOf(true);
  // between the first made of an outlined event and the last, every reply but what is drawn wherever it is (a
  // persistent message, a message an answer of its ended with -- read whole, drawn.py's `answer_ends` -- a page it made:
  // laid.ts, heads.ts's ARTIFACT) -- the agent's messages to other actors kept whole among them (its records', read
  // whole) folded with them, as far behind the turn's end
  const folds = (r: Obj, k: number) =>
    k >= first &&
    k <= last &&
    r.kind !== "artifact" &&
    !(r.kind === "text" && (r.message_type === PERSISTENT || (r.ends_turn === true && !marked[k])));
  const out: Obj[] = [];
  let run: { after: unknown; n: number; steps: Map<string, [Obj, number]> } | null = null;
  const end = () => {
    if (run) out.push({ kind: "outlined", after: run.after, n: run.n, steps: [...run.steps.values()] });
    run = null;
  };
  for (const [k, r] of replies.entries()) {
    if (!folds(r, k)) {
      end();
      out.push(r);
      continue;
    }
    run ||= { after: r.after ?? 0, n: 0, steps: new Map() };
    const stub = stubOf(r);
    const key = JSON.stringify(stub);
    const got = run.steps.get(key);
    if (got) got[1]++;
    else run.steps.set(key, [stub, 1]);
    run.n++;
  }
  end();
  return out;
}
