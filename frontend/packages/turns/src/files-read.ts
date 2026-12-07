// A turn's events read for its files (view/files.ts makes them): the notes stored ahead of its message, its own
// events, the touches of its calls wherever stored, the results that came after its end, the answer's pieces not
// stored yet -- each from the session's directory (agents.events' `cwd`); and what an agent did to a file since a
// time, of its turns' files (files.py's `changes`). The latest turn's own events kept, by whose view asks (`owner`),
// so that its files asked again -- as the turn goes on, every few seconds -- read only the rows after them, not the
// whole turn again (`ownEvents`).
import fs from "node:fs";
import path from "node:path";
import { touchOf, type CallFiles, type Touch } from "./file-readings.ts";
import { filesOf } from "./files.ts";
import type { Ev } from "./heads.ts";
import type { Obj, Part } from "./types.ts";

/** What a turn's files are read by, taken from what the backend keeps of the agent (agent.ts's `filesPlan`): the turn
 * picked, where it and the turns after it begin, the rows left out (withdrawn), and the conversation's newest row. */
export interface FilesPlan {
  pick: number;
  starts: (number | null)[];
  leftOut: Set<number>;
  agentsOwn: Set<string>;
  isRecord: (type: string) => boolean;
}

/** How many turns before a turn are read for what was seen of a file one of its changes ag's hook did not check is
 * placed in (files.py read the session from its start for it). */
export const KNOWN_TURNS = 8;
/** How many turns after a turn its calls' results are looked for, where they came after its end. */
export const LATE_TURNS = 2;
/** The rows (of every channel) before a turn's message first looked through for the notes stored ahead of it. */
export const AHEAD_ROWS = 256;
const READ_LIMIT = 5000;
const SKIP = ["task_activity", "model_call"];
const REPLIES = ["reply_part", "reply_end", "model_call"];
const TOLD = new Set(["environment_update", "context_stream"]); // (agent.ts's: what the agent is told)

interface PageEvent {
  row: number;
  type: string;
  at: number | null;
  parts: Part[];
  properties: Obj;
  payload: unknown;
  reading?: unknown;
}
export type Read = (ask: Obj) => Promise<{ events: PageEvent[]; more: boolean; next: number }>;

/** The latest turn's own events read so far, kept for the next read of its files: the turn's start, the directory they
 * were read from, the events, oldest first -- of KEPT_TURNS owners at most (keep.ts's: an agent's view), the one used
 * last kept longest. */
interface TurnRead {
  start: number;
  cwd: string;
  events: PageEvent[];
}
const KEPT_TURNS = 8;
const turnReads = new Map<object, TurnRead>();

async function all(read: Read, ask: Obj): Promise<PageEvent[]> {
  const out: PageEvent[] = [];
  for (let after = (ask.after as number) || 0; ;) {
    const page = await read({ ...ask, after, limit: READ_LIMIT, preview: 0 });
    out.push(...page.events);
    if (!page.more) return out;
    after = page.next;
  }
}

/** A conversation's event as the files pass reads it: its parts whole, a skill's instructions with the call that
 * loaded them (its `call_id` property). */
function evOf(e: PageEvent): Ev {
  const parts = e.parts.map((p) => ({ ...p }));
  const p = e.properties || {};
  if (p.kind === "skill" && p.call_id) for (const x of parts) if (x.kind === "note") x.loaded_by = String(p.call_id);
  return { row: e.row, type: e.type, at: e.at, parts, stored: null };
}

/** The pending answer's pieces (agent.ts's `#pending`, data.py's `replies`): recorded as they came, after the
 * conversation's newest event, that no call carried back yet. */
function pendingOf(replies: PageEvent[]): Ev[] {
  const ends = new Set<unknown>();
  const lastPart = new Map<unknown, number>();
  let turned = 0;
  for (const r of replies) {
    const answer = r.properties?.answer_id ?? null;
    const p = (r.payload && typeof r.payload === "object" ? r.payload : {}) as Obj;
    if (r.type === "reply_end") ends.add(answer);
    else if (r.type === "model_call" && p.kind === "turn") turned = Math.max(turned, r.row);
    else if (r.type === "reply_part") lastPart.set(answer, r.row);
  }
  const out: Ev[] = [];
  for (const r of replies) {
    const answer = r.properties?.answer_id ?? null;
    if (r.type !== "reply_part" || (!ends.has(answer) && turned > lastPart.get(answer)!)) continue;
    const p = (r.payload && typeof r.payload === "object" ? r.payload : {}) as Obj;
    out.push({ row: null, type: typeof p.type === "string" ? p.type : "?", at: r.at, parts: r.parts, stored: null });
  }
  return out;
}

