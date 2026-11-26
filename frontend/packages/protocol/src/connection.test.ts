// A connection over a WebSocket (connection.ts), on a socket the test plays: the hellos, a message's bytes in the frame
// after it both ways, a refusal, and the connection opened again as it goes -- 1 s, then twice as long each try, at
// most 10 s -- the calls it carried failed, a call made while it opens waiting for it.
import assert from "node:assert/strict";
import { describe, it, mock } from "node:test";
import { Connection, PROTOCOL, type SocketLike } from "./index.ts";

const tick = () => new Promise((r) => setImmediate(r));

class FakeSocket implements SocketLike {
  readyState = 0;
  binaryType = "blob";
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  sent: (string | Uint8Array)[] = [];
  constructor() {
    queueMicrotask(() => {
      this.readyState = 1;
      this.onopen?.();
    });
  }
  send(data: string | Uint8Array) {
    this.sent.push(data);
  }
  close() {
    this.readyState = 3;
    this.onclose?.();
  }
  /** A message from the server, its bytes (`blob`) in the frame after it. */
  tell(m: Record<string, unknown>, blob?: Uint8Array) {
    this.onmessage?.({ data: JSON.stringify(blob ? { ...m, bytes: blob.length } : m) });
    if (blob) this.onmessage?.({ data: blob.buffer.slice(blob.byteOffset, blob.byteOffset + blob.length) });
  }
  hello(more: Record<string, unknown> = {}) {
    this.tell({ hello: { protocol: PROTOCOL, calls: ["agents.type"], conn: "k1", ...more } });
  }
  messages() {
    return this.sent.filter((s) => typeof s === "string").map((s) => JSON.parse(s as string));
  }
}

function made(more: Partial<ConstructorParameters<typeof Connection>[0]> = {}) {
  const sockets: FakeSocket[] = [];
  const said: string[] = [];
  const c = new Connection({
    socket: () => {
      const s = new FakeSocket();
      sockets.push(s);
      return s;
    },
    library: "test",
    what: "the test's connection",
    opened: (id) => void said.push(`opened ${id}`),
    failed: (e) => void said.push(`failed ${e.message}`),
    gone: () => void said.push("gone"),
    ...more,
  });
  return { c, sockets, said };
}

describe("a connection", () => {
  it("exchanges hellos, then carries calls both ways, bytes after their message", async () => {
    const served: unknown[] = [];
    const { c, sockets, said } = made({ serve: async (call, args) => void served.push([call, args]) });
    const started = c.start();
    await tick();
    const s = sockets[0];
    assert.deepEqual(s.messages(), [{ hello: { protocol: PROTOCOL, library: "test" } }]);
    s.hello();
    await started;
    assert.deepEqual([c.isOpen, c.id, c.calls, said], [true, "k1", ["agents.type"], ["opened k1"]]);
    const typed = c.ask("agents.type", { channel: "c1", data: new Uint8Array([104, 105]) });
    const [call, blob] = s.sent.slice(-2);
    assert.deepEqual(JSON.parse(call as string), {
      id: 1,
      call: "agents.type",
      args: { channel: "c1", data: { $bytes: [0, 2] } },
      bytes: 2,
    });
    assert.deepEqual(blob, new Uint8Array([104, 105]));
    s.tell({ reply: 1, value: null });
    assert.equal(await typed, null);
    const items: unknown[] = [];
    c.stream("agents.terminal", { channel: "c1" }).on((i) => items.push(i));
    await tick();
    s.tell({ reply: 3, stream: true });
    s.tell({ stream: 3, item: { data: { $bytes: [0, 3] }, at: 3 } }, new Uint8Array([1, 2, 3]));
    assert.deepEqual(items, [{ data: new Uint8Array([1, 2, 3]), at: 3 }]);
    s.tell({ id: 2, call: "panel_tool", args: { tool: "t" } });
    await tick();
    assert.deepEqual(served, [["panel_tool", { tool: "t" }]]);
    assert.deepEqual(s.messages().at(-1), { reply: 2, value: null });
  });

  it("is refused by the server's hello, and tried again", async () => {
    const { c, sockets, said } = made();
    const started = c.start();
    await tick();
    sockets[0].tell({ hello: { protocol: PROTOCOL, refused: "no such instance" } });
    await started;
    assert.deepEqual(said, ["failed no such instance"]);
    c.close();
  });

  it("opens again after it goes, its calls failed, waiting longer each try", async () => {
    mock.timers.enable({ apis: ["setTimeout"] });
    try {
      const { c, sockets, said } = made();
      const started = c.start();
      await tick();
      sockets[0].hello();
      await started;
      const waiting = c.ask("agents.state", { channel: "c1" });
      sockets[0].close(); // the server restarted
      assert.equal(((await waiting.catch((e) => e)) as { kind: string }).kind, "gone");
      assert.equal(((await c.ask("agents.state", {}).catch((e) => e)) as { kind: string }).kind, "gone"); // closed
      assert.deepEqual(said, ["opened k1", "gone"]);
      const tries = async (ms: number) => {
        mock.timers.tick(ms);
        await tick();
        return sockets.length;
      };
      assert.equal(await tries(999), 1);
      assert.equal(await tries(1), 2); // after 1 s
      sockets[1].close(); // refused
      await tick();
      assert.equal(await tries(1999), 2);
      assert.equal(await tries(1), 3); // after 2 s
      const meanwhile = c.ask("agents.state", { channel: "c1" }); // made while it opens: waits for it
      sockets[2].hello({ conn: "k2" });
      await tick();
      const asked = sockets[2].messages().at(-1);
      assert.equal(asked.call, "agents.state");
      sockets[2].tell({ reply: asked.id, value: { status: "idle" } });
      assert.deepEqual(await meanwhile, { status: "idle" });
      assert.deepEqual([c.id, said.at(-1)], ["k2", "opened k2"]);
      c.close();
      assert.equal(await tries(20000), 3); // closed for good: not tried again
    } finally {
      mock.timers.reset();
    }
  });
});
