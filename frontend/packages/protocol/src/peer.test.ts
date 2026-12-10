// A peer answering with streams, both ways: what an app's backend in Node (and, step 15, a server in TypeScript) answers
// with -- a call answered by a stream of items, cancelled by the asker; the asker's own items on it (protocol.echo, the
// desktop link); events; a call whose answer may be either.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { failure, Peer, Streamed, type Incoming, type Message } from "./index.ts";

const tick = () => new Promise((r) => setTimeout(r, 0));

function pair(
  serve?: (call: string, args: Record<string, unknown>, inc: Incoming) => Promise<unknown>,
  first: 1 | 2 = 1,
) {
  const sent: Message[] = [];
  const told: [string, Record<string, unknown>][] = [];
  let open = true;
  const peer = new Peer({
    send: (m) => sent.push(m),
    open: () => open,
    first,
    what: "the app's connection",
    serve,
    event: (name, args) => told.push([name, args]),
  });
  return { peer, sent, told, close: () => (open = false) };
}

describe("a peer answering with streams", () => {
  it("answers a Streamed with its items, then its end; a failure in them ends it failed", async () => {
    const { peer, sent } = pair(async (call) => {
      if (call === "three") return new Streamed([1, 2, 3]);
      return new Streamed(
        (async function* () {
          yield "a";
          throw failure("refused", "no more");
        })(),
      );
    });
    peer.take({ id: 2, call: "three", args: {} });
    peer.take({ id: 4, call: "broken", args: {} });
    await tick();
    assert.deepEqual(
      sent.filter((m) => m.reply === 2 || m.stream === 2),
      [
        { reply: 2, stream: true },
        { stream: 2, item: 1 },
        { stream: 2, item: 2 },
        { stream: 2, item: 3 },
        { stream: 2, end: true },
      ],
    );
    assert.deepEqual(
      sent.filter((m) => m.reply === 4 || m.stream === 4),
      [
        { reply: 4, stream: true },
        { stream: 4, item: "a" },
        { stream: 4, error: "refused", message: "broken: no more" },
      ],
    );
  });

  it("stops a stream the asker cancels, telling its producer", async () => {
    let stopped = false,
      release: () => void = () => {};
    const { peer, sent } = pair(async () => {
      async function* items() {
        yield 1;
        await new Promise<void>((r) => (release = r));
        yield 2;
      }
      return new Streamed(items(), () => {
        stopped = true;
        release();
      });
    });
    peer.take({ id: 2, call: "ticks", args: {} });
    await tick();
    peer.take({ cancel: 2 });
    await tick();
    assert.ok(stopped);
    assert.deepEqual(sent, [
      { reply: 2, stream: true },
      { stream: 2, item: 1 },
    ]); // nothing after the cancel
  });

  it("echoes the asker's own items on protocol.echo, bytes too, until it ends them", async () => {
    const { peer, sent } = pair();
    peer.take({ id: 2, call: "protocol.echo", args: {} });
    await tick();
    const raw = new Uint8Array([0, 255]);
    peer.take({ stream: 2, item: { n: 1 } });
    peer.take({ stream: 2, item: raw });
    await tick();
    peer.take({ stream: 2, end: true });
    await tick();
    assert.deepEqual(sent, [
      { reply: 2, stream: true },
      { stream: 2, item: { n: 1 } },
      { stream: 2, item: raw },
      { stream: 2, end: true },
    ]);
  });

  it("cancels what it answers as the connection goes, and says nothing to a side gone", async () => {
    let cancelled = false;
    const { peer, sent, close } = pair(async (_call, _args, inc) => {
      void inc.whenCancelled.then(() => (cancelled = true));
      return new Promise(() => {}); // never answered
    });
    peer.take({ id: 2, call: "tool", args: {} });
    await tick();
    close();
    peer.gone("its stdin closed");
    await tick();
    assert.ok(cancelled);
    assert.deepEqual(sent, []);
  });

  it("takes events in order", () => {
    const { peer, told } = pair();
    peer.take({ event: "a", args: { n: 1 } });
    peer.take({ event: "b" });
    assert.deepEqual(told, [
      ["a", { n: 1 }],
      ["b", {}],
    ]);
  });
});

