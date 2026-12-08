// Manage groups -- Groups' panel (apps/groups: a first party app of the overlay slot, in a frame of its own) -- as the
// specs drive it: opened from the settings panel (the logo); its rows, one a group (step 35: the groups alone), found
// by the group's title -- not by its "Merge into…", which names the other groups. What it asks of the platform --
// Galaxia's tree.*, on its panel's own connection -- taken by the test (`groupsCalls`); the home it follows (home.watch)
// and the apps' manifests (apps.list) changed on their way as the list's are (`groupsHome`). And the list's own drag
// outside every group (`dragOutside`), or over where that is when it is not offered (`dragNowhere`).
import type { FrameLocator, Locator, Page, WebSocketRoute } from "@playwright/test";
import { applyHomePatch } from "@galaxia/protocol";
import type { HomeChange } from "../src/core/model/types";
import { panelRouted, type PanelRouted } from "./panel-as";
import { appOrigin, expect, homeStill, pageHomeRouted } from "./test";

/** Groups' panel, where the overlay slot draws it. */
export const groups = (page: Page): FrameLocator =>
  page.frameLocator("#slot-overlay .app-pane[data-app=groups] iframe");
export const panel = (page: Page) => groups(page).locator("dialog.mg-dialog");
export const question = (page: Page) => groups(page).locator("dialog.mv-dialog");
/** `text` as a pattern matching it alone, whole. */
const exactly = (text: string) => new RegExp("^" + text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$");
/** The row of the group titled `title` (its title in full, in its <b>: none while it is renamed). */
export const mgRow = (page: Page, title: string) =>
  panel(page)
    .locator(".mg-row.group")
    .filter({ has: groups(page).locator(".mg-name > b", { hasText: exactly(title) }) });
export async function manage(page: Page) {
  await page.locator("#about-btn").click();
  await page.locator("#manage-groups").click();
  await expect(page.locator("#slot-overlay")).toBeVisible();
  await expect(panel(page).locator("h3")).toHaveText("Manage groups");
}
export async function closeManage(page: Page) {
  await panel(page).getByRole("button", { name: "Close", exact: true }).click();
  await expect(page.locator("#slot-overlay")).toBeHidden();
}
// `row` dragged by hand onto the "Outside every group" area of `where` (the list's head), shown only once a drag has
// started; `says`, what it says then. (The pointer moved onto it, not hovered there: while the Sidebar's drag lasts,
// its pane takes drops over its frame, as any pane that takes them -- the pointer still the frame's, held.)
export async function dragOutside(page: Page, row: Locator, where: Locator, says: string) {
  await row.hover();
  await page.mouse.down();
  const at = (await row.boundingBox())!;
  await page.mouse.move(at.x + 20, at.y + at.height + 12, { steps: 4 });
  const outside = where.locator(".outside-drop");
  await expect(outside).toHaveText(says);
  const to = (await outside.boundingBox())!;
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 4 });
  await page.mouse.up();
}
// `row` (the row or folder line keyed `key`) dragged by hand over the list's head (of `where`, the list), where the
// "Outside every group" area would be, and let go there: the area never shown meanwhile -- nowhere outside every group
// for it to go (step 35: with no start group among the home's groups to be the list's top).
export async function dragNowhere(page: Page, row: Locator, where: Locator, key: string) {
  await row.hover();
  await page.mouse.down();
  const at = (await row.boundingBox())!;
  await page.mouse.move(at.x + 20, at.y + at.height + 12, { steps: 4 });
  await expect(where.locator(`[data-key="${key}"]`)).toHaveClass(/\bdragging\b/); // picked up
  const outside = where.locator(".outside-drop");
  await expect(outside).toBeHidden();
  const head = (await outside.locator("xpath=..").locator("h2").boundingBox())!; // the list's head, under it
  await page.mouse.move(head.x + head.width / 2, head.y + head.height / 2, { steps: 4 });
  await expect(outside).toBeHidden();
  await page.mouse.up();
  await expect(where.locator(".dragging")).toHaveCount(0); // let go
}

type Agent = { channel: string; harness?: string; [k: string]: unknown };
/** The home as the server sends it, what the specs change of it. */
export type HomeJson = {
  gatherers: { name: string; agents: Agent[]; [k: string]: unknown }[];
  now: number;
  merged?: boolean;
  /** the list's tree: its folders, groups and tasks (@galaxia/ui/home/list), and where each item is */
  nodes?: Record<string, unknown>[];
  items?: Record<string, string>;
  instances?: Record<string, unknown>;
  [k: string]: unknown;
};
/** The apps found, as apps.list answers. */
export type Listed = { apps: { name: string; [k: string]: unknown }[]; [k: string]: unknown };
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

