// Each app's panel in a process of its own, in Chrome (api/apps.py: every answer of an app's origin says
// Origin-Agent-Cluster): the page and the panels no longer share one main thread, so a panel's heavy work holds up
// neither the page nor another panel. (Firefox and WebKit keep a site's origins in one process whatever is asked.)
import { expect, test } from "./test";

// (no trace: its snapshot before each action reads every frame, the busy one too -- waiting till it is free)
test.use({ trace: "off" });

test("each app's panel is in a process of its own: one busy holds up neither the page nor Chat", async ({
  page,
  browser,
  browserName,
}) => {
  test.skip(browserName !== "chromium", "Firefox and WebKit keep a site's origins in one process whatever is asked");
  test.setTimeout(60_000);
  await page.goto("/?sidebar");
  const side = page.frameLocator("#slot-side iframe");
  await expect(side.locator("#agents .agent:not([data-of-app])").first()).toBeVisible();
  const chat = page.frameLocator("#pane-here iframe.app-frame");
  await expect(chat.locator("#main")).toBeVisible();
  // every panel's frame a target of its own: in another process than the page's
  const cdp = await browser.newBrowserCDPSession();
  const apart = async () =>
    ((await cdp.send("Target.getTargets")).targetInfos as { type: string; url: string }[])
      .filter((t) => t.type === "iframe")
      .map((t) => new URL(t.url).origin);
  const origins = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLIFrameElement>(".app-pane > iframe")].map((f) => new URL(f.src).origin),
  );
  expect(origins.length).toBeGreaterThanOrEqual(2);
  await expect
    .poll(async () => {
      const own = await apart();
      return origins.filter((o) => !own.includes(o));
    })
    .toEqual([]);
  // the Sidebar's panel busy 5 s: the page's menu opens, and Chat shows its History, meanwhile -- its work not over yet
  const sideFrame = await (await page.locator("#slot-side iframe").elementHandle())!.contentFrame();
  let over = false;
  const busy = sideFrame!
    .evaluate(
      () =>
        new Promise<void>((done) =>
          setTimeout(() => {
            const t = performance.now();
            while (performance.now() - t < 5000);
            done();
          }),
        ),
    )
    .then(() => (over = true));
  await page.waitForTimeout(100);
  await page.locator("#about-btn").click();
  await expect(page.locator("#about")).toBeVisible({ timeout: 2000 });
  await page.keyboard.press("Escape");
  await chat.getByRole("button", { name: "History" }).first().click();
  await expect(chat.locator('input[aria-label="Search the history"]')).toBeVisible({ timeout: 2000 });
  expect(over).toBe(false);
  await busy;
});
