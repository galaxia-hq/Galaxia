// A first run: a home with no group, no actor and no model set (application_layer/testing/serve.py --empty:
// playwright.config.ts's fourth dashboard, the projects "<engine>-fresh"). The page opens Settings -- the home's own
// instance, in no group (features/layout/settings-page.ts) -- at the model's box, as it opened that box before Settings
// was an app; and the logo's menu opens it again there, with no group to open it in.
import { NOW } from "./home";
import { expect, test } from "./test";
import { settings, settingsPane } from "./settings-app";

test("a fresh home with no group and no model opens Settings at the model", async ({ page, request }) => {
  const home = await (await request.get("/api/home")).json();
  expect(home.gatherers).toEqual([]); // no group at all
  const cfg = await (await request.get("/api/apps?gatherer=")).json();
  expect((cfg.apps as { name: string }[]).map((a) => a.name)).toContain("settings");
  await page.clock.setFixedTime(new Date(NOW * 1000));
  await page.goto("/");
  await expect(settingsPane(page)).toBeVisible({ timeout: 30_000 });
  const tab = page.locator(".lay-tabs:visible .lay-tab[aria-selected=true]");
  await expect(tab).toContainText("Settings"); // its tab, a page of the dashboard's
  const model = settings(page).locator("#cfg-model-name");
  await expect(model).toBeVisible();
  await expect(model).toBeFocused(); // at the model: its box
  await expect(model).toHaveValue("");
  await expect(page.locator("#cfg-flag")).toBeVisible(); // "No model set", on the logo
  const opened = await (await request.get("/api/home")).json();
  const own = Object.values(opened.instances as Record<string, { app: string; gatherer: string }>);
  expect(own.filter((i) => i.app === "settings")).toEqual([expect.objectContaining({ gatherer: "" })]); // the home's
  expect(opened.gatherers).toEqual([]); // and still no group

  // closed, then opened again from the logo's menu: the same panel, General shown
  await settingsPane(page).locator(".app-x").click();
  await expect(settingsPane(page)).toBeHidden();
  await page.locator("#about-btn").click();
  await page.locator("#open-settings").click();
  await expect(settingsPane(page)).toBeVisible();
  await expect(settings(page).locator("#part-general")).toBeVisible();
  await expect(page.locator(".app-pane[data-app=settings]")).toHaveCount(1); // one frame, kept
});
