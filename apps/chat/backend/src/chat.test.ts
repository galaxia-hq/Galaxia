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
import { FORMAT } from "@galaxia/turns/agent";
import type { ChatsOptions } from "@galaxia/turns/keep";
import type { PageAsk } from "@galaxia/turns/types";
import { AGENT, Log, NOW, T } from "./views.fixture.ts";

const FOLDER = path.resolve(import.meta.dirname, "..", ".."); // apps/chat: its app.toml
process.env.GALAXIA_FIRST_PARTY_APPS = path.dirname(FOLDER); // (the system tier's: an app that comes with Galaxia)
describe("Chat's backend's views of agents", () => {
  let tmp: string, home: string, data: string, log: Log;
  /** A test's own: each agent's log by its channel (none: `log`'s), and agents.events answered its way (none: paged). */
  let logFor: ((channel: string) => Log) | null = null;
  let events: ((a: PageAsk & { channel?: string }) => unknown) | null = null;
  /** Told of each agents.now asked: as a view is opened (keep.ts's `#open`, its first call). */
  let nowAsked: ((channel: string) => void) | null = null;
  const started: FakeGalaxia[] = [];
  const start = async (o: ChatsOptions = {}) => {
    const fake = await FakeGalaxia.start((g) => setup(g, { chats: { saveMs: 10, ...o } }), {
      folder: FOLDER,
      home,
      data,
    });
    started.push(fake);
    const answers = fake.platform.answers;
    const of = (a: { channel?: unknown }) => (logFor ? logFor(String(a.channel)) : log);
    answers["agents.events"] = (a: PageAsk & { channel?: string }) => (events ? events(a) : of(a).page(a));
    answers["agents.event_body"] = () => ({ value: null });
    answers["agents.watch_events"] = (a: PageAsk & { channel?: string }) => ({ page: of(a).page(a) });
    answers["agents.now"] = (a: { channel?: unknown }) => {
      nowAsked?.(String(a.channel));
      return { now: NOW };
    };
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
    logFor = events = nowAsked = null;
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
    // its first read: its latest turns -- those Chat draws whole (step 36: WHOLE answered, and one more), the answers
    // after its newest event -- from its first row (fewer turns than that); its records and messages from the start
    // read alongside it, once (step 36: needed only where the window begins after the first row)
    const window = log.asked.find((a) => a.turns !== undefined)!;
    assert.equal(window.turns, 4);
    assert.deepEqual(window.skip, ["file_touched", "model_call", "task_activity"]);
    await new Promise((r) => setTimeout(r, 100));
    assert.equal(log.asked.filter((a) => a.types?.includes("user_message")).length, 1);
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
    const bare = (): boolean => {
      try {
        const c = (JSON.parse(fs.readFileSync(kept, "utf8")) as { carry?: { bare?: boolean; bareBefore?: number } })
          .carry;
        return !!c?.bare && !c.bareBefore;
      } catch {
        return false;
      }
    };
    let fake = await start();
    await view(fake); // (a first read: its earlier turns by their messages alone, kept so -- step 36: none read after)
    for (const until = Date.now() + 5000; !bare() && Date.now() < until;) await sleep(10);
    assert.ok(bare(), "kept as a first read made it: its earlier turns by their messages alone");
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
    // (its earlier turns' reads: forward from one asked for, before the first read whole -- step 36's `extend`)
    const fromStart = () => log.asked.filter((a) => a.before !== undefined && !a.types && a.turns === undefined);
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

  it("reads a first read's earlier turns only once one is asked for, as the Monitor's (`earlier: \"asked\"`, the default)", async () => {
    for (let k = 0; k < 40; k++) {
      log.user(`Question ${k}.`);
      log.add("agent_message", [{ kind: "text", role: "assistant", text: `Answer ${k}.` }]);
    }
    const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
    // (an earlier turn's read: forward from it, before the first read whole -- step 36's `extend`)
    const earlier = () => log.asked.filter((a) => a.before !== undefined && !a.types && a.turns === undefined);
    const fake = await start({ earlier: "asked" });
    let got = await view(fake);
    // (its latest turns at once; numbered from the session's start once its records and messages from it are read)
    for (const until = Date.now() + 5000; got.turns_count !== 42 && Date.now() < until;) {
      await sleep(10);
      got = await view(fake);
    }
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

  it("numbers a first read's turns from the session's start before showing them (step 36)", async () => {
    // a first read (nothing kept, or what was kept of another FORMAT: an update changed what is kept) -- its window a few
    // turns, a short session's too: its view waits for its records and its user's messages from the start, so that a
    // turn shown, or gone to by a link, is the session's turn n (it was drawn first as of its window alone)
    for (let k = 0; k < 40; k++) {
      log.user(`Question ${k}.`);
      log.add("agent_message", [{ kind: "text", role: "assistant", text: `Answer ${k}.` }]);
    }
    const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
    let release!: () => void;
    const held = new Promise<void>((ok) => (release = ok));
    const fromStart = (a: PageAsk) => a.after === 0 && !!a.types?.includes("user_message");
    let askedFromStart = 0;
    events = (a) => {
      if (!fromStart(a)) return log.page(a);
      askedFromStart++;
      return held.then(() => log.page(a)); // (its records and messages from the start: held until let go)
    };
    const fake = await start();
    const asked = view(fake);
    const before = await Promise.race([asked, sleep(300).then(() => null)]);
    assert.equal(before, null, "not shown as of its window alone");
    for (const until = Date.now() + 5000; !askedFromStart && Date.now() < until;) await sleep(10);
    assert.equal(askedFromStart, 1, "its records and messages from the start read, once");
    assert.ok(!fs.existsSync(path.join(data, "chats", "g", `${AGENT}.json`)), "not kept as of its window alone");
    release();
    const got = await asked;
    assert.equal(got.turns_count, 42);
    const last = got.turns[got.turns.length - 1] as { text: string; replies: { text: string }[] };
    assert.deepEqual([last.text, last.replies.map((r) => r.text)], ["Question 39.", ["Answer 39."]]);
    assert.equal((got.turns[got.turns.length - 1] as { n: number }).n, 41);
    const [status, early] = await fake.json(null, "GET", `chat/${AGENT}`, undefined, {
      query: { group: "g", from: "0", to: "2" },
    });
    assert.equal(status, 200, JSON.stringify(early));
    assert.deepEqual(
      (early as { turns: { n: number; text: string }[] }).turns.map((t) => [t.n, t.text]),
      [
        [0, "Hello."],
        [1, "List the files."],
      ],
    );
  });

  for (const userTurns of [true, false])
    it(`draws a first read's latest turn whole where its latest messages are another agent's, none a turn of its own (${userTurns ? "its turns counted as the user's: one read" : "every message counted: read again from further back"})`, async () => {
      // the agent layer counts the user's own messages alone as opening a turn, as the view does (step 36's 2c: its
      // window read once); one before it counted each (its `turns`), the view none (heads.ts's givenAsRow) -- its window
      // read again from further back, till it holds the latest turn whole: no message of the coordinator's a turn's head
      log.userTurns = userTurns;
      for (let k = 0; k < 40; k++) log.user(`Question ${k}.`);
      log.add("agent_message", [{ kind: "text", role: "assistant", text: "Answer 39." }]); // (the latest two answered)
      log.user("Coordinate them.");
      for (let k = 0; k < 30; k++) {
        log.given(`Go on with ${k}.`);
        log.add("agent_message", [{ kind: "text", role: "assistant", text: `Done ${k}.` }]);
      }
      const fake = await start();
      const shown = await view(fake);
      const last = shown.turns[shown.turns.length - 1] as {
        text: string;
        sender?: unknown;
        replies: { kind: string }[];
      };
      assert.deepEqual(
        [last.text, last.sender, last.replies.filter((r) => r.kind === "received").length],
        ["Coordinate them.", undefined, 30],
      );
      // its window read once, else from further back; the records it reads whole sent so (step 36's 2c: none fetched
      // one by one after) -- but turn_stopped, whose error it clips
      const windows = log.asked.filter((a) => a.turns !== undefined);
      const asked = (a: (typeof windows)[0]) => a.user_turns && a.uncut?.includes("message_sent");
      assert.ok(windows.every((a) => asked(a) && !a.uncut!.includes("turn_stopped")));
      assert.ok(userTurns ? windows.length === 1 : windows.some((a) => (a.turns ?? 0) > 24), `${windows.length} reads`);
      let got = shown;
      for (const until = Date.now() + 5000; got.turns_count !== 43 && Date.now() < until;) got = await view(fake);
      assert.equal(got.turns_count, 43); // Hello, List the files, 40 questions, Coordinate them
      assert.ok(
        got.turns.every((t) => !t.sender),
        "no turn headed by a message not the user's",
      );
    });

  it("reads back as it starts the latest views kept, one at a time, a pane's ask first -- none of another FORMAT", async () => {
    // after an update that changed what is kept, its views kept are each a first read from the session's start:
    // none read back as it starts (every one at once kept the agent service from the page's first reads), each read
    // once a pane asks for it; those it can read back read one after another, waiting for a pane's ask
    const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
    const logs = new Map<string, Log>();
    logFor = (channel) => {
      let l = logs.get(channel);
      if (!l) {
        logs.set(channel, (l = new Log()));
        l.user(`Hello, ${channel}.`);
        l.add("agent_message", [{ kind: "text", role: "assistant", text: "Hi." }]);
      }
      return l;
    };
    const kept = (a: string) => path.join(data, "chats", "g", `${a}.json`);
    const format = (a: string): unknown => {
      try {
        return (JSON.parse(fs.readFileSync(kept(a), "utf8")) as { format?: unknown }).format;
      } catch {
        return null;
      }
    };
    let fake = await start();
    const asked = async (a: string) => {
      const [status, got] = await fake.json(null, "GET", `chat/${a}`, undefined, { query: { group: "g" } });
      assert.equal(status, 200, JSON.stringify(got));
    };
    for (const a of ["c1", "c2", "c3", "c4"]) await asked(a);
    for (const until = Date.now() + 5000; ["c1", "c2", "c3", "c4"].some((a) => format(a) !== FORMAT);) {
      assert.ok(Date.now() < until, "kept");
      await sleep(10);
    }
    await chats!.close();
    await fake.close();
    started.length = 0;
    for (const a of ["c3", "c4"]) {
      const was = fs.readFileSync(kept(a), "utf8");
      fs.writeFileSync(kept(a), was.replace(`{"format":${FORMAT},`, `{"format":${FORMAT - 1},`)); // (written before)
    }
    // its reads timed: [agent, start, end], each answered 40 ms later; and when each view was opened
    const reads: [string, number, number][] = [];
    const opened: [string, number][] = [];
    nowAsked = (a) => opened.push([a, Date.now()]);
    events = async (a) => {
      const t0 = Date.now();
      await sleep(40);
      reads.push([String(a.channel), t0, Date.now()]);
      return logFor!(String(a.channel)).page(a);
    };
    // (its setup reads back what it kept: `warm`; its earlier turns read once asked for, so a pane's reads are its ask's
    // alone -- Chat's read them after its first view, apart, not a pane's ask the views warmed wait for)
    fake = await start({ earlier: "asked" });
    await asked("c9"); // a pane's ask, as it starts: an agent with nothing kept
    await sleep(600);
    const of = (a: string) => reads.filter((r) => r[0] === a);
    assert.deepEqual([...of("c3"), ...of("c4")], [], "none kept of another FORMAT read as it starts");
    assert.ok(of("c1").length && of("c2").length, "those kept as it writes them read back");
    // each opened once the one before it is read (its reads ended), none while the pane's ask was being read (from its
    // opening to its last read's end)
    const openedAt = (a: string) => opened.find((o) => o[0] === a)![1];
    const before = (a: string, b: string) => opened.findIndex((o) => o[0] === a) < opened.findIndex((o) => o[0] === b);
    const readTo = (a: string) => Math.max(...of(a).map((r) => r[2]));
    const warmed = ["c1", "c2"].sort((x, y) => openedAt(x) - openedAt(y));
    assert.ok(openedAt(warmed[1]) >= readTo(warmed[0]), "one at a time");
    for (const a of warmed)
      assert.ok(
        before(a, "c9") || openedAt(a) >= readTo("c9"),
        `${a} opened while the pane's ask was being read: not waiting for it`,
      );
    await asked("c3"); // asked for: read
    assert.ok(of("c3").length > 0);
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
