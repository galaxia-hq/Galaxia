// Chat's backend's views of agents (@galaxia/turns: DESIGN.md "Step 11b: the plan", phase 2) through its routes, given @galaxia/app's
// fake Galaxia: an agent's events paged from a log of the test's own as agents.events pages them, kept fresh by
// agents.watch_events, its status from agents.now, kept on disk in the data folder and read on from its cursor by a
// backend started again. That the view is chat_view.py's, event for event, is tests/test_chat_backend.py's to check
// (the agent layer's pages of recorded runs and long sessions).
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import { FakeGalaxia } from "@galaxia/app/testing";
import { chats, setup } from "./backend.ts";
import { clip, pyLen, pySlice, said, words } from "@galaxia/turns/text";
import type { ChatsOptions } from "@galaxia/turns/keep";
import type { Event, Page, PageAsk, Read } from "@galaxia/turns/types";

const FOLDER = path.resolve(import.meta.dirname, "..", ".."); // apps/chat: its app.toml
process.env.GALAXIA_FIRST_PARTY_APPS = path.dirname(FOLDER); // (the system tier's: an app that comes with Galaxia)
const AGENT = "c1";
const T = 1_800_000_000;

/** An agent's log, paged as events.py pages it (after, before, types, skip, turns, limit, reads_after). */
class Log {
  events: Event[] = [];
  reads: Read[] = [];
  asked: PageAsk[] = [];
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
  page(a: PageAsk): Page {
    this.asked.push(a);
    const newest = this.events.length;
    let first = (a.after || 0) + 1;
    if (a.turns !== undefined) {
      const opens = this.events.filter((e) => e.type === "user_message").map((e) => e.row);
      if (opens.length >= a.turns) first = Math.max(first, opens[opens.length - a.turns]);
    }
    const upper = a.before !== undefined ? Math.min(newest, a.before - 1) : newest;
    const limit = a.limit || 2000;
    const rows = this.events.filter(
      (e) =>
        e.row >= first && e.row <= upper && (!a.types || a.types.includes(e.type)) && !(a.skip || []).includes(e.type),
    );
    const more = rows.length > limit;
    const got = rows.slice(0, limit);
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
      next: more ? got[got.length - 1].row : Math.max(a.after || 0, upper),
      more,
      newest,
      remade: false,
      withdrawn: [],
      reads,
      reads_next: readsNext,
      reads_more: false,
    };
  }
}

