// What seen.ts works out of a home, apart from the page: every actor taken as seen.
import type { ListHome } from "./types";

/** Every actor of `home` taken as seen: as of `had`, where it has one (by its key); else as it is now (its `last`). */
export function everySeen(home: Pick<ListHome, "gatherers">, had: Record<string, number>): Record<string, number> {
  const at = { ...had };
  for (const g of home.gatherers) for (const a of g.agents) if (a.last && a.key && !at[a.key]) at[a.key] = a.last;
  return at;
}
