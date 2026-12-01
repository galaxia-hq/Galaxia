// A bar between a Chat pane and a Browser's pane dragged in the app, let go over the Browser's native page: the drag
// ends, and the page is shown again over its pane at the pane's new size. While a bar is dragged the native page is out
// of sight under its still picture (the panels' frames let the pointer by, so the page takes its pane to be covered);
// a drag that never ended kept the resize cursor over the work area, nothing in the panels' frames clickable, and the
// page hidden -- the pane black past its picture -- until the platform's page was loaded again. The release over a
// native page is the native page's, which the platform's page never hears: the app tells it (browsers.ts's `onRelease`,
// agApp.onReleased), and the page ends the drag (frontend/compositor/src/core/page/press-drag.ts; the other ways a drag
// ends, frontend/compositor/e2e/layout-drag-ends.spec.ts). So does a drag of a panel's own, in its frame -- Chat's pane
// picked up by its head -- which the page tells of that release (every panel's kit ends the presses it follows:
// galaxia.ui.followPress). The Browser app's clone: GALAXIA_BROWSER_APP (e2e/apps.ts).
import { _electron as electron, expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { execFileSync, spawn, type ChildProcess } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import http from "node:http";
import type { AddressInfo } from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { appsEnv, BROWSER_APP, NO_BROWSER_APP } from "./apps.ts";
import { actorRow, appWindow, chat, platformShown } from "./page.ts";
import { portsOf } from "./ports.ts";

const DESKTOP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const REPO = path.resolve(DESKTOP, "..", ".."); // the repository: this folder is its frontend/desktop/
const PYTHON = process.env.GALAXIA_PYTHON || "";
test.skip(!PYTHON, "GALAXIA_PYTHON (a Python with ag's platform packages) is needed to run real platforms");
test.skip(!BROWSER_APP, NO_BROWSER_APP);

const ports = portsOf("drag");
const PAGE = `<!doctype html><title>Wide</title><body style="margin:0;background:rgb(0,128,255)"><h1>Wide</h1>`;

let scratch = "";
let home = "";
let port = 0;
let site = "";
let key = "";
let platform: ChildProcess | null = null;
let siteServer: http.Server | null = null;

function env(): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(process.env)) if (v !== undefined) out[k] = v;
  for (const k of ["GALAXIA_AGENT", "GALAXIA_PLATFORM", "GALAXIA_STUB_HARNESS", "ANTHROPIC_BASE_URL"]) delete out[k];
  out.GALAXIA_DAEMON_STOPS_WITH_PLATFORM = "1"; // its agent daemon stopped with the test's platform
  Object.assign(out, appsEnv(true)); // no index of apps; the Browser app (e2e/apps.ts)
  return out;
}
/** Each app's panel's origin, as the platform lists it. */
const origins: Record<string, string> = {};
async function originOf(app: string): Promise<URL> {
  if (!origins[app]) {
    const got = (await ask("/api/apps")) as { apps?: { name: string; origin: string }[] };
    for (const a of got.apps || []) origins[a.name] = a.origin;
  }
  if (!origins[app]) throw new Error(`${app}: no such app listed`);
  return new URL(origins[app]);
}
/** A request to the platform (`app`: to that app's own origin, as its panel makes one): its JSON answer. */
async function ask(route: string, body?: unknown, app?: string): Promise<Record<string, unknown>> {
  const at = app ? Number((await originOf(app)).port) : port;
  return new Promise((resolve, reject) => {
    const data = body === undefined ? undefined : JSON.stringify(body);
    const host = `127.0.0.1:${at}`;
    const req = http.request(
      { host: "127.0.0.1", port: at, path: route, method: data === undefined ? "GET" : "POST",
        headers: { "content-type": "application/json", origin: `http://${host}`, host } },
      (res) => {
        let text = "";
        res.on("data", (c) => (text += c));
        res.on("end", () => {
          try {
            resolve(JSON.parse(text) as Record<string, unknown>);
          } catch {
            reject(new Error(`${route}: ${res.statusCode} ${text.slice(0, 200)}`));
          }
        });
      },
    );
    req.on("error", reject);
    req.end(data);
  });
}
async function until(check: () => Promise<boolean>, ms = 60_000): Promise<void> {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    if (await check()) return;
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error("timed out");
}
/** The app's native pages: each one's address, whether it shows, and where. */
const pagesOf = (app: ElectronApplication) =>
  app.evaluate(({ BrowserWindow }) => {
    const w = BrowserWindow.getAllWindows()[0];
    return w.contentView.children
      .filter((v) => (v as Electron.WebContentsView).webContents !== w.webContents)
      .map((v) => ({ url: (v as Electron.WebContentsView).webContents.getURL(), visible: v.getVisible(), bounds: v.getBounds() }));
  });