/** What the test does to Groups' panel's connection: its home changed, its apps' manifests changed, its calls taken --
 * and the list's home (the Sidebar's) sent again once one is answered, as the server's changes reach it. */
interface Route {
  home: ((home: HomeJson) => HomeJson) | null;
  apps: ((listed: Listed) => Listed) | null;
  answer: ((asked: Asked) => unknown) | null;
  asked: Asked[];
  list: PanelRouted | null;
}
const routes = new WeakMap<Page, Route>();
const parsed = (m: string | Buffer): Record<string, unknown> | null => {
  if (typeof m !== "string") return null;
  try {
    return JSON.parse(m) as Record<string, unknown>;
  } catch {
    return null;
  }
};
/** Groups' panel's connection (its origin's /_galaxia/ws) routed through the test: once for the page. */
async function routed(page: Page): Promise<Route> {
  const had = routes.get(page);
  if (had) return had;
  const r: Route = { home: null, apps: null, answer: null, asked: [], list: null };
  routes.set(page, r);
  const host = new URL(appOrigin("groups")).host.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); // (its socket's: ws://)
  await page.routeWebSocket(new RegExp(`^wss?://${host}/_galaxia/ws`), (ws: WebSocketRoute) => {
    const server = ws.connectToServer();
    const calls = new Map<number, string>(); // this connection's calls, by id
    const homes = new Map<number, HomeJson>(); // each home.watch's home as the server sent it so far
    ws.onMessage((m) => {
      const c = parsed(m) as { id?: number; call?: string; args?: Record<string, unknown>; bytes?: number } | null;
      if (c && c.id !== undefined && c.call && !c.bytes) {
        calls.set(c.id, c.call);
        if (r.answer && /^tree\./.test(c.call)) {
          const made: Asked = { call: c.call, ...(c.args || {}) };
          r.asked.push(made);
          const id = c.id;
          void (async () => {
            try {
              ws.send(JSON.stringify({ reply: id, value: (await r.answer!(made)) ?? {} }));
              r.list?.again(); // (the home as the test's says it is now: the list follows it, as the server's)
            } catch (e) {
              const kind = e instanceof Refused ? e.kind : "refused";
              ws.send(JSON.stringify({ reply: id, error: kind, message: String((e as Error).message || e) }));
            }
          })();
          return;
        }
      }
      server.send(m);
    });
    server.onMessage(async (m) => {
      const got = parsed(m) as {
        reply?: number;
        stream?: unknown;
        value?: unknown;
        item?: Record<string, unknown>;
      } | null;
      // apps.list's answer, its manifests changed
      if (got && got.reply !== undefined && "value" in got && calls.get(got.reply) === "apps.list" && r.apps)
        return ws.send(JSON.stringify({ ...got, value: r.apps(got.value as Listed) }));
      // a home.watch's item: the home it makes (whole, or the one before with its changes) changed, and sent whole
      if (got && typeof got.stream === "number" && got.item && calls.get(got.stream) === "home.watch" && r.home) {
        const id = got.stream,
          item = got.item as { home?: HomeJson; v?: number; changes?: HomeChange[] };
        const home = item.home ? item.home : homes.has(id) ? applyHomePatch(homes.get(id)!, item.changes || []) : null;
        if (!home) return ws.send(m);
        homes.set(id, home);
        return ws.send(JSON.stringify({ stream: id, item: { home: await r.home(structuredClone(home)), v: item.v } }));
      }
      ws.send(m);
    });
  });
  return r;
}

/** The home as `change` makes it of the server's, for the page (the home it follows, held still: the page reads the
 * home again after each change, home.read, as the test's home says it is then), for the list (the Sidebar's home.watch, on its
 * own connection: panel-as.ts) and for Manage groups (its home.watch's: each item sent whole, as `change` makes it
 * then); `apps`, the apps found as Manage groups reads them (apps.list's). */
export async function groupsHome(
  page: Page,
  change: (home: HomeJson) => HomeJson,
  apps: ((listed: Listed) => Listed) | null = null,
) {
  (await pageHomeRouted(page)).change.push((home) => change(home as HomeJson));
  await homeStill(page);
  const list = await panelRouted(page, "sidebar");
  list.change.push((home) => change(home as HomeJson));
  const r = await routed(page);
  r.home = change;
  r.apps = apps;
  r.list = list;
}

/** Groups' calls of the platform (tree.*) taken by the test: each kept as it was made, in order -- {call,
 * ...its arguments} -- and answered with what `answer` makes of it (undefined: {}; thrown: refused, a Refused's kind
 * or "refused"); none passed on. */
export async function groupsCalls(page: Page, answer: (asked: Asked) => unknown = () => ({})): Promise<Asked[]> {
  const r = await routed(page);
  r.answer = answer;
  return r.asked;
}
