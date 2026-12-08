// A turn as the agent layer reads it for Chat to draw (step 36, "Chat reads what it shows": drawn.py's `tail`): its
// start, its newest events and what of the rest Chat draws, whole -- the rest outlined, each event its row, type, time,
// the properties the passes read and its parts as they tell steps apart, every text a digest (drawn.py's `digest`: the
// same for two texts the passes take for one). The outline comes compact (drawn.py's `_compact`, step 36's A2):
// {types, props, names, ids, senders, events}, each event [row (after the first, how far after the one before), its
// type's index, at, its properties' index (-1: none), its parts], a part's call name, call id and sender an index into
// the tables beside them. `fromOutline` makes one list of a page's events, oldest first, each outlined event said so
// (`outline`) and put back whole.
import type { Event, Obj } from "./types.ts";

/** What a digest begins with (drawn.py's DIGEST): a text the agent layer left out, its digest in its place. */
export const DIGEST = "\u0000#";

/** Whether `v` is a text's digest, not the text. */
export const isDigest = (v: unknown): boolean => typeof v === "string" && v.startsWith(DIGEST);

/** A page's outline, as the agent layer sends it. */
export interface Outline {
  types: string[];
  props: Obj[];
  names: string[];
  ids: string[];
  senders: Obj[];
  events: [number, number, number | null, number, Obj[]][];
}

/** One outlined event put back (its row, and its tables' indexes their values): an event, `outline` true. */
function eventOf(o: Outline, row: number, [, type, at, props, parts]: Outline["events"][number]): Event {
  return {
    row,
    type: o.types[type] ?? "?",
    at,
    agent: "",
    text: null,
    payload: null,
    properties: props >= 0 ? { ...o.props[props] } : {},
    cut: [],
    reading: {},
    parts: parts.map((p) => ({
      ...p,
      ...(typeof p.name === "number" ? { name: o.names[p.name] } : {}),
      ...(typeof p.id === "number" ? { id: o.ids[p.id] } : {}),
      ...(typeof p.sender === "number" ? { sender: o.senders[p.sender] ?? null } : {}),
    })),
    outline: true,
  } as unknown as Event;
}

/** A tail page's events, whole and outlined, as one list by row. */
export function fromOutline(page: Obj): Event[] {
  const o = page.outline as Outline | null | undefined;
  let row = 0;
  const outlined = o ? o.events.map((e, k) => eventOf(o, (row = k ? row + e[0] : e[0]), e)) : [];
  return [...((page.events as Event[] | undefined) || []), ...outlined].sort((a, b) => a.row - b.row);
}
