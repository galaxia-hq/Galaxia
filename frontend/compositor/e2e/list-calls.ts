// The list's calls of the dashboard -- the system tier's (features/list/calls.ts: groups.*, folders.*, tasks.*,
// agents.save, rename, close and discard, apps.list, rename, sleep and close, home.seen), on the page's own connection
// (/_galaxia/ws) -- taken by the test (`listCalls`): each kept as it was made, in order -- {call, ...its arguments} --
// and answered with what `answer` makes of it: a value (undefined: {}), PASS (passed on to the dashboard, its answer
// the page's), or thrown (refused: a Refused's kind, else "refused").
import type { Page } from "@playwright/test";
import { galaxiaRouted, PASS } from "./test";

export { PASS };
/** A call of the list's as it was made: its name and its arguments, by name. */
export type Asked = { call: string } & Record<string, unknown>;
/** A refusal a call taken here is answered with (thrown by `answer`): its kind and why. */
export class Refused extends Error {
  constructor(
    public kind: string,
    message: string,
  ) {
    super(message);
  }
}
/** The calls the list makes of the dashboard. */
export const LIST_CALLS =
  /^(groups|folders|tasks)\.|^agents\.(save|rename|close|discard)$|^apps\.(list|rename|sleep|close)$|^home\.seen$/;
/** The page's own connection's URL (not an agent pane's: Chat's panel's, ?gatherer=&instance=). */
const PAGE_OWN = /\/_galaxia\/ws$/;

/** The list's calls named by `which` (a pattern of their names: the list's own, LIST_CALLS, by default) taken here --
 * each kept, in order, and answered with what `answer` makes of it (module doc) -- the rest passed on. */
export async function listCalls(
  page: Page,
  answer: (asked: Asked) => unknown = () => ({}),
  which: RegExp = LIST_CALLS,
): Promise<Asked[]> {
  const r = await galaxiaRouted(page);
  const asked: Asked[] = [];
  r.calls.push((call, args, go, url) => {
    if (!which.test(call) || !PAGE_OWN.test(url)) return false;
    const made: Asked = { call, ...args };
    asked.push(made);
    void (async () => {
      try {
        const v = await answer(made);
        if (v === PASS) go.pass();
        else go.answer(v ?? {});
      } catch (e) {
        go.refuse(e instanceof Refused ? e.kind : "refused", String((e as Error).message || e));
      }
    })();
    return true;
  });
  return asked;
}

/** apps.list's answers for a group -- the list's reads of a group's open apps: its instances, the agents attached to
 * each, its tasks -- changed on their way back to the page: fn(answer, group) -> the answer. */
export async function listAppsAs(page: Page, change: (got: Record<string, unknown>, group: string) => unknown) {
  const r = await galaxiaRouted(page);
  r.replies.push((call, args, value) =>
    call === "apps.list" && typeof args.group === "string"
      ? change(value as Record<string, unknown>, args.group)
      : value,
  );
}

/** The apps read slowly, each `ms` late: a group's as the apps' host reads them (/api/apps?gatherer=) and the list does
 * (apps.list of the group). */
export async function appsSlow(page: Page, ms: number) {
  const late = () => new Promise((r) => setTimeout(r, ms));
  await page.route("**/api/apps?*", async (route) => {
    await late();
    await route.continue();
  });
  await listCalls(
    page,
    async () => {
      await late();
      return PASS;
    },
    /^apps\.list$/,
  );
}
