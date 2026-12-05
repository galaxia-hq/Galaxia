// (DESIGN.md, step 28) A connected app's way to Galaxia, as galaxia_app's dial.py is a Python one's: where Galaxia is,
// what the app says it is, and a WebSocket to `/apps/connect` carrying the protocol's messages (a text message each, its
// bytes the next one, binary) -- a PipeLike the Session runs over as over a pipe.
//
//   address(url)          `url`, else GALAXIA_URL, else `url` in $GALAXIA_HOME/run/address.json (GALAXIA_HOME set: that
//                         home's alone), else in ~/.galaxia/run/address.json; null: none found
//   manifestData(given)   its app.toml's data: `given` (the data, an app.toml or its folder), else GALAXIA_MANIFEST's,
//                         else ./app.toml
//   openSocket(address)   the socket, open -> a SocketPipe; rejected: Galaxia not reached, or it refused
//   closedPipe(why)       a pipe of no connection: the session's before it first connects
import { failure, pack, unpack, type Message } from "@galaxia/protocol";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { parse } from "smol-toml";
import { GalaxiaError } from "./errors.ts";
import type { PipeLike } from "./pipe.ts";

export const PATH = "/apps/connect";
export const URL_ENV = "GALAXIA_URL";
export const HOME_ENV = "GALAXIA_HOME";
export const MANIFEST_ENV = "GALAXIA_MANIFEST";
export const GROUP_ENV = "GALAXIA_GROUP";
export const PLACE_ENV = "GALAXIA_PLACE";
/** what a process an app runs inherits: the app's name -- a child of an app's is no app of its own */
export const CHILD_ENV = "GALAXIA_APP_PARENT";
/** ms before connecting again, its connection lost: the first, the most */
export const AGAIN = [1000, 30_000];

/** Galaxia's home: GALAXIA_HOME, else ~/.galaxia. */
export const homeOf = (): string => process.env[HOME_ENV] || path.join(os.homedir(), ".galaxia");

/** Where Galaxia is (module doc). */
export function address(url?: string | null): string | null {
  if (url) return url.replace(/\/+$/, "");
  if (process.env[URL_ENV]) return String(process.env[URL_ENV]).replace(/\/+$/, "");
  try {
    const said = JSON.parse(fs.readFileSync(path.join(homeOf(), "run", "address.json"), "utf8")) as { url?: unknown };
    return typeof said.url === "string" && said.url ? said.url.replace(/\/+$/, "") : null;
  } catch {
    return null;
  }
}

/** The app's app.toml's data (module doc). GalaxiaError "invalid": none, or not TOML. */
export function manifestData(given?: string | Record<string, unknown> | null): Record<string, unknown> {
  if (given && typeof given === "object") return { ...given };
  const where = String(given || process.env[MANIFEST_ENV] || process.cwd());
  let file = where;
  try {
    if (fs.statSync(where).isDirectory()) file = path.join(where, "app.toml");
  } catch {
    // (a file's path that isn't there: said below)
  }
  let text: string;
  try {
    text = fs.readFileSync(file, "utf8");
  } catch {
    throw new GalaxiaError(
      `no app.toml to say who this app is (${file}): run it in its folder, or give connect() its manifest (or ${MANIFEST_ENV})`,
      "invalid",
    );
  }
  try {
    return parse(text) as Record<string, unknown>;
  } catch (e) {
    throw new GalaxiaError(`${file}: ${(e as Error).message}`, "invalid");
  }
}

/** The protocol over a WebSocket's whole messages (module doc). */
export class SocketPipe implements PipeLike {
  readonly what: string;
  readonly closed: Promise<string>;
  #ws: WebSocket;
  #open = true;
  #why = "";
  #lost: (why: string) => void = () => {};
  #held: Message[] = [];
  #take: ((m: Message) => void) | null = null;
  #first: ((m: Message | null) => void) | null = null;
  #waiting: Record<string, unknown> | null = null;