const panel = (page: Page) => page.locator(".app-pane[data-app=browser]");
/** Where the Browser's screen is in the window: its panel's frame, and the screen in it. */
async function screenOf(page: Page) {
  const f = await panel(page).locator("iframe").evaluate((el) => {
    const r = el.getBoundingClientRect();
    return { x: r.left + el.clientLeft, y: r.top + el.clientTop };
  });
  const s = await panel(page).frameLocator("iframe").locator(".bw-stage").evaluate((el) => {
    const r = el.getBoundingClientRect();
    return { x: r.left, y: r.top, w: r.width, h: r.height };
  });
  return { x: f.x + s.x, y: f.y + s.y, width: s.w, height: s.h };
}
/** The page at `site` shown over the Browser's screen, as large as it is now: its view's place. */
async function over(app: ElectronApplication, page: Page, what: string) {
  let last: unknown = null;
  await until(async () => {
    const want = await screenOf(page);
    const b = (await pagesOf(app)).find((p) => p.url === site && p.visible)?.bounds;
    last = { want, b };
    return !!b && Math.abs(b.x - want.x) < 2 && Math.abs(b.y - want.y) < 2 && Math.abs(b.width - want.width) < 2 &&
      Math.abs(b.height - want.height) < 2;
  }, 10_000).catch(() => {
    throw new Error(`${what}: ${JSON.stringify(last)}`);
  });
  return (await pagesOf(app)).find((p) => p.url === site && p.visible)!.bounds;
}
/** The drag over: no resize cursor over the work area, the panels' frames taking the pointer again, the bar not
 * marked. */
async function dragOver(page: Page) {
  await expect(page.locator(".work[data-resizing]")).toHaveCount(0);
  await expect(page.locator(".lay-bar.on")).toHaveCount(0);
  const chat = (await page.locator("#pane-here").boundingBox())!;
  const at = await page.evaluate(([x, y]) => {
    const el = document.elementFromPoint(x, y)!;
    return { cursor: getComputedStyle(el).cursor, frame: el.localName === "iframe" };
  }, [chat.x + chat.width / 2, chat.y + chat.height / 2]);
  expect(at.frame).toBe(true); // (Chat's frame takes the pointer again)
  expect(at.cursor).not.toMatch(/resize/);
  expect(await page.locator(".work").evaluate((w) => getComputedStyle(w).cursor)).not.toMatch(/resize/);
}

test.beforeAll(async () => {
  scratch = mkdtempSync("/tmp/agdr-"); // short: ag's notification socket in the home must fit macOS's limit
  home = path.join(scratch, "home");
  const root = path.join(scratch, "site");
  mkdirSync(home);
  mkdirSync(root);
  ports.keepApps(home);
  execFileSync(PYTHON, ["-c", [
    "import os",
    "from galaxia.agents.context.home import home",
    "h = home(); h.ensure()",
    "p = os.path.join(h.root, 'config.toml'); s = open(p).read()",
    "open(p, 'w').write(s.replace('model = \"\"', 'model = \"claude-code/haiku\"', 1) + '\\n[platform]\\nchat = \"headless\"\\n')",
    "home().manager('g').init('g')",
  ].join("\n")], { cwd: REPO, env: { ...env(), GALAXIA_HOME: home } });
  siteServer = http.createServer((_req, res) => {
    res.setHeader("content-type", "text/html");
    res.end(PAGE);
  });
  await new Promise<void>((r) => siteServer!.listen(ports.site, "127.0.0.1", r));
  site = `http://127.0.0.1:${(siteServer.address() as AddressInfo).port}/`;
  port = await ports.platform();
  const stubbed = { ...env(), GALAXIA_STUB_HARNESS: "1" }; // the stub in every harness's place: nothing real run
  platform = spawn(PYTHON, ["-m", "application_layer.server", "--home", home, "--port", String(port)], { cwd: REPO, env: stubbed,
    stdio: process.env.AG_E2E_DEBUG ? ["ignore", "inherit", "inherit"] : "ignore" });
  await until(async () => (await ask("/api/home").catch((): Record<string, unknown> => ({}))).home === home);
  const made = await ask("/api/apps/start", { app: "browser", gatherer: "g", cwd: root, harness: "claude" });
  key = String((made.instance as { id: string }).id);
});

