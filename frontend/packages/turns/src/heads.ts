// A session's turns, from its events (galaxia/agents/view/files.py's turn-building, ported for Chat's view: `_turn_starts`
// and `_pass` for no turn's files). A turn is what follows one of the user's messages, up to the next -- not counting
// one written while the turn ran (sent mid-turn, held until it ended, an answer to what it asked), which is part of it.
// Each turn's head: {n, row_id, at, text, kind, replies, now, more, last, end, stopped, calls, sent?, ran?, output?,
// artifacts?, work} -- what the user asked, what the agent said back and thought (each reply with `after`, how many of
// the turn's calls came before it), what it is doing (`now`), its newest call while nothing readable came after it
// (`last`), how it stopped short, how many calls it made, what it messaged other actors, what it made for the user to
// look at (artifacts.ts: a card among its replies for a page it published), and what its calls are doing (work.ts).
//
// A long session's earlier turns are kept as one pass left them (`Carry`, as files.py's `_Carry`): a pass reads the
// events from the carry's row on, on top of it -- the same as a pass from the start, but where what came later changed
// what was kept (a held message matched with an earlier turn's, an earlier event withdrawn: `Stale`).
import { clip, pySlice, strip } from "./text.ts";
import { Kind, Shape, type Obj, type Part, type Sender } from "./types.ts";
import { ok, summary, type Act } from "./work.ts";
import { ARTIFACT, keep } from "./artifacts.ts";

export const HELD_SECONDS = 30;
export const COMMAND_OUTPUT = 4000;
/** How many of a session's latest turns each pass reads again; how many more before what is kept moves on (files.py's
 * TAIL_TURNS, STEP_TURNS). */
export let TAIL_TURNS = 4;
export let STEP_TURNS = 8;

/** The steps what is kept moves on by, changed (a test's: a short run's carry moved on every turn). */
export function steps(tail: number, step: number): void {
  TAIL_TURNS = tail;
  STEP_TURNS = step;
}

/** A conversation's event as a pass reads it (files.py's `_events`' tuples): its row (null: an answer not stored yet,
 * data.py's `replies`), type, time, parts, and the user's (kind, words) as stored. `cuts`: the sizes of the strings a
 * preview cut, by part and path ("<part>/input/..."), for `_call_view`'s clip; `failed`: a result whose whole output
 * says tests failed. */
export interface Ev {
  row: number | null;
  type: string;
  at: number | null;
  parts: Part[];
  stored: [string, string] | null;
  cuts?: Record<string, number>;
  failed?: Record<number, boolean>;
}

/** A message the harness held (data.py's `meanwhile`). */
export interface Held {
  text: string;
  words: string;
  sent: number | null;
  written?: unknown;
  joins_after?: number | null;
}

export type Head = Obj & {
  n: number;
  row_id: number | null;
  at: number | null;
  text: string;
  replies: Obj[];
  now: Obj | null;
  more: Obj[];
  last: Obj | null;
  end: number | null;
  stopped: Obj | null;
  calls: number;
};

export interface Stop {
  kind: string;
  at: number;
  text: string | null;
  status: number | null;
  reason: string | null;
}

/** What was kept of a session's earlier turns (files.py's `_Carry`, but what the view needs alone). */
export interface Carry {
  row: number; // the first row of the turns after
  heads: Head[];
  wentOn: (number | null)[];
  ats: number[];
  inOrder: boolean;
  agents: Record<string, string>; // a subagent's id: what it was started for
  spawned: Record<string, { n: number | null; given: boolean }>; // a subagent whose report comes later: its turn
  skills: Record<string, unknown>; // a Skill call's input, by its id (a skill's note names its call)
  used: string[]; // the held messages matched with the earlier turns' (by heldKey)
  asked: [number | null, string][]; // the earlier turns' first messages: (at, the text sent, stripped)
  leftOut: number[]; // the earlier rows left out, withdrawn
  /** Made of the earlier turns' messages alone (a first read of a session's latest turns): its heads hold their
   * messages, not what they did; filled once the earlier events are read. */
  bare?: boolean;
  /** Read back from disk in its lighter form (agent.ts's `toJSON`): its heads before this one hold their messages
   * alone, as a bare carry's; filled once the earlier events are read. */
  bareBefore?: number;
}

