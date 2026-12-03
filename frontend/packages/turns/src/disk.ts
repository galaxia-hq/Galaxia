// What Chat's backend keeps of an agent on disk, made lighter (agent.ts's `toJSON`).
import { WINDOW } from "./chat.ts";
import type { Carry, Head } from "./heads.ts";

/** What of a head its lighter form on disk keeps (`toJSON`): its message, what came with it, and when it ended. */
const BARE_HEAD = ["n", "row_id", "at", "text", "kind", "more", "end", "stopped", "sent", "sender"];

/** What is kept is lighter on disk (`toJSON`): of the earlier turns carried, all but the latest WINDOW hold their
 * messages alone (BARE_HEAD), as a first read's bare carry does -- most of a long session's kept bytes are its earlier
 * turns' replies -- and are read again from the events once the view is made (keep.ts's `fill`). */
export function lighter(carry: Carry | null): Carry | null {
  if (!carry || carry.bare) return carry;
  const k = Math.max(carry.bareBefore ?? 0, carry.heads.length - WINDOW);
  if (k <= 0) return carry;
  const heads = carry.heads.map((h, n) => {
    if (n >= k) return h;
    const out: Record<string, unknown> = { replies: [], now: null, last: null, calls: 0 };
    for (const key of BARE_HEAD) if (key in h) out[key] = (h as Record<string, unknown>)[key];
    if (!("more" in out)) out.more = [];
    return out as Head;
  });
  return { ...carry, heads, bareBefore: k };
}
