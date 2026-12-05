// ITEMS IN WINDOWS OF THEIR OWN (DESIGN.md, step 29: features/layout/windows.ts). In the desktop app -- played here: its
// preload's agApp.openWindow, closeWindow, dragOut and dragOutEnd -- an actor's pane or an app's panel is taken into a
// window of its own, from its menu or dragged out of the window, and closed where it was; a window's page shows its item
// alone (no top bar, list or tab bar), keeps its layout in its own storage, never the main window's, and closes once its
// item is closed. A screen tab (29.2) too: its tasks shown there as they were laid out. As each is dragged, the desktop
// app is told what to picture and where it is held, and told once the drag is over, however it ends. In a browser, none
// of it is offered.
import type { Page } from "@playwright/test";
import { chat, expect, oneProcess, panelMenu, paneChat, test } from "./test";
import { CLAUDE, CODEX, GATHERER, open } from "./home";
import { addNotepad } from "./task-home";
import { side } from "./sidebar";

oneProcess(); // (a drag out of a frame: e2e/test.ts)

type Place = { x: number; y: number; w: number; h: number };
type Asked = { spec: Record<string, string>; at: Place };
type Drag = {
  spec: Record<string, string>;
  shot: Place | null;
  hold: { x: number; y: number };
  size: { w: number; h: number };
};
/** The desktop app's windows, played before the page loads: each window it is asked for kept, and made at once; each
 * close of the window the page asks, counted; each drag it is told of kept, and each end of one, in order. */
async function desktopWindows(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as {
      agApp: unknown;
      __windows: unknown[];
      __closed: number;
      __drags: unknown[];
      __said: string[];
    };
    w.__windows = [];
    w.__closed = 0;
    w.__drags = [];
    w.__said = [];
    w.agApp = {
      openWindow: (spec: unknown, at: unknown) => {
        w.__windows.push({ spec, at });
        w.__said.push("open");
        return Promise.resolve(true);
      },
      closeWindow: () => void w.__closed++,
      dragOut: (spec: unknown, shot: unknown, hold: unknown, size: unknown) => {
        w.__drags.push({ spec, shot, hold, size });
        w.__said.push("drag");
        return Promise.resolve(true);
      },
      dragOutEnd: () => void w.__said.push("end"),
    };
  });
  return {
    asked: () => page.evaluate(() => (window as unknown as { __windows: Asked[] }).__windows),
    closed: () => page.evaluate(() => (window as unknown as { __closed: number }).__closed),
    drags: () => page.evaluate(() => (window as unknown as { __drags: Drag[] }).__drags),
    said: () => page.evaluate(() => (window as unknown as { __said: string[] }).__said),
  };
}
const tabs = (page: Page) => page.locator(".lay-tabs:visible .lay-tab");
const notesShown = (page: Page) => page.locator("#top-row > .app-pane[data-app=notepad]:not([hidden])");
const actorRow = (page: Page) => side(page).locator("#agents .agent", { hasText: CLAUDE });
const windowMenuItem = (page: Page) =>
  page.locator(".row-menu[role=menu]").getByRole("menuitem", { name: "Open in new window" });
/** The page of a window of its own showing `spec`, in a page of its own (as the desktop app opens one). */
async function windowPage(page: Page, spec: Record<string, string>): Promise<Page> {
  const other = await page.context().newPage();
  await desktopWindows(other);
  await other.goto(`/?${new URLSearchParams({ window: JSON.stringify(spec) })}`);
  return other;
}

test("an actor's pane opened in a window of its own from its menu: asked of the desktop app, closed here", async ({
  page,
}) => {
  const app = await desktopWindows(page);
  await open(page);
  await actorRow(page).click();
  await expect(chat(page).locator("#panes .fl-grid")).toBeVisible();
  const box = (await page.locator("#pane-here").boundingBox())!;
  await chat(page).locator("#pane-here > .pane-top").click({ button: "right" });
  await windowMenuItem(page).click();
  await expect.poll(async () => (await app.asked()).length).toBe(1);
  const [{ spec, at }] = await app.asked();
  expect(spec).toMatchObject({ kind: "item", group: GATHERER, name: CLAUDE });
  expect(spec.task).toContain(spec.item); // (an actor alone: its task is its own)
  expect(at).toEqual({ x: box.x + 24, y: box.y + 24, w: box.width, h: box.height }); // over the pane, down and right
  await expect(page.locator("#pane-here")).toBeHidden(); // closed here, as its × closes it
});