export class Stale extends Error {}

export const heldKey = (q: Held): string =>
  JSON.stringify([q.text, q.sent ?? null, q.joins_after ?? null, q.written ?? null]);

const userTexts = (parts: Part[]): string[] =>
  parts.filter((p) => p.kind === "text" && p.role === "user").map((p) => p.text || "");
/** Who a user's message is from, where another agent sent it or a watch's news told it (the agent layer's `sender`, on
 * its first part of the user's words): {sender} to spread into what shows it, {} for the user's own. */
const senderOf = (parts: Part[]): { sender?: Sender } => {
  const sender = parts.find((p) => p.sender)?.sender;
  return sender ? { sender } : {};
};

export interface Start {
  i: number;
  row: number | null;
  at: number | null;
  text: string;
  kind: string;
  sender?: Sender;
}

/** Where the turns start, of the events `evs` (files.py's `_turn_starts`): ([start], more). Every message of the user's
 * starts a turn of its own, drawn as any other where it came -- one written while a turn ran too (Kind.MID_TURN, an
 * answer typed to a question, one the harness held for the turn's end): no longer stacked on the turn's own message,
 * so `more` is always empty (kept for the view's shape). `held` is taken from as matched, as before. */
export function turnStarts(evs: Ev[], held: Held[]): { starts: Start[]; more: Map<number, Obj[]> } {
  const starts: Start[] = [];
  const more = new Map<number, Obj[]>();
  for (let i = 0; i < evs.length; i++) {
    const e = evs[i];
    if (e.type !== "user_message") continue;
    const said = userTexts(e.parts);
    if (!said.length) continue;
    const [kind, text] = e.stored || ["user", said[0]]; // (the events carry what its harness's rules read, if not stored)
    if (kind !== Kind.MID_TURN && kind !== Kind.ASK_REPLY && e.at !== null) {
      const first = strip(said[0]);
      const k = held.findIndex(
        (q) =>
          strip(q.text) === first &&
          (q.sent !== null && q.sent !== undefined
            ? Math.abs(e.at! - q.sent) <= HELD_SECONDS
            : e.at! >= (q.joins_after as number)),
      );
      if (k >= 0) held.splice(k, 1); // (the message its harness held: stored now, no longer held)
    }
    starts.push({ i, row: e.row, at: e.at, text, kind, ...senderOf(e.parts) });
  }
  return { starts, more };
}

const view = (p: Part | Obj): Obj => {
  const v = (p as Obj).view;
  return v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {};
};

/** A call as its source shows it: its tool, its input and its view, clipped (files.py's `_call_view`). */
export function callView(p: Part, cuts: Record<string, number> | undefined, at: number): Obj {
  const sizes = new Map<string, number>();
  for (const [k, v] of Object.entries(cuts || {})) if (k.startsWith(`${at}/`)) sizes.set(k.slice(String(at).length), v);
  return {
    name: p.name ?? null,
    input: clip(p.input ?? null, COMMAND_OUTPUT, sizes, "/input"),
    view: clip(view(p), COMMAND_OUTPUT, sizes, "/view"),
  };
}

const NOTES: Record<string, string> = {
  [Kind.SKILL]: "skill",
  [Kind.AGENT_REPORT]: "report",
  [Kind.PEER_MESSAGE]: "peer",
  [Kind.LOCAL_COMMAND]: "command",
  [Kind.COMMAND_OUTPUT]: "printed",
};
const NEEDS: Record<string, string[]> = {
  skill: ["instructions"],
  report: ["text"],
  peer: ["text"],
  command: ["name"],
  printed: ["text"],
};