  constructor(ws: WebSocket, what: string) {
    this.what = what;
    this.#ws = ws;
    this.closed = new Promise((resolve) => {
      this.#lost = resolve;
    });
    ws.binaryType = "arraybuffer";
    ws.addEventListener("message", (ev: MessageEvent) => this.#got(ev.data));
    ws.addEventListener("close", () => this.close("the other side ended"));
    ws.addEventListener("error", () => this.close("the connection failed"));
  }

  get isOpen(): boolean {
    return this.#open;
  }
  get why(): string {
    return this.#why;
  }

  #got(data: unknown): void {
    if (!this.#open) return;
    if (this.#waiting) {
      const m = this.#waiting;
      this.#waiting = null;
      if (data instanceof ArrayBuffer) return this.#deliver(unpack(m as never, new Uint8Array(data)) as Message);
      return this.close("the other side broke the protocol: bytes expected");
    }
    if (typeof data !== "string") return this.close("the other side broke the protocol: bytes with no message");
    let m: Record<string, unknown>;
    try {
      m = JSON.parse(data) as Record<string, unknown>;
    } catch {
      return this.close("the other side broke the protocol: not JSON");
    }
    const n = m.bytes;
    delete m.bytes;
    if (typeof n === "number" && n > 0) this.#waiting = m;
    else this.#deliver((data.includes('"$bytes"') ? unpack(m as never, new Uint8Array(0)) : m) as Message);
  }

  #deliver(m: Message): void {
    if (this.#first) {
      const f = this.#first;
      this.#first = null;
      return f(m);
    }
    if (this.#take) this.#take(m);
    else this.#held.push(m);
  }

  send(m: Message): void {
    if (!this.#open) throw failure("gone", `${this.what} is closed (${this.#why})`);
    const [value, blob] = pack(m as never) as [Record<string, unknown>, Uint8Array | null];
    if (blob && blob.length) value.bytes = blob.length;
    this.#ws.send(JSON.stringify(value));
    if (blob && blob.length) this.#ws.send(blob);
  }

  ready(): Promise<void> | null {
    return null; // (a socket's: its messages queued in order)
  }

  first(): Promise<Message | null> {
    if (this.#held.length) return Promise.resolve(this.#held.shift() as Message);
    if (!this.#open) return Promise.resolve(null);
    return new Promise((resolve) => {
      this.#first = resolve;
      void this.closed.then(() => {
        if (this.#first === resolve) {
          this.#first = null;
          resolve(null);
        }
      });
    });
  }

  each(fn: (m: Message) => void): void {
    this.#take = fn;
    for (const m of this.#held.splice(0)) fn(m);
  }

  close(why = "closed"): void {
    if (!this.#open) return;
    this.#open = false;
    this.#why = why;
    try {
      this.#ws.close(1000);
    } catch {
      // (closed already)
    }
    this.#lost(why);
  }
}

/** The socket to Galaxia at `where`, open (module doc). */
export function openSocket(where: string, what: string): Promise<SocketPipe> {
  const url = where.replace(/^http/, "ws") + PATH;
  return new Promise((resolve, reject) => {
    let ws: WebSocket;
    try {
      ws = new WebSocket(url);
    } catch (e) {
      return reject(e as Error);
    }
    const pipe = new SocketPipe(ws, what);
    ws.addEventListener("open", () => resolve(pipe), { once: true });
    void pipe.closed.then((why) => reject(new Error(why)));
  });
}

/** A pipe of no connection (module doc): calls over it fail "gone", saying `why`. */
export function closedPipe(why: string, what: string): PipeLike {
  return {
    what,
    closed: Promise.resolve(why),
    isOpen: false,
    why,
    send: () => {
      throw failure("gone", `${what}: ${why}`);
    },
    ready: () => null,
    first: () => Promise.resolve(null),
    each: () => {},
    close: () => {},
  };
}
