// The platform's page in the app's window as these tests reach it: the list of actors is the Sidebar's (Galaxia's own app
// in the screen's side slot: its rows in its frame, its hover card and menus popups of their own -- Galaxia's shipped
// helpers, application_layer/testing/e2e/sidebar.ts), an actor's pane Chat's panel in its frame.
import { expect, type FrameLocator, type Locator, type Page } from "@playwright/test";
import { sidebar } from "../../../application_layer/testing/e2e/sidebar.ts";

export {
  sidebar,
  sidebarCard,
  sidebarPopup,
  sidebarPopupPage,
  sidebarRows,
} from "../../../application_layer/testing/e2e/sidebar.ts";
export { settledBox } from "../../../application_layer/testing/e2e/home.ts";

/** Chat's panel in an actor's pane (its frame); none given, the pane picked's (#pane-here). */
export const chat = (page: Page, pane?: Locator): FrameLocator =>
  (pane ?? page.locator("#pane-here")).frameLocator("iframe.app-frame");

/** The window showing the platform at `port`: its page loaded, its list drawn in the Sidebar's frame. */
export async function platformShown(page: Page, port: number, timeout = 60_000): Promise<void> {
  await page.waitForURL(`http://127.0.0.1:${port}/`, { timeout });
  await expect(sidebar(page).locator("#agents")).toBeVisible({ timeout: 30_000 });
}

/** An actor's row in the list (not a group's coordinator's): the first, or the one of channel `c`. */
export const actorRow = (page: Page, c?: string): Locator =>
  c
    ? sidebar(page).locator(`#agents .agent[data-key$="${c}"]`)
    : sidebar(page).locator("#agents .agent:not(.coordinator)").first();