test("a window's page shows its actor alone -- no top bar, list or tabs -- and closes with it", async ({ page }) => {
  const app = await desktopWindows(page);
  await open(page);
  await actorRow(page).click();
  await chat(page).locator("#pane-here > .pane-top").click({ button: "right" });
  await windowMenuItem(page).click();
  await expect.poll(async () => (await app.asked()).length).toBe(1);
  const kept = await page.evaluate(() => localStorage.getItem("ag-platform-layout"));
  const [{ spec }] = await app.asked();
  const own = await windowPage(page, spec);
  await expect(own).toHaveTitle(CLAUDE);
  await expect(paneChat(own.locator("#pane-here")).locator("#panes .fl-grid")).toBeVisible();
  for (const part of [".topbar", ".side", "#slot-side"]) await expect(own.locator(part)).toBeHidden();
  const ownWindow = await own.evaluate(() => sessionStorage.getItem("ag-platform-layout"));
  expect(ownWindow).toContain(spec.item); // its layout its own,
  expect(await own.evaluate(() => localStorage.getItem("ag-platform-layout"))).toBe(kept); // the main window's untouched
  // its item closed (its ×, in its Chat): the window closes
  await paneChat(own.locator("#pane-here")).locator("#pane-close").click();
  await expect.poll(() => own.evaluate(() => (window as unknown as { __closed: number }).__closed)).toBe(1);
});

test("an app's panel opened in a window of its own from its row's menu, and shown there alone", async ({ page }) => {
  const app = await desktopWindows(page);
  await open(page);
  await actorRow(page).click();
  await addNotepad(page, actorRow(page));
  const notes = page.locator("#top-row > .app-pane[data-app=notepad]:not([hidden])");
  await expect(notes).toHaveCount(1);
  await (await panelMenu(page, notes)).getByRole("menuitem", { name: "Open in new window" }).click();
  await expect.poll(async () => (await app.asked()).length).toBe(1);
  const [{ spec }] = await app.asked();
  expect(spec).toMatchObject({ kind: "item", group: GATHERER, app: "notepad" });
  expect(spec.item).toMatch(/^app:/);
  await expect(notes).toHaveCount(0); // closed here
  const own = await windowPage(page, spec);
  await expect(own.locator("#top-row > .app-pane[data-app=notepad]:not([hidden])")).toHaveCount(1);
  await expect(own.locator("#pane-here")).toBeHidden(); // its task's actor not shown with it
});

test("a window of its own is never a phone's page: narrowed, its item alone fills it, its × there", async ({
  page,
}) => {
  const app = await desktopWindows(page);
  await open(page);
  await actorRow(page).click();
  await addNotepad(page, actorRow(page));
  const notes = page.locator("#top-row > .app-pane[data-app=notepad]:not([hidden])");
  await expect(notes).toHaveCount(1);
  await (await panelMenu(page, notes)).getByRole("menuitem", { name: "Open in new window" }).click();
  await chat(page).locator(".fl-grip, #pane-here > .pane-top").first().click({ button: "right" });
  await windowMenuItem(page).click();
  await expect.poll(async () => (await app.asked()).length).toBe(2);
  const [panel, pane] = (await app.asked()).map((a) => a.spec);
  // its app's panel: alone, its task's actor not brought back under it at a phone's width
  const own = await windowPage(page, panel);
  await expect(own.locator("#top-row > .app-pane[data-app=notepad]:not([hidden])")).toHaveCount(1);
  await own.setViewportSize({ width: 480, height: 420 });
  const fills = async (l: ReturnType<Page["locator"]>) => {
    const b = (await l.boundingBox())!;
    return b.width > 440 && b.height > 380; // (the whole window, but its frame's margin)
  };
  await expect.poll(() => fills(own.locator("#top-row > .app-pane[data-app=notepad]"))).toBe(true);
  await expect(own.locator("#pane-here")).toBeHidden();
  // its actor's pane: the whole window, its × shown
  const other = await windowPage(page, pane);
  await other.setViewportSize({ width: 420, height: 380 });
  await expect(paneChat(other.locator("#pane-here")).locator("#panes .fl-grid")).toBeVisible();
  await expect
    .poll(async () => {
      const b = (await other.locator("#pane-here").boundingBox())!;
      return b.width > 390 && b.height > 340; // (the whole window, but its frame's margin)
    })
    .toBe(true);
  await expect(paneChat(other.locator("#pane-here")).locator("#pane-close")).toBeVisible();
});

