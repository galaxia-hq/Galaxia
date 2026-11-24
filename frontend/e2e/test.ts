// Playwright's `test`, with one check more on every test: the page threw no error while it ran (an error in the page's
// script would otherwise pass unseen, its view drawn as far as it got). And after each, every agent it attached to an
// app's instance detached again: an actor opened opens the apps it is attached to with it (its task's, features/layout/panes.js's
// openTaskApps), so one a test left attached would open above a later test's view. The instances stay. Then what a
// helper of the test's asked to have undone (`atEnd`). All of it whether the test passed or not: one that failed half
// way must not leave the home changed under the tests after it.
import { expect, test as base, type Frame, type Locator, type Page, type WebSocketRoute } from "@playwright/test";
import { applyHomePatch } from "../src/core/api/home-patch";
import type { HomePatch } from "../src/core/api/types";

const RESIZE_NOTICE = /^ResizeObserver loop completed with undelivered notifications\.?$/;

export const test = base.extend({
  page: async ({ page }, use) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => {
      // (WebKit says ResizeObserver's own notice -- observations left for the next frame, as the spec has it -- as an
      // error of the page's; the other engines don't)
      if (!RESIZE_NOTICE.test(err.message)) errors.push(err.message);
    });
    await readOrigins(page);
    await use(page);
    try {
      expect(errors, "errors thrown in the page").toEqual([]);
    } finally {
      // a request a test's route still answers, as it ends: let go (Playwright's Firefox can fail to, its request gone)
      await page.unrouteAll({ behavior: "ignoreErrors" }).catch(() => {});
      await clearApps(page);
      for (const undo of undos.splice(0).reverse()) await undo(page);
    }
  },
});

const undos: ((page: Page) => Promise<unknown>)[] = [];

// Each app's panel's origin, as the dashboard lists it (/api/apps): a port of the app's own (application_layer/dashboard/
// app_ports.py), chosen as the run's dashboard found it -- read as each test starts.
const origins: Record<string, string> = {};
async function readOrigins(page: Page) {
  const got = (await (await page.request.get("/api/apps")).json()) as { apps: { name: string; origin: string }[] };
  for (const a of got.apps || []) origins[a.name] = a.origin;
}
/** App `name`'s panel's origin: http://127.0.0.1:<its port>. */
export function appOrigin(name: string): string {
  const o = origins[name];
  if (!o) throw new Error(`${name}: no such app listed`);
  return o;
}
/** The panel's own connection to the dashboard (application_layer/dashboard/api/panel_socket.py), played by the test for
 * an instance the test made up (the dashboard knows none such, so it refuses the panel's): its hellos, its message
 * stream, and each handler's call the page hands it (/api/apps/handle) passed on to it, as the dashboard would. Calls
 * are answered null. */
export async function fakePanelSocket(page: Page, instance: string) {
  const conn = `fake-${instance}`;
  let socket: WebSocketRoute | null = null;
  let ids = 0;
  await page.routeWebSocket(new RegExp(`/_galaxia/ws\\?.*instance=${instance}`), (ws) => {
    socket = ws;
    ws.onMessage((raw) => {
      const m = JSON.parse(String(raw)) as { hello?: unknown; id?: number; call?: string };
      if (m.hello) ws.send(JSON.stringify({ hello: { protocol: "1.0", calls: [], conn } }));
      else if (m.call === "ui.on_message") ws.send(JSON.stringify({ reply: m.id, stream: true }));
      else if (m.call) ws.send(JSON.stringify({ reply: m.id, value: null }));
    });
  });
  await page.route("**/api/apps/handle", async (route) => {
    const b = route.request().postDataJSON() as { conn: string; handler: string; args: unknown };
    if (b.conn !== conn) return route.fallback();
    socket?.send(JSON.stringify({ id: (ids += 2), call: b.handler, args: b.args }));
    await route.fulfill({ json: {} });
  });
}
/** App `name`'s panel's frame: the first on its origin (its panel's, before any frame of its own in it). */
export function appFrame(page: Page, name: string): Frame | undefined {
  const o = appOrigin(name);
  return page.frames().find((f) => f.url().startsWith(`${o}/`));
}
/** What a helper changed in the home, undone after the test that called it -- as the test itself would at its end, had
 * it got there (editor-home.ts's startEditor: its actor forgotten), and after the test's own undoing if it did. */
