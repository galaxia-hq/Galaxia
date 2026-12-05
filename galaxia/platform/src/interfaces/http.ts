// What a part's routes are made of (connections/http/ serves them: DESIGN.md, step 15, section 2's `Http`): a request
// as a route reads it, its answer, and the routes a part registers.

/** A request as a route reads it. */
export interface Req {
  method: string;
  /** its path, %-decoded as ASGI's `path` is, its leading slashes made one */
  path: string;
  /** the query as the page's routes read it: the first value of each name, a value left blank no value */
  query: Record<string, string>;
  /** its headers, lower case, one value each */
  headers: Record<string, string>;
  /** the path's named pieces */
  params: Record<string, string>;
  /** its body, read (a write's alone; GET: empty) */
  body: Buffer;
  /** the port it came in on */
  port: number;
  /** the address it came from */
  client: string;
  /** aborted once its client hangs up before it is answered (the page's own origin's routes: connections/http/) */
  gone?: AbortSignal;
}

/** An answer to a request: its status, its headers (lower case), its body -- or, `stream`, a body sent piece by piece
 * as each comes (server-sent events, a chunked body), `close()` once it is over however (the other side gone too); or,
 * `file`, a file on disk served as it is, its ranges as asked for (Starlette's FileResponse:
 * connections/http/ranges.ts). */
export interface Res {
  status: number;
  headers: Record<string, string>;
  body: Buffer;
  stream?: { pieces: AsyncIterable<Uint8Array>; close?: () => void };
  file?: { path: string; mediaType: string; filename: string | null; disposition: "inline" | "attachment" };
}

/** A request to an app's backend's routes, on its own origin (/api/<path>, any method), as connections/http/ hands it
 * to apps/:
 * its own-origin checks made (connections/http/'s), its body read. */
export interface AppApiRequest {
  app: string;
  method: string;
  /** what follows /api/ (its path %-decoded) */
  path: string;
  /** the query as it came (undecoded) */
  query: string;
  headers: Record<string, string>;
  body: Buffer;
  /** the address it came from */
  client: string;
  /** the platform's own port (its answers framed by its page) */
  port: number;
}

export type Handler = (req: Req) => Res | Promise<Res>;

/** The routes of the platform's own origin, which a part adds its own to: each its owner's. */
export interface Routes {
  add(methods: string | readonly string[], path: string, handler: Handler, owner: string): void;
}
