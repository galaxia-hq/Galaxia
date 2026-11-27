// Settings (apps/settings: the first party app -- the look, ag's settings, the app manager), as the specs drive it:
// opened from the logo's menu (its "Open Settings", or "Manage apps": at its Apps), its panel in its tab (a page of the
// dashboard's: features/layout/settings-page.ts), its page in that panel's frame.
import type { Page } from "@playwright/test";
import { expect } from "./test";

/** Settings' panel, as the work area shows it. */
export const settingsPane = (page: Page) => page.locator(".lay-empty > .app-pane[data-app=settings]");
/** Its page, in its frame. */
export const settings = (page: Page) => settingsPane(page).frameLocator("iframe");

/** Settings opened from the logo's menu -- `via` its "Open Settings" (General), or "Manage apps" (its Apps) -- and
 * drawn (its bar, the part asked for). */
export async function openSettings(page: Page, via: "open-settings" | "manage-apps" = "open-settings") {
  await page.locator("#about-btn").click();
  await page.locator(`#${via}`).click();
  await expect(settingsPane(page)).toBeVisible();
  const part = via === "manage-apps" ? "#part-apps" : "#part-general";
  await expect(settings(page).locator(part)).toBeVisible();
  await expect(page.locator("#about")).toBeHidden(); // the menu closed
}
