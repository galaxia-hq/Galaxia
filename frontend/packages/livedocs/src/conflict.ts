// What a room is made of (room.ts): how a conflict is settled, a file held, an actor's change put in; a refusal; the
// file a room edits (a Disk: the caller's I/O); one page's stream of it (Conn, its Queue); a conflict (Conflict) and
// whose it is (putBy); ranges of a text as ranges of its lines (lineRanges); an actor's mark.
import type { Range } from "./merge.ts";
import { lines as splitLines } from "./text.ts";

/** How a conflict is settled (`settle`). */
export const TAKES = ["mine", "theirs", "both", "edited"] as const;
/** How a page takes the file's changes on disk (`hold`), the least strict first: never asked about, asked about in the
 * conflict zone, each asked about. */
export const HOLDS = ["never", "zone", "ask"] as const;
/** How an actor's change is put in (`put`): at once, or held for the pages to accept. */
export const PUTS = ["live", "propose"] as const;

/** What the page is told: why a file cannot be listed, opened or saved. */
export class DocError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DocError";
  }
}

/** The file changed while it was read: read it again later. */
export class Changing extends Error {
  constructor() {
    super("the file changed while it was read");
    this.name = "Changing";
  }
}

/** What a file is known by, to tell it changed: its time, size and inode (the service's), compared whole. */
export type Signature = string;

/** The file a room edits: the caller's I/O. */
export interface Disk {
  /** its signature now; null: it does not exist (any other failure thrown) */
  signature(): Signature | null;
  /** its text and signature, read between two looks at it that agree: Changing thrown where they don't, DocError
   * where it is no text to edit (an OS error's words as Python's OSError says them) */
  read(): { text: string; sig: Signature };
  /** `text` written in place of the file, if its signature is still `expected` (null: it was missing) -> its new
   * signature; null, nothing written, where it changed since */
  write(text: string, expected: Signature | null): Signature | null;
}

/** One page's stream of a file: what it is sent (`queue`: [event, value], or null to end), its Yjs client id, its last
 * awareness update (its user and cursor), and how it takes the file's changes on disk (`hold`: HOLDS). */
export class Conn {
  readonly id: string;
  readonly client: number;
  readonly queue = new Queue<[string, Record<string, unknown>] | null>();
  aware: Uint8Array | null = null;
  hold: string;

  constructor(id: string, client: number, hold = "zone") {
    this.id = id;
    this.client = client;
    this.hold = hold;
  }
}

/** A queue a stream takes from: put at once, taken as it comes. */
export class Queue<T> {
  readonly #items: T[] = [];
  readonly #waiting: ((item: T) => void)[] = [];

  put(item: T): void {
    const w = this.#waiting.shift();
    if (w) w(item);
    else this.#items.push(item);
  }

  /** The next item, now (undefined: none). */
  takeNow(): T | undefined {
    return this.#items.shift();
  }

  /** The next item, as it comes. */
  take(): Promise<T> {
    if (this.#items.length) return Promise.resolve(this.#items.shift() as T);
    return new Promise((resolve) => this.#waiting.push(resolve));
  }

  get size(): number {
    return this.#items.length;
  }
}

/** Lines the pages and the file on disk both changed, differently, or that the file changed in the conflict zone
 * (`zone`), or anywhere while a page asks first (`asked`): the pages' kept in the document -- from `start` to `end`,
 * moved with each edit (Room's #move) -- and the file's (`theirs`, over `base`), until a page settles it. Or an
 * actor's change put in through an app, not taken in until a page says -- its lines (`theirs`) in place of these
 * (`agent`: who the app said, with `put` and `why`: "approve", a proposal; "zone", lines the pages are editing). */
export class Conflict {
  readonly id: string;
  readonly at: number;
  readonly zone: boolean;
  readonly agent: Record<string, unknown> | null;
  /** when the file first changed these lines, unsettled */
  since: number;
  start: number;
  end: number;
  readonly base: string;
  readonly theirs: string;
  readonly asked: boolean;

  constructor(
    start: number,
    end: number,
    base: string,
    theirs: string,
    o: {
      zone?: boolean;
      since?: number | null;
      agent?: Record<string, unknown> | null;
      id?: string;
      asked?: boolean;
      now: number;
    },
  ) {
    this.id = o.id as string;
    this.at = o.now;
    this.zone = !!o.zone;
    this.agent = o.agent ?? null;
    this.since = o.since === undefined || o.since === null ? this.at : o.since;
    this.start = start;
    this.end = end;
    this.base = base;
    this.theirs = theirs;
    this.asked = !!o.asked;
  }
}

/** Python's truth of a JSON value. */
export function truthy(v: unknown): boolean {
  if (v === null || v === undefined || v === false || v === 0 || v === "") return false;
  if (Array.isArray(v)) return v.length > 0;
  if (typeof v === "object") return Object.keys(v as object).length > 0;
  return true;
}

/** Python's == of two JSON values. */
export function equal(x: unknown, y: unknown): boolean {
  if (x === y) return true;
  if (x === undefined) x = null;
  if (y === undefined) y = null;
  if (x === null || y === null || typeof x !== "object" || typeof y !== "object") return x === y;
  if (Array.isArray(x) !== Array.isArray(y)) return false;
  const kx = Object.keys(x as object);
  const ky = Object.keys(y as object);
  if (kx.length !== ky.length) return false;
  return kx.every(
    (k) => k in (y as object) && equal((x as Record<string, unknown>)[k], (y as Record<string, unknown>)[k]),
  );
}

/** Whether `c` is an actor's change put in through an app (Room.put) -- that actor's (`channel`), held why (`why`). */
export function putBy(c: Conflict, channel?: unknown, why?: string): boolean {
  const a = c.agent;
  return !!(
    a &&
    truthy(a.put) &&
    (channel === undefined || equal(a.channel, channel)) &&
    (why === undefined || equal(a.why, why))
  );
}

/** The ranges of `text` as ranges [start, end) of its lines: each line a range is on, or an empty range is at. */
export function lineRanges(text: string, ranges: readonly (readonly [number, number])[]): Range[] {
  const starts: number[] = [];
  let at = 0;
  for (const line of splitLines(text)) {
    starts.push(at);
    at += line.length;
  }
  if (!starts.length) return [];
  const right = (x: number) => {
    let lo = 0;
    let hi = starts.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (x < starts[mid]) hi = mid;
      else lo = mid + 1;
    }
    return lo;
  };
  return ranges.map(([a, b]) => [right(a) - 1, right(Math.max(a, b - 1))] as const);
}

/** [start, end, gatherer, channel] of lines an actor put in live (`put`). */
export type Mark = [number, number, unknown, unknown];
