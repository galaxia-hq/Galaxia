// A turn's files read again as the turn goes on (files-read.ts's turnFiles, its latest turn's own events kept for
// whose view asks): only the rows after the newest read are read, and the files and commands are what a whole read of
// the turn makes -- a call's result come after its call was read, a touch, a row withdrawn; read whole again for
// another directory, another turn, an earlier turn, a database made again.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { turnFiles, type FilesPlan, type Read } from "./files-read.ts";
import type { Obj, Part } from "./types.ts";

const T = 1_800_000_000;
const CWD = "/w";

interface Row {
  row: number;
  type: string;
  at: number | null;
  parts: Part[];
  properties: Obj;
  payload: unknown;
}

/** A session's events, paged as the agent layer's events.py pages them (after, before, types, skip, limit, calls),
 * each ask kept. */
class Session {
  events: Row[] = [];
  asked: Obj[] = [];
  first: number;
  constructor(first = 1) {
    this.first = first;
  }
  add(type: string, parts: Obj[] = [], payload: unknown = null): number {
    const row = this.first + this.events.length;
    this.events.push({ row, type, at: T + row, parts: parts as unknown as Part[], properties: {}, payload });
    return row;
  }
  user(text: string): number {
    return this.add("user_message", [{ kind: "text", role: "user", text }]);
  }
  call(id: string, name: string, files: Obj): number {
    return this.add("agent_message", [{ kind: "call", id, name, input: {}, files }]);
  }
  result(id: string, text: string): number {
    return this.add("tool_result", [{ kind: "result", id, text }]);
  }
  touch(call: string, path: string, how: string, detail: Obj = {}): number {
    return this.add("file_touched", [], { call, path, how, checked: true, detail });
  }
  read: Read = async (ask) => {
    this.asked.push(ask);
    const pick = (rows: Row[]) => structuredClone(rows) as never;
    if (ask.calls) {
      const calls = new Set(ask.calls as string[]);
      const got = this.events.filter((e) => e.type === "file_touched" && calls.has((e.payload as Obj).call as string));
      return { events: pick(got), more: false, next: 0 };
    }
    const after = (ask.after as number) || 0,
      before = ask.before as number | undefined,
      types = ask.types as string[] | undefined,
      skip = (ask.skip as string[] | undefined) || [],
      limit = (ask.limit as number) || 5000;
    const rows = this.events.filter(
      (e) =>
        e.row > after &&
        (before === undefined || e.row < before) &&
        (!types || types.includes(e.type)) &&
        !skip.includes(e.type),
    );
    const got = rows.slice(0, limit);
    return { events: pick(got), more: rows.length > limit, next: got.length ? got[got.length - 1].row : after };
  };
  /** The asks of a turn's own events (its main read: neither the notes ahead of it, nor its calls' touches, nor the
   * answer's pieces) since the last look. */
  ownAsks(start: number): Obj[] {
    const got = this.asked.filter(
      (a) => !a.calls && !a.types && (a.after as number) >= start - 1 && !(a.skip as string[]).includes("file_touched"),
    );
    this.asked = [];
    return got;
  }
}

/** The plan of the turns beginning at `starts`, the latest picked unless `pick` is given. */
const planOf = (starts: number[], o: { pick?: number; leftOut?: number[] } = {}): FilesPlan => ({
  pick: o.pick ?? starts.length - 1,
  starts,
  leftOut: new Set(o.leftOut || []),
  agentsOwn: new Set(),
  isRecord: () => false,
});

/** A session with a turn going on: its message, a read and an edit, the read's result. */
function going(first = 1): { s: Session; start: number } {
  const s = new Session(first);
  s.user("hello");
  s.add("agent_message", [{ kind: "text", role: "assistant", text: "hi" }]);
  const start = s.user("fix it");
  s.call("c1", "Read", { read: `${CWD}/a.ts` });
  s.touch("c1", `${CWD}/a.ts`, "read");
  s.result("c1", "a's lines");
  s.call("c2", "Edit", { edits: [[`${CWD}/b.ts`, null, "x", false]] });
  s.touch("c2", `${CWD}/b.ts`, "edit");
  return { s, start };
}

/** The files and commands a whole read of the turn makes (no owner: nothing kept, nothing used). */
const whole = (s: Session, plan: FilesPlan, cwd = CWD) => turnFiles(s.read, plan, cwd);