/** What a note of the harness's is, as the view shows it (files.py's `_note`); null for a note of another kind. */
export function note(part: Part, loadedBy: Obj | null): Obj | null {
  const read = (part.said || {}) as { kind?: string; detail?: Obj };
  const kind = NOTES[read.kind || ""];
  const said = (read.detail || {}) as Obj;
  if (kind === undefined || !NEEDS[kind].every((k) => k in said)) return null;
  const text = (k: string) => String((said[k] as string) || "");
  if (kind === "skill") {
    const given = loadedBy?.input;
    const inp = given && typeof given === "object" && !Array.isArray(given) ? (given as Obj) : {};
    return {
      kind,
      name: text("name") || String((inp.skill as string) || ""),
      args: text("args") || String((inp.args as string) || ""),
      text: text("instructions"),
    };
  }
  if (kind === "report") return { kind, from: text("from"), text: text("text") };
  if (kind === "peer") return { kind, name: text("name"), text: text("text") };
  if (kind === "command") return { kind, name: text("name") };
  return { kind, text: pySlice(text("text"), COMMAND_OUTPUT) };
}

/** (step 30) Who an app's note is from (a context_stream's payload, its part's text): its `sender` (the agent layer's,
 * an app's), else its `said` and the stream's label (an app's own events.insert); null: no app's message (another
 * stream's words, or none to read). */
export function appNoteSender(text: unknown): Obj | null {
  let payload: unknown;
  try {
    payload = typeof text === "string" ? JSON.parse(text) : null;
  } catch {
    return null;
  }
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return null;
  const { sender, said, stream, text: words } = payload as Obj;
  if (sender && typeof sender === "object" && (sender as Obj).from === "app") return sender as Obj;
  if (!said || typeof said !== "object" || Array.isArray(said)) return null;
  const s = said as Obj;
  return {
    from: "app",
    id: null,
    name: typeof stream === "string" ? stream : null,
    kind: typeof s.kind === "string" ? s.kind : null,
    fields: s.fields && typeof s.fields === "object" ? s.fields : {},
    by_user: s.by_user === true,
    text: typeof words === "string" ? words : "",
  };
}

class Turn {
  head: Head;
  acts = new Map<string, Act>();
  skill: [string, boolean] | null = null;
  wentOn: number | null = null;
  marks: [number, number][] = [];
  constructor(n: number, row: number | null, at: number | null, text: string) {
    this.head = {
      n,
      row_id: row,
      at,
      text,
      replies: [],
      now: null,
      more: [],
      last: null,
      end: null,
      stopped: null,
      calls: 0,
    };
  }
}

export interface PassContext {
  stops: Stop[];
  held: Held[];
  reports: Record<string, string>;
  sent: [number, Obj][]; // what it messaged other actors: (row, {kind, to, to_name, text, at})
}

export interface Left {
  heads: Turn[];
  owned: Map<number, Head>;
  agents: Record<string, string>;
  spawned: Record<string, { n: number | null; given: boolean }>;
  skills: Record<string, unknown>;
  used: Set<string>;
  asked: [number | null, string][];
}

/** One pass over a session's events `evs`, on top of `carry` (files.py's `_pass`, no turn kept in full): (the turns,
 * what the pass left). `final`: the events to the session's end -- the record's stops and its subagents' reports put
 * in then. */