describe("a peer asking for either", () => {
  it("is given a value, or a stream it sends its own items on", async () => {
    const { peer, sent } = pair(undefined, 2);
    const a = peer.request("open", { x: 1 });
    peer.take({ reply: 2, value: { title: "t" } });
    assert.deepEqual(await a, { value: { title: "t" } });
    const b = peer.request("native", {});
    peer.take({ reply: 4, stream: true });
    const got = await b;
    assert.ok("stream" in got);
    const items: unknown[] = [];
    got.stream.on((i) => items.push(i));
    peer.take({ stream: 4, item: "from the app" });
    peer.streamItem(got.id, "to the app");
    assert.deepEqual(sent.at(-1), { stream: 4, item: "to the app" });
    got.stream.close();
    assert.deepEqual(sent.at(-1), { cancel: 4 });
    assert.deepEqual(items, ["from the app"]);
  });

  it("holds what comes with the reply -- items, the end -- for the stream's first reader", async () => {
    const { peer } = pair(undefined, 2);
    const asked = peer.request("request", {});
    peer.take({ reply: 2, stream: true }); // all in one read of the pipe, before the answer is handed over
    peer.take({ stream: 2, item: { status: 200 } });
    peer.take({ stream: 2, item: "a" });
    peer.take({ stream: 2, end: true });
    const got = await asked;
    assert.ok("stream" in got);
    const items: unknown[] = [];
    for await (const i of got.stream) items.push(i);
    assert.deepEqual(items, [{ status: 200 }, "a"]);
  });
});

describe("a call cancelled by the asker's signal (2026-12-10)", () => {
  it("tells the other side {cancel: id} and fails cancelled while it waits; aborted after its answer, or never, nothing", async () => {
    const { peer, sent } = pair();
    const ctrl = new AbortController();
    const waiting = peer.request("tool", { tool: "wait" }, ctrl.signal);
    const [asked] = sent.filter((m) => m.call === "tool");
    ctrl.abort();
    await assert.rejects(
      waiting,
      (e: Error & { kind?: string }) => e.kind === "cancelled" && /tool: cancelled/.test(e.message),
    );
    assert.deepEqual(sent.at(-1), { cancel: asked.id });
    peer.take({ reply: asked.id, value: "late" }); // (an answer after the cancel: let go of)
    // answered first: a later abort sends nothing
    const later = new AbortController();
    const answered = peer.request("tool", { tool: "quick" }, later.signal);
    const quick = sent.at(-1) as Message;
    peer.take({ reply: quick.id, value: { content: [] } });
    assert.deepEqual(await answered, { value: { content: [] } });
    const before = sent.length;
    later.abort();
    await tick();
    assert.equal(sent.length, before);
    // never aborted, and no signal at all: as before
    const plain = peer.request("tool", { tool: "plain" });
    const p = sent.at(-1) as Message;
    peer.take({ reply: p.id, value: 1 });
    assert.deepEqual(await plain, { value: 1 });
    // aborted before it is asked: cancelled at once, told
    const gone = new AbortController();
    gone.abort();
    await assert.rejects(
      peer.request("tool", {}, gone.signal),
      (e: Error & { kind?: string }) => e.kind === "cancelled",
    );
    assert.ok("cancel" in (sent.at(-1) as Message));
  });

  it("answering, sees the asker's cancel of a plain call as its Incoming's cancelled", async () => {
    let seen: Incoming | null = null;
    const { peer } = pair(async (_call, _args, inc) => {
      seen = inc;
      await inc.whenCancelled;
      return "stopped";
    });
    peer.take({ id: 2, call: "tool", args: {} });
    await tick();
    assert.equal((seen as Incoming | null)?.cancelled, false);
    peer.take({ cancel: 2 });
    await tick();
    assert.equal((seen as Incoming | null)?.cancelled, true);
  });
});
