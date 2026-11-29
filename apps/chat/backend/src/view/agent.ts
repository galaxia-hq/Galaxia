// One agent's view, kept (DESIGN.md "Step 11b: the plan", phase 2): what Chat's backend keeps of the agent's events,
// read in from the system tier's pages from a cursor, and the view made of them (chat.ts) -- in memory and on disk, in
// Chat's data folder (views.ts), so that a restart reads on from its cursor.
//
// The first read of an agent (nothing kept, `first`): its records and its user's messages of the whole session, by
// type (cheap at any length: which messages open a turn is decided over them all); its latest turns' events (`turns`
// = WINDOW + MORE_TURNS), but the file touches, model calls and task activity (most of a long session's rows, and none
// of the view's); the answer's pieces and the model calls after its newest event of the conversation. Its turns
// before those are known by their messages alone (a `bare` carry) until the rest of its events are read (`fill`):
// what they did, and what an earlier turn's call says of a later one (a subagent it started, whose report comes
// later). Then each page from the cursor on (`apply`). Where what is kept no longer holds (a message the harness held
// matched with an earlier turn's, an earlier event withdrawn), the session's events are read again (`refill`).
import {
  boundary,
  carried,
  heldEarlier,
  heldKey,
  pass,
  Stale,
  turnStarts,
  type Carry,
  type Ev,
  type Head,
} from "./heads.ts";
import { leftOutRows, recordOf, stops as stopsOf, AGENTS_OWN } from "./esc.ts";
import { meanwhile, unstored, view, WINDOW, type ViewAsk } from "./chat.ts";
import { FACT_TYPES, Store, type Fact, type UserMessage } from "./store.ts";
import { strip } from "./text.ts";
import { TESTS_FAILED } from "./work.ts";
import type { FilesPlan } from "./files.ts";
import { Kind, type Event, type Obj, type Page, type PageAsk, type Part, type Source } from "./types.ts";

/** The records (agent_layer/log/data.py's RECORDS and APP_RECORDS; an app's own types are named `<app>.<what>`): never
 * the conversation. */
export const RECORDS = new Set([
  "model_call", "reply_part", "reply_end", "call_failed", "recap", "name", "harness", "session_file", "asked",
  "ask_settled", "turn_stopped", "task_started", "task_ended", "task_activity", "message_queued", "message_sent",
  "message_withdrawn", "file_touched", "chat_sent", "answer_given", "terminal_input", "actor_message", "role",
  "group", "folder", "filed", "session_made", "session_state", "session_discarded",
  "app_opened", "app_closed", "app_attached", "app_detached", "app_call", "app_notified", "app_notice_settled",
  "app_named", "app_regrouped", "app_access",
]); // prettier-ignore
export const isRecord = (type: string): boolean => RECORDS.has(type) || type.includes(".");
/** What the agent is told, not what it says or is asked (data.py's TOLD): no call carrying an answer back. */
export const TOLD = new Set(["environment_update", "context_stream"]);
/** What the view reads none of: most of a long session's rows (the model calls, but after the conversation's newest). */
export const SKIP_FIRST = ["file_touched", "model_call", "task_activity"];
export const SKIP_FOLLOW = ["file_touched", "task_activity"];
export const REPLIES = ["reply_part", "reply_end", "model_call"];
/** How many turns more than the view's window a first read reads (a held message or a note ahead of a message can
 * make the first of them part of the one before). */
export const MORE_TURNS = 4;
export const LIMIT = 5000;
export const MOST = 20000;
/** What is kept on disk changes in a way nothing else would tell. */
export const FORMAT = 2;
/** What of a head its lighter form on disk keeps (`toJSON`): its message, what came with it, and when it ended. */
const BARE_HEAD = ["n", "row_id", "at", "text", "kind", "more", "end", "stopped", "sent"];

interface Reply {
  row: number;
  type: string;
  at: number | null;
  answer: unknown;
  parts?: Part[];
  piece?: string;
  stop?: unknown;
  turn?: boolean;
}

