// What an actor asks, as an app's panel is told it (app-hooks.ts's appActorSaid): what an answer names it by, and
// whether it is answered from the page -- the dashboard's terminal open and nothing typed in it since, not reopened
// since by a harness that does not ask again -- as Chat reads it (apps/chat's asking/ask.ts: the same rules).
import type { Actor, Asking } from "./types";

/** What an answer names an ask by (data.py's `id`): a question's or a plan's call, a permission's own key. */
export const askKey = (ask: Asking): string => ask.id || ask.call || "";

/** Whether what `a` asks is answered from the page (`here`): its terminal open, nothing typed into it since it asked,
 * not opened again since by a harness that does not ask again (`asks_shown_again`, the home's `harness_info`). */
export function askWhere(
  a: Actor,
  ask: Asking,
  harnessInfo: Record<string, { asks_shown_again?: boolean | null } | undefined> | null | undefined,
  snapshot: boolean,
): { here: boolean } {
  const s = (a.session || {}) as { terminal?: unknown; typed?: number | null; since?: number | null };
  const touched = !!(s.terminal && s.typed && ask.at != null && s.typed >= ask.at);
  const h = ask.harness || a.harness;
  const reopened = !!(
    s.terminal &&
    s.since &&
    ask.at &&
    s.since > ask.at &&
    (h ? harnessInfo?.[h]?.asks_shown_again : undefined) === false
  );
  return { here: !snapshot && !!s.terminal && !touched && !reopened };
}
