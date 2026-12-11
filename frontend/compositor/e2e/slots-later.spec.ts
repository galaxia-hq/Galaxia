// The places out of sight loaded later (features/layout/slots.ts): the overlay's apps (the Monitor, Groups), the corner's
// (Notifications) and the new tab's (the Launcher, while no tab showing nothing is in sight) placed once the panels in
// sight have started -- each one's frame loaded and its connection open -- not as the page starts, where they would go
// before them; one asked for meanwhile placed at once.
import type { Page } from "@playwright/test";
import { open } from "./home";
import { appOrigin, expect, test } from "./test";
import { side } from "./sidebar";

const overlay = (page: Page, app: string) => page.locator(`#slot-overlay .app-pane[data-app=${app}] > iframe`);
const corner = (page: Page) => page.locator("#slot-corner .app-pane[data-app=notifications] > iframe");
const launcherFrame = (page: Page) => page.locator(".work > .lay-empty .app-pane[data-app=launcher] > iframe");

/** Chat's panel's page held, from now till the answer's let go: the panel in sight that has not started. */
async function holdChat(page: Page): Promise<() => void> {
  let go = () => {};
  const held = new Promise<void>((r) => (go = r));
  const chat = appOrigin("chat");
  await page.route(
    (u) => u.origin === chat && u.pathname === "/",
    async (route) => {
      await held;
      await route.continue().catch(() => {});
    },
  );
  return go;
}
/** The page opened on the first actor's pane (Chat's): the actor shown, as the page starts next time. */
async function openOnActor(page: Page) {
  await open(page);
  await side(page).locator("#agents .agent:not([data-of-app])").first().click();
  await expect(page.locator("#pane-here iframe.app-frame")).toHaveCount(1);
}

test("the overlay's, the corner's and the new tab's apps are made once the panels in sight have started", async ({
  page,
}) => {
  await openOnActor(page);
  const go = await holdChat(page);
  await page.reload({ waitUntil: "domcontentloaded" }); // (its load waits on every frame made by then: Chat's, held)
  await expect(page.locator("#pane-here iframe.app-frame")).toHaveCount(1); // (made: its page not come)
  await page.waitForTimeout(600);
  for (const out of [overlay(page, "monitor"), overlay(page, "groups"), corner(page), launcherFrame(page)])
    await expect(out).toHaveCount(0);
  go();
  await expect(overlay(page, "monitor")).toHaveCount(1);
  await expect(overlay(page, "groups")).toHaveCount(1);
  await expect(corner(page)).toHaveCount(1);
  await expect(launcherFrame(page)).toHaveCount(1); // (out of sight: another tab is shown)
  await expect(launcherFrame(page)).toBeHidden();
});

test("one asked for before then is placed at once: the Monitor opened, a new tab shown", async ({ page }) => {
  await openOnActor(page);
  const go = await holdChat(page);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.locator("#pane-here iframe.app-frame")).toHaveCount(1);
  await expect(overlay(page, "monitor")).toHaveCount(0);
  await expect(launcherFrame(page)).toHaveCount(0);
  await page.locator("#top-full .lb-full").click();
  await expect(
    page.frameLocator("#slot-overlay .app-pane[data-app=monitor] > iframe").locator(".m-card").first(),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await page.locator(".lay-tab-add").click();
  await expect(
    page.frameLocator(".work > .lay-empty .app-pane[data-app=launcher] > iframe").locator("textarea.nt-text"),
  ).toBeVisible();
  // its box given the keyboard, as a new tab's is: the frame in focus, its box in it
  const frame = await (await launcherFrame(page).elementHandle())!.contentFrame();
  await expect
    .poll(() => frame!.evaluate(() => document.hasFocus() && !!document.activeElement?.matches("textarea.nt-text")))
    .toBe(true);
  go();
});
