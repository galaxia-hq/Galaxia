// The home followed (the system tier's home.watch, of some of its fields): @galaxia/kit/home's followHome -- the home
// whole first, then each change made into it, the home told whole each time; changes that don't fit the home here, and
// a stream that ends, opened again (at once, or a second on) for the home whole.
import { followHome as follow, type Watching } from "@galaxia/kit/home";
import type { Home } from "./types";

export type { Watching };
export { AGAIN_MS } from "@galaxia/kit/home";

/** The home's fields `topics` followed, `fn` told each home as it comes -> what stops it. */
export function followHome(g: Watching, topics: string[], fn: (home: Home) => void): () => void {
  const f = follow<Home>(g, topics, fn);
  return () => f.stop();
}
