// Answers as the page reads them, for every part's routes (application_layer/server/api/common.py's `send`, `answer`,
// `failure`, `not_found`, `_body`; its `Errors`: a route's failure as the page reads it -- HttpError):
// a body, its type as given (no charset added), not kept by the browser unless said; JSON as Python's json.dumps
// writes it (", " and ": ", every character past ASCII escaped, an integral float as JavaScript has it: a number is
// compared by value).

import type { Res } from "../protocols/http.ts";

export type { Res };

export const REFUSED = "only the platform's own page may do that";

/** A response as http.server's handler sent it: its type as given, not kept by the browser (`cache`). */
export function send(
  status: number,
  body: Buffer | string,
  kind: string,
  cache = "no-store",
  headers: Record<string, string> = {},
): Res {
  return {
    status,
    headers: { "content-type": kind, "cache-control": cache, ...headers },
    body: typeof body === "string" ? Buffer.from(body, "utf8") : body,
  };
}

/** JSON as json.dumps writes it. */
export function answer(value: unknown, status = 200): Res {
  return send(status, dumps(value), "application/json");
}

export function failure(status: number, message: string, more: Record<string, unknown> = {}): Res {
  return answer({ error: message, ...more }, status);
}

export function notFound(body = "not found"): Res {
  return send(404, body, "text/plain");
}

/** `value` as Python's json.dumps(value) writes it: ", " between items, ": " after a key, ASCII (each other character
 * its \uXXXX escape, a surrogate pair two). */
export function dumps(value: unknown): string {
  return write(value === undefined ? null : value);
}

function write(v: unknown): string {
  if (v === null || v === undefined) return "null";
  if (typeof v === "string") return ascii(JSON.stringify(v));
  if (typeof v === "number")
    return Number.isFinite(v) ? JSON.stringify(v) : v !== v ? "NaN" : v > 0 ? "Infinity" : "-Infinity";
  if (typeof v === "boolean") return v ? "true" : "false";
  if (Array.isArray(v)) return `[${v.map((x) => write(x === undefined ? null : x)).join(", ")}]`;
  if (typeof v === "object") {
    const parts: string[] = [];
    for (const [k, x] of Object.entries(v as Record<string, unknown>)) {
      if (x === undefined) continue;
      parts.push(`${ascii(JSON.stringify(k))}: ${write(x)}`);
    }
    return `{${parts.join(", ")}}`;
  }
  return "null";
}

function ascii(json: string): string {
  return json.replace(/[\u007f-￿]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);
}

/** A route's refusal: its status and its words, answered {"error": message, ...more} (common.py's Errors: a POST's
 * ValueError 400; any other failure 500 "<its type>: <its words>"). */
export class HttpError extends Error {
  readonly status: number;
  readonly more: Record<string, unknown>;

  constructor(status: number, message: string, more: Record<string, unknown> = {}) {
    super(message);
    this.name = "HttpError";
    this.status = status;
    this.more = more;
  }
}

/** A POST's body: a JSON object (common.py's `_body`), else an HttpError 400 -- an empty one too: "a JSON object,
 * please"; one not JSON, the JSON reader's own words. */
export function jsonBody(body: Buffer): Record<string, unknown> {
  if (!body.length) throw new HttpError(400, "a JSON object, please");
  let value: unknown;
  try {
    value = JSON.parse(body.toString("utf8"));
  } catch (err) {
    throw new HttpError(400, (err as Error).message);
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new HttpError(400, "a JSON object, please");
  return value as Record<string, unknown>;
}