test("a pane dragged out of the window by its head and let go there: in a window of its own, under the pointer", async ({
  page,
}) => {
  const app = await desktopWindows(page);
  await open(page);
  await actorRow(page).click();
  await expect(chat(page).locator("#panes .fl-grid")).toBeVisible();
  const head = (await chat(page).locator("#pane-here > .pane-top").boundingBox())!;
  const pane = (await page.locator("#pane-here").boundingBox())!;
  const from = { x: head.x + 60, y: head.y + head.height / 2 };
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(from.x + 10, from.y + 10, { steps: 3 });
  const vw = page.viewportSize()!.width;
  await page.mouse.move(vw + 200, from.y + 40, { steps: 8 }); // past the window's right edge
  await page.mouse.up();
  await expect.poll(async () => (await app.asked()).length).toBe(1);
  const [{ spec, at }] = await app.asked();
  expect(spec).toMatchObject({ kind: "item", group: GATHERER, name: CLAUDE });
  // the point held kept under the pointer: the pane's top left as far from it as it was (from where the press became a
  // drag, a few pixels on from where it was pressed)
  const near = (a: number, b: number) => expect(Math.abs(a - b)).toBeLessThanOrEqual(8);
  near(at.x, vw + 200 - (from.x - pane.x));
  near(at.y, from.y + 40 - (from.y - pane.y));
  expect([Math.round(at.w), Math.round(at.h)]).toEqual([Math.round(pane.width), Math.round(pane.height)]);
  await expect(page.locator("#pane-here")).toBeHidden();
  // (29.2) the desktop app told of the drag as it began -- the pane to picture, the point held -- and of its end, after
  // the window it opened
  const [drag] = await app.drags();
  expect(drag.spec).toEqual(spec);
  expect(drag.shot).toEqual({ x: pane.x, y: pane.y, w: pane.width, h: pane.height });
  near(drag.hold.x + pane.x, from.x);
  near(drag.hold.y + pane.y, from.y);
  await expect.poll(() => app.said()).toEqual(["drag", "open", "end"]);
});

test("a pane's drag let go in the window, or given up by Esc: the desktop app told it is over, no window", async ({
  page,
}) => {
  const app = await desktopWindows(page);
  await open(page);
  await actorRow(page).click();
  await expect(chat(page).locator("#panes .fl-grid")).toBeVisible();
  const head = (await chat(page).locator("#pane-here > .pane-top").boundingBox())!;
  const from = { x: head.x + 60, y: head.y + head.height / 2 };
  const vw = page.viewportSize()!.width;
  // out of the window and back in, let go there
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(from.x + 10, from.y + 10, { steps: 3 });
  await page.mouse.move(vw + 150, from.y + 40, { steps: 6 });
  await page.mouse.move(from.x + 30, from.y + 60, { steps: 6 });
  await page.mouse.up();
  await expect.poll(() => app.said()).toEqual(["drag", "end"]);
  // out, then Esc, then let go out there
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(from.x + 10, from.y + 10, { steps: 3 });
  await page.mouse.move(vw + 150, from.y + 40, { steps: 6 });
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await expect.poll(() => app.said()).toEqual(["drag", "end", "drag", "end"]);
  expect(await app.asked()).toEqual([]);
  await expect(page.locator("#pane-here")).toBeVisible();
});

test("an item's row dragged out of the window from the list and let go there: that item in a window of its own", async ({
  page,
}) => {
  const app = await desktopWindows(page);
  await open(page);
  const row = side(page).locator("#agents .agent", { hasText: CODEX });
  const b = (await row.boundingBox())!;
  const from = { x: b.x + b.width / 2, y: b.y + b.height / 2 };
  const vh = page.viewportSize()!.height;
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(from.x + 10, from.y + 10, { steps: 3 });
  await page.mouse.move(from.x + 10, vh + 150, { steps: 10 }); // past the window's bottom edge
  await page.mouse.up();
  await expect.poll(async () => (await app.asked()).length).toBe(1);
  const [{ spec, at }] = await app.asked();
  expect(spec).toMatchObject({ kind: "item", group: GATHERER });
  expect(spec.item).not.toMatch(/^app:/);
  expect(at.y).toBeGreaterThan(vh); // where it was let go
});

