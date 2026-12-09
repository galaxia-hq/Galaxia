// (37.3a) The agents' calls as the platform stops (agents/drain.ts; DESIGN.md, "Step 37", 37.3a): a call refused,
// never begun, once the platform stops; a short one in flight given its time and answered; a long one (actors_wait)
// cut short and answered as an ordinary answer -- each actor where it is, the words to call again -- the platform
// stopping, its agent service lost, or its agent service ended it (`cut`); its caller gone, cancelled as before.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { Drain, WHERE_WAIT, type Ask } from "../src/agents/drain.ts";
import { cutShort, restarting, unknown, waitedMost } from "../src/agents/told.ts";
import { WAIT_MOST } from "../src/agents/actor_tools.ts";
import type { ToolResult } from "../src/interfaces/apps.ts";

const said = (r: ToolResult) => (r.content[0] as { text: string }).text;
const ok = (t: string): ToolResult => ({ content: [{ type: "text", text: t }], isError: false });
const sleep = (ms: number) => new Promise((done) => setTimeout(done, ms));
const NOT_DONE = { actors: [{ id: "c2", status: "running", done: false }] };
const DONE = { actors: [{ id: "c2", status: "idle", done: true, reply: "ok" }] };

/** A fake agent service's actors_wait: waits until aborted (or `answer` resolves it), each call kept; a 0 s wait
 * answered at once with where c2 is (`now`). */
function waiting(now: unknown = NOT_DONE) {
  const asked: { args: Record<string, unknown>; aborted: () => boolean }[] = [];
  let release: (v: unknown) => void = () => undefined;
  const ask: Ask = (_op, args, signal) => {
    asked.push({ args, aborted: () => signal?.aborted === true });
    if (args.seconds === 0) return Promise.resolve(now);
    return new Promise((done, fail) => {
      release = done;
      signal?.addEventListener("abort", () => fail(Object.assign(new Error("cancelled"), { kind: "cancelled" })));
    });
  };
  return { ask, asked, answer: (v: unknown) => release(v) };
}

describe("drain.ts: the agents' calls as the platform stops", () => {
  it("refuses a call once the platform stops, never begun, saying to call it again", async () => {
    const d = new Drain();
    let ran = 0;
    assert.equal(said(await d.enter("actors_send", async () => (ran++, ok("sent")))), "sent");
    await d.drain(10);
    const got = await d.enter("actors_send", async () => (ran++, ok("sent")));
    assert.equal(got.isError, true);
    assert.equal(said(got), restarting("actors_send"));
    assert.equal(ran, 1); // (never begun)
  });

  it("gives a short call in flight its time: answered, and the stop waits for it", async () => {
    const d = new Drain();
    const sent = d.enter("actors_send", async () => (await sleep(150), ok("sent")));
    const t0 = Date.now();
    await d.drain(5_000);
    assert.ok(Date.now() - t0 >= 100, "the stop waited for the send");
    assert.equal(said(await sent), "sent");
  });

  it("waits `ms` at most for a call that does not end, which then answers that what came of it is unknown", async () => {
    const d = new Drain();
    const stuck = d.enter("actors_send", () => new Promise<ToolResult>(() => undefined));
    const t0 = Date.now();
    await d.drain(120);
    assert.ok(Date.now() - t0 < 1_000);
    const got = await stuck;
    assert.deepEqual([got.isError, said(got)], [true, unknown("actors_send")]); // (never dropped)
  });

  it("cuts a wait short as the platform stops: an ordinary answer, where each one is, and to call again", async () => {
    const d = new Drain();
    const f = waiting();
    const long = d.enter("actors_wait", () =>
      d.long(f.ask, "actors_wait", { refs: ["c2"], seconds: 240 }, false, "seconds"),
    );
    await sleep(20);
    await d.drain(5_000);
    const got = await long;
    assert.equal(got.isError, false);
    assert.equal(said(got), `${JSON.stringify(NOT_DONE)}\n${cutShort("actors_wait")}`);
    assert.equal(f.asked[0].aborted(), true); // (cancelled at the agent service)
    assert.equal(f.asked[1].args.seconds, 0); // (where each one is, asked at once)
  });

  it("says the words alone where where each one is cannot be told in time", async () => {
    const d = new Drain();
    const hangs: Ask = (_op, args, signal) =>
      new Promise((_done, fail) => {
        if (args.seconds !== 0) signal?.addEventListener("abort", () => fail(new Error("cancelled")));
      });
    const long = d.long(hangs, "actors_wait", { refs: ["c2"], seconds: 240 }, false, "seconds");
    await sleep(20);
    const t0 = Date.now();
    await d.drain(10);
    const got = await long;
    assert.equal(said(got), cutShort("actors_wait"));
    assert.match(cutShort("actors_wait"), /wait a few seconds, not calling at once, then call actors_wait again/);
    assert.ok(Date.now() - t0 >= WHERE_WAIT - 100);
  });

  it("answers a wait whose agent service went under it as cut short, not an error", async () => {
    const d = new Drain();
    let n = 0;
    const lost: Ask = (_op, args) =>
      n++ === 0
        ? Promise.reject(Object.assign(new Error("the connection to galaxia.sock ended"), { kind: "lost" }))
        : Promise.resolve(args.seconds === 0 ? NOT_DONE : DONE);
    const got = await d.long(lost, "actors_wait", { refs: ["c2"], seconds: 240 }, false, "seconds");
    assert.equal(got.isError, false);
    assert.equal(said(got), `${JSON.stringify(NOT_DONE)}\n${cutShort("actors_wait")}`);
  });

  it("says a wait the agent service ended as it stopped (its `cut`) cut short", async () => {
    const d = new Drain();
    const f = waiting();
    const long = d.long(f.ask, "actors_wait", { refs: ["c2"], seconds: 240 }, false, "seconds");
    await sleep(10);
    const ended = { ...NOT_DONE, cut: "its agent service stopped" };
    f.answer(ended);
    assert.equal(said(await long), `${JSON.stringify(ended)}\n${cutShort("actors_wait")}`);
  });

  it("answers as before otherwise: done, plain; bounded at WAIT_MOST with one not done, saying so", async () => {
    const d = new Drain();
    const f = waiting();
    const done = d.long(f.ask, "actors_wait", { refs: ["c2"], seconds: 30 }, false, "seconds");
    await sleep(10);
    f.answer(DONE);
    assert.equal(said(await done), JSON.stringify(DONE));
    const g = waiting();
    const capped = d.long(g.ask, "actors_wait", { refs: ["c2"], seconds: WAIT_MOST }, true, "seconds");
    await sleep(10);
    g.answer(NOT_DONE);
    assert.equal(said(await capped), `${JSON.stringify(NOT_DONE)}\n${waitedMost("actors_wait", WAIT_MOST)}`);
  });

  it("leaves a wait whose caller went (its signal) cancelled, as before, and a refusal the agent layer's error", async () => {
    const d = new Drain();
    const f = waiting();
    const gone = new AbortController();
    const long = d.long(f.ask, "actors_wait", { refs: ["c2"], seconds: 240 }, false, "seconds", gone.signal);
    await sleep(10);
    gone.abort();
    assert.equal((await long).isError, true); // (the agent layer's word for it, as before: none reads it)
    assert.equal(f.asked.length, 1); // (nothing asked again)
    const refused: Ask = () => Promise.reject(Object.assign(new Error("c9: no such actor"), { kind: "not_found" }));
    const got = await d.long(refused, "actors_wait", { refs: ["c9"], seconds: 5 }, false, "seconds");
    assert.deepEqual([got.isError, said(got)], [true, "c9: no such actor"]);
  });
});