/** The turn's own events, from `start` (to the next turn's message `nextRow`, if there is one), read from `cwd`. The
 * latest turn's: those kept for `owner` and the rows after them -- read from the newest kept, which must be there still
 * as it was (else the database was made again: the turn read whole) -- then kept for it again. Rows are only ever added
 * to a session, and a result's reading finds its call in whichever page it is (events.py's `_Calls`), so this is what
 * a whole read gives. What is kept is the events as they were read, and the pass is given a copy of its own: the files
 * made of them change what they are made of (a search's hits joined into the rows of the block before), and a pass on
 * the same events changed would make other files. An earlier turn's read whole, as it is read once: its turn over,
 * what was kept of it let go of. */
async function ownEvents(
  read: Read,
  start: number,
  nextRow: number | null,
  cwd: string,
  owner?: object,
): Promise<PageEvent[]> {
  const ask = { ...(nextRow !== null ? { before: nextRow + 1 } : {}), skip: SKIP, cwd };
  const had = owner ? turnReads.get(owner) : undefined;
  if (nextRow !== null) {
    if (owner && had?.start === start) turnReads.delete(owner);
    return all(read, { ...ask, after: start - 1 });
  }
  let events: PageEvent[] | null = null, // the pass's own
    kept: PageEvent[] = []; // as they were read
  const last = had && had.start === start && had.cwd === cwd ? had.events[had.events.length - 1] : undefined;
  if (last) {
    const more = await all(read, { ...ask, after: last.row - 1 });
    if (more.length && more[0].row === last.row && more[0].type === last.type && more[0].at === last.at) {
      const fresh = more.slice(1);
      kept = [...had!.events, ...structuredClone(fresh)];
      events = [...structuredClone(had!.events), ...fresh];
    }
  }
  if (!events) {
    events = await all(read, { ...ask, after: start - 1 });
    if (owner) kept = structuredClone(events);
  }
  if (owner) {
    turnReads.delete(owner); // (used last: kept longest)
    if (kept.length) turnReads.set(owner, { start, cwd, events: kept });
    for (const old of turnReads.keys()) if (turnReads.size > KEPT_TURNS) turnReads.delete(old);
  }
  return events;
}

/** The turn `plan.pick`'s events read (module doc of FilesAsk), from the directory `cwd`, and its files made; the
 * latest turn's own events kept for `owner` (keep.ts's: the agent's view), its next read reading only the rows after. */