test.afterAll(async () => {
  if (platform && platform.exitCode === null) {
    const gone = new Promise((r) => platform!.once("exit", r));
    platform.kill();
    await gone;
  }
  siteServer?.close();
  rmSync(scratch, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
});

test("a bar beside a Browser dragged and let go over its native page: the drag over, the page shown at its pane's new size", async () => {
  const app = await electron.launch({ args: [DESKTOP, "--home", home, "--port", String(port)], env: env() });
  if (process.env.AG_E2E_DEBUG) app.process().stdout?.on("data", (d) => process.stdout.write(`[app] ${d}`));
  try {
    const page = await appWindow(app, port);
    await platformShown(page, port);
    await actorRow(page).click();
    await expect(panel(page)).toHaveCount(1); // the Browser above its actor's pane
    expect((await ask(`/api/w/g/${key}/nav`, { url: site }, "browser")).done).toBe(site);
    // the chat to the left of the Browser (its head's menu): the two side by side, a bar between them
    await page.locator("#pane-here iframe.app-frame").contentFrame().locator("#pane-here > .pane-top")
      .click({ button: "right", position: { x: 30, y: 10 } });
    await page.locator(".row-menu[role=menu]").getByRole("menuitem", { name: /To the left/ }).click();
    await page.mouse.move(5, 5);
    const bar = page.locator('.lay-bar[data-dir="row"]:not(.still)');
    await expect(bar).toHaveCount(1);
    let was = await over(app, page, "beside the chat");

    // dragged 150 px left, the Browser's pane wider; let go there, over its native page (the page told)
    const press = async () => {
      const b = (await bar.boundingBox())!;
      const x = b.x + b.width / 2 - 1, y = b.y + b.height / 2; // (the bar's middle: its right edge is under the page)
      await page.mouse.move(x, y);
      await page.mouse.down();
      await page.mouse.move(x - 150, y, { steps: 10 });
      await expect(page.locator('.work[data-resizing="row"]')).toHaveCount(1);
      return { x: x - 150, y };
    };
    let at = await press();
    await page.mouse.move(at.x + 40, at.y); // (onto the Browser's screen: the bar follows)
    await page.mouse.up();
    await dragOver(page);
    let now = await over(app, page, "let go");
    expect(now.width).toBeGreaterThan(was.width + 80);
    was = now;

    // again, let go over the native page as the window has it: the release the native page's alone (its webContents
    // given the button's release where the pointer is over it), which the platform's page never hears
    at = await press();
    const released = await app.evaluate(({ BrowserWindow }, [x, y]) => {
      const w = BrowserWindow.getAllWindows()[0];
      const v = w.contentView.children.find((c) => (c as Electron.WebContentsView).webContents !== w.webContents)!;
      const b = v.getBounds();
      (v as Electron.WebContentsView).webContents.sendInputEvent({ type: "mouseUp", x: x - b.x + 20, y: y - b.y, button: "left", clickCount: 1 });
      return true;
    }, [at.x, at.y]);
    expect(released).toBe(true);
    await dragOver(page);
    now = await over(app, page, "let go over the native page");
    expect(now.width).toBeGreaterThan(was.width + 80);
    // the pointer moved on (Playwright's button still held for the platform's page), then let go: the drag stays over
    await page.mouse.move(at.x - 100, at.y, { steps: 4 });
    await page.mouse.up();
    await dragOver(page);
    expect((await over(app, page, "after")).width).toBe(now.width);
  } finally {
    await app.close();
  }
});

test("Chat's pane dragged by its head and let go over the Browser's native page: the drag over, nothing moved", async () => {
  const app = await electron.launch({ args: [DESKTOP, "--home", home, "--port", String(port)], env: env() });
  if (process.env.AG_E2E_DEBUG) app.process().stdout?.on("data", (d) => process.stdout.write(`[app] ${d}`));
  try {
    const page = await appWindow(app, port);
    await platformShown(page, port);
    await actorRow(page).click();
    await expect(panel(page)).toHaveCount(1);
    expect((await ask(`/api/w/g/${key}/nav`, { url: site }, "browser")).done).toBe(site);
    await over(app, page, "shown");
    const here = page.locator("#pane-here"),
      was = (await here.boundingBox())!;
    const head = (await chat(page).locator("#pane-here > .pane-top").boundingBox())!;
    const screen = await screenOf(page);
    // picked up by its head (Chat's frame's drag: the pointer its own), over the Browser's screen: the page's cover
    // over the work area while it goes
    const x = head.x + 30, y = head.y + head.height / 2;
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x + 10, y + 10, { steps: 3 });
    const at = { x: screen.x + screen.width / 2, y: screen.y + screen.height / 2 };
    await page.mouse.move(at.x, at.y, { steps: 8 });
    await expect(page.locator(".lay-cover")).toHaveCount(1);
    // let go over the native page as the window has it: the release the native page's alone, which neither the page
    // nor Chat's frame hears -- the app tells the page, the page Chat's frame
    const released = await app.evaluate(({ BrowserWindow }, [x, y]) => {
      const w = BrowserWindow.getAllWindows()[0];
      const v = w.contentView.children.find((c) => (c as Electron.WebContentsView).webContents !== w.webContents)!;
      const b = v.getBounds();
      (v as Electron.WebContentsView).webContents.sendInputEvent({ type: "mouseUp", x: x - b.x, y: y - b.y, button: "left", clickCount: 1 });
      return true;
    }, [at.x, at.y]);
    expect(released).toBe(true);
    await expect(page.locator(".lay-cover")).toHaveCount(0);
    // the pointer moved on (Playwright's button still held for the platform's page), then let go: nothing more
    await page.mouse.move(at.x - 40, at.y, { steps: 4 });
    await page.mouse.up();
    await expect(page.locator(".lay-cover")).toHaveCount(0);
    expect(await here.boundingBox()).toEqual(was);
    await over(app, page, "after");
  } finally {
    await app.close();
  }
});