const NOW = {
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

describe("Chat's backend's views of agents", () => {
  let tmp: string, home: string, data: string, log: Log;
  const started: FakeGalaxia[] = [];
  const start = async (o: ChatsOptions = {}) => {
    const fake = await FakeGalaxia.start((g) => setup(g, { chats: { saveMs: 10, ...o } }), {
      folder: FOLDER,
      home,
      data,
    });
    started.push(fake);
    const answers = fake.platform.answers;
    answers["agents.events"] = (a: PageAsk) => log.page(a);
    answers["agents.event_body"] = () => ({ value: null });
    answers["agents.watch_events"] = (a: PageAsk) => ({ page: log.page(a) });
    answers["agents.now"] = () => ({ now: NOW });
    return fake;
  };
  const view = async (fake: FakeGalaxia) => {
    const [status, got] = await fake.json(null, "GET", `chat/${AGENT}`, undefined, { query: { group: "g" } });
    assert.equal(status, 200, JSON.stringify(got));
    return got as Record<string, unknown> & { turns: Record<string, unknown>[] };
  };
  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(os.tmpdir(), "chat-views-"));
    home = path.join(tmp, "home");
    data = path.join(home, "galaxia", "apps", "chat", "data");
    fs.mkdirSync(home);
    log = new Log();
    log.user("Hello.");
    log.add("agent_message", [{ kind: "text", role: "assistant", text: "Hi." }]);
    log.add("model_call", [], { payload: { kind: "turn", harness: "claude" } });
    log.user("List the files.");
    log.add("tool_call", [
      {
        kind: "call",
        id: "t1",
        name: "Bash",
        input: { command: "ls" },
        view: { shape: "shell", command: "ls" },
        label: "ls",
        doing: "read",
      },
    ]);
    log.add("tool_output", [{ kind: "result", id: "t1", error: false, text: "a\nb" }]);
    log.add("agent_message", [{ kind: "text", role: "assistant", text: "Two files." }]);
    log.reads.push({ id: 1, at: T + 1, row: 1 }, { id: 2, at: T + 4, row: 4 });
  });
  afterEach(async () => {
    await chats?.close();
    for (const fake of started.splice(0)) await fake.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  });

  it("makes an agent's view of its events, its status the home's", async () => {
    const fake = await start();
    const got = await view(fake);
    assert.equal(got.turns_count, 2);
    assert.deepEqual(
      got.turns.map((t) => [t.n, t.text, (t.replies as { text: string }[]).map((r) => r.text), t.calls]),
      [
        [0, "Hello.", ["Hi."], 0],
        [1, "List the files.", ["Two files."], 1],
      ],
    );
    assert.deepEqual((got.turns[1].work as { ended: { kind: string } }).ended.kind, "read");
    assert.deepEqual(got.current, { state: "done", turn: 1, doing: null, failing: null, asking: null, stopped: null });
    // its first read: its records and messages by type, its latest turns, the answers after its newest event
    assert.ok(log.asked[0].types?.includes("user_message"));
    assert.equal(log.asked[1].turns, 24);
    assert.deepEqual(log.asked[1].skip, ["file_touched", "model_call", "task_activity"]);
    const [bad] = await fake.json(null, "GET", `chat/${AGENT}`);
    assert.equal(bad, 400); // (whose group?)
  });

  it("shows a subagent started as an actor as a card in its turn, the reply a later wait gave under it", async () => {
    const call = (id: string, name: string, input: Record<string, unknown>) =>
      log.add("tool_call", [{ kind: "call", id, name, input, view: {}, label: name, doing: "run" }]);
    log.user("Count the words, with a subagent.");
    call("s1", "mcp__ag-apps__actors_new", { text: "Count the words", subagent: true });
    const spawned = { id: "a1b2c3d4", name: "Count the words", later: true, actor: true };
    log.add("tool_output", [{ kind: "result", id: "s1", error: false, text: "{}", spawned }]);
    log.add("agent_message", [{ kind: "text", role: "assistant", text: "Started it." }]);
    log.user("Is it done?");
    call("w1", "mcp__ag-apps__actors_wait", { refs: ["a1b2c3d4"] });
    const waited = [{ id: "a1b2c3d4", text: "42 words." }];
    log.add("tool_output", [{ kind: "result", id: "w1", error: false, text: "{}", waited }]);
    log.add("agent_message", [{ kind: "text", role: "assistant", text: "It counted 42." }]);
    const got = await view(await start());
    const replies = got.turns.map((t) => (t.replies as Record<string, unknown>[]).map((r) => r.kind));
    assert.deepEqual(replies.slice(2), [["subagent", "text"], ["text"]]); // the card where it started, none at the wait
    assert.deepEqual((got.turns[2].replies as Record<string, unknown>[])[0], {
      kind: "subagent",
      id: "a1b2c3d4",
      name: "Count the words",
      text: "42 words.",
      after: 1,
    });
  });

  it("watches it change, as its events are stored and its status changes", async () => {
    const fake = await start();
    const s = await fake.request(null, "GET", `chat/${AGENT}/watch`, { query: { group: "g" } });
    const items = (s.items as AsyncIterable<unknown>)[Symbol.asyncIterator]();
    const first = ((await items.next()).value as [{ view: { turns_count: number } }])[0].view;
    assert.equal(first.turns_count, 2);
    log.user("And now?");
    fake.platform.shell.push("agents.watch_events", { page: log.page({ after: 7, skip: ["file_touched"] }) });
    const second = ((await items.next()).value as [{ view: { turns_count: number; current: { state: string } } }])[0]
      .view;
    assert.deepEqual([second.turns_count, second.current.state], [3, "done"]);
    fake.platform.shell.push("agents.now", { now: { ...NOW, status: "running", code: "running", turn_over: false } });
    const third = ((await items.next()).value as [{ view: { current: { state: string; turn: number } } }])[0].view;
    assert.deepEqual([third.current.state, third.current.turn], ["working", 2]);
    await items.return?.(undefined);
  });

  it("puts its status beside the events it came of: never Done between a message stored and its status", async () => {
    const fake = await start();
    const asOf = (row: number, more: Record<string, unknown> = {}) => ({ now: { ...NOW, as_of: row, ...more } });
    const running = { status: "running", code: "running", turn_over: false };
    fake.platform.answers["agents.now"] = () => asOf(7); // its state has stepped all 7 events
    const s = await fake.request(null, "GET", `chat/${AGENT}/watch`, { query: { group: "g" } });
    const items = (s.items as AsyncIterable<unknown>)[Symbol.asyncIterator]();
    type View = {
      turns_count: number;
      turns: { replies: { text: string }[] }[];
      current: { state: string; turn: number };
    };
    const next = async () => ((await items.next()).value as [{ view: View }])[0].view;
    const tick = () => new Promise((ok) => setTimeout(ok, 50));
    const first = await next();
    assert.deepEqual([first.turns_count, first.current.state], [2, "done"]);
    // behind: the message stored (row 8), its status still of row 7 (its turn over) -- at work, not Done
    log.user("And now?");
    fake.platform.shell.push("agents.watch_events", { page: log.page({ after: 7, skip: ["file_touched"] }) });
    const stored = await next();
    assert.deepEqual([stored.turns_count, stored.current.state, stored.current.turn], [3, "working", 2]);
    // its answer stored (row 9) before its status says the turn is over: at work until it does, then Done
    fake.platform.shell.push("agents.now", asOf(8, running));
    await tick();
    log.add("agent_message", [{ kind: "text", role: "assistant", text: "Now." }]);
    fake.platform.shell.push("agents.watch_events", { page: log.page({ after: 8, skip: ["file_touched"] }) });
    let got = await next();
    while (!got.turns[got.turns.length - 1].replies.some((r) => r.text === "Now.")) {
      assert.equal(got.current.state, "working");
      got = await next();
    }
    assert.deepEqual([got.current.state, got.current.turn], ["working", 2]);
    fake.platform.shell.push("agents.now", asOf(9));
    got = await next();
    assert.deepEqual([got.current.state, got.current.turn], ["done", 2]);
    // ahead: its status of a message (row 10) the view has not read -- held, so the turn before is never drawn at
    // work; the page of it comes, and the new turn is at work at once
    log.user("Next.");
    fake.platform.shell.push("agents.now", asOf(10, running));
    await tick();
    fake.platform.shell.push("agents.watch_events", { page: log.page({ after: 9, skip: ["file_touched"] }) });
    const ahead = await next();
    assert.deepEqual([ahead.turns_count, ahead.current.state, ahead.current.turn], [4, "working", 3]);
    await items.return?.(undefined);
  });

  it("follows an agent's events and status again once the platform attached it again (a reattach)", async () => {
    // the platform's web service started again, the backend kept and attached again: each stream it had ended
    // ("gone") -- the view's events and status followed again from its cursor, not frozen where they were
    const fake = await start();
    const opened = (call: string) => fake.platform.calls.filter((c) => c.call === call).length;
    const until = async (ok: () => boolean) => {
      for (const end = Date.now() + 5000; !ok();) {
        assert.ok(Date.now() < end, "timed out");
        await new Promise((r) => setTimeout(r, 20));
      }
    };
    type View = { turns_count: number; current: { state: string; turn: number } };
    const watch = async () => {
      const s = await fake.request(null, "GET", `chat/${AGENT}/watch`, { query: { group: "g" } });
      const items = (s.items as AsyncIterable<unknown>)[Symbol.asyncIterator]();
      return async () => ((await items.next()).value as [{ view: View }])[0].view;
    };
    let next = await watch();
    assert.deepEqual([(await next()).turns_count], [2]);
    const before = [opened("agents.watch_events"), opened("agents.now")];
    await fake.platform.reattach();
    await until(() => opened("agents.watch_events") > before[0] && opened("agents.now") > before[1]);
    // after it: a message stored and its turn at work -- both reach the view
    const running = { now: { ...NOW, status: "running", code: "running", turn_over: false } };
    log.user("After the restart?");
    fake.platform.answers["agents.now"] = () => running;
    fake.platform.shell.push("agents.watch_events", { page: log.page({ after: 7, skip: ["file_touched"] }) });
    fake.platform.shell.push("agents.now", running);
    next = await watch(); // (the panel's stream was of the attachment before: asked again, as the new platform does)
    let got = await next();
    while (got.turns_count < 3 || got.current.state !== "working") got = await next();
    assert.deepEqual([got.turns_count, got.current.state, got.current.turn], [3, "working", 2]);
  });

  it("knows a stored message by the send it came of, where its words and times cannot tell", async () => {
    // Esc took "List the files." back and it was sent again: the harness stored it again, the same row (4) with the
    // time it was first stored -- long before the send. The call that stored it said which send it came of.
    log.add("chat_sent", [], { payload: { cid: "b", text: "List the files.", at: T + 20 } });
    log.add("chat_stored", [], { payload: { cid: "b", row: 4 } });
    const got = await view(await start());
    assert.equal(got.opening, null); // no second "List the files." beside the one stored
    assert.deepEqual(got.waiting, []);
    assert.equal(got.turns_count, 2);
  });

  it("follows again from its cursor where a page could not be taken in", async () => {
    const fake = await start();
    const s = await fake.request(null, "GET", `chat/${AGENT}/watch`, { query: { group: "g" } });
    const items = (s.items as AsyncIterable<unknown>)[Symbol.asyncIterator]();
    await items.next();
    let fails = 1;
    fake.platform.answers["agents.event_body"] = () => {
      if (fails-- > 0) throw new Error("not now");
      return { value: { kind: "agent_report", detail: { from: "x", text: "the whole report" } } };
    };
    log.add(
      "user_message",
      [
        {
          kind: "note",
          name: "report",
          text: "...",
          said: { kind: "agent_report", detail: { from: "x", text: "the" } },
        },
      ],
      {
        cut: [{ path: ["parts", 0, "said", "detail", "text"], size: 16, kept: 3 }],
      },
    );
    const watched = log.asked.length;
    fake.platform.shell.push("agents.watch_events", { page: log.page({ after: 7, skip: ["file_touched"] }) });
    const got = ((await items.next()).value as [{ view: { turns: { replies: { text: string }[] }[] } }])[0].view;
    const last = got.turns[got.turns.length - 1];
    assert.equal(last.replies[last.replies.length - 1].text, "the whole report"); // its body read whole, the second time
    assert.ok(log.asked.slice(watched).some((a) => a.after === 7)); // followed again from its cursor
    await items.return?.(undefined);
  });

  it("keeps what it read on disk: started again, it reads on from its cursor", async () => {
    let fake = await start();
    await view(fake);
    await chats!.close();
    await fake.close();
    started.length = 0;
    const kept = path.join(data, "chats", "g", `${AGENT}.json`);
    assert.ok(fs.existsSync(kept), "kept in its data folder");
    log.user("Once more.");
    log.asked.length = 0;
    fake = await start();
    const got = await view(fake);
    assert.equal(got.turns_count, 3);
    assert.equal(log.asked[0].after, 7); // read on from its cursor: no first read again
    assert.equal(log.asked[0].types, undefined);
  });

  it("reads back the latest views it kept as it starts, before any is asked for", async () => {
    const fake = await start();
    await view(fake);
    await chats!.close();
    await fake.close();
    started.length = 0;
    log.asked.length = 0;
    await start(); // (its setup reads back what it kept: `warm`)
    const until = Date.now() + 5000;
    while (!log.asked.some((a) => a.after === 7) && Date.now() < until) await new Promise((r) => setTimeout(r, 10));
    assert.ok(log.asked.some((a) => a.after === 7)); // followed from its cursor, unasked
    assert.ok(!log.asked.some((a) => a.types !== undefined)); // no first read
  });

  it("reads a long view back as it starts with its latest turns alone: its earlier ones once one is asked for", async () => {
    for (let k = 0; k < 40; k++) {
      log.user(`Question ${k}.`);
      log.add("agent_message", [{ kind: "text", role: "assistant", text: `Answer ${k}.` }]);
    }
    const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
    const kept = path.join(data, "chats", "g", `${AGENT}.json`);
    const bareBefore = (): number => {
      try {
        return (
          (JSON.parse(fs.readFileSync(kept, "utf8")) as { carry?: { bareBefore?: number } }).carry?.bareBefore ?? 0
        );
      } catch {
        return 0;
      }
    };
    let fake = await start();
    await view(fake); // (a first read: its earlier turns read after its first view, then written in its lighter form)
    for (const until = Date.now() + 5000; !bareBefore() && Date.now() < until;) await sleep(10);
    assert.ok(bareBefore() > 2, "kept in its lighter form: its earlier turns by their messages alone");
    await chats!.close();
    await fake.close();
    started.length = 0;
    log.asked.length = 0;
    const cursor = log.events.length;
    fake = await start(); // (its setup reads back what it kept: `warm`)
    for (const until = Date.now() + 5000; !log.asked.some((a) => a.after === cursor) && Date.now() < until;)
      await sleep(10);
    assert.ok(log.asked.some((a) => a.after === cursor)); // followed from its cursor, unasked
    await sleep(200);
    const fromStart = () => log.asked.filter((a) => a.after === 0 || (a.types && a.types.length === 0));
    assert.deepEqual(fromStart(), [], "its earlier turns not read as it starts");
    const got = await view(fake);
    assert.equal(got.turns_count, 42);
    await sleep(200);
    assert.deepEqual(fromStart(), [], "nor once its latest turns are shown");
    const [status, early] = await fake.json(null, "GET", `chat/${AGENT}`, undefined, {
      query: { group: "g", from: "2", to: "4" },
    });
    assert.equal(status, 200, JSON.stringify(early));
    assert.ok(fromStart().length > 0, "read once one is asked for");
    const t = (early as { turns: { n: number; text: string; replies: { text: string }[] }[] }).turns.find(
      (x) => x.n === 2,
    );
    assert.deepEqual([t?.text, t?.replies.map((r) => r.text)], ["Question 0.", ["Answer 0."]]); // whole, its reply too
  });

  it("reads a first read's earlier turns only once one is asked for, as the Monitor's (`earlier: \"asked\"`)", async () => {
    for (let k = 0; k < 40; k++) {
      log.user(`Question ${k}.`);
      log.add("agent_message", [{ kind: "text", role: "assistant", text: `Answer ${k}.` }]);
    }
    const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
    // (`earlier`'s reads: the read log's from the start, then the events before the first read's, from row 1)
    const earlier = () => log.asked.filter((a) => (a.types && a.types.length === 0) || (a.after === 0 && !a.types));
    const fake = await start({ earlier: "asked" });
    const got = await view(fake);
    assert.equal(got.turns_count, 42);
    await sleep(300);
    assert.deepEqual(earlier(), [], "not read after its first view");
    const [status, early] = await fake.json(null, "GET", `chat/${AGENT}`, undefined, {
      query: { group: "g", from: "2", to: "4" },
    });
    assert.equal(status, 200, JSON.stringify(early));
    assert.ok(earlier().length > 0, "read once one is asked for");
    const t = (early as { turns: { n: number; text: string; replies: { text: string }[] }[] }).turns.find(
      (x) => x.n === 2,
    );
    assert.deepEqual([t?.text, t?.replies.map((r) => r.text)], ["Question 0.", ["Answer 0."]]); // whole, its reply too
  });
});

describe("Python's ways with text", () => {
  it("counts and cuts in code points, splits on Python's whitespace", () => {
    assert.equal(pyLen("a😀b"), 3);
    assert.equal(pySlice("a😀bc", 2), "a😀");
    assert.deepEqual(words(" a\x1fb  c "), ["a", "b", "c"]);
    assert.equal(said("  !ls   -la "), "! ls -la");
  });
  it("clips as data.py's _clip, a string cut by a preview counted whole", () => {
    assert.equal(clip("x".repeat(5), 3), "xxx\n… (2 more characters)");
    assert.deepEqual(clip({ a: ["yyyy"] }, 3, new Map([["/a/0", 1500]])), { a: ["yyy\n… (1,497 more characters)"] });
  });
});