describe("a turn's files read again as it goes on", () => {
  it("reads only the rows after the newest read, and makes what a whole read makes", async () => {
    const owner = {};
    const { s, start } = going();
    const plan = planOf([1, start]);
    const first = await turnFiles(s.read, plan, CWD, owner);
    assert.deepEqual(first, await whole(s, plan));
    assert.ok(first.files.length > 0 && first.commands.length > 0);
    s.asked = [];
    await turnFiles(s.read, plan, CWD, owner); // nothing new: the newest row read again alone
    const newest = s.events[s.events.length - 1].row;
    assert.deepEqual(
      s.ownAsks(start).map((a) => a.after),
      [newest - 1],
    );
    // the turn goes on: a result of the edit, read before, comes now (its call in the rows read before); a new call
    // with its touch; another result later still
    s.result("c2", "edited");
    s.call("c3", "Write", { writes: [`${CWD}/c.ts`] });
    s.touch("c3", `${CWD}/c.ts`, "write");
    s.result("c3", "written");
    const again = await turnFiles(s.read, plan, CWD, owner);
    assert.deepEqual(
      s.ownAsks(start).map((a) => a.after),
      [newest - 1],
    );
    assert.deepEqual(again, await whole(s, plan));
    assert.notDeepEqual(again, first);
  });

  it("reads on from the events as they were read: never as the files made of them changed them", async () => {
    // a search's hits in one file, told twice: the files made join the second's rows to the first's -- of the events
    // read, kept for the next read, were they not the pass's own copy
    const owner = {};
    const { s, start } = going();
    s.call("c7", "Grep", {});
    s.touch("c7", `${CWD}/a.ts`, "hit", { hits: [[1, "one"]] });
    s.touch("c7", `${CWD}/a.ts`, "hit", { hits: [[5, "five"]] });
    s.result("c7", "a.ts:1:one\na.ts:5:five");
    const plan = planOf([1, start]);
    const first = await turnFiles(s.read, plan, CWD, owner);
    for (let n = 0; n < 3; n++) assert.deepEqual(await turnFiles(s.read, plan, CWD, owner), first);
    assert.notEqual(s.ownAsks(start).at(-1)!.after, start - 1); // (read on: what was kept used)
    assert.deepEqual(first, await whole(s, plan));
  });

  it("a row withdrawn since is left out, as a whole read leaves it out", async () => {
    const owner = {};
    const { s, start } = going();
    await turnFiles(s.read, planOf([1, start]), CWD, owner);
    const late = s.call("c4", "Read", { read: `${CWD}/d.ts` });
    s.result("c4", "d's lines");
    const plan = planOf([1, start], { leftOut: [late] }); // (taken back: the view's plan says so)
    s.asked = [];
    const got = await turnFiles(s.read, plan, CWD, owner);
    assert.equal(s.ownAsks(start)[0].after, late - 2); // (read on from the newest read)
    assert.deepEqual(got, await whole(s, plan));
  });

  it("is read whole again from another directory, for another turn, for an earlier one, a database made again", async () => {
    const owner = {};
    const { s, start } = going();
    const plan = planOf([1, start]);
    await turnFiles(s.read, plan, CWD, owner);
    await turnFiles(s.read, plan, CWD, owner);
    assert.notEqual(s.ownAsks(start).at(-1)!.after, start - 1); // (kept: read on)
    // another directory: whole
    assert.deepEqual(await turnFiles(s.read, plan, "/elsewhere", owner), await whole(s, plan, "/elsewhere"));
    assert.equal(s.ownAsks(start)[0].after, start - 1);
    // a new turn: whole, from its start
    const next = s.user("and now this");
    s.call("c5", "Read", { read: `${CWD}/e.ts` });
    const plan2 = planOf([1, start, next]);
    assert.deepEqual(await turnFiles(s.read, plan2, CWD, owner), await whole(s, plan2));
    assert.equal(s.ownAsks(next)[0].after, next - 1);
    // the earlier turn, over: whole, to the new turn's message
    const earlier = planOf([1, start, next], { pick: 1 });
    assert.deepEqual(await turnFiles(s.read, earlier, CWD, owner), await whole(s, earlier));
    assert.deepEqual(
      s
        .ownAsks(start)
        .filter((a) => a.before === next + 1)
        .map((a) => a.after),
      [start - 1, start - 1],
    );
    // the latest read on, then its database made again (its rows other ones): read whole, not on from what was kept
    await turnFiles(s.read, plan2, CWD, owner);
    assert.notEqual(s.ownAsks(next).at(-1)!.after, next - 1);
    const remade = going(5).s; // (the same events from another row on)
    const at = remade.user("and now this");
    remade.call("c5", "Read", { read: `${CWD}/e.ts` });
    remade.call("c6", "Read", { read: `${CWD}/f.ts` });
    const plan3 = planOf([5, start + 4, at]);
    assert.equal(at, next + 4);
    const got = await turnFiles(remade.read, planOf([5, start + 4, next]), CWD, owner); // (its old start: a row there)
    assert.deepEqual(got, await whole(remade, planOf([5, start + 4, next])));
    assert.deepEqual(await turnFiles(remade.read, plan3, CWD, owner), await whole(remade, plan3));
  });

  it("keeps each view's own: another's never read on from", async () => {
    const [mine, theirs] = [{}, {}];
    const a = going(),
      b = going();
    b.s.call("x9", "Read", { read: `${CWD}/other.ts` });
    const plan = planOf([1, a.start]);
    await turnFiles(a.s.read, plan, CWD, mine);
    await turnFiles(a.s.read, plan, CWD, mine);
    assert.notEqual(a.s.ownAsks(a.start).at(-1)!.after, a.start - 1); // (its own kept: read on)
    assert.deepEqual(await turnFiles(b.s.read, plan, CWD, theirs), await whole(b.s, plan));
    assert.equal(b.s.ownAsks(b.start)[0].after, b.start - 1);
  });
});
