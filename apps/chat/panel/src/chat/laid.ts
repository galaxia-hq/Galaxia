// A turn's steps as Chat lays them out: the messages it shows whole, and what folds between them. Every persistent
// message the agent gave (its `message_type`, knowledge's parts.py: persistent_message -- what the user needs even if
// they didn't care how it did its work) is shown whole where it came, while its turn is; its progress updates, thoughts
// and commands fold between them. A turn folded (by itself, a click, "Collapse all") is folded whole, these with it. A turn with no persistent message -- an agent that gave no types, a malformed marker, one
// it forgot -- has its last message shown whole, as before types were given.
import { PERSISTENT_MESSAGE } from "@galaxia/ui/message-types";
import type { Step } from "./TurnFiles";

/** One message shown whole (`main`), after the steps since the one before it (`minor`: folded behind a + but the
 * latest few); `main` null: a turn with no message, its steps all folded so. */
export interface Run {
  minor: Step[];
  main: Step | null;
}

/** A turn's steps laid out: its runs, the steps after the last message shown whole (`after`), and whether those are
 * its persistent messages (`kept`) or, it gave none, its last message. */
export interface Laid {
  runs: Run[];
  after: Step[];
  kept: boolean;
}

const isText = (x: Step): boolean => "r" in x && x.r.kind === "text";

export function laid(steps: Step[]): Laid {
  let mains = steps.flatMap((x, k) => ("r" in x && isText(x) && x.r.message_type === PERSISTENT_MESSAGE ? [k] : []));
  const kept = mains.length > 0;
  if (!kept) {
    const last = steps.map(isText).lastIndexOf(true);
    mains = last < 0 ? [] : [last];
  }
  if (!mains.length) return { runs: steps.length ? [{ minor: steps, main: null }] : [], after: [], kept };
  const runs: Run[] = [];
  let from = 0;
  for (const m of mains) {
    runs.push({ minor: steps.slice(from, m), main: steps[m] });
    from = m + 1;
  }
  return { runs, after: steps.slice(from), kept };
}