/** Claude with a Notepad, one task, in tab 1; Codex in tab 2, shown. */
async function twoTabs(page: Page) {
  await open(page);
  await actorRow(page).click();
  await addNotepad(page, actorRow(page));
  await expect(notesShown(page)).toHaveCount(1);
  await side(page).locator("#agents .agent", { hasText: CODEX }).click();
  await expect(tabs(page)).toHaveCount(2);
  await expect(tabs(page).nth(1)).toHaveAttribute("aria-selected", "true");
}

test("a screen tab opened in a window of its own from its menu: its tasks there as they were, the tab gone here", async ({
  page,
}) => {
  const app = await desktopWindows(page);
  await twoTabs(page);
  const id = await tabs(page).nth(0).getAttribute("data-id");
  await tabs(page).nth(0).click({ button: "right" });
  await windowMenuItem(page).click();
  await expect.poll(async () => (await app.asked()).length).toBe(1);
  const [{ spec, at }] = await app.asked();
  expect(spec).toMatchObject({ kind: "tab", tab: id });
  const work = (await page.locator(".work").boundingBox())!;
  expect([Math.round(at.w), Math.round(at.h)]).toEqual([Math.round(work.width), Math.round(work.height)]);
  await expect(tabs(page)).toHaveCount(1); // closed here, as its × closes it
  await expect(tabs(page).nth(0)).toHaveAttribute("aria-selected", "true");
  // its window's page: Claude's pane and its Notepad, side by side as they were; no top bar, list or tabs
  const own = await windowPage(page, spec);
  await expect(paneChat(own.locator("#pane-here")).locator("#panes .fl-grid")).toBeVisible();
  await expect(notesShown(own)).toHaveCount(1);
  for (const part of [".topbar", ".side", ".lay-tabs"]) await expect(own.locator(part).first()).toBeHidden();
  expect(await own.evaluate(() => (window as unknown as { __closed: number }).__closed)).toBe(0);
});

test("a tab's window closes once its last panel is closed", async ({ page }) => {
  const app = await desktopWindows(page);
  await open(page);
  await side(page).locator("#agents .agent", { hasText: CODEX }).click();
  await expect(tabs(page)).toHaveCount(1);
  const id = await tabs(page).nth(0).getAttribute("data-id");
  await tabs(page).nth(0).click({ button: "right" });
  await windowMenuItem(page).click();
  await expect.poll(async () => (await app.asked()).length).toBe(1);
  const [{ spec }] = await app.asked();
  expect(spec).toMatchObject({ kind: "tab", tab: id });
  const own = await windowPage(page, spec);
  await expect(paneChat(own.locator("#pane-here")).locator("#panes .fl-grid")).toBeVisible();
  await paneChat(own.locator("#pane-here")).locator("#pane-close").click();
  await expect.poll(() => own.evaluate(() => (window as unknown as { __closed: number }).__closed)).toBe(1);
});

test("a tab dragged off the bar and let go out of the window: in a window of its own, pictured as it went", async ({
  page,
}) => {
  const app = await desktopWindows(page);
  await twoTabs(page);
  const id = await tabs(page).nth(1).getAttribute("data-id"); // Codex's, shown
  const chip = (await tabs(page).nth(1).boundingBox())!;
  const vw = page.viewportSize()!.width;
  await page.mouse.move(chip.x + chip.width / 2, chip.y + chip.height / 2);
  await page.mouse.down();
  await page.mouse.move(chip.x + chip.width / 2 + 10, chip.y + chip.height / 2 + 10, { steps: 3 });
  await page.mouse.move(vw + 200, chip.y + 60, { steps: 8 }); // past the window's right edge
  await page.mouse.up();
  await expect.poll(async () => (await app.asked()).length).toBe(1);
  const [{ spec }] = await app.asked();
  expect(spec).toMatchObject({ kind: "tab", tab: id });
  const [drag] = await app.drags();
  expect(drag.spec.tab).toBe(id);
  const work = (await page.locator(".work").boundingBox())!;
  expect(drag.shot).toEqual({ x: work.x, y: work.y, w: work.width, h: work.height }); // the tab shown: pictured
  await expect.poll(() => app.said()).toEqual(["drag", "open", "end"]);
  await expect(tabs(page)).toHaveCount(1);
});

test("in a browser, no window of its own is offered", async ({ page }) => {
  await open(page);
  await actorRow(page).click();
  await chat(page).locator("#pane-here > .pane-top").click({ button: "right" });
  await expect(windowMenuItem(page)).toHaveCount(0);
});