export function atEnd(undo: (page: Page) => Promise<unknown>) {
  undos.push(undo);
}

/** Every app a test opened closed, and every task it made undone: an app open is a row of the list, and an actor in a
 * task one of its row's, in the tests after it. */
async function clearApps(page: Page) {
  type Listed = { instances: { id: string; gatherer: string }[] };
  type Home = { gatherers: { name: string }[]; tasks?: Record<string, { tasked: Record<string, number> }> };
  const home = (await (await page.request.get("/api/home")).json()) as Home;
  for (const g of home.gatherers) {
    const got = (await (await page.request.get(`/api/apps?gatherer=${encodeURIComponent(g.name)}`)).json()) as Listed;
    for (const i of got.instances || [])
      await page.request.post("/api/apps/close", { data: { gatherer: g.name, instance: i.id } });
  }
  const left = ((await (await page.request.get("/api/home")).json()) as Home).tasks || {};
  for (const [g, t] of Object.entries(left))
    if (Object.keys(t.tasked).length)
      await page.request.post("/api/tasks", { data: { gatherer: g, do: "out", items: Object.keys(t.tasked) } });
}
export { expect };

/** The engines the tests run in (playwright.config.ts's projects). */
export type Engine = "chromium" | "firefox" | "webkit";
/** The test (called in it) skipped in `engines`, for a reason outside the dashboard: `why`, said in the run's report.
 * Every one is listed in playwright.config.ts's head. */
export function skipIn(engines: Engine[], why: string) {
  test.skip(engines.includes(test.info().project.name as Engine), why);
}
/** A known bug of the page in these engines, to be fixed (not a test that can't run there): marked, not run, and
 * listed in each run's report as such. */
export function fixmeIn(engines: Engine[], why: string) {
  test.fixme(engines.includes(test.info().project.name as Engine), why);
}
/** Why a test's own paste or copy -- a ClipboardEvent it dispatches, with a DataTransfer it filled -- can't be made in
 * Firefox: Firefox gives such an event (an untrusted one) a clipboard of its own, empty, whatever it was made with. */
export const SYNTHETIC_PASTE =
  "Firefox gives a page's own paste and copy events (a test's ClipboardEvent, its DataTransfer filled) an empty " +
  "clipboard of their own: a test can't paste or copy there";
/** The engine the test runs in. */
export const engine = (): Engine => test.info().project.name as Engine;

/** The caret put at the start or the end of `at`'s words -- as Home or End puts it in Chromium, where Firefox and WebKit on
 * a Mac keep the Mac's own keys (Home and End there move no caret). */
export function caretAt(at: Locator, end: boolean): Promise<void> {
  return at.evaluate((n, end) => {
    const r = document.createRange();
    r.selectNodeContents(n);
    r.collapse(!end);
    getSelection()!.removeAllRanges();
    getSelection()!.addRange(r);
  }, end);
}

/** The key a shortcut's ⌘ or Ctrl is in the page or panel `at`, as its own code tells a Mac (the dashboard's
 * core/page/dom.ts, a panel's): "Meta" where it takes itself to be on one, else "Control". Engines differ: Chromium
 * says the platform of its user agent (Desktop Chrome's: Windows), Firefox and WebKit the computer's (a Mac's, here). */
export function modKey(at: Page | Frame): Promise<"Meta" | "Control"> {
  return at.evaluate(() => {
    const nav = navigator as Navigator & { userAgentData?: { platform?: string } };
    return /mac|iphone|ipad/i.test(nav.userAgentData?.platform || navigator.platform || "") ? "Meta" : "Control";
  });
}

/** An app's panel's menu (features/layout/panes.js's appPanelMenu: where it can be moved, and "Close panel"), opened as the reader
 * opens it -- an app's panel has no head: its row in the list right-clicked (an app in a task: its row in the task's
 * card, the task's row hovered). */
export async function panelMenu(page: Page, pane: Locator): Promise<Locator> {
  const src = (await pane.locator("iframe").getAttribute("src")) || "";
  const id = new URL(src).searchParams.get("instance") || "";
  let row = page.locator(`#agents .app-row[data-instance="${id}"]`);
  if (!(await row.count())) {
    const tasks = page.locator("#agents .agent.task");
    for (let i = 0; i < (await tasks.count()); i++) {
      await page.mouse.move(0, 0); // the pointer come from off the list: the card shown afresh
      await tasks.nth(i).hover();
      const card = page.locator("#actor-card.live");
      await expect(card).toBeVisible();
      row = card.locator(`.c-app-row[data-instance="${id}"] .c-row`);
      if (await row.count()) break;
    }
  }
  await row.click({ button: "right" });
  const menu = page.locator(".row-menu[role=menu]");
  await expect(menu).toHaveCount(1);
  return menu;
}

