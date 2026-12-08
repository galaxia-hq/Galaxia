// A turn as the agent layer reads it for Chat to draw (step 36, "Chat reads what it shows": drawn.py's `tail`): its
// start, its newest events and what of the rest Chat draws, whole -- the rest outlined, each event its row, type, time,
// the properties the passes read and its parts as they tell steps apart, every text a digest (drawn.py's `digest`: the
// same for two texts the passes take for one). `fromOutline` makes one list of them, oldest first, each outlined event
// said so (`outline`) and its parts' senders put back (the page says each once, in `senders`).
import type { Event, Obj } from "./types.ts";

/** What a digest begins with (drawn.py's DIGEST): a text the agent layer left out, its digest in its place. */
export const DIGEST = "\u0000#";

/** Whether `v` is a text's digest, not the text. */
export const isDigest = (v: unknown): boolean => typeof v === "string" && v.startsWith(DIGEST);

/** A tail page's events, whole and outlined, as one list by row: an outlined one `outline` true, each part's `sender`
 * (an index into the page's `senders`) put back. */
export function fromOutline(page: Obj): Event[] {
  const senders = (page.senders as Obj[] | undefined) || [];
  const outlined = ((page.outline as Obj[] | undefined) || []).map(
    (o) =>
      ({
        agent: "",
        text: null,
        payload: null,
        cut: [],
        reading: {},
        ...o,
        parts: ((o.parts as Obj[] | undefined) || []).map((p) =>
          typeof p.sender === "number" ? { ...p, sender: senders[p.sender] ?? null } : p,
        ),
        outline: true,
      }) as unknown as Event,
  );
  return [...((page.events as Event[] | undefined) || []), ...outlined].sort((a, b) => a.row - b.row);
}
