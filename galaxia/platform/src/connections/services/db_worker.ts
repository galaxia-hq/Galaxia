/**
 * The database service's client's worker (db_client.ts; DESIGN.md, step 38): the thread that holds the platform's
 * connection to the service while the platform's own thread waits for each answer. Its code is this function's text --
 * run as a worker of `eval` (db_client.ts's Bridge), so the platform's one bundled file carries it -- and so it reaches
 * nothing of its module: Node's own modules by process.getBuiltinModule, no import or require for a bundler to move.
 */
/** The worker's code: plain JavaScript, made from this function's text (so the platform's one bundle carries it). It
 * holds one connection to the service -- utils/rpc's frames: a header line of JSON, then `bytes` raw bytes; a `hello`
 * first -- and answers each {id, op, args} posted to it on `port`, then counts `signal` up and wakes the caller. */
export function workerMain(): void {
  // (Node's own modules by process.getBuiltinModule: no import or require for a bundler to move out of this text)
  const { parentPort, workerData } = process.getBuiltinModule("node:worker_threads");
  const net = process.getBuiltinModule("node:net");
  const { signal, port, socket, interfaceName, version, helloMs } = workerData;
  let sock: import("node:net").Socket | null = null;
  let ready: Promise<void> | null = null;
  let buf: Buffer<ArrayBufferLike> = Buffer.alloc(0);
  let next = 1;
  const waiting = new Map<number, { ok: (v: unknown) => void; fail: (e: unknown) => void }>();

  function lost(why: string): void {
    sock = null;
    ready = null;
    for (const w of waiting.values()) w.fail({ lost: why });
    waiting.clear();
  }

  function read(): void {
    for (;;) {
      const nl = buf.indexOf(10);
      if (nl < 0) return;
      const header = JSON.parse(buf.subarray(0, nl).toString("utf8"));
      const size = typeof header.bytes === "number" ? header.bytes : 0;
      if (buf.length < nl + 1 + size) return;
      const body = buf.subarray(nl + 1, nl + 1 + size);
      buf = buf.subarray(nl + 1 + size);
      const w = waiting.get(header.id);
      if (!w) continue;
      waiting.delete(header.id);
      if (header.error !== undefined)
        w.fail({ error: header.error, message: header.message, details: header.details || {} });
      else w.ok(size ? JSON.parse(body.toString("utf8")) : null);
    }
  }

  function ask(op: string, args: unknown): Promise<unknown> {
    const s = sock;
    if (!s) return Promise.reject({ lost: "not connected" });
    const id = next++;
    const body = Buffer.from(JSON.stringify(args ?? {}), "utf8");
    return new Promise((ok, fail) => {
      waiting.set(id, { ok, fail });
      s.write(`${JSON.stringify({ id, op, bytes: body.length })}\n`);
      s.write(body);
    });
  }

  function connect(): Promise<void> {
    if (ready) return ready;
    ready = new Promise<void>((ok, fail) => {
      const s = net.createConnection(socket);
      let opened = false;
      s.on("connect", () => {
        opened = true;
        sock = s;
        const late = setTimeout(() => {
          s.destroy();
          fail({ down: `no answer to its hello in ${helloMs} ms` });
        }, helloMs);
        ask("hello", { protocol: 1, interface: interfaceName, version }).then(
          () => {
            clearTimeout(late);
            ok();
          },
          (e: { message?: string; lost?: string }) => {
            clearTimeout(late);
            s.destroy();
            fail({ down: e.message || e.lost || "its hello refused" });
          },
        );
      });
      s.on("data", (d: Buffer) => {
        buf = buf.length ? Buffer.concat([buf, d]) : d;
        read();
      });
      s.on("error", (e: Error) => {
        if (!opened) {
          ready = null;
          fail({ down: e.message });
        }
      });
      s.on("close", () => {
        buf = Buffer.alloc(0);
        lost("the connection ended");
      });
    });
    return ready;
  }

  parentPort?.on("message", async (msg: { id: number; op: string; args: unknown; timeoutMs: number }) => {
    let out: Record<string, unknown>;
    try {
      await connect();
      let timer: NodeJS.Timeout | undefined;
      const answer = await Promise.race([
        ask(msg.op, msg.args),
        new Promise((_, fail) => {
          timer = setTimeout(() => fail({ lost: `no answer in ${msg.timeoutMs} ms` }), msg.timeoutMs);
        }),
      ]);
      clearTimeout(timer);
      out = { id: msg.id, value: answer };
    } catch (e) {
      out = { id: msg.id, ...(e && typeof e === "object" ? e : { lost: String(e) }) };
    }
    port.postMessage(out);
    Atomics.add(signal, 0, 1);
    Atomics.notify(signal, 0);
  });
}