export function pass(ctx: PassContext, evs: Ev[], carry: Carry | null, final: boolean): { turns: Head[]; left: Left } {
  const base = carry ? carry.heads : [];
  const first = base.length;
  const owned = new Map<number, Head>();
  const earlier = (n: number): Head => {
    let h = owned.get(n);
    if (!h) {
      h = { ...base[n], replies: [...base[n].replies] };
      owned.set(n, h);
    }
    return h;
  };
  const used0 = new Set(carry ? carry.used : []);
  const held = ctx.held.filter((q) => !used0.has(heldKey(q)));
  const was = new Set(held.map(heldKey));
  const { starts, more } = turnStarts(evs, held);
  const left = new Set(held.map(heldKey));
  const used = new Set([...was].filter((k) => !left.has(k)));
  if (carry && (!starts.length || starts[0].row !== carry.row)) throw new Stale("the first turn after those kept");
  const heads = starts.map((s, n) => new Turn(first + n, s.row, s.at, s.text));
  heads.forEach((h, n) => {
    h.head.kind = starts[n].kind;
    if (starts[n].sender) h.head.sender = starts[n].sender;
  });
  for (const [n, got] of more) heads[n].head.more = got;
  for (const [row, m] of ctx.sent) {
    let n: number | null = null;
    for (let k = starts.length - 1; k >= 0; k--)
      if (starts[k].row !== null && starts[k].row! <= row) {
        n = k;
        break;
      }
    if (n !== null) ((heads[n].head.sent ||= []) as Obj[]).push(m);
  }
  const joined = new Set<unknown>();
  for (const got of more.values()) for (const m of got) joined.add(m.row_id);
  const replyOf = (n: number | null): Obj[] =>
    n === null ? [] : n >= first ? heads[n - first].head.replies : earlier(n).replies;
  const begins = new Map<number, Turn>();
  starts.forEach((s, n) => begins.set(s.i, heads[n]));
  let cur: Turn | null = null;
  const order: [Turn | null, Obj][] = []; // (turn, call part or skill note), in the order called
  const agents: Record<string, string> = { ...(carry?.agents || {}) };
  const spawned: Record<string, { n: number | null; given: boolean }> = {};
  for (const [k, v] of Object.entries(carry?.spawned || {})) spawned[k] = { ...v };
  const skills: Record<string, unknown> = { ...(carry?.skills || {}) };
  const results = new Set<string>(); // the calls whose results came: how many, each one's `seq`
  for (let i = 0; i < evs.length; i++) {
    const e = evs[i];
    cur = begins.get(i) || cur;
    if (joined.has(e.row) && cur) {
      cur.head.stopped = null; // it went on, with a message written as it ran
      cur.wentOn = e.at;
    }
    const head: Obj = cur ? cur.head : { replies: [], now: null, last: null };
    const acts = cur ? cur.acts : new Map<string, Act>();
    if (e.at && ((head.end as number) || 0) < e.at) head.end = e.at;
    e.parts.forEach((p, k) => {
      if (p.kind === "call") {
        order.push([cur, { part: p, at: e.at }]);
        if (p.id && view(p).shape === Shape.SKILL) skills[p.id] = p.input ?? null;
        const label = p.label || "";
        head.now = { kind: "call", id: p.id ?? null, text: label };
        head.last = {
          id: p.id ?? null,
          text: label,
          call: callView(p, e.cuts, k),
          running: true,
          error: false,
          output: "",
        };
        acts.set(p.id || `#${acts.size}`, { id: p.id ?? null, kind: p.doing || "run", ended: null, ok: true });
      } else if (p.kind === "result" && p.id) {
        results.add(p.id);
        const a = acts.get(p.id);
        if (a && a.ended === null)
          Object.assign(a, { ended: e.at || 0, seq: results.size, ok: ok(a.kind, !!p.error, !!e.failed?.[k]) });
        if ((head.now as Obj | null)?.id === p.id) head.now = null;
        const last = head.last as Obj | null;
        if (last && last.id === p.id)
          Object.assign(last, {
            running: false,
            error: !!p.error,
            output: pySlice(String(p.shown ?? p.text ?? "") || "", COMMAND_OUTPUT),
            exit: p.exit ?? null,
            took: p.took ?? null,
          });
        const made = p.spawned;
        if (made && made.id) {
          agents[made.id] = made.name || "";
          if (made.later) spawned[made.id] = { n: (head.n as number) ?? null, given: false };
          // an actor started as its subagent (actors_new): a card among the turn's replies, its reply put under it
          if (made.actor)
            (head.replies as Obj[]).push({ kind: "subagent", id: made.id, name: made.name || "", _o: order.length });
        }
        for (const w of p.waited || []) {
          // a wait's reply (actors_wait): under the card of the subagent it is -- the latest said -- else, a subagent
          // whose card is not drawn (none started here), as its report once
          const start = spawned[w.id];
          if (!start) continue;
          const said = replyOf(start.n);
          const k = said.findIndex((r) => r.kind === "subagent" && r.id === w.id);
          if (k >= 0) said[k] = { ...said[k], text: w.text };
          else if (!start.given) said.push({ kind: "report", name: agents[w.id] ?? "", text: w.text });
          start.given = true;
        }
        // what it made for the user to look at (a page it published): the turn's, and a card where its call came back
        if (p.artifacts?.length) keep(head, p.artifacts, order.length, e.at, e.row);
      } else if (p.kind === "text" && p.role === "assistant" && strip(p.text || "")) {
        (head.replies as Obj[]).push({ kind: "text", text: p.text, _o: order.length });
        head.now = head.last = null;
        // a visualization it drew live in this reply: the turn's (shown where it is, no card of its own)
        if (p.artifacts?.length) keep(head, p.artifacts, order.length, e.at, e.row);
      } else if (p.kind === "thinking") {
        const said = head.replies as Obj[];
        if (!said.length || said[said.length - 1].kind !== "thinking")
          said.push({ kind: "thinking", texts: [], _o: order.length });
        if (strip(p.text || "")) {
          (said[said.length - 1].texts as string[]).push(p.text || "");
          head.last = null;
        }
        head.now = { kind: "thinking" };
      } else if (p.kind === "note" && p.name === "context_stream") {
        // (step 30) an app's message given to the agent as a note as it worked: where it came, who it is from
        const sender = appNoteSender(p.text);
        if (sender) (head.replies as Obj[]).push({ kind: "app_note", sender, _o: order.length });
      } else if (p.kind === "note") {
        const by = p.loaded_by;
        const n = note(p, by ? ({ input: skills[by] } as Obj) : null);
        if (n === null) {
          if (p.said?.kind === Kind.INTERRUPT)
            head.stopped = { kind: "interrupted", at: null, text: null, status: null, reason: null };
        } else if (n.kind === "report") {
          const from = n.from as string;
          delete n.from;
          n._o = order.length;
          n.name = agents[from] ?? "";
          const start = spawned[from];
          if (start === undefined) (head.replies as Obj[]).push(n);
          else if (!start.given) {
            start.given = true;
            replyOf(start.n).push(n);
          }
        } else if (n.kind === "peer" && n.text) {
          (head.replies as Obj[]).push({ ...n, name: agents[n.name as string] ?? n.name, _o: order.length });
        } else if (n.kind === "skill") {
          order.push([cur, { skill: n }]);
          const last = head.last as Obj | null;
          if (((last?.call as Obj | undefined)?.name ?? null) === "Skill")
            last!.output = pySlice(n.text as string, COMMAND_OUTPUT);
        } else if (n.kind === "command") ((head.ran ||= []) as string[]).push(n.name as string);
        else head.output = n.text;
      }
    });
  }
  if (final && Object.values(spawned).some((x) => !x.given))
    for (const [path, x] of Object.entries(spawned)) {
      const said = !x.given ? ctx.reports[path] : undefined;
      if (said) replyOf(x.n).push({ kind: "report", name: agents[path] ?? "", text: said });
    }
  order.forEach(([t, o], i) => {
    if (o.skill) {
      const n = o.skill as Obj;
      if (t) {
        const asked = t.skill && !t.skill[1] ? t.skill[0] : "";
        if (asked && (asked === n.name || asked.endsWith(`:${n.name as string}`))) t.skill![1] = true;
        else {
          t.head.calls++;
          t.skill = [n.name as string, true];
        }
      }
    } else {
      const p = o.part as Part;
      const inner =
        p.calls && p.calls.length && p.id && typeof p.input === "string"
          ? p.calls.map((c) => view(c as unknown as Obj))
          : [view(p)];
      for (const v of inner)
        if (t && v.shape !== Shape.TODO) {
          t.head.calls++;
          t.skill = v.shape === Shape.SKILL ? [String((v.name as string) || ""), false] : null;
        }
    }
    if (t) t.marks.push([i, t.head.calls]);
  });
  for (const h of heads) {
    const places = h.marks.map((m) => m[0]);
    for (const r of h.head.replies) {
      const o = r._o as number | undefined;
      delete r._o;
      const k = o !== undefined ? bisectLeft(places, o) : places.length;
      r.after = k ? h.marks[k - 1][1] : 0;
    }
    // what it made for the user to look at: after its messages, under the last (never folded away with the earlier)
    if (h.head.replies.some((r) => r.kind === ARTIFACT))
      h.head.replies = [
        ...h.head.replies.filter((r) => r.kind !== ARTIFACT),
        ...h.head.replies.filter((r) => r.kind === ARTIFACT),
      ];
  }
  if (final)
    for (const s of ctx.stops) {
      let h: Turn | undefined;
      for (let k = heads.length - 1; k >= 0; k--)
        if (((heads[k].head.at as number) || 0) <= s.at) {
          h = heads[k];
          break;
        }
      if (h) {
        if (h.head.stopped === null && !(h.wentOn && s.at < h.wentOn)) h.head.stopped = { ...s };
        continue;
      }
      const n = carry ? turnAt(carry, s.at) : null;
      if (n !== null && (owned.get(n) || base[n]).stopped === null && !(carry!.wentOn[n] && s.at < carry!.wentOn[n]!))
        earlier(n).stopped = { ...s };
    }
  for (const h of heads) {
    const w: Obj = summary([...h.acts.values()]);
    if (!h.head.last) w.last = null;
    h.head.work = w;
  }
  const turns = [...base.map((b, n) => owned.get(n) || b), ...heads.map((h) => h.head)];
  return {
    turns,
    left: {
      heads,
      owned,
      agents,
      spawned,
      skills,
      used,
      asked: starts.map((s) => [s.at, userTexts(evs[s.i].parts)[0] ?? ""]),
    },
  };
}

