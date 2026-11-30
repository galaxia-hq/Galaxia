// What an agent at work is doing, for its avatar to act out (galaxia/agents/view/work.py's `summary` and `ok`): the kind of
// each call is the agent layer's reading of it (a call part's `doing`, work.py's `doing`), how it ended is read here.

/** What a test run's output says when some failed: unittest's, pytest's, jest's, go's, cargo's (work.py's). */
export const TESTS_FAILED =
  /^FAILED\b|\bFAILED \(|\b[1-9]\d* (?:failed|errors?)\b|^FAIL\b|^--- FAIL|^not ok\b|test result: FAILED/m;

export interface Act {
  id: string | null;
  kind: string;
  ended: number | null;
  ok: boolean;
  seq?: number;
}

/** Whether a call of `kind` that ended so went well: not an error, and for tests none failed (`failed`: its whole
 * output says some did). */
export const ok = (kind: string, error: boolean, failed: boolean): boolean => !error && !(kind === "test" && failed);

export function summary(calls: Act[]): {
  doing: string | null;
  last: string | null;
  helpers: number;
  ended: { id: string | null; kind: string; ok: boolean; at: number } | null;
  failed: number;
} {
  const running = calls.filter((c) => c.ended === null);
  const done = calls.filter((c) => c.ended !== null);
  const later = (a: Act, b: Act) => (a.ended! - b.ended! || (a.seq || 0) - (b.seq || 0)) > 0;
  let last: Act | null = null;
  for (const c of done) if (last === null || later(c, last)) last = c; // max: the first of the greatest
  const byCame = [...done].sort((a, b) => b.ended! - a.ended! || (b.seq || 0) - (a.seq || 0));
  let failed = 0;
  for (const c of byCame) {
    if (c.ok) break;
    failed++;
  }
  return {
    doing: running.length ? running[running.length - 1].kind : null,
    last: calls.length ? calls[calls.length - 1].kind : null,
    helpers: running.filter((c) => c.kind === "team").length,
    ended: last ? { id: last.id, kind: last.kind, ok: last.ok, at: last.ended! } : null,
    failed,
  };
}
