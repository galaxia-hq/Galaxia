// A large file's merges, off the event loop (DESIGN.md, step 15, section 8: "anything slow and synchronous now blocks
// every request ... moved to a worker thread if one takes over ~20 ms"; 15.7's "Left"): what a room's operation asks
// worked out on its way (@galaxia/livedocs' asks: a three-way merge, a text's edits, two lists of lines' opcodes --
// strings in, data out, no I/O) answered here, at once, where it is small, else by a worker thread, which the event
// loop does not wait for -- every other room's operations, the pages' and panels' calls, a home's read go on
// meanwhile; the room's own wait their turn (docs.ts's `queued`).
//
//   INLINE_MAX       the most characters an ask goes through answered at once (its texts' or lines' together: what its
//                    time grows with -- faster than they do where lines repeat: blank ones, a fence): a change on disk
//                    merged into a 66 KB file, its merge and its edits, measured at ~5 ms; DESIGN.md's 0.9 MB, ~65 ms
//                    of the ~105 ms its operation took on the event loop; 20,000 lines of prose's, 380 ms
//   SLOW_MS          an ask answered at once that took longer (a smaller file's diff that is costly all the same): its
//                    room's asks are the worker's from then on
//   Merges.answer    an ask answered: its value, or a promise of the worker's
//
// The worker is this module run again in a thread of its own (`new Worker(import.meta.filename)`: the platform's bundle
// in production, this file in the tests) with `workerData` saying so (WORKER): it answers each ask it is posted as
// @galaxia/livedocs answers it here, so the answer is the same either way. One worker, started on the first ask it is
// given, its asks answered in order; it keeps no process alive (unref'd while nothing is asked). One that fails (its
// thread's error, or its end) has what it was asked answered here instead, said on stderr; one started again for the
// next large ask -- after FAILS failures in a row, none: every ask answered here.
import { isMainThread, parentPort, Worker, workerData } from "node:worker_threads";
import { answer, size, type Ask } from "@galaxia/livedocs/asks";

export const INLINE_MAX = 200_000;
export const SLOW_MS = 20;
export const FAILS = 3;
/** what `workerData` says in the worker thread */
export const WORKER = "galaxia-docs-merges";

type Asked = { ask: Ask; ok: (value: unknown) => void };

export class Merges {
  /** the most characters an ask answered at once goes through (a test's less, or more) */
  inlineMax: number;
  /** an ask answered at once that took longer makes its room's the worker's (SLOW_MS; a test's less) */
  slowMs: number;
  #worker: Worker | null = null;
  #asked = new Map<number, Asked>();
  #next = 1;
  #fails = 0;
  #slow = new WeakSet<object>();
  readonly #say: (line: string) => void;

  constructor(o: { inlineMax?: number; slowMs?: number; say?: (line: string) => void } = {}) {
    this.inlineMax = o.inlineMax ?? INLINE_MAX;
    this.slowMs = o.slowMs ?? SLOW_MS;
    this.#say = o.say ?? ((line) => process.stderr.write(`${line}\n`));
  }

  /** `ask` -- of `room`'s operation -- answered: at once where it is small (and its room's asks have been quick), else
   * by the worker (module doc). */
  answer(ask: Ask, room: object | null = null): unknown {
    const big = size(ask) > this.inlineMax || (room !== null && this.#slow.has(room));
    if (!big || this.#fails >= FAILS) return this.here(ask, room);
    return new Promise((ok) => {
      const id = this.#next++;
      this.#asked.set(id, { ask, ok });
      const worker = this.#started();
      if (this.#asked.size === 1) worker.ref();
      worker.postMessage({ id, ask });
    });
  }

  /** How many asks the worker has not answered yet. */
  get waiting(): number {
    return this.#asked.size;
  }

  /** No more worker: what it was asked answered here. */
  close(): void {
    const worker = this.#worker;
    this.#worker = null;
    if (worker) void worker.terminate();
    this.#answerHere();
  }

  private here(ask: Ask, room: object | null): unknown {
    const start = performance.now();
    const got = answer(ask);
    if (room !== null && performance.now() - start >= this.slowMs) this.#slow.add(room);
    return got;
  }

  #started(): Worker {
    if (this.#worker) return this.#worker;
    const worker = new Worker(import.meta.filename, { workerData: { [WORKER]: true } });
    worker.unref();
    worker.on("message", (m: { id: number; value?: unknown; error?: string }) => {
      const asked = this.#asked.get(m.id);
      if (!asked) return;
      this.#asked.delete(m.id);
      if (!this.#asked.size) worker.unref();
      this.#fails = 0;
      // (an ask the worker could not answer: answered here, where its error is thrown as it would have been)
      if (m.error !== undefined) {
        try {
          asked.ok(answer(asked.ask));
        } catch (err) {
          asked.ok(Promise.reject(err));
        }
      } else asked.ok(m.value);
    });
    const failed = (why: string) => {
      if (this.#worker !== worker) return;
      this.#worker = null;
      this.#fails += 1;
      this.#say(`platform: the merges' worker ${why}: ${this.#asked.size} merge(s) made on the event loop instead`);
      this.#answerHere();
    };
    worker.on("error", (err) => failed(`failed (${err.message})`));
    worker.on("exit", (code) => failed(`ended (${code})`));
    this.#worker = worker;
    return worker;
  }

  /** What the worker was asked and did not answer, answered here, in order. */
  #answerHere(): void {
    const left = [...this.#asked.values()];
    this.#asked.clear();
    for (const asked of left) {
      try {
        asked.ok(answer(asked.ask));
      } catch (err) {
        asked.ok(Promise.reject(err));
      }
    }
  }
}

/** The worker's side: each ask posted answered, in order (module doc). */
function serve(): void {
  parentPort?.on("message", (m: { id: number; ask: Ask }) => {
    try {
      parentPort?.postMessage({ id: m.id, value: answer(m.ask) });
    } catch (err) {
      parentPort?.postMessage({ id: m.id, error: String((err as Error)?.message ?? err) });
    }
  });
}

if (!isMainThread && (workerData as Record<string, unknown> | null)?.[WORKER]) serve();
