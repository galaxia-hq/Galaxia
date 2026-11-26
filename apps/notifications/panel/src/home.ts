// The home followed (the system tier's home.watch, of some of its fields): the home whole first, then each change made
// into it (@galaxia/protocol's applyHomePatch, as the server made it: sync/patch.py) -- the home told whole each time.
// Changes that don't fit the home here (another base, or a patch that can't be made) and a stream that ends: opened
// again -- at once, or a second on -- for the home whole.
import { applyHomePatch, type HomeChange } from "@galaxia/protocol";
import type { Home } from "./types";

type Item = Record<string, unknown>;
/** What it follows the home with: home.watch, as the page's `galaxia` and a first party panel's have it. */
export interface Watching {
  system: {
    home: {
      watch(
        options: { topics?: unknown[] },
        each: (item: Item) => void,
      ): { close(): void; readonly done: Promise<unknown> };
    };
  };
}

/** How long after its stream ends it is opened again. */
export const AGAIN_MS = 1000;

/** The home's fields `topics` followed, `fn` told each home as it comes -> what stops it. */
export function followHome(g: Watching, topics: string[], fn: (home: Home) => void): () => void {
  let stopped = false,
    home: Home | null = null,
    v: unknown = null,
    run = 0,
    stream: { close(): void } | null = null,
    later: ReturnType<typeof setTimeout> | undefined;
  const open = () => {
    if (stopped) return;
    const mine = ++run;
    const s = g.system.home.watch({ topics }, (item) => {
      if (stopped || mine !== run) return;
      if (item.home && typeof item.home === "object") {
        home = item.home as Home;
        v = item.v;
        return fn(home);
      }
      if (home && item.base === v && Array.isArray(item.changes))
        try {
          home = applyHomePatch(home, item.changes as HomeChange[]);
          v = item.v;
          return fn(home);
        } catch {
          /* (opened again, below) */
        }
      run++; // changes that don't fit: the home whole again, at once
      s.close();
      clearTimeout(later);
      later = setTimeout(open, 0);
    });
    stream = s;
    void s.done.then(() => {
      if (stopped || mine !== run) return;
      clearTimeout(later);
      later = setTimeout(open, AGAIN_MS);
    });
  };
  open();
  return () => {
    stopped = true;
    clearTimeout(later);
    stream?.close();
  };
}
