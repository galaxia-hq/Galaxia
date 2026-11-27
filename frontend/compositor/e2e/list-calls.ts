// The list's calls of the dashboard -- the system tier's (features/list/calls.ts: groups.*, folders.*, tasks.*,
// agents.save, rename, close and discard, apps.rename, sleep and close, home.seen), on the page's own connection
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
  /^(groups|folders|tasks)\.|^agents\.(save|rename|close|discard)$|^apps\.(rename|sleep|close)$|^home\.seen$/;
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

/** A group's apps as the page reads them (the apps' host's /api/apps?gatherer=, which the list reads them through:
 * its open instances, the agents attached to each, its tasks) changed on their way: fn(answer, group) -> the answer. */
export async function listAppsAs(page: Page, change: (got: Record<string, unknown>, group: string) => unknown) {
  await page.route("**/api/apps?gatherer=*", async (route) => {
    const g = new URL(route.request().url()).searchParams.get("gatherer") || "";
    await route.fulfill({ json: await change(await (await route.fetch()).json(), g) });
  });
}

/** A group's apps read slowly by the page (/api/apps?gatherer=: the apps' host's, and the list's through it), each
 * `ms` late. */
export async function appsSlow(page: Page, ms: number) {
  await page.route("**/api/apps?*", async (route) => {
    await new Promise((r) => setTimeout(r, ms));
    await route.continue();
  });
}