/** What is kept no longer holds: the session's events are to be read again from its start (`refill`). */
export class NeedsRefill extends Error {}

/** One agent's kept events and view. */
export class AgentView {
  readonly agent: string;
  store = new Store();
  /** The conversation's events from the carry's row on (all of them, nothing carried). */
  conv: Ev[] = [];
  carry: Carry | null = null;
  /** The rows of the conversation's events read that are not the agent's own (AGENTS_OWN) nor the user's messages:
   * what a row withdrawn is told by -- one of these, or a user's message, left out; any other row, the agent's own, kept,
   * or a record. */
  others: number[] = [];
  /** The answer's pieces, their ends and the model calls after the conversation's newest event (data.py's `replies`). */
  replies: Reply[] = [];
  lastConv = 0;
  /** The cursor: every event up to `next` read; the reads up to `readsNext`; the newest row of the database seen. */
  next = 0;
  readsNext = 0;
  newest = 0;
  opened = false;
  /** The calls that run tests, by id: a result of one is read whole for what it says failed. */
  tests = new Set<string>();
  /** Why what was kept was last found not to hold (`refill`), for a reader of the backend's own state. */
  stale = "";
  #turns: Head[] | null = null;
  /** Counted as what is kept changes: written to disk as it does (views.ts). */
  changed = 0;

  constructor(agent: string) {
    this.agent = agent;
  }

  get bare(): boolean {
    return !!this.carry?.bare;
  }

  /** Read back in its lighter form: its turns before `carry.bareBefore` hold their messages alone (`toJSON`). */
  get partial(): boolean {
    return !!this.carry?.bareBefore;
  }

  // ---------------------------------------------------------------- pages read in

  /** A page's events taken in -- a body a preview cut read whole where the view needs it so (`source`); `conv` false:
   * its records and user's messages alone (the first read's of the whole session). */
  async apply(page: Page, source: Source, conv = true): Promise<void> {
    if (page.remade) {
      this.reset();
      return;
    }
    for (const e of page.events) await this.#take(e, source, conv);
    this.store.withdrawn = page.withdrawn || [];
    if (page.reads?.length) this.store.addReads(page.reads);
    this.newest = Math.max(this.newest, page.newest || 0);
    this.#turns = null;
    this.changed++;
  }

  reset(): void {
    this.store = new Store();
    this.conv = [];
    this.carry = null;
    this.others = [];
    this.replies = [];
    this.lastConv = this.next = this.readsNext = this.newest = 0;
    this.opened = false;
    this.tests.clear();
    this.#turns = null;
    this.changed++;
  }

  async #take(e: Event, source: Source, conv: boolean): Promise<void> {
    const t = e.type;
    if (t === "user_message") {
      const p = e.properties || {};
      this.store.addUser({
        row: e.row,
        at: e.at,
        said: e.parts.filter((x) => x.kind === "text" && x.role === "user").map((x) => x.text || ""),
        kind: (p.kind as string) ?? null,
        words: (p.words as string) ?? null,
      });
    }
    if (isRecord(t)) {
      if ((FACT_TYPES as readonly string[]).includes(t)) await this.#fact(e, source);
      else if (conv && REPLIES.includes(t) && e.row > this.lastConv && !this.replies.some((r) => r.row === e.row))
        this.#reply(e);
      return;
    }
    if (!conv) return;
    if (!TOLD.has(t) && e.row > this.lastConv) {
      this.lastConv = e.row;
      this.replies = this.replies.filter((r) => r.row > e.row);
    }
    const last = this.conv.length ? this.conv[this.conv.length - 1].row! : this.carry ? this.carry.row - 1 : 0;
    if (e.row <= last) return; // (read already)
    this.conv.push(await this.#lean(e, source));
  }

