// A page's texts sent once put back (AgentAPI's events, `spans`: step 36's 2b): in an event, a string of 64 characters
// or more found in its longest string is sent empty, and the page's `spans` say where it was and where in the longest
// it is (in UTF-16 code units, as a JavaScript string's) -- a user's message carries its words three times, a
// message's record twice. Put back as the page comes in (keep.ts's Source, the driver's), before anything reads it: a
// span that cannot be put back fails the read, with its event's row -- never an empty text drawn as the message.
import { valueAt } from "./kinds.ts";
import type { Page } from "./types.ts";

/** A text a page sent once that cannot be put back: the page is not read. */
export class SpanError extends Error {
  readonly row: number;
  constructor(row: number, path: unknown[], why: string) {
    super(`event ${row}: its text at ${JSON.stringify(path)}, sent once, cannot be put back (${why})`);
    this.name = "SpanError";
    this.row = row;
  }
}

/** The page `page` with each text it sent once put back where it was (its events changed in place), its `spans` none.
 * SpanError: one that cannot be. */
export function restored<P extends Pick<Page, "events"> & { spans?: Page["spans"] }>(page: P): P {
  const spans = page.spans;
  if (!spans || !spans.length) return page;
  const events = new Map(page.events.map((e) => [e.row, e]));
  for (const s of spans) {
    const e = events.get(s.row);
    if (!e) throw new SpanError(s.row, s.path, "no such event in the page");
    const whole = valueAt(e, s.within as (string | number)[]);
    if (typeof whole !== "string") throw new SpanError(s.row, s.path, `no text at ${JSON.stringify(s.within)}`);
    if (!(
      Number.isInteger(s.start) &&
      Number.isInteger(s.end) &&
      0 <= s.start &&
      s.start < s.end &&
      s.end <= whole.length
    ))
      throw new SpanError(s.row, s.path, `${s.start} to ${s.end} not in its ${whole.length}`);
    const key = s.path[s.path.length - 1];
    const holder = s.path.length ? valueAt(e, s.path.slice(0, -1) as (string | number)[]) : undefined;
    if (holder === null || typeof holder !== "object" || (typeof key !== "string" && typeof key !== "number"))
      throw new SpanError(s.row, s.path, "no such place in the event");
    const at = holder as Record<string | number, unknown>;
    if (at[key] !== "") throw new SpanError(s.row, s.path, "no empty text there");
    at[key] = whole.slice(s.start, s.end);
  }
  page.spans = [];
  return page;
}
