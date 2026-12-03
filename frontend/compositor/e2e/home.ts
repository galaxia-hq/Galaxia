// The test home's actors and the page opened on them: Galaxia's helpers, shipped (application_layer/testing/e2e/home.ts).
import type { Page } from "@playwright/test";
import { open } from "../../../application_layer/testing/e2e/home";
import { expect } from "./test";

export * from "../../../application_layer/testing/e2e/home";

/** The slots whose panels the page makes out of sight once it has started (features/layout/slots.ts's placeLater):
 * the overlay's (Manage groups, the Monitor), the corner's (Notifications) and a new tab's page (the Launcher). */
export const LATER_SLOTS = ["overlay", "corner", "new_tab"];

/** The panels the page makes out of sight once it has started loaded: each first party app's of LATER_SLOTS the
 * platform lists. In Chromium each panel's frame is in a process of its own (each app's origin its own: the platform's
 * Origin-Agent-Cluster), and as one of those loads its first page Chromium gives the keyboard back to the page itself,
 * nothing in it focused -- what a click of the test's gave a panel a moment before is undone: a row pressed in the list
 * is not in focus, a box or a menu opened there closes as it loses the keys. On a busy machine they load after the list
 * is drawn, while the test clicks (in one process, as in Firefox and WebKit, never: 0 of 100, against 12 of 100). A test
 * whose first click gives a panel the keyboard waits for them (`openSettled`). */
export async function settled(page: Page): Promise<void> {
  const listed = (await (await page.request.get("/api/apps")).json()) as {
    apps: { name: string; first_party: boolean; slot: string; panel: string | null }[];
  };
  for (const app of listed.apps)
    if (app.first_party && app.panel && LATER_SLOTS.includes(app.slot))
      await expect(
        page.locator(`.app-pane[data-app=${app.name}] iframe`).first().contentFrame().locator("body > *").first(),
      ).toBeAttached();
}

/** The page opened (`open`), and the panels it makes out of sight loaded (`settled`). */
export async function openSettled(page: Page): Promise<void> {
  await open(page);
  await settled(page);
}
