// The list's calls of the platform -- the system tier's (the Sidebar's list/calls.ts: groups.*, folders.*, tasks.*,
// agents.save, rename, close and discard, apps.rename, sleep and close, home.seen), on the Sidebar's own connection (its
// frame's /_galaxia/ws: panel-as.ts), and the page's own (/_galaxia/ws: what the page itself makes of them, home.seen) --
// taken by the test (`listCalls`): each kept as it was made, in order -- {call, ...its arguments} -- and answered with
// what `answer` makes of it: a value (undefined: {}), PASS (passed on to the platform, its answer the page's), or
// thrown (refused: a Refused's kind, else "refused").
import type { Page } from "@playwright/test";
import { panelRouted } from "./panel-as";
import { appsListedAs, isPageOwn, pageRouted, PASS, type CallGo } from "./test";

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
/** The calls the list makes of the platform. */
export const LIST_CALLS =
  /^(groups|folders|tasks)\.|^agents\.(save|rename|close|discard)$|^apps\.(rename|sleep|close)$|^home\.seen$/;

/** The list's calls named by `which` (a pattern of their names: the list's own, LIST_CALLS, by default) taken here --
 * each kept, in order, and answered with what `answer` makes of it (module doc) -- the rest passed on. */
export async function listCalls(
  page: Page,
  answer: (asked: Asked) => unknown = () => ({}),
  which: RegExp = LIST_CALLS,
): Promise<Asked[]> {
  const asked: Asked[] = [];
  const take = (call: string, args: Record<string, unknown>, go: CallGo) => {
    if (!which.test(call)) return false;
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
  };
  (await panelRouted(page, "sidebar")).takers.push(take);
  (await pageRouted(page)).calls.push((call, args, go, url) => isPageOwn(url) && take(call, args, go));
  return asked;
}

/** A group's apps as the list reads them (the Sidebar's apps.list of it) and the page does (the apps' host's apps.list of
 * it, on the page's own connection: its open instances, the agents attached to each, its tasks) changed on their way:
 * fn(answer, group) -> the answer. */
export async function listAppsAs(page: Page, change: (got: Record<string, unknown>, group: string) => unknown) {
  (await panelRouted(page, "sidebar")).replies.push((call, args, value) =>
    call === "apps.list" && typeof args.group === "string" && value && typeof value === "object"
      ? change(structuredClone(value) as Record<string, unknown>, args.group)
      : value,
  );
  await appsListedAs(page, (got, group) => (group === undefined ? got : change(got, group)));
}

/** A group's apps read slowly (the Sidebar's apps.list of it; the page's, on its own connection), each `ms` late. */
export async function appsSlow(page: Page, ms: number) {
  const late = (call: string, args: Record<string, unknown>, go: CallGo) => {
    if (call !== "apps.list" || typeof args.group !== "string" || !args.group) return false;
    setTimeout(() => go.pass(), ms);
    return true;
  };
  (await panelRouted(page, "sidebar")).takers.push(late);
  (await pageRouted(page)).calls.push((call, args, go, url) => isPageOwn(url) && late(call, args, go));
}

/** The apps found as the page reads them (the apps' host's apps.list of none, on the page's own connection) and as the
 * list does (the Sidebar's apps.list of none: every app found) changed on their way: fn(answer) -> the answer, its
 * `apps` the manifests. */
export async function appsFoundAs(page: Page, change: (got: { apps: Record<string, unknown>[] }) => unknown) {
  (await panelRouted(page, "sidebar")).replies.push((call, args, value) =>
    call === "apps.list" && args.group === undefined && value && typeof value === "object"
      ? change(structuredClone(value) as { apps: Record<string, unknown>[] })
      : value,
  );
  await appsListedAs(page, (got, group) => (group === undefined ? change(got) : got));
}