  async #fact(e: Event, source: Source): Promise<void> {
    let payload = (e.payload && typeof e.payload === "object" ? e.payload : {}) as Obj;
    let sizes: Record<string, number> | undefined;
    if (e.cut?.length) {
      if (e.type === "turn_stopped") {
        sizes = {};
        for (const c of e.cut) if (c.path[0] === "payload") sizes["/" + c.path.slice(1).join("/")] = c.size;
      } else {
        const whole = await source.body(e.row, ["payload"]); // (its words whole: matched with the messages')
        if (whole && typeof whole === "object") payload = whole as Obj;
      }
    }
    const read = e.properties?.read_id;
    const f: Fact = { row: e.row, type: e.type, at: e.at, payload, read: typeof read === "number" ? read : null };
    if (sizes) f.sizes = sizes;
    this.store.addFact(f);
  }

  #reply(e: Event): void {
    const p = (e.payload && typeof e.payload === "object" ? e.payload : {}) as Obj;
    const r: Reply = { row: e.row, type: e.type, at: e.at, answer: e.properties?.answer_id ?? null };
    if (e.type === "reply_part") {
      r.parts = e.parts;
      r.piece = typeof p.type === "string" ? p.type : "?";
    } else if (e.type === "reply_end") r.stop = p.stop ?? null;
    else r.turn = p.kind === "turn";
    this.replies.push(r);
  }

  /** A conversation's event as the passes read it (module doc of heads.ts's Ev): what a preview cut of it that the view
   * reads whole read whole -- a subagent's report, another session's message (their words), a test run's output (what
   * failed), a call's input or view a list of which was cut (shown clipped, as a whole) -- and the sizes of the strings
   * cut (`_call_view`'s clip). The files a harness's note gives the agent left out: a turn's files', not the view's. */
  async #lean(e: Event, source: Source): Promise<Ev> {
    const parts = e.parts.map((p) => ({ ...p }));
    const p = e.properties || {};
    const ev: Ev = {
      row: e.row,
      type: e.type,
      at: e.at,
      parts,
      stored: p.kind && p.words !== null && p.words !== undefined ? [p.kind as string, p.words as string] : null,
    };
    if (!AGENTS_OWN.has(e.type) && e.type !== "user_message") this.others.push(e.row);
    if (p.kind === Kind.SKILL && p.call_id)
      for (const x of parts) if (x.kind === "note") x.loaded_by = String(p.call_id);
    const cutAt = new Map<number, Event["cut"]>();
    for (const c of e.cut || [])
      if (c.path[0] === "parts" && typeof c.path[1] === "number") {
        if (!cutAt.has(c.path[1])) cutAt.set(c.path[1], []);
        cutAt.get(c.path[1])!.push(c);
      }
    for (let i = 0; i < parts.length; i++) {
      const x = parts[i];
      const cuts = cutAt.get(i) || [];
      if (x.kind === "call") {
        if (x.id && x.doing === "test") this.tests.add(x.id);
        for (const key of ["input", "view"] as const) {
          const mine = cuts.filter((c) => c.path[2] === key);
          if (mine.some((c) => Array.isArray(valueAt(x, c.path.slice(2))))) {
            (x as unknown as Obj)[key] = await source.body(e.row, ["parts", i, key]); // (a list cut: whole)
            continue;
          }
          for (const c of mine) (ev.cuts ||= {})[`${i}/${c.path.slice(2).join("/")}`] = c.size;
        }
      } else if (x.kind === "result") {
        if (x.id && this.tests.has(x.id)) {
          let text = x.text || "";
          if (cuts.some((c) => c.path[2] === "text") && !TESTS_FAILED.test(text))
            text = String((await source.body(e.row, ["parts", i, "text"])) ?? "");
          if (TESTS_FAILED.test(text)) (ev.failed ||= {})[i] = true;
        }
      } else if (x.kind === "note" && x.said) {
        const kind = x.said.kind;
        if ((kind === Kind.AGENT_REPORT || kind === Kind.PEER_MESSAGE) && cuts.some((c) => c.path[2] === "said"))
          x.said = (await source.body(e.row, ["parts", i, "said"])) as Part["said"];
        if (x.said?.detail && "loaded" in x.said.detail) {
          const rest = { ...x.said.detail };
          delete rest.loaded;
          x.said = { ...x.said, detail: rest };
        }
      }
    }
    return ev;
  }

  // ---------------------------------------------------------------- reads

  /** Read in to the newest: the first read (nothing kept), or on from the cursor. */
  async ready(source: Source): Promise<void> {
    if (!this.opened) await this.first(source);
    else await this.catchUp(source);
  }

  /** Pages read on from the cursor until none is left. */
  async catchUp(source: Source): Promise<void> {
    for (;;) {
      const page = await source.events({
        after: this.next,
        skip: SKIP_FOLLOW,
        limit: LIMIT,
        reads_after: this.readsNext,
      });
      if (page.remade) return this.first(source);
      await this.follow(page, source);
      if (!(page.more || page.reads_more)) return;
    }
  }

  /** A page from the cursor taken in (agents.watch_events' too), the cursor moved on. */
  async follow(page: Page, source: Source): Promise<void> {
    if (page.remade) {
      this.reset();
      return;
    }
    await this.apply(page, source);
    this.next = Math.max(this.next, page.next);
    this.readsNext = Math.max(this.readsNext, page.reads_next);
  }

  /** The first read of the agent (module doc). */
  async first(source: Source): Promise<void> {
    this.reset();
    for (let after = 0; ;) {
      const page = await source.events({ after, types: [...FACT_TYPES, "user_message"], limit: MOST, preview: 0 });
      await this.apply(page, source, false);
      if (!page.more) break;
      after = page.next;
    }
    let ask: PageAsk = { turns: WINDOW + MORE_TURNS, skip: SKIP_FIRST, limit: LIMIT, reads_after: -1 };
    let start: number | null = null;
    for (;;) {
      const page = await source.events(ask);
      await this.apply(page, source);
      if (start === null) start = page.first;
      this.next = page.next;
      this.readsNext = page.reads_next;
      if (!(page.more || page.reads_more)) break;
      ask = { after: page.next, skip: SKIP_FIRST, limit: LIMIT, reads_after: page.reads_next };
    }
    for (let from = this.lastConv; from < this.next;) {
      // the answer's pieces and the model calls after the conversation's newest event
      const page = await source.events({ after: from, before: this.next + 1, types: REPLIES, limit: LIMIT });
      await this.apply(page, source);
      if (!page.more) break;
      from = page.next;
    }
    this.opened = true;
    await this.#bare(source, start ?? 1);
    this.changed++;
  }

  /** The turns before the first read's by their messages alone (Carry.bare): from the first turn whose message the read
   * holds on, the read's events. */
  async #bare(source: Source, first: number): Promise<void> {
    const ctx = this.#context();
    const kept = this.#kept(ctx.leftOut);
    const users: Ev[] = this.store.users
      .filter((u) => kept(u.row, "user_message"))
      .map((u) => ({
        row: u.row,
        type: "user_message",
        at: u.at,
        parts: u.said.map((t) => ({ kind: "text", role: "user", text: t })),
        stored: u.kind && u.words !== null ? [u.kind, u.words] : null,
      }));
    const { starts } = turnStarts(users, [...ctx.held]);
    const want = starts[Math.max(0, starts.length - (WINDOW + MORE_TURNS))];
    if (want && want.row !== null && want.row < first) {
      // its latest messages that open a turn opened fewer (many written as a turn ran): the rows before them read too
      const gap: Ev[] = [];
      for (let after = want.row - 1; ;) {
        const page = await source.events({ after, before: first, skip: SKIP_FIRST, limit: LIMIT });
        for (const e of page.events) if (!isRecord(e.type)) gap.push(await this.#lean(e, source));
        if (!page.more) break;
        after = page.next;
      }
      this.conv = [...gap, ...this.conv];
      first = want.row;
    }
    const open = starts.find((s) => s.row !== null && s.row >= first && this.conv.some((e) => e.row === s.row));
    const row = open ? open.row! : this.next + 1;
    const { left } = pass(
      { ...ctx, stops: [], sent: [] },
      users.filter((u) => u.row! < row),
      null,
      false,
    );
    this.carry = { ...carried(null, left, row, []), bare: true };
    this.conv = this.conv.filter((e) => e.row! >= row);
  }

  /** The turns before the first read's read whole (module doc): `earlier`, then `takeEarlier`. */
  async fill(source: Source): Promise<void> {
    this.takeEarlier(await this.earlier(source));
  }

  /** The turns before the first read's read (module doc) -- their events and the read log before the first read's --
   * not taken in yet: none while the turns are not bare. What else is read meanwhile goes on (keep.ts reads them
   * apart, and takes them in in turn). */
  async earlier(source: Source): Promise<{ before: number; evs: Ev[] } | null> {
    if (!this.carry?.bare && !this.carry?.bareBefore) return null;
    const before = this.carry.row;
    const known = this.store.readIds.length ? this.store.readIds[0] : Infinity;
    for (let reads = 0; ;) {
      const page = await source.events({
        after: this.next,
        before: this.next + 1,
        types: [],
        limit: MOST,
        reads_after: reads,
      });
      const got = page.reads.filter((r) => r.id < known);
      this.store.addReads(got);
      reads = page.reads_next;
      if (!page.reads_more || got.length < page.reads.length) break;
    }
    return { before, evs: await this.#events(source, before) };
  }

  /** What `earlier` read taken in: the turns passed over from the session's start -- unless what is kept was made
   * again meanwhile (its first read again, or read again whole). */
  takeEarlier(got: { before: number; evs: Ev[] } | null): void {
    if (!got || !(this.carry?.bare || this.carry?.bareBefore) || this.carry.row !== got.before) return;
    this.conv = [...got.evs, ...this.conv.filter((e) => e.row! >= got.before)];
    this.others.sort((a, b) => a - b);
    this.carry = null;
    this.#turns = null;
    this.changed++;
  }

  /** The session's events read again from its start (module doc): what was kept no longer held. */
  async refill(source: Source): Promise<void> {
    this.others = [];
    const evs = await this.#events(source, this.next + 1);
    this.others.sort((a, b) => a - b);
    this.conv = evs;
    this.carry = null;
    this.#turns = null;
    this.changed++;
  }

  /** The conversation's events of the rows before `before`, as the passes read them. */
  async #events(source: Source, before: number): Promise<Ev[]> {
    const evs: Ev[] = [];
    for (let after = 0; ;) {
      const page = await source.events({ after, before, skip: SKIP_FIRST, limit: LIMIT });
      for (const e of page.events) if (!isRecord(e.type)) evs.push(await this.#lean(e, source));
      if (!page.more) break;
      after = page.next;
    }
    return evs;
  }

  // ---------------------------------------------------------------- the turns

  #context() {
    const stops = stopsOf(this.store);
    return {
      stops,
      held: meanwhile(this.store),
      reports: recordOf(this.store).reports(),
      leftOut: leftOutRows(this.store, stops),
    };
  }

  /** Whether an event of row `row` and type `type` is the conversation's (files.py's `_kept`): not left out, or the
   * agent's own. */
  #kept(leftOut: Set<number>) {
    return (row: number | null, type: string) => row === null || !leftOut.has(row) || AGENTS_OWN.has(type);
  }

  /** The rows before `row` of the conversation left out (files.py's `_left_out`). */
  #leftBefore(leftOut: Set<number>, row: number): number[] {
    const others = new Set(this.others);
    return [...leftOut].filter((r) => r < row && (this.store.userAt.has(r) || others.has(r))).sort((a, b) => a - b);
  }

  #sent(from: number): [number, Obj][] {
    const out: [number, Obj][] = [];
    for (const f of this.store.of("actor_message")) {
      if (f.row < from || typeof f.payload.text !== "string") continue;
      const m: Obj = {};
      for (const k of ["kind", "to", "to_name", "text", "at"]) m[k] = f.payload[k] ?? null;
      out.push([f.row, m]);
    }
    return out;
  }

  /** The answers recorded as they came that no call carried back yet (data.py's `replies`), as events. */
  #pending(): Ev[] {
    const ends = new Map<unknown, unknown>();
    let turned = 0;
    const lastPart = new Map<unknown, number>();
    for (const r of this.replies) {
      if (r.type === "reply_end") ends.set(r.answer, r.stop);
      else if (r.type === "model_call" && r.turn) turned = Math.max(turned, r.row);
      else if (r.type === "reply_part") lastPart.set(r.answer, r.row);
    }
    const out: Ev[] = [];
    for (const r of this.replies) {
      if (r.type !== "reply_part" || (!ends.has(r.answer) && turned > lastPart.get(r.answer)!)) continue;
      out.push({
        row: null,
        type: r.piece || "?",
        at: r.at,
        parts: (r.parts || []).map((p) => ({ ...p })),
        stored: null,
      });
    }
    return out;
  }

  /** Every turn of the session (heads.ts's pass, on top of what is kept), what is kept moved on where it may.
   * NeedsRefill: what is kept no longer holds. */
  turns(): Head[] {
    if (this.#turns) return this.#turns;
    const ctx = this.#context();
    const kept = this.#kept(ctx.leftOut);
    const carry = this.carry;
    try {
      if (carry && !carry.bare) {
        if (JSON.stringify(this.#leftBefore(ctx.leftOut, carry.row)) !== JSON.stringify(carry.leftOut))
          throw new Stale("an earlier event withdrawn, or no longer");
        const used = new Set(carry.used);
        if (
          heldEarlier(
            carry,
            ctx.held.filter((q) => !used.has(heldKey(q))),
          )
        )
          throw new Stale("a message of an earlier turn's held by the harness");
      }
      const evs = [...this.conv.filter((e) => kept(e.row, e.type)), ...this.#pending()];
      const pc = { ...ctx, sent: this.#sent(carry ? carry.row : 0) };
      if (carry?.bare && !evs.some((e) => e.row === carry.row)) return (this.#turns = carry.heads); // (none read)
      const got = pass(pc, evs, carry, true);
      this.#turns = got.turns;
      this.#move(pc, evs, ctx.leftOut);
      return got.turns;
    } catch (e) {
      if (!(e instanceof Stale) || carry?.bare) throw e;
      this.stale = e.message;
      throw new NeedsRefill(e.message);
    }
  }

  /** What is kept moved on over the events (files.py's `_moved`): the turns before the latest TAIL_TURNS passed over
   * once, where they may. */
  #move(pc: Parameters<typeof pass>[0], evs: Ev[], leftOut: Set<number>): void {
    if (this.carry?.bare) return;
    const used = new Set(this.carry ? this.carry.used : []);
    const { starts } = turnStarts(
      evs,
      pc.held.filter((q) => !used.has(heldKey(q))),
    );
    const first = this.carry ? this.carry.heads.length : 0;
    const j = boundary(evs, starts, first, first + starts.length);
    if (j === null) return;
    const row = evs[j].row!;
    const { left } = pass({ ...pc, sent: pc.sent.filter(([r]) => r < row) }, evs.slice(0, j), this.carry, false);
    this.carry = carried(this.carry, left, row, this.#leftBefore(leftOut, row));
    this.conv = this.conv.filter((e) => e.row! >= row);
    this.changed++;
  }

  /** Chat's view (chat.ts) of what is kept now -- of an agent of a database with no rows yet (none made before its
   * first call: chat_view's `of`), its sends alone. NeedsRefill: what is kept no longer holds (`refill`, then again). */
  view(ask: ViewAsk): Obj {
    if (!this.opened || this.newest === 0) return unstored(ask.now, ask.at);
    return view(this.store, this.turns(), { ...ask, newest: ask.newest ?? this.newest });
  }

  /** `view`, read again from the session's start where what is kept no longer holds. */
  async viewOf(source: Source, ask: ViewAsk): Promise<Obj> {
    try {
      return this.view(ask);
    } catch (e) {
      if (!(e instanceof NeedsRefill)) throw e;
      await this.refill(source);
      return this.view(ask);
    }
  }

  /** What turn `turn`'s files are read by (files.ts's FilesPlan; null: the latest), with the turns now -- no plan for
   * an agent with no turns. NeedsRefill as `turns`. */
  filesPlan(turn: number | null): { plan: FilesPlan | null; turns: Head[] } {
    const turns = this.opened && this.newest ? this.turns() : [];
    if (!turns.length) return { plan: null, turns };
    const pick = turn === null ? turns.length - 1 : Math.max(0, Math.min(Math.trunc(turn), turns.length - 1));
    const leftOut = this.#context().leftOut;
    return { plan: { pick, starts: turns.map((h) => h.row_id), leftOut, agentsOwn: AGENTS_OWN, isRecord }, turns };
  }

  /** `filesPlan`, the session read again from its start where what is kept no longer holds. */
  async filesPlanOf(source: Source, turn: number | null): Promise<{ plan: FilesPlan | null; turns: Head[] }> {
    try {
      return this.filesPlan(turn);
    } catch (e) {
      if (!(e instanceof NeedsRefill)) throw e;
      await this.refill(source);
      return this.filesPlan(turn);
    }
  }

  // ---------------------------------------------------------------- on disk

  toJSON(): Obj {
    const s = this.store;
    return {
      format: FORMAT,
      agent: this.agent,
      next: this.next,
      readsNext: this.readsNext,
      newest: this.newest,
      lastConv: this.lastConv,
      opened: this.opened,
      facts: Object.fromEntries(s.facts),
      users: s.users,
      reads: [s.readIds, s.readAts, s.readRows],
      withdrawn: s.withdrawn,
      conv: this.conv,
      carry: lighter(this.carry),
      others: this.others,
      replies: this.replies,
      tests: [...this.tests],
    };
  }

  static fromJSON(o: Obj): AgentView | null {
    if (!o || o.format !== FORMAT || typeof o.agent !== "string") return null;
    const v = new AgentView(o.agent);
    v.next = o.next as number;
    v.readsNext = o.readsNext as number;
    v.newest = o.newest as number;
    v.lastConv = o.lastConv as number;
    v.opened = !!o.opened;
    for (const [k, list] of Object.entries((o.facts as Obj) || {})) v.store.facts.set(k, list as Fact[]);
    for (const u of (o.users as UserMessage[]) || []) v.store.addUser(u);
    const [ids, ats, rows] = (o.reads as [number[], (number | null)[], (number | null)[]]) || [[], [], []];
    v.store.readIds = ids;
    v.store.readAts = ats;
    v.store.readRows = rows;
    v.store.withdrawn = (o.withdrawn as Page["withdrawn"]) || [];
    v.conv = (o.conv as Ev[]) || [];
    v.carry = (o.carry as Carry) || null;
    v.others = (o.others as number[]) || [];
    v.replies = (o.replies as Reply[]) || [];
    for (const id of (o.tests as string[]) || []) v.tests.add(id);
    return v;
  }
}

/** What is kept is lighter on disk (`toJSON`): of the earlier turns carried, all but the latest WINDOW hold their
 * messages alone (BARE_HEAD), as a first read's bare carry does -- most of a long session's kept bytes are its earlier
 * turns' replies -- and are read again from the events once the view is made (keep.ts's `fill`). */
function lighter(carry: Carry | null): Carry | null {
  if (!carry || carry.bare) return carry;
  const k = Math.max(carry.bareBefore ?? 0, carry.heads.length - WINDOW);
  if (k <= 0) return carry;
  const heads = carry.heads.map((h, n) => {
    if (n >= k) return h;
    const out: Record<string, unknown> = { replies: [], now: null, last: null, calls: 0 };
    for (const key of BARE_HEAD) if (key in h) out[key] = (h as Record<string, unknown>)[key];
    if (!("more" in out)) out.more = [];
    return out as Head;
  });
  return { ...carry, heads, bareBefore: k };
}

function valueAt(x: unknown, path: (string | number)[]): unknown {
  let v = x;
  for (const k of path) {
    if (v === null || typeof v !== "object") return undefined;
    v = (v as Record<string | number, unknown>)[k];
  }
  return v;
}

export { strip };