/** An app's panel (`pane`) closed, the app left open: "Close panel" picked from its menu (panelMenu). */
export async function closePanel(page: Page, pane: Locator) {
  await (await panelMenu(page, pane)).getByRole("menuitem", { name: /Close panel/ }).click();
  await page.mouse.move(0, 0); // the task's card, if one was shown for it, put away
}

/** An agent attached to an app's instance (or detached), as attaching it to the app's task does -- what the panel's
 * head's agents menu asked, before panels had no head. */
export async function attachTo(page: Page, gatherer: string, instance: string, channel: string, on = true) {
  const r = await page.request.post(`/api/apps/${on ? "attach" : "detach"}`, { data: { gatherer, instance, channel } });
  expect(r.ok()).toBe(true);
}

/** The page's streams each its own HTTP request, as before they shared a WebSocket (src/core/api/stream.ts): the socket
 * refused, so the page opens each as an EventSource -- which `page.route` can hold back or answer, as a socket's
 * messages it cannot. */
export const streamsAsRequests = (page: Page) => page.routeWebSocket(/\/api\/ws$/, (ws) => ws.close());

/** The page's streams as the server sends them, each `chat` (what Chat shows of the actor: chat_view.py's view) passed
 * through `change` on its way; `again()` sends the latest again, changed as `change` changes it now. */
export async function chatAs(page: Page, change: (view: Record<string, unknown>) => Record<string, unknown>) {
  let last: [string, Record<string, unknown>] | null = null;
  let socket: WebSocketRoute | null = null;
  await page.routeWebSocket(/\/api\/ws$/, (ws) => {
    socket = ws;
    const server = ws.connectToServer();
    server.onMessage((m) => {
      const [id, name, ...data] = typeof m === "string" ? m.split("\n") : [];
      if (name !== "chat") return ws.send(m);
      last = [id, JSON.parse(data.join("\n"))];
      ws.send(`${id}\nchat\n${JSON.stringify(change(last[1]))}`);
    });
  });
  return {
    again: () => {
      if (socket && last) socket.send(`${last[0]}\nchat\n${JSON.stringify(change(last[1]))}`);
    },
  };
}

/** A stream's home as the server has sent it so far, with its `v`: its `home`, then each `home-patch` made into it
 * (`had`, the one before it); undefined for another event, or a patch before any home. */
export function homeSent(
  had: Record<string, unknown> | undefined,
  name: string,
  data: string,
): Record<string, unknown> | undefined {
  if (name === "home") return JSON.parse(data);
  if (name !== "home-patch" || !had) return undefined;
  const patch = JSON.parse(data) as HomePatch;
  return { ...applyHomePatch(had, patch.changes), v: patch.v };
}

/** The page's homes as the server sends them, each passed through `change` -- its patches made into the home, and the
 * home sent whole -- `again()` sends the latest again, changed as `change` changes it now -- once the stream has sent
 * one (`sent()`): the page's first home comes from /api/home, and the stream sends one only when the home changes. */
export async function homeAs(page: Page, change: (home: Record<string, unknown>) => Record<string, unknown>) {
  const last = new Map<string, Record<string, unknown>>();
  let socket: WebSocketRoute | null = null;
  await page.routeWebSocket(/\/api\/ws$/, (ws) => {
    socket = ws;
    const server = ws.connectToServer();
    server.onMessage((m) => {
      const [id, name, ...data] = typeof m === "string" ? m.split("\n") : [];
      const home = homeSent(last.get(id), name, data.join("\n"));
      if (!home) return ws.send(m);
      last.set(id, home);
      ws.send(`${id}\nhome\n${JSON.stringify(change(structuredClone(home)))}`);
    });
  });
  return {
    again: () => {
      for (const [id, h] of last) socket?.send(`${id}\nhome\n${JSON.stringify(change(structuredClone(h)))}`);
    },
    sent: () => last.size > 0,
  };
}
