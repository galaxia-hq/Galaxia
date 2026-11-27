// The Sidebar's frame made as the page starts (step 11: the list the Sidebar's where the page asks, `?sidebar`): from
// what the last load placed, kept in this browser (its manifest and its instance) -- not once the apps found are read
// and its instance opened. Its calls of the page are answered only once the apps found say it is the app kept; a frame
// kept that is not (another app's origin, another instance) is taken away, and the Sidebar placed as they say.
import type { Page } from "@playwright/test";
import { NOW } from "./home";
import { sideCard } from "./sidebar";
import { appOrigin, expect, test } from "./test";

const KEPT = "ag-dashboard-side-app";
const side = (page: Page) => page.locator("#slot-side > .app-pane[data-app=sidebar] > iframe");
const rows = (page: Page) =>
  page.frameLocator("#slot-side > .app-pane[data-app=sidebar] > iframe").locator("#agents .agent");

/** The page opened with the Sidebar's list, its rows drawn: what it placed kept from now. */
async function openFramed(page: Page) {
  await page.clock.setFixedTime(new Date(NOW * 1000));
  await page.goto("/?sidebar");
  await expect(rows(page).first()).toBeVisible();
  await expect.poll(() => page.evaluate((k) => !!localStorage.getItem(k), KEPT)).toBe(true);
}
/** The apps found (the page's /api/apps) held from now: what lets them go. */
async function holdApps(page: Page): Promise<() => void> {
  let go = () => {};
  const held = new Promise<void>((r) => (go = r));
  await page.route(/\/api\/apps$/, async (route) => {
    await held;
    await route.continue().catch(() => {});
  });
  return go;
}

test("the Sidebar's frame is made as the page starts, from what the last load kept, and told nothing till the apps found say it is the Sidebar", async ({
  page,
}) => {
  await openFramed(page);
  const go = await holdApps(page);
  await page.reload();
  await expect(side(page)).toHaveCount(1); // (made before the apps found came)
  await expect(side(page)).toHaveAttribute("src", new RegExp(`^${appOrigin("sidebar")}/`));
  await page.waitForTimeout(400);
  await expect(rows(page)).toHaveCount(0); // (its hello unanswered: not connected, no home)
  go();
  await expect(rows(page).first()).toBeVisible();
  await expect(side(page)).toHaveCount(1); // (the same frame: kept)
});

test("a frame kept that is not the Sidebar's as the apps found have it is taken away unanswered, and the Sidebar placed", async ({
  page,
}) => {
  await openFramed(page);
  // what is kept names another app's origin (the Notepad's), as what another home's dashboard on this port kept would
  const other = appOrigin("notepad");
  await page.evaluate(
    ([k, o]) => {
      const kept = JSON.parse(localStorage.getItem(k)!);
      kept.app.origin = o;
      localStorage.setItem(k, JSON.stringify(kept));
    },
    [KEPT, other],
  );
  const sockets: string[] = [];
  page.on("websocket", (ws) => sockets.push(ws.url()));
  const go = await holdApps(page);
  await page.reload();
  await expect(side(page)).toHaveAttribute("src", new RegExp(`^${other}/`));
  await page.waitForTimeout(400);
  go();
  await expect(side(page)).toHaveAttribute("src", new RegExp(`^${appOrigin("sidebar")}/`));
  await expect(rows(page).first()).toBeVisible();
  // the Notepad's panel was never answered: it opened no connection of its own (the kit opens one once the page
  // answers its hello)
  expect(sockets.filter((u) => u.startsWith(other.replace(/^http/, "ws")))).toEqual([]);
  await expect
    .poll(() => page.evaluate((k) => JSON.parse(localStorage.getItem(k)!).app.origin, KEPT))
    .toBe(appOrigin("sidebar"));
});

test("a frame kept bound to another instance is put anew bound to the one opened now", async ({ page }) => {
  await openFramed(page);
  const id = await page.evaluate((k) => JSON.parse(localStorage.getItem(k)!).instance.id as string, KEPT);
  await page.evaluate((k) => {
    const kept = JSON.parse(localStorage.getItem(k)!);
    kept.instance.id = "0000000000000000";
    localStorage.setItem(k, JSON.stringify(kept));
  }, KEPT);
  await page.reload();
  await expect(side(page)).toHaveAttribute("src", new RegExp(`[?&]instance=${id}(&|$)`));
  await expect(side(page)).toHaveCount(1);
  await expect(rows(page).first()).toBeVisible();
});

test("the rail and the hover card come in chunks of their own: folded as the page starts, the rail drawn; the card a popup's", async ({
  page,
}) => {
  await openFramed(page);
  const frame = page.frameLocator("#slot-side > .app-pane[data-app=sidebar] > iframe");
  await frame.locator(".lb-fold:visible").first().click();
  await expect(frame.locator("#rail .r-actor").first()).toBeVisible();
  await page.reload(); // (folded still: the rail the first draw, its chunk loaded first)
  await expect(frame.locator("#rail .r-actor").first()).toBeVisible();
  await frame.locator(".lb-fold:visible").first().click();
  await expect(rows(page).first()).toBeVisible();
  await rows(page).first().hover(); // the card: a popup's page of its own, its chunk the card's
  await expect(sideCard(page)).toBeVisible();
});
