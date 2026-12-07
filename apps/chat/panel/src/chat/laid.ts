// A turn's steps as Chat lays them out: the messages it shows whole, and what folds between them -- what the turn keeps
// of its messages (galaxia/agents/model/message_types.py's `kept`). Every persistent message the agent gave (its
// `message_type`, knowledge's parts.py: persistent_message -- what the user needs even if they didn't care how it did
// its work; a chat_say call's, or a marker's of old) is shown whole where it came, while its turn is, and so is its last
// message where that gave no type: its reply, which is persistent. Its progress updates, any other message that gave no
// type (an agent that wrote it plain, or one started before chat_say), thoughts and commands fold between them; a turn
// whose last message is a progress update (a chat_say call with no reply after it) folds that too. A turn folded (by
// itself, a click, "Collapse all") is folded whole, these with it.
import { PERSISTENT_MESSAGE } from "@galaxia/ui/message-types";
import type { Step } from "./TurnFiles";

/** One message shown whole (`main`), after the steps since the one before it (`minor`: folded behind a + but the
 * latest few); `main` null: a turn with no message shown whole, its steps all folded so. */
export interface Run {
  minor: Step[];
  main: Step | null;
}

/** A turn's steps laid out: its runs, the steps after the last message shown whole (`after`), and whether it gave any
 * persistent message (`kept`) -- else what shows whole is its last message alone, or nothing. */
export interface Laid {
  runs: Run[];
  after: Step[];
  kept: boolean;
}

const isText = (x: Step): boolean => "r" in x && x.r.kind === "text";
/** The type a message gave itself; null: none. */
const typeOf = (x: Step): string | null => ("r" in x ? x.r.message_type || null : null);

export function laid(steps: Step[]): Laid {
  const texts = steps.flatMap((x, k) => (isText(x) ? [k] : []));
  const last = texts.length ? texts[texts.length - 1] : -1;
  const mains = texts.filter(
    (k) => typeOf(steps[k]) === PERSISTENT_MESSAGE || (k === last && typeOf(steps[k]) === null),
  );
  const kept = mains.some((k) => typeOf(steps[k]) === PERSISTENT_MESSAGE);
  if (!mains.length) return { runs: steps.length ? [{ minor: steps, main: null }] : [], after: [], kept };
  const runs: Run[] = [];
  let from = 0;
  for (const m of mains) {
    runs.push({ minor: steps.slice(from, m), main: steps[m] });
    from = m + 1;
  }
  return { runs, after: steps.slice(from), kept };
}
