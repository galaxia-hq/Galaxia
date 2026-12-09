// One agent's view, kept (DESIGN.md "Step 11b: the plan", phase 2): what Chat's backend keeps of the agent's events,
// read in from the system tier's pages from a cursor, and the view made of them (chat.ts) -- in memory and on disk, in
// Chat's data folder (views.ts), so that a restart reads on from its cursor.
//
// The first read of an agent (nothing kept, `first`): its latest turns' events (`turns` = WINDOW + MORE_TURNS), but the
// file touches, model calls and task activity (most of a long session's rows, and none of the view's); the answer's
// pieces and the model calls after its newest event of the conversation -- its view drawn of those alone (`window`);
// then its records and its user's messages of the whole session, by type (cheap at any length, yet the longest of
// these reads: which messages open a turn is decided over them all), read apart and taken in (`fromStart`,
// `takeFromStart`). Its turns before the window's are known by their messages alone (a `bare` carry) until the rest
// of its events are read (`fill`):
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
import { unstored, view, type ViewAsk } from "./chat.ts";
import { FACT_TYPES, Store, type Fact, type UserMessage } from "./store.ts";
import { NEWEST } from "./newest.ts";
import { strip } from "./text.ts";
import { relabelFired } from "./senders.ts";
import { doings } from "./work.ts";
import { lean } from "./lean.ts";
import { answeredIn, bareTo, carriesNothing, usersOf } from "./bare.ts";
import { contextOf, keptBy, pendingOf, sentOf } from "./pass-input.ts";
import type { FilesPlan } from "./turn-files.ts";
import type { Event, Obj, Page, PageAsk, Source } from "./types.ts";
import { lighter } from "./disk.ts";
import { fromOutline } from "./outline.ts";
import { isRecord, REPLIES, SKIP_FIRST, SKIP_FOLLOW, TOLD, type Reply } from "./kinds.ts";

export { isRecord, RECORDS, SKIP_FIRST, SKIP_FOLLOW, TOLD } from "./kinds.ts";

/** How many turns more than the view's window a first read reads (a held message or a note ahead of a message can
 * make the first of them part of the one before). */
export const MORE_TURNS = 4;
/** How many of its latest turns the agent answered -- said, thought or called in -- a first read holds whole: those
 * Chat draws whole at first (its Turns.tsx's `foldsAt`: every turn before the second-to-last answered one folded); the
 * turns before them held by their messages alone, with what each did counted (`counts`), each read once asked for
 * (`extend`) -- step 36's step 2. */
export const WHOLE = 2;
export const LIMIT = 5000;
/** The records a page sends whole (AgentAPI's events `uncut`): those the view keeps, read whole -- none fetched one by one
 * after (`#fact`: bfa7e4ca's first read fetched 262 so, step 36's 2c) -- but turn_stopped, whose error it clips itself. */
export const UNCUT = FACT_TYPES.filter((t) => t !== "turn_stopped");
export const MOST = 20000;
/** How many of the latest turn's newest conversation events a first read holds whole (`drawn`: the agent layer's
 * drawn.py TAIL) -- with what else of it Chat draws, the rest outlined. */
export const TAIL = 60;
/** What is kept on disk changes in a way nothing else would tell (3: a message's sender, step 22.4b -- what was kept
 * before is read again, so that every message another agent sent says who it is from; 4: a message written while a turn
 * ran a turn of its own, step 30 -- the turns kept before had it stacked on the turn's message; 5: an app's
 * note given as the agent worked a reply where it came, step 30's part 2; 6: another agent's message or a notice written
 * while a turn ran a row of that turn, not a turn of its own; 7: an agent's message with the type it gave it,
 * persistent_message or progress_update, its marker taken off; 8: one not the user's that started the agent working
 * again a row of the latest turn too, the session's first message alone starting a turn whoever wrote it; 9: a message
 * the agent sent another actor a row of its turn where it sent it, not a list of the turn's; 10: a galaxia_exec
 * program's calls each counted, a page's preview never cutting their list -- its messages placed among them where they
 * came, not too early with the rest after its reply; 11: a first read's turns before its latest answered two held by their
 * messages alone, with what each did counted, read once asked for -- step 36's step 2; 12: a first read of what Chat
 * draws, the latest turn's far events outlined and those before it held by their messages, the user's messages but
 * the turns' starts and those of the latest turn kept as the agent layer gives them -- step 36's (B): one kept before
 * set aside, disk.ts's `setAside`). */
