// A call answered by a stream: its items as they come, until either side ends it (a GalaxiaStream, galaxia.d.ts).

/** A call's answer that comes as a stream of items, until either side ends it. */
export interface GalaxiaStream<T> extends AsyncIterable<T> {
  /** Each item, as it comes, given to `fn` too. */
  on(fn: (item: T) => void): GalaxiaStream<T>;
  /** Ended from this side. */
  close(): void;
  /** Settled once it has ended, either side ending it; with why the other side ended it, if it failed. */
  readonly done: Promise<Error | null>;
}

/** What starts a stream: given `item` (one came) and `end` (it ended, failed or not: whether it was still going), it
 * returns what stops it from this side, if anything. */
export type StreamStart<T> = (
  item: (v: T) => void,
  end: (error: Error | null) => boolean,
) => (() => void) | null | void;

/** An error thrown where nothing waits for it, apart: one listener's error stops none of the rest. */
export const raiseApart = (e: unknown): void => {
  setTimeout(() => {
    throw e;
  });
};

/** A stream, its items given by `start`'s `item` until its `end`: to each listener (`on`), and to each `for await`. */
export function makeStream<T>(start: StreamStart<T>): GalaxiaStream<T> {
  const each = new Set<(v: T) => void>();
  const queues = new Set<{ items: T[]; wake: (() => void) | null }>();
  let ended = false,
    failedWith: Error | null = null,
    settle: (e: Error | null) => void = () => {};
  const done = new Promise<Error | null>((resolve) => {
    settle = resolve;
  });
  let stop: (() => void) | null = null;
  const s: GalaxiaStream<T> = {
    on(fn) {
      if (typeof fn === "function") each.add(fn);
      return s;
    },
    close() {
      if (end(null) && stop) stop();
    },
    get done() {
      return done;
    },
    [Symbol.asyncIterator]() {
      const q: { items: T[]; wake: (() => void) | null } = { items: [], wake: null };
      queues.add(q);
      const next = (): Promise<IteratorResult<T>> => {
        if (q.items.length) return Promise.resolve({ value: q.items.shift() as T, done: false });
        if (ended) {
          queues.delete(q);
          return failedWith ? Promise.reject(failedWith) : Promise.resolve({ value: undefined, done: true });
        }
        return new Promise((resolve) => {
          q.wake = () => {
            q.wake = null;
            resolve(next());
          };
        });
      };
      return {
        next,
        return() {
          queues.delete(q);
          s.close();
          return Promise.resolve({ value: undefined, done: true });
        },
      };
    },
  };
  function item(v: T) {
    if (ended) return;
    for (const fn of each) {
      try {
        fn(v);
      } catch (e) {
        raiseApart(e);
      }
    }
    for (const q of queues) {
      q.items.push(v);
      if (q.wake) q.wake();
    }
  }
  function end(error: Error | null): boolean {
    if (ended) return false;
    ended = true;
    failedWith = error || null;
    settle(failedWith);
    for (const q of queues) if (q.wake) q.wake();
    return true;
  }
  stop = start(item, end) || null;
  return s;
}
