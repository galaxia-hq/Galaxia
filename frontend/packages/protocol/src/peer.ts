// One end of a connection that speaks galaxia_interface's protocol (protocol.py) -- an app's backend over its stdin and
// stdout, a panel over its WebSocket (/_galaxia/ws) -- once its hellos are exchanged: requests and replies both ways,
// each by its id (this side's odd, or even), streams of items, a stream cancelled, every call and stream failed as the
// connection goes. What carries the messages (and their bytes: bytes.ts) is the transport's.
//
//   {id, call, args}                     a call: answered by {reply: id, value}, {reply: id, error: kind, message}, or
//                                        {reply: id, stream: true} then {stream: id, item}... and {stream: id} (its
//                                        end; with error and message, failed)
//   {cancel: id}                         a stream ended by the side that asked for it
import { failure, type GalaxiaError } from "./errors.ts";
import { makeStream, type GalaxiaStream } from "./stream.ts";

/** A message: its JSON, its bytes in place. */
export type Message = Record<string, unknown>;

/** What a stream's items go to, once its reply says it is one. */
export interface StreamTo {
  item: (v: unknown) => void;
  end: (error: Error | null) => boolean | void;
}

export interface PeerOptions {
  /** Sends a message to the other side. */
  send(message: Message): void;
  /** Whether the connection is open now: a call made while it is not fails at once ("gone"). */
  open(): boolean;
  /** This side's first id: 1, its ids odd (a panel's); 2, even. */
  first: 1 | 2;
  /** The connection, as a failure names it: "the panel's connection". */
  what?: string;
  /** A call of the other side's (a handler's), answered: its value, or a failure (its `kind`, "error" if none). */
  serve?(call: string, args: Record<string, unknown>): Promise<unknown>;
}

interface Waiting {
  resolve: (v: unknown) => void;
  reject: (e: Error) => void;
  stream: StreamTo | null;
}

export class Peer {
  readonly #o: PeerOptions;
  #seq: number;
  readonly #waiting = new Map<number, Waiting>();
  readonly #streams = new Map<number, StreamTo>();

  constructor(options: PeerOptions) {
    this.#o = options;
    this.#seq = options.first - 2;
  }

  /** A call to the other side: its id, and its answer -- or, `stream`, its items to `stream` once its reply says it is
   * one (the answer then null). `refuse`: a failure to give it instead of sending it, if any. */
  ask(
    name: string,
    args?: Record<string, unknown> | null,
    stream?: StreamTo | null,
    refuse?: () => GalaxiaError | null,
  ): { id: number; promise: Promise<unknown> } {
    const id = (this.#seq += 2);
    const promise = new Promise<unknown>((resolve, reject) => {
      const refused = refuse ? refuse() : null;
      if (refused) return reject(refused);
      if (!this.#o.open()) return reject(failure("gone", `${name}: ${this.#o.what || "the connection"} is closed`));
      this.#waiting.set(id, { resolve, reject, stream: stream || null });
      this.#o.send({ id, call: name, args: args || {} });
    });
    return { id, promise };
  }

  /** A call answered by a stream, as a GalaxiaStream: closed from this side, it is cancelled (if the connection is
   * still open). */
  stream<T = unknown>(
    name: string,
    args?: Record<string, unknown> | null,
    refuse?: () => GalaxiaError | null,
  ): GalaxiaStream<T> {
    return makeStream<T>((item, end) => {
      const { id, promise } = this.ask(name, args, { item: item as (v: unknown) => void, end }, refuse);
      promise.catch((e: Error) => end(e));
      return () => {
        this.#streams.delete(id);
        this.#waiting.delete(id);
        if (this.#o.open()) this.#o.send({ cancel: id });
      };
    });
  }

  /** A message from the other side: a reply, a stream's item or end, or a call of its own (served, and answered). */
  take(m: Message): void {
    if (m.reply !== undefined) {
      const id = Number(m.reply);
      const w = this.#waiting.get(id);
      if (!w) return;
      this.#waiting.delete(id);
      if (m.error) return w.reject(failure(String(m.error), m.message as string));
      if (m.stream && w.stream) this.#streams.set(id, w.stream);
      return w.resolve(m.stream ? null : m.value);
    }
    if (m.stream !== undefined) {
      const id = Number(m.stream);
      const s = this.#streams.get(id);
      if (!s) return;
      if ("item" in m) return void s.item(m.item);
      this.#streams.delete(id);
      return void s.end(m.error ? failure(String(m.error), m.message as string) : null);
    }
    if (m.id !== undefined && m.call) {
      const serve = this.#o.serve || (() => Promise.reject(failure("not_found", `${String(m.call)}: no such handler`)));
      serve(String(m.call), (m.args || {}) as Record<string, unknown>).then(
        (value) => this.#o.send({ reply: m.id, value: value === undefined ? null : value }),
        (e: { kind?: string; message?: string } | null) =>
          this.#o.send({ reply: m.id, error: (e && e.kind) || "error", message: String((e && e.message) || e) }),
      );
    }
  }

  /** The connection gone (`why`): each call waiting and each stream failed so ("gone"). */
  gone(why: string): void {
    const e = failure("gone", why);
    for (const w of this.#waiting.values()) w.reject(e);
    this.#waiting.clear();
    for (const s of this.#streams.values()) s.end(e);
    this.#streams.clear();
  }
}