export async function turnFiles(
  read: Read,
  plan: FilesPlan,
  cwd: string,
  owner?: object,
): Promise<{ files: Obj[]; commands: Obj[] }> {
  const { pick, starts, leftOut, agentsOwn, isRecord } = plan;
  const start = starts[pick];
  if (start === null || start === undefined) return { files: [], commands: [] };
  const nextRow = pick + 1 < starts.length ? starts[pick + 1] : null;
  const kept = (e: PageEvent) => !leftOut.has(e.row) || agentsOwn.has(e.type);
  const conv = (e: PageEvent) => !isRecord(e.type) && kept(e);
  // the notes stored just ahead of its message: back from it until an event of another kind
  const ahead: PageEvent[] = [];
  const floor = pick > 0 && starts[pick - 1] !== null ? (starts[pick - 1] as number) : 0;
  for (let span = AHEAD_ROWS, before = start; before > floor + 1; span *= 4) {
    const after = Math.max(floor, before - span);
    const got = (await all(read, { after, before, skip: [...SKIP, "file_touched"], cwd })).filter(conv);
    let k = got.length;
    while (k > 0 && got[k - 1].parts.every((p) => p.kind === "note")) k--;
    ahead.unshift(...got.slice(k));
    if (k > 0 || after <= floor) break;
    before = after + 1;
  }
  const main = await ownEvents(read, start, nextRow, cwd, owner);
  const evs: Ev[] = ahead.map(evOf);
  const first = evs.length;
  const touches: Touch[] = [];
  let next: number | null = null;
  let lastConv = start;
  const mine = new Set<string>(),
    answered = new Set<string>();
  for (const e of main) {
    if (e.type === "file_touched") {
      const t = touchOf(e);
      if (t) touches.push(t);
      continue;
    }
    if (!conv(e)) continue;
    if (e.row === nextRow) next = evs.length;
    else {
      if (!TOLD.has(e.type)) lastConv = Math.max(lastConv, e.row);
      for (const p of e.parts)
        if (p.kind === "call" && p.id) {
          mine.add(p.id);
          for (const q of ((p as unknown as Obj).files as CallFiles | undefined)?.inner || []) if (q.id) mine.add(q.id);
        } else if (p.kind === "result" && p.id) answered.add(p.id);
    }
    evs.push(evOf(e));
  }
  if (mine.size) {
    // its calls' file touches, wherever they were stored (an older gatherer's copied in after the rest)
    const seen = new Set(touches.map((t) => t.row));
    for (const e of (await read({ calls: [...mine], cwd, preview: 0 })).events) {
      const t = e.type === "file_touched" && !seen.has(e.row) ? touchOf(e) : null;
      if (t) touches.push(t);
    }
    touches.sort((a, b) => a.row - b.row);
  }
  if (nextRow !== null) {
    const missing = [...mine].filter((id) => !answered.has(id) && main.some((e) => callOf(e, id)));
    if (missing.length) {
      // results that came after the turn's end: looked for through the next LATE_TURNS turns
      const until = pick + 1 + LATE_TURNS < starts.length ? starts[pick + 1 + LATE_TURNS] : null;
      const late = await all(read, { after: nextRow, ...(until ? { before: until } : {}), skip: SKIP, cwd });
      for (const e of late) {
        if (e.type === "file_touched") {
          const t = touchOf(e);
          if (t && mine.has(t.call) && !touches.some((x) => x.row === t.row)) touches.push(t);
        } else if (conv(e)) {
          const parts = e.parts.filter((p) => p.kind === "result" && p.id && missing.includes(p.id));
          if (parts.length) evs.push({ ...evOf({ ...e, parts }) });
        }
      }
    }
  } else {
    // the latest turn: the answer's pieces after its newest event, not stored yet
    const replies = await all(read, { after: lastConv, types: REPLIES, cwd });
    evs.push(...pendingOf(replies));
  }
  const needs = new Set<string>();
  const got = filesOf({ evs, start: first, next, touches, needs });
  if (!needs.size || pick === 0) return got;
  // a change ag's hook did not check, placed among the lines seen of its file: those the turns before saw too
  const from = starts[Math.max(0, pick - KNOWN_TURNS)] ?? 0;
  const earlier = (
    await all(read, { after: Math.max(0, from - 1), before: aheadFirst(ahead, start), skip: SKIP, cwd })
  ).filter((e) => e.type === "file_touched" || conv(e));
  const before: Ev[] = [];
  for (const e of earlier) {
    if (e.type === "file_touched") {
      const t = touchOf(e);
      if (t) touches.push(t);
    } else before.push(evOf(e));
  }
  return filesOf({
    evs: [...before, ...evs],
    start: first + before.length,
    next: next === null ? null : next + before.length,
    touches,
  });
}

/** The row the notes stored ahead of a turn's message begin at (the earlier turns' read ends before it). */
const aheadFirst = (ahead: PageEvent[], start: number): number => (ahead.length ? ahead[0].row : start);

const callOf = (e: PageEvent, id: string): boolean => e.parts.some((p) => p.kind === "call" && p.id === id);

/** A path followed through its links, as Python's os.path.realpath: the part that exists resolved, the rest as given. */
function real(p: string): string {
  const abs = path.resolve(p);
  for (let at = abs, rest = ""; ;) {
    try {
      return path.join(fs.realpathSync(at), rest);
    } catch {
      const up = path.dirname(at);
      if (up === at) return abs;
      rest = path.join(path.basename(at), rest);
      at = up;
    }
  }
}
const CHANGED = new Set(["edit", "write", "delete"]);

/** What the agent did to the file `file` since `since` (seconds; files.py's `changes`), of its turns (`all`: the plan
 * of its latest and the turns): the calls that wrote, edited or deleted it since then, the oldest first, each a source
 * of a turn's files with its turn's `turn` (n) and `asked` (what the user asked in it). The file is the same by its
 * path as given or followed through links (/tmp, /private/tmp). */
export async function fileChanges(
  read: Read,
  all: { plan: FilesPlan | null; turns: Obj[] },
  file: string,
  since: number,
  cwd: string,
): Promise<Obj[]> {
  const out: Obj[] = [];
  if (!all.plan) return out;
  const same = new Set([path.resolve(file), real(file)]);
  for (const [n, t] of all.turns.entries()) {
    if (((t.end as number) || (t.at as number) || 0) < since) continue; // over before then
    const got = await turnFiles(read, { ...all.plan, pick: n }, cwd);
    for (const f of got.files) {
      if (!same.has(f.path as string) && !same.has(real(f.path as string))) continue;
      for (const src of f.sources as Obj[])
        if ((src.kinds as string[]).some((k) => CHANGED.has(k)) && ((src.at as number) || 0) >= since)
          out.push({ ...src, turn: t.n, asked: t.text });
    }
  }
  return out;
}
