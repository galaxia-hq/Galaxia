// A PANEL SHOWN AGAIN IS PLACED FIRST (features/layout/place.ts): a panel out of sight -- the page's own pane laid away
// while another tab shows, an app's panel held for the tab left -- shown again is put at its place before it is shown,
// so its frame (in a process of its own, as shipped) never lays out at a passing size between: an <iframe>'s own, no
// width and 150 high, as it was for a frame where the pane was shown and placed after. Each frame here notes each size
// its window is given; shown again, it is given its place's size alone.
import type { FrameLocator, Page } from "@playwright/test";
import { expect, test } from "./test";
import { CLAUDE, CODEX, open } from "./home";
import { addNotepad } from "./task-home";
import { side } from "./sidebar";

const row = (page: Page, text: string) => side(page).locator("#agents .agent:not([data-of-app])", { hasText: text });
const tabs = (page: Page) => page.locator(".lay-tabs:visible .lay-tab");
const notepad = (page: Page) => page.locator("#top-row > .app-pane[data-app=notepad]");
type Sized = Window & { sizes?: [number, number][] };

test.beforeEach(async ({ page }) => {
  // every panel's frame notes each size its window is given
  await page.context().addInitScript(() => {
    if (!/[?&]host=/.test(location.href)) return;
    const w = window as Sized;
    w.sizes = [];
    addEventListener("resize", () => w.sizes!.push([innerWidth, innerHeight]));
  });
});

/** The sizes frame `f` was given since `from` (its count of them then) but none (hidden: 0 by 0), and the size it has. */
const givenSince = (f: FrameLocator, from: number) =>
  f.locator("body").evaluate((_b, n) => {
    const w = window as Sized;
    return { given: w.sizes!.slice(n).filter(([x, y]) => x || y), now: [innerWidth, innerHeight] };
  }, from);
const count = (f: FrameLocator) => f.locator("body").evaluate(() => (window as Sized).sizes!.length);

test("the page's own pane, laid away while a new tab shows, is placed before it is shown again", async ({ page }) => {
  await open(page);
  await row(page, CLAUDE).click();
  const chat = page.locator("#pane-here iframe.app-frame").contentFrame();
  await expect(chat.locator("#main")).toBeVisible();
  for (let i = 0; i < 3; i++) {
    const from = await count(chat);
    await page.locator(".lay-tab-add").click(); // a new tab: the pane laid away
    await expect(page.locator("#pane-here")).toBeHidden();
    await tabs(page).nth(0).click(); // shown again
    await expect(page.locator("#pane-here")).toBeVisible();
    await page.waitForTimeout(300);
    const { given, now } = await givenSince(chat, from);
    for (const size of given) expect(size).toEqual(now); // its place's size, never another between
    await expect(tabs(page)).toHaveCount(1); // (the new tab, left holding nothing, gone)
  }
});

test("an app's panel held for the tab left is placed before it is shown again", async ({ page }) => {
  await open(page);
  await row(page, CLAUDE).click();
  await addNotepad(page, row(page, CLAUDE));
  await expect(notepad(page)).toBeVisible();
  const frame = notepad(page).locator("iframe").contentFrame();
  await row(page, CODEX).click(); // tab 2: the Notepad's panel held for tab 1
  await expect(tabs(page)).toHaveCount(2);
  for (let i = 0; i < 3; i++) {
    await expect(notepad(page)).toBeHidden();
    const from = await count(frame);
    await tabs(page).nth(0).click(); // shown again
    await expect(notepad(page)).toBeVisible();
    await page.waitForTimeout(300);
    const { given, now } = await givenSince(frame, from);
    for (const size of given) expect(size).toEqual(now);
    await tabs(page).nth(1).click();
  }
});
