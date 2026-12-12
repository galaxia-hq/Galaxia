// A loaded machine's late answers, made to happen every time (2026-12-09, test reliability 10): the page's own read of a
// group's apps (apps.list of a group: openTaskApps', selectApp's instanceOf) answered 1.5 s late while the reader goes on.
// A lone app's row clicked, then "+" pressed at once: the new tab shows nothing -- the click's panel, its read come back,
// not put in the tab the reader has gone to since (layout-tabs-kept:63, apps-alone-back:11 and layout-task-tabs:30 failed
// so on loaded runs: items.ts's selectApp showed it there unconditionally).
import type { Page } from "@playwright/test";
import { expect, isPageOwn, pageRouted, test } from "./test";
import { CLAUDE, CODEX, GATHERER, open } from "./home";
import { popupPage, side } from "./sidebar";

const LATE_MS = 1500;
const tabs = (page: Page) => page.locator(".lay-tabs:visible .lay-tab");
const shown = (page: Page) => page.locator("#top-row > .app-pane[data-app=notepad]:not([hidden])");
const at = (page: Page, folder: string) => page.locator(`#top-row > .app-pane[aria-label="Notepad · ${folder}"]`);
const beside = process.platform === "darwin" ? "Meta" : "Control";
const row = (page: Page, text: string) => side(page).locator("#agents .agent:not([data-of-app])", { hasText: text });
const current = (page: Page, text: string) => row(page, text).locator(".a-main");

test(`a lone app's row clicked, then "+" at once, its group's apps read late: the new tab shows no panel`, async ({
  page,
}) => {
  for (const folder of ["k1", "k2"]) {
    const r = await page.request.post("/api/apps/open", {
      data: { app: "notepad", gatherer: GATHERER, folder: `/w/${folder}` },
    });
    expect(r.ok()).toBe(true);
  }
  await pageRouted(page);
  await open(page);
  const lone = async (folder: string) => {
    await side(page).getByRole("button", { name: "Open Notepad", exact: true }).click({ button: "right" });
    return popupPage(page)
      .getByRole("menuitem")
      .filter({ hasText: new RegExp("^" + folder + "(?:$|\\s|/)") });
  };
  await (await lone("k1")).click();
  await expect(at(page, "k1")).toBeVisible();
  // from now on the page's own reads of a group's apps come late
  (await pageRouted(page)).calls.push((call, args, go, url) => {
    if (!isPageOwn(url) || call !== "apps.list" || typeof args.group !== "string" || !args.group) return false;
    setTimeout(() => go.pass(), LATE_MS);
    return true;
  });
  await (await lone("k2")).click();
  await expect(at(page, "k2")).toBeVisible();
  const n = await tabs(page).count();
  await page.locator(".lay-tab-add").click();
  await expect(tabs(page)).toHaveCount(n + 1);
  await page.waitForTimeout(LATE_MS + 1000); // (every late read answered: what it would put here, put by now)
  await expect(shown(page)).toHaveCount(0);
});

test(`a task opened beside (⌘+click), then another row clicked while its apps are read: the focus stays on that row`, async ({
  page,
}) => {
  await pageRouted(page);
  await open(page);
  await row(page, CLAUDE).click();
  // from now on the page's own reads of a group's apps come late: the task opened beside reads them before its focus
  (await pageRouted(page)).calls.push((call, args, go, url) => {
    if (!isPageOwn(url) || call !== "apps.list" || typeof args.group !== "string" || !args.group) return false;
    setTimeout(() => go.pass(), LATE_MS);
    return true;
  });
  await row(page, CODEX).click({ modifiers: [beside] }); // beside, in the tab shown
  await expect(page.locator("#panes > .pane").nth(1)).toHaveCount(1);
  await row(page, CLAUDE).click(); // open here: in focus
  await expect(current(page, CLAUDE)).toHaveAttribute("aria-current", "true");
  await page.waitForTimeout(LATE_MS + 1000); // (the read answered: what the ⌘+click does after it, done by now)
  await expect(current(page, CLAUDE)).toHaveAttribute("aria-current", "true");
});