export const FORMAT = 12;

/** What is kept no longer holds: the session's events are to be read again from its start (`refill`). */
export class NeedsRefill extends Error {}

/** A first read whose latest window alone is read (`window`): where the window began (`start`), and its events as
 * read (`conv`) -- the turns before it to be known once its records and messages from the session's start are. */
export interface Counting {
  start: number;
  conv: Ev[];
}

/** What `fromStart` read, for the first read counting `of`: its records and messages, the newest row then. */
export interface FromStart {
  of: Counting;
  store: Store;
  newest: number;
}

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
  /** A first read's latest window read, its records and messages from the session's start not taken in yet
   * (`window`): its view drawn as of the window alone, and neither written to disk nor read further back till then. */
  counting: Counting | null = null;
  #turns: Head[] | null = null;
  /** What each turn held by its message alone did (the agent layer's turn_counts), by its message's row: drawn with it
   * (`turns`) -- how many commands its calls made, whether the agent said or thought anything in it. */
  counts = new Map<number, { calls: number; replied: boolean }>();
  /** Counted as what is kept changes: written to disk as it does (views.ts). */
  changed = 0;
  /** Its records read with the words of those whose message is stored digests (`drawn`: drawn.py's `stored_words`) --
   * its messages to other actors before its latest turn among them, read whole again as the turns there are
   * (`#sendsWhole`). */
  digested = false;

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
    this.digested = false;
    this.counting = null;
    this.tests.clear();
    this.#turns = null;
    this.changed++;
  }

  async #take(e: Event, source: Source, conv: boolean): Promise<void> {
    const t = e.type;
    if (t === "user_message") {
      const p = e.properties || {};
      const sender = e.parts.find((x) => x.sender)?.sender;
      this.store.addUser({
        row: e.row,
        at: e.at,
        said: e.parts.filter((x) => x.kind === "text" && x.role === "user").map((x) => x.text || ""),
        kind: (p.kind as string) ?? null,
        words: (p.words as string) ?? null,
        ...(sender ? { sender } : {}),
      });
    }
    if (isRecord(t)) {
      if ((FACT_TYPES as readonly string[]).includes(t)) {
        const f = await this.#fact(e, source);
        if (t === "delivered") relabelFired(f.payload, this.store.users, this.conv);
      } else if (conv && REPLIES.includes(t) && e.row > this.lastConv && !this.replies.some((r) => r.row === e.row))
        await this.#reply(e, source);
      return;
    }
    if (!conv) return;
    if (!TOLD.has(t) && e.row > this.lastConv) {
      this.lastConv = e.row;
      this.replies = this.replies.filter((r) => r.row > e.row);
    }
    const last = this.conv.length ? this.conv[this.conv.length - 1].row! : this.carry ? this.carry.row - 1 : 0;
    if (e.row <= last) return; // (read already)
    const ev = await this.#lean(e, source);
    if ((e as { outline?: boolean }).outline) ev.outline = true; // (its texts digests: drawn once read whole)
    this.conv.push(ev);
  }

  async #fact(e: Event, source: Source): Promise<Fact> {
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
    return f;
  }

  async #reply(e: Event, source: Source): Promise<void> {
    const p = (e.payload && typeof e.payload === "object" ? e.payload : {}) as Obj;
    const r: Reply = { row: e.row, type: e.type, at: e.at, answer: e.properties?.answer_id ?? null };
    if (e.type === "reply_part") {
      await doings(e, e.parts, source);
      r.parts = e.parts;
      r.piece = typeof p.type === "string" ? p.type : "?";
    } else if (e.type === "reply_end") r.stop = p.stop ?? null;
    else r.turn = p.kind === "turn";
    this.replies.push(r);
  }

  /** A conversation's event as the passes read it (lean.ts): this view's rows of others' events and test calls kept. */
  #lean(e: Event, source: Source): Promise<Ev> {
    return lean(e, source, this);
  }

  // ---------------------------------------------------------------- reads

  /** Read in to the newest: the first read whole (nothing kept), or on from the cursor. (keep.ts reads a first read's
   * latest window alone first: `window`, then `fromStart`.) */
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
        uncut: UNCUT,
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

  /** The first read of the agent (module doc), whole: its latest window, then its records and its user's messages from
   * the session's start taken in. */
  async first(source: Source): Promise<void> {
    await this.window(source);
    await this.takeFromStart(await this.fromStart(source));
  }

  /** A first read of what Chat draws (step 36's (B), "Chat reads what it shows"): the latest turn as the agent layer
   * reads it for Chat to draw (its `tail`: its start, its TAIL newest events and what else of it Chat draws, whole; the
   * rest outlined) and each turn's start (`openings`) -- the turns before the latest held by their messages alone (a
   * bare carry), what each did counted once asked (`countsWanted`) -- with the answer's pieces after its newest event,
   * and its records (`readRecords`). No turn read whole but what Chat draws: the latest's outlined events read whole once
   * one is to be drawn (`readWhole`), an earlier turn once asked for (`extend`, `fill`). */
  async drawn(source: Source, tail = TAIL): Promise<void> {
    const records = AgentView.readRecords(this.agent, source); // (alongside the turn: it depends on nothing it reads)
    void records.catch(() => {});
    this.reset();
    const page = await source.events({ tail, openings: true, uncut: UNCUT, reads_after: -1 });
    const first = page.first;
    for (const o of page.openings || [])
      if (o.row < first)
        this.store.addUser({
          row: o.row,
          at: o.at ?? null,
          said: [o.text],
          kind: o.kind || "user",
          words: o.text,
          ...(o.sender ? { sender: o.sender as UserMessage["sender"] } : {}),
        });
    // the messages before it that open none: the user's own and those withdrawn whole, the rest a digest (what is read
    // of them: their words, beside a take-back's -- esc.ts's sentAgain, withdrawnReads; the view's hang-ups)
    type Other = [number, number | null, string, string, Obj | null, number];
    for (const [row, at, kind, words, sender, said] of (page.others as Other[] | null) || [])
      this.store.addUser({
        row,
        at,
        said: said ? [words] : [], // (a note of its harness's own: none of the user's words, no turn)
        kind,
        words,
        ...(sender ? { sender: sender as unknown as UserMessage["sender"] } : {}),
      });
    for (const e of fromOutline(page as unknown as Obj)) await this.#take(e, source, true);
    this.store.withdrawn = page.withdrawn || [];
    if (page.reads?.length) this.store.addReads(page.reads);
    this.next = page.next;
    this.readsNext = page.reads_next;
    this.newest = Math.max(this.newest, page.newest || 0);
    for (let from = this.lastConv; from < this.next;) {
      // the answer's pieces and the model calls after the conversation's newest event
      const got = await source.events({ after: from, before: this.next + 1, types: REPLIES, limit: LIMIT });
      await this.apply(got, source);
      if (!got.more) break;
      from = got.next;
    }
    const s = await records;
    for (const list of s.facts.values()) for (const f of list) this.store.addFact(f);
    this.store.capped = s.capped;
    this.newest = Math.max(this.newest, s.newest);
    this.digested = true;
    this.opened = true;
    // the turns before it held by their messages alone (another's message a row of the turn it came in, its words a
    // digest: folded, as the view's outlined replies are -- chat.ts)
    const users = usersOf(this.store);
    if (users.some((u) => u.row! < first))
      ({ carry: this.carry, conv: this.conv } = bareTo(this.store, this.conv, first, false, users));
    this.#turns = null;
    this.changed++;
  }

  /** The session's records from its start (`readFromStart`'s, but its user's messages: a first read of what Chat draws
   * knows each turn's start from the agent layer -- `drawn`), read into a store of their own; the newest row read. */
  static async readRecords(agent: string, source: Source): Promise<Store & { newest: number }> {
    const read = new AgentView(agent);
    read.store.capped = NEWEST;
    for (let after = 0; ;) {
      const page = await source.events({
        after,
        types: [...FACT_TYPES],
        limit: MOST,
        preview: 0,
        newest: NEWEST,
        digests: true,
      });
      await read.apply(page, source, false);
      if (!page.more) break;
      after = page.next;
    }
    return Object.assign(read.store, { newest: read.newest });
  }

  /** Whether a turn holds events read as outlines (`drawn`): none of them drawn until it is read whole (`readWhole`). */
  get outlined(): boolean {
    return this.conv.some((e) => e.outline);
  }

  /** The number of the turn holding the events read as outlines (`drawn`): the turn a fold of which opened has it read
   * whole (keep.ts's `view`). Null: none outlined (or what is kept no longer holds: made again at the next view). */
  outlinedTurn(): number | null {
    const row = this.conv.find((e) => e.outline)?.row;
    if (row === undefined || row === null) return null;
    try {
      const turns = this.turns();
      for (let k = turns.length - 1; k >= 0; k--) if ((turns[k].row_id ?? Infinity) <= row) return k;
      return turns.length ? 0 : null;
    } catch {
      return null;
    }
  }

  /** The events read as outlines read whole (`drawn`): every conversation event from the first outlined one's turn's
   * start (the carry's row; none, the first read) up to the cursor -- not taken in yet (keep.ts reads them apart, and
   * takes them in in turn). Null: none outlined. */
  async readWhole(source: Source): Promise<{ from: number; upto: number; evs: Ev[] } | null> {
    if (!this.outlined) return null;
    const from = this.carry ? this.carry.row : this.conv[0].row!;
    const upto = this.next;
    const evs: Ev[] = [];
    for (let after = from - 1; ;) {
      const page = await source.events({ after, before: upto + 1, skip: SKIP_FIRST, limit: LIMIT });
      for (const e of page.events) if (!isRecord(e.type)) evs.push(await this.#lean(e, source));
      if (!page.more) break;
      after = page.next;
    }
    return { from, upto, evs };
  }

  /** What `readWhole` read taken in -- unless what is kept moved on meanwhile (read again, or carried past it). */
  takeWhole(got: { from: number; upto: number; evs: Ev[] } | null): void {
    if (!got || !this.outlined || (this.carry ? this.carry.row : this.conv[0].row!) !== got.from) return;
    this.conv = [
      ...this.conv.filter((e) => e.row! < got.from),
      ...got.evs,
      ...this.conv.filter((e) => e.row! > got.upto),
    ];
    this.others = [...new Set(this.others)].sort((a, b) => a - b);
    this.#turns = null;
    this.changed++;
  }

  /** A first read's latest window (module doc): its latest turns' events and the answer's pieces after them, its view
   * made of them alone -- where the window begins after the session's first row, the turns before it not known yet
   * (`counting`: none drawn), until its records and its user's messages from the session's start are read
   * (`fromStart`) and taken in (`takeFromStart`). So a long session's latest turns are shown before its whole length
   * is read (a view kept of an older FORMAT read again); a window from the first row has read them all already. */
  async window(source: Source): Promise<void> {
    // its turns counted as the view counts them (the agent layer's `user_turns`: step 36's 2c), at most as many as its
    // -- one read; where a source counts otherwise, or the latest are not answered yet, read again from further back,
    // till it holds the latest whole or begins at the session's first row (the turns before its latest are read once its
    // messages from the session's start are: #bare's gap)
    // (step 36's step 2) its latest turns read till they hold the WHOLE latest the agent answered -- what Chat draws
    // whole at first -- beside the window's first turn, which a held message or a note ahead could make part of the one
    // before; or begin at the session's first row
    let start: number | null;
    for (let turns = WHOLE + 2; ; turns *= 2) {
      start = await this.#latest(source, turns);
      if ((start ?? 1) <= 1 || answeredIn(this.conv) >= WHOLE) break;
    }
    for (let from = this.lastConv; from < this.next;) {
      // the answer's pieces and the model calls after the conversation's newest event
      const page = await source.events({ after: from, before: this.next + 1, types: REPLIES, limit: LIMIT });
      await this.apply(page, source);
      if (!page.more) break;
      from = page.next;
    }
    this.opened = true;
    if ((start ?? 1) > 1) this.counting = { start: start!, conv: this.conv }; // (from the first row: every one read)
    this.#bare(start ?? 1, (start ?? 1) > 1);
    this.changed++;
  }

  /** The window's events read afresh (`window`): from the `turns`-th newest message of the user's own (the agent
   * layer's `user_turns`: the turns as the view counts them, step 36's 2c -- the log counts every message another agent
   * sent as opening one, bfa7e4ca's latest turn 376 of them); where it began. */
  async #latest(source: Source, turns: number): Promise<number | null> {
    this.reset();
    let ask: PageAsk = { turns, user_turns: true, skip: SKIP_FIRST, limit: LIMIT, reads_after: -1, uncut: UNCUT };
    let start: number | null = null;
    for (;;) {
      const page = await source.events(ask);
      await this.apply(page, source);
      if (start === null) start = page.first;
      this.next = page.next;
      this.readsNext = page.reads_next;
      if (!(page.more || page.reads_more)) break;
      ask = { after: page.next, skip: SKIP_FIRST, limit: LIMIT, reads_after: page.reads_next, uncut: UNCUT };
    }
    return start;
  }

  /** A first read's records and its user's messages from the session's start (module doc: cheap at any length, yet the
   * longest of its reads), read -- not taken in yet: what else is read meanwhile goes on (keep.ts reads them apart,
   * and takes them in in turn). Null: none to read (no first read counting). */
  async fromStart(source: Source, early?: Promise<Omit<FromStart, "of"> | null>): Promise<FromStart | null> {
    const of = this.counting;
    if (!of) return null;
    const got = (early && (await early)) || (await AgentView.readFromStart(this.agent, source));
    return { of, ...got };
  }

  /** The session's records and its user's messages from its start, read into a store of their own (`fromStart`'s) --
   * readable before a first read's window is (keep.ts reads them alongside it: step 36), as they depend on nothing it
   * reads; taken in with what the window and the pages followed since read (`takeFromStart`). Of the records its
   * readers take the newest of alone, those (newest.ts's NEWEST; the store's `capped`: step 36's 2b). */
  static async readFromStart(agent: string, source: Source): Promise<Omit<FromStart, "of">> {
    const read = new AgentView(agent); // (its own store: the view's goes on taking pages meanwhile)
    read.store.capped = NEWEST;
    for (let after = 0; ;) {
      const ask = { after, types: [...FACT_TYPES, "user_message"], limit: MOST, preview: 0, newest: NEWEST };
      const page = await source.events(ask);
      await read.apply(page, source, false);
      if (!page.more) break;
      after = page.next;
    }
    return { store: read.store, newest: read.newest };
  }

  /** What `fromStart` read taken in: its records and messages, with those read since (the window's, and the pages
   * followed meanwhile); the turns before the window's then known by their messages (`#bare`, as a first read whole
   * makes them) -- unless what is kept was made again meanwhile. */
  async takeFromStart(got: FromStart | null): Promise<void> {
    const c = this.counting;
    if (!got || !c || got.of !== c) return;
    const s = got.store;
    this.newest = Math.max(this.newest, got.newest);
    for (const list of this.store.facts.values()) for (const f of list) s.addFact(f);
    for (const u of this.store.users) s.addUser(u);
    s.withdrawn = this.store.withdrawn;
    [s.readIds, s.readAts, s.readRows] = [this.store.readIds, this.store.readAts, this.store.readRows];
    this.store = s;
    const row = this.carry ? this.carry.row : Infinity; // (the window's events before its first turn, put back)
    this.conv = [...c.conv.filter((e) => e.row! < row), ...this.conv.filter((e) => e.row! >= row)];
    this.carry = null;
    this.counting = null;
    this.#bare(c.start);
    this.#turns = null;
    this.changed++;
  }

  /** The turns before the first read's by their messages alone (Carry.bare): from the first turn whose message the read
   * holds on, the read's events. `opened`: the messages known begin after the session's first (a window's alone): a
   * turn before them, so that one not the user's among them opens none (heads.ts's givenAsRow). */
  #bare(first: number, opened = false): void {
    const users = usersOf(this.store);
    const { starts } = turnStarts(users, [...contextOf(this.store).held], opened);
    const open = starts.find((s) => s.row !== null && s.row >= first && this.conv.some((e) => e.row === s.row));
    if (!open && !users.length) return void (this.carry = null); // (none read yet: bare.ts's carriesNothing)
    ({ carry: this.carry, conv: this.conv } = bareTo(
      this.store,
      this.conv,
      open ? open.row! : this.next + 1,
      opened,
      users,
    ));
  }

  /** The turns from row `row` on (a turn held by its message alone, asked for) read whole -- its events up to the first
   * turn read whole, as a pass reads forward: not taken in yet (keep.ts reads them apart, and takes them in in turn).
   * Null: none to read (none held so, or held from a row before it). */
  async extend(source: Source, row: number): Promise<{ row: number; before: number; evs: Ev[]; sends: Fact[] } | null> {
    if (this.counting || !this.carry?.bare || row >= this.carry.row) return null;
    const before = this.carry.row;
    const evs: Ev[] = [];
    for (let after = row - 1; ;) {
      const page = await source.events({ after, before, skip: SKIP_FIRST, limit: LIMIT });
      for (const e of page.events) if (!isRecord(e.type)) evs.push(await this.#lean(e, source));
      if (!page.more) break;
      after = page.next;
    }
    return { row, before, evs, sends: await this.#sendsWhole(source, row, before) };
  }

  /** Its messages to other actors from row `from` to before `before` read whole, where its records were read with
   * their words digests (`digested`): the turns read whole there draw them (pass-input.ts's `sentOf`). */
  async #sendsWhole(source: Source, from: number, before: number): Promise<Fact[]> {
    if (!this.digested) return [];
    const out: Fact[] = [];
    for (let after = from - 1; ;) {
      const page = await source.events({ after, before, types: ["actor_message"], limit: MOST, uncut: UNCUT });
      for (const e of page.events) {
        const read = e.properties?.read_id;
        const payload = (e.payload && typeof e.payload === "object" ? e.payload : {}) as Obj;
        out.push({ row: e.row, type: e.type, at: e.at, payload, read: typeof read === "number" ? read : null });
      }
      if (!page.more) break;
      after = page.next;
    }
    return out;
  }

  /** What `extend` read taken in: the turns from its row on whole, those before by their messages alone -- unless what
   * is kept moved on meanwhile (read again, or from another row). */
  takeExtended(got: { row: number; before: number; evs: Ev[]; sends?: Fact[] } | null): void {
    if (!got || !this.carry?.bare || this.carry.row !== got.before) return;
    for (const f of got.sends || []) this.store.replaceFact(f);
    this.conv = [...got.evs, ...this.conv.filter((e) => e.row! >= got.before)];
    this.others.sort((a, b) => a - b);
    ({ carry: this.carry, conv: this.conv } = bareTo(this.store, this.conv, got.row));
    this.#turns = null;
    this.changed++;
  }

  /** The rows of the turns held by their messages alone among the latest `window` with nothing counted yet: what
   * the agent layer's turn_counts is asked for (keep.ts), with the row the turns read whole begin at. */
  countsWanted(window: number): { starts: number[]; end: number } | null {
    const c = this.carry;
    if (!c?.bare || this.counting) return null;
    const total = this.turns().length;
    const from = Math.max(0, total - window);
    const rows = c.heads
      .slice(from)
      .map((h) => h.row_id)
      .filter((r): r is number => r !== null);
    if (!rows.length || rows.every((r) => this.counts.has(r))) return null;
    return { starts: rows, end: c.row };
  }

  /** What the agent layer counted of turns held by their messages alone, taken in. */
  takeCounts(got: { row: number; calls: number; replied: boolean }[]): void {
    for (const x of got) this.counts.set(x.row, { calls: x.calls, replied: x.replied });
    this.#turns = null;
    this.changed++;
  }

  /** The turns before the first read's read whole (module doc): `earlier`, then `takeEarlier`. */
  async fill(source: Source): Promise<void> {
    this.takeEarlier(await this.earlier(source));
  }

  /** The turns before the first read's read (module doc) -- their events and the read log before the first read's --
   * not taken in yet: none while the turns are not bare. What else is read meanwhile goes on (keep.ts reads them
   * apart, and takes them in in turn). */
  async earlier(source: Source): Promise<{ before: number; evs: Ev[]; sends: Fact[] } | null> {
    if (this.counting || (!this.carry?.bare && !this.carry?.bareBefore)) return null; // (its window's turns alone)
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
    return { before, evs: await this.#events(source, before), sends: await this.#sendsWhole(source, 1, before) };
  }

  /** What `earlier` read taken in: the turns passed over from the session's start -- unless what is kept was made
   * again meanwhile (its first read again, or read again whole). */
  takeEarlier(got: { before: number; evs: Ev[]; sends?: Fact[] } | null): void {
    if (!got || !(this.carry?.bare || this.carry?.bareBefore) || this.carry.row !== got.before) return;
    for (const f of got.sends || []) this.store.replaceFact(f);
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
    for (const f of await this.#sendsWhole(source, 1, this.next + 1)) this.store.replaceFact(f);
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

  /** The rows before `row` of the conversation left out (files.py's `_left_out`). */
  #leftBefore(leftOut: Set<number>, row: number): number[] {
    const others = new Set(this.others);
    return [...leftOut].filter((r) => r < row && (this.store.userAt.has(r) || others.has(r))).sort((a, b) => a - b);
  }

  /** Every turn of the session (heads.ts's pass, on top of what is kept), what is kept moved on where it may.
   * NeedsRefill: what is kept no longer holds. */
  turns(): Head[] {
    if (this.#turns) return this.#turns;
    const ctx = contextOf(this.store);
    const kept = keptBy(ctx.leftOut);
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
      const evs = [...this.conv.filter((e) => kept(e.row, e.type)), ...pendingOf(this.replies)];
      const pc = { ...ctx, sent: sentOf(this.store, carry ? carry.row : 0) };
      if (carry?.bare && !evs.some((e) => e.row === carry.row))
        return (this.#turns = this.#counted(carry.heads, carry)); // (none read)
      const got = pass(pc, evs, carry, true);
      this.#turns = this.#counted(got.turns, carry);
      this.#move(pc, evs, ctx.leftOut);
      return got.turns;
    } catch (e) {
      if (!(e instanceof Stale) || carry?.bare) throw e;
      this.stale = e.message;
      throw new NeedsRefill(e.message);
    }
  }

  /** The turns, each held by its message alone (a bare carry's) said so (`bare`), with what it did where counted. */
  #counted(turns: Head[], carry: Carry | null): Head[] {
    if (!carry?.bare) return turns;
    for (let k = 0; k < carry.heads.length && k < turns.length; k++) {
      const h = turns[k];
      h.bare = true;
      const c = h.row_id === null ? undefined : this.counts.get(h.row_id);
      if (c) {
        h.calls = c.calls;
        h.replied = c.replied;
      }
    }
    return turns;
  }

  /** What is kept moved on over the events (files.py's `_moved`): the turns before the latest TAIL_TURNS passed over
   * once, where they may. */
  #move(pc: Parameters<typeof pass>[0], evs: Ev[], leftOut: Set<number>): void {
    if (this.carry?.bare) return;
    const used = new Set(this.carry ? this.carry.used : []);
    const first = this.carry ? this.carry.heads.length : 0;
    const { starts } = turnStarts(
      evs,
      pc.held.filter((q) => !used.has(heldKey(q))),
      first > 0, // (a message not the user's after a kept turn: a row of the latest, givenAsRow)
    );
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
    return view(this.store, this.turns(), { ...ask, newest: ask.newest ?? this.newest, conv: this.lastConv });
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

  /** What turn `turn`'s files are read by (turn-files.ts's FilesPlan; null: the latest), with the turns now -- no plan for
   * an agent with no turns. NeedsRefill as `turns`. */
  filesPlan(turn: number | null): { plan: FilesPlan | null; turns: Head[] } {
    const turns = this.opened && this.newest ? this.turns() : [];
    if (!turns.length) return { plan: null, turns };
    const pick = turn === null ? turns.length - 1 : Math.max(0, Math.min(Math.trunc(turn), turns.length - 1));
    const leftOut = contextOf(this.store).leftOut;
    return { plan: { pick, starts: turns.map((h) => h.row_id), leftOut }, turns };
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
      capped: s.capped,
      conv: this.conv,
      carry: lighter(this.carry),
      others: this.others,
      replies: this.replies,
      tests: [...this.tests],
      counts: [...this.counts],
      digested: this.digested,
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
    v.store.capped = (o.capped as Record<string, number> | null) ?? null;
    v.conv = (o.conv as Ev[]) || [];
    v.carry = (o.carry as Carry) || null;
    if (carriesNothing(v.carry, v.conv, v.store.users)) v.carry = null;
    v.others = (o.others as number[]) || [];
    v.replies = (o.replies as Reply[]) || [];
    for (const id of (o.tests as string[]) || []) v.tests.add(id);
    for (const [row, c] of (o.counts as [number, { calls: number; replied: boolean }][]) || []) v.counts.set(row, c);
    v.digested = !!o.digested;
    return v;
  }
}

export { strip };
