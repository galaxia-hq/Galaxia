import { adoptAll } from "./apps/own_agents.ts";
import { scheduleHostOf, Schedules } from "./apps/schedules.ts";
import type { build } from "./main.ts";

/** The apps' backends started with the platform (server.py's STARTED_WITH: Chat's, the Monitor's), so the first pane
 * after a restart waits for no process to start; each one's failure said, then started on first need. */
export const STARTED_WITH: readonly [string, string][] = [
  ["chat", "Chat"],
  ["monitor", "the Monitor"],
];

/** What the platform does as it starts (server.py): the log service's feed followed (each commit's group told on the
 * bus: what an app's subscriptions read again: hub.py's LogChanges); and, with live updates, Chat's and the Monitor's
 * backends started, each app's actors from before it was an app attached to it (own_agents.ts's `adoptAll`), the
 * apps' [[schedules]] run as they come due. -> what stops it. */
export function liveStart(
  parts: Awaited<ReturnType<typeof build>>,
  say: (line: string) => void,
  live: boolean,
): () => void {
  const unfollow = parts.log.commits((group) => parts.changes.ring(group, "log"), say);
  if (!live) return unfollow;
  void (async () => {
    for (const [name, label] of STARTED_WITH) {
      try {
        if (parts.apps.hosted(name)) await parts.apps.backend(name);
      } catch (err) {
        say(`platform: ${label}'s backend not started with the platform (${(err as Error).message})`);
      }
    }
    try {
      await parts.homeView.read(false); // and the home read once now, as the page would read it first: what each view's
    } catch (err) {
      // agent's status (agents.now) is read from
      say(`platform: the home not read as it started (${(err as Error).message})`);
    }
  })();
  void (async () => {
    try {
      const rows = (await parts.agents.call("sessions", {})) as Record<string, unknown>[];
      await adoptAll(rows, parts.apps.ownAgents, (app) => parts.apps.hosted(app) !== null, parts.apps.places);
    } catch {
      // (none adopted now: each attached as its app is next opened)
    }
  })();
  const schedules = new Schedules({
    host: scheduleHostOf(parts.apps),
    file: parts.home.schedulesFile,
    clock: () => parts.clock.now(),
  }).start();
  return () => {
    unfollow();
    schedules.close();
    parts.galaxias.close();
  };
}
