// THE HOME, as the Monitor follows it: the system tier's home.watch, of the fields it reads alone (TOPICS) -- the home
// whole first, then its changes ({v, base, changes}), each made into the home it follows (@galaxia/protocol's
// applyHomePatch: the server's own cases pin it), each actor given its key. Changes that don't fit the home it has (made
// from another, or not to be made): the stream closed and opened again, the home whole first; ended by the dashboard
// (gone, restarting), opened again a second later.
import { applyHomePatch, PatchError, type HomeChange } from "@galaxia/protocol";
import type { GalaxiaStream } from "@galaxia/kit/galaxia";
import { key } from "./rules";
import type { Home } from "./types";

/** The home's fields the Monitor reads (home.watch's `topics`): the groups and their actors; the reader's choices of
 * them -- hidden, named, saved, filed in folders --; what the reader has seen (an actor's Finished); the harnesses'
 * names and marks. */
export const TOPICS = ["gatherers", "hiding", "titles", "saved", "folders", "seen", "harness_info"];
/** How long after the dashboard ended it the home is followed again. */
export const AGAIN_MS = 1000;

/** What of the panel's `galaxia` following the home takes. */
export interface Watcher {
  system: {
    home: {
      watch(options: { topics?: unknown[] }, each?: (item: Record<string, unknown>) => void): GalaxiaStream<unknown>;
    };
  };
}

/** Each actor of a home given its key (one no change reached: the one keyed before). */
function keyed(home: Home): Home {
  for (const g of home.gatherers || []) for (const a of g.agents || []) a.key ??= key(g.name, a.channel);
  return home;
}

/** The home followed: fn(home) with each one made -> what stops it. */
export function followHome(galaxia: Watcher, fn: (home: Home) => void): () => void {
  let home: Home | null = null,
    v: unknown = null,
    stream: GalaxiaStream<unknown> | null = null,
    stopped = false,
    again: ReturnType<typeof setTimeout> | undefined;
  const open = () => {
    if (stopped) return;
    let mine = false;
    const closeIt = () => {
      mine = true;
      s.close();
    };
    const s = galaxia.system.home.watch({ topics: TOPICS }, (item) => {
      const it = item as { home?: Home; v?: unknown; base?: unknown; changes?: HomeChange[] };
      if (it.home) home = keyed(it.home);
      else {
        if (!home || !it.changes || it.base !== v) return closeIt(); // (not this home's)
        try {
          home = keyed(applyHomePatch(home, it.changes));
        } catch (e) {
          if (!(e instanceof PatchError)) throw e;
          return closeIt();
        }
      }
      v = it.v;
      fn(home);
    });
    stream = s;
    void s.done.then((e) => {
      if (!stopped) again = setTimeout(open, mine && !e ? 0 : AGAIN_MS);
    });
  };
  open();
  return () => {
    stopped = true;
    clearTimeout(again);
    stream?.close();
  };
}
