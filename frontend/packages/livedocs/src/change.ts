// A Yjs text made to hold another (livedocs.py's `change`): what differs deleted and inserted, line by line -- and
// within changed lines by character (code points, as Python's str), where they are short -- the rest left as it is,
// so what others typed around it stays where it was. Positions are Yjs's (UTF-16 units), where pycrdt's were UTF-8
// bytes.
import type * as Y from "yjs";
import { SequenceMatcher } from "./difflib.ts";
import { lines } from "./text.ts";

/** Changed lines up to this many characters (code points, old and new) are changed by character. */
export const FINE = 4000;

/** Make `text` hold `now`: [start, end, what replaces it] of the old text, applied from the end. */
export function change(text: Y.Text, now: string): void {
  const old = text.toString();
  if (old === now) return;
  const a = lines(old);
  const b = lines(now);
  const starts = [0]; // each line's start in old
  for (const line of a) starts.push(starts[starts.length - 1] + line.length);
  const ops: [number, number, string][] = [];
  for (const [tag, i1, i2, j1, j2] of new SequenceMatcher(null, a, b, false).getOpcodes()) {
    if (tag === "equal") continue;
    const was = a.slice(i1, i2).join("");
    const put = b.slice(j1, j2).join("");
    const wasPoints = Array.from(was);
    const putPoints = Array.from(put);
    if (tag === "replace" && wasPoints.length + putPoints.length <= FINE) {
      const at = [0]; // each code point's start in `was`, in UTF-16 units
      for (const p of wasPoints) at.push(at[at.length - 1] + p.length);
      for (const [t, k1, k2, l1, l2] of new SequenceMatcher(null, wasPoints, putPoints, false).getOpcodes())
        if (t !== "equal") ops.push([starts[i1] + at[k1], starts[i1] + at[k2], putPoints.slice(l1, l2).join("")]);
    } else ops.push([starts[i1], starts[i2], put]);
  }
  for (let n = ops.length - 1; n >= 0; n--) {
    // from the end: each leaves the positions before it as they were
    const [start, end, put] = ops[n];
    if (end > start) text.delete(start, end - start);
    if (put) text.insert(start, put);
  }
}
