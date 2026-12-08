// What the specs of apps' panels share: an app's panel opened from the test group's folder's
// menu, its routes asked as the panel asks them, the kit's colours checked loaded, and the page's theme picked.
import type { FrameLocator, Page } from "./pw";
import { expect } from "./test";
import { GATHERER } from "./home";
import { folderLine, sidebarMenu, sidebarPopupPage } from "./sidebar";

/** An app set to open with no agent of its own (the Apps page's "Opens" choice), as it opens where no harness can give
 * an agent its tools (CI's): its menu entry opens it at once, not a box starting an agent with it. Before the page
 * loads, which reads the apps then; `on` false: as it was. */
export async function alone(page: Page, name: string, on = true) {
  expect(
    (
      await page.request.post("/api/apps/settings", {
        data: { app: name, agent: !on },
      })
    ).ok(),
  ).toBe(true);
}

/** An app's panel opened from the "+" menu of the test group's folder in the list (the Sidebar's: its menu a popup of
 * its own): the panel, and its instance's id. */
export async function openApp(page: Page, label: string, name: string) {
  const row = folderLine(page, GATHERER);
  await row.hover(); // its buttons shown while hovered
  await row.locator("button.new-actor").click();
  await sidebarMenu(page)
    .getByRole("menuitem")
    .filter({
      has: sidebarPopupPage(page).locator(".nm", {
        hasText: new RegExp(`^${label}$`),
      }),
    })
    .click();
  const pane = page.locator(`#top-row > .app-pane[data-app=${name}]`);
  await expect(pane).toHaveCount(1);
  const src = (await pane.locator("iframe").getAttribute("src")) || "";
  return {
    panel: pane.frameLocator("iframe"),
    instance: new URL(src).searchParams.get("instance") || "",
  };
}

/** A route of the app's backend asked as its panel asks it (the panel kit's galaxia.request: on the app's own origin, with its
 * gatherer and instance): its JSON. */
export async function appPost(
  panel: FrameLocator,
  instance: string,
  path: string,
  body: object = {},
) {
  const q = new URLSearchParams({ gatherer: GATHERER, instance }).toString();
  return panel.locator("body").evaluate(
    async (_, [path, q, body]) => {
      const r = await fetch(`/api/${path}?${q}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      return r.json();
    },
    [path, q, body] as const,
  );
}

/** The kit's colours (kit.css: frontend/packages/kit/build.mjs) loaded in the panel, from /_galaxia/kit.css: its first
 * stylesheet, with its rules. */
export async function kitLoaded(panel: FrameLocator) {
  const sheet = panel.locator('link[rel=stylesheet][href="/_galaxia/kit.css"]');
  await expect(sheet).toHaveCount(1);
  await expect
    .poll(() =>
      sheet.evaluate((n) => (n as HTMLLinkElement).sheet?.cssRules.length || 0),
    )
    .toBeGreaterThan(1);
}

/** The page's theme ("light", "dark" or "system") picked as the user picks it: in Settings (Galaxia's own app,
 * apps/settings), opened from the logo's menu -- then its panel closed, and the tab shown before shown again. */
export async function pickTheme(page: Page, theme: string) {
  const tabs = page.locator(".lay-tabs:visible .lay-tab");
  const was = await tabs.evaluateAll((ts) =>
    ts.findIndex((t) => t.getAttribute("aria-selected") === "true"),
  );
  await page.locator("#about-btn").click();
  await page.locator("#open-settings").click();
  const pane = page.locator(".app-pane[data-app=settings]"); // (in its tab: a page of the platform's)
  const pick = pane
    .frameLocator("iframe")
    .locator(`[data-theme-pick="${theme}"]`);
  await pick.click();
  await expect(pick).toHaveAttribute("aria-pressed", "true");
  await pane.locator(".app-x").click();
  await expect(pane).toBeHidden(); // (its tab closed: its frame kept, hidden, for its next open)
  if (was >= 0 && (await tabs.count()) > was) await tabs.nth(was).click();
}
