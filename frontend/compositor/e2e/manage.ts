// Manage groups (Groups: features/groups/), as the specs drive it: opened from the settings panel (the logo); its rows
// found by their names -- not their switches, which name groups too -- and dragged as the list's are, a change of group
// asked first there (in the list, done at once by the default rule). What it asks of the dashboard -- Galaxia's
// groups.* and folders.* -- taken by the test (`groupsCalls`), and the home it shows changed as the list's is
// (`groupsHome`).
import type { Locator, Page } from "@playwright/test";
import { expect, galaxiaRouted, streamsAsRequests } from "./test";

export const panel = (page: Page) => page.locator("dialog.mg-dialog");
export const question = (page: Page) => page.locator("dialog.mv-dialog");
export const mgRow = (page: Page, text: string) =>
  panel(page)
    .locator(".mg-row")
    .filter({ has: page.locator(".mg-name", { hasText: text }) })
    .first();
export async function manage(page: Page) {
  await page.locator("#about-btn").click();
  await page.locator("#manage-groups").click();
  await expect(panel(page).locator("h3")).toHaveText("Manage groups");
}
export const closeManage = (page: Page) => panel(page).getByRole("button", { name: "Close", exact: true }).click();
// `row` dragged by hand onto the "Outside every group" area of `where` (the panel, or the list's head), shown only once
// a drag has started; `says`, what it says then
export async function dragOutside(page: Page, row: Locator, where: Locator, says: string) {
  await row.hover();
  await page.mouse.down();
  const at = (await row.boundingBox())!;
  await page.mouse.move(at.x + 20, at.y + at.height + 12, { steps: 4 });
  const outside = where.locator(".outside-drop");
  await expect(outside).toHaveText(says);
  await outside.hover();
  await page.mouse.up();
}

type Agent = { channel: string; harness?: string; [k: string]: unknown };
/** The home as the server sends it, what the specs change of it. */
export type HomeJson = {
  gatherers: { name: string; agents: Agent[]; [k: string]: unknown }[];
  now: number;
  merged?: boolean;
  folders?: Record<string, unknown>;
  titles?: Record<string, string>;
  places?: Record<string, unknown>;
  [k: string]: unknown;
};
/** The home as `change` makes it of the server's, for the list (/api/home, its stream held back: the page reads the
 * home again after each change, as the test's home says it is then) and for Manage groups. */
export async function groupsHome(page: Page, change: (home: HomeJson) => HomeJson | Promise<HomeJson>) {
  await page.route("**/api/home", async (route) => {
    const home = (await (await route.fetch()).json()) as HomeJson;
    await route.fulfill({ json: await change(home) });
  });
  await streamsAsRequests(page);
  await page.route("**/api/stream*", (route) => route.abort());
}

/** A call of Groups' as it was made: its name and its arguments, by name. */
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
/** Groups' calls of the dashboard (groups.*, folders.*) taken by the test: each kept as it was made, in order -- {call,
 * ...its arguments} -- and answered with what `answer` makes of it (undefined: {}; thrown: refused, a Refused's kind
 * or "refused"); none passed on. */
export async function groupsCalls(page: Page, answer: (asked: Asked) => unknown = () => ({})): Promise<Asked[]> {
  const asked: Asked[] = [];
  const r = await galaxiaRouted(page);
  r.calls.push((call, args, go) => {
    if (!/^(groups|folders)\./.test(call)) return false;
    const made = { call, ...args };
    asked.push(made);
    void (async () => {
      try {
        go.answer((await answer(made)) ?? {});
      } catch (e) {
        go.refuse(e instanceof Refused ? e.kind : "refused", String((e as Error).message || e));
      }
    })();
    return true;
  });
  return asked;
}