function bisectLeft(xs: number[], x: number): number {
  let lo = 0,
    hi = xs.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (xs[mid] < x) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function bisectRight(xs: number[], x: number): number {
  let lo = 0,
    hi = xs.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (x < xs[mid]) hi = mid;
    else lo = mid + 1;
  }
  return lo;
}

/** The latest of the earlier turns asked at or before `at` (files.py's `_turn_at`). */
function turnAt(carry: Carry, at: number): number | null {
  if (carry.inOrder) {
    const k = bisectRight(carry.ats, at);
    return k ? k - 1 : null;
  }
  for (let n = carry.ats.length - 1; n >= 0; n--) if (carry.ats[n] <= at) return n;
  return null;
}

/** What a pass over the turns before row `row` (`left`, on top of `carry`) leaves to carry on (files.py's `_carried`). */
export function carried(carry: Carry | null, left: Left, row: number, leftOut: number[]): Carry {
  const base = carry ? carry.heads : [];
  const heads = [...base.map((b, n) => left.owned.get(n) || b), ...left.heads.map((h) => h.head)];
  const ats = heads.map((h) => (h.at as number) || 0);
  return {
    row,
    heads,
    wentOn: [...(carry ? carry.wentOn : []), ...left.heads.map((h) => h.wentOn)],
    ats,
    inOrder: ats.every((a, i) => i === 0 || ats[i - 1] <= a),
    agents: { ...left.agents },
    spawned: Object.fromEntries(Object.entries(left.spawned).map(([k, v]) => [k, { ...v }])),
    skills: { ...left.skills },
    used: [...new Set([...(carry ? carry.used : []), ...left.used])],
    asked: [...(carry ? carry.asked : []), ...left.asked.map(([at, t]) => [at, strip(t)] as [number | null, string])],
    leftOut,
    ...(carry?.bareBefore ? { bareBefore: carry.bareBefore } : {}), // (its earlier turns still to be read again)
  };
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

/** Where in `evs` (from the turn `first` on, their turns `starts`) what is kept may move on to (files.py's
 * `_boundary`, for the turns alone: no call's files weighed): the first event of the latest turn but TAIL_TURNS, at
 * least STEP_TURNS turns on, no further than turn `least`, whose first event is a stored message with nothing before
 * it that comes with it (a note stored ahead of it). null: none such. */
export function boundary(evs: Ev[], starts: Start[], first: number, least: number): number | null {
  const last = starts.length - TAIL_TURNS;
  if (last < STEP_TURNS) return null;
  for (let k = last; k >= STEP_TURNS; k--) {
    if (first + k > least) continue;
    const { i, row } = starts[k];
    if (row === null || i === 0 || evs[i - 1].parts.every((p) => p.kind === "note")) continue;
    return i;
  }
  return null;
}
