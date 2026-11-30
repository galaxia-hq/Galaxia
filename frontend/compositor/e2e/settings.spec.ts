// Settings (apps/settings, the first party app: its panel, opened from the logo's menu): ag's settings and this page's
// look, the theme among them -- set from its frame, the page answering (config.look).
import { chat, expect, test } from "./test";
import { CODEX, masks, open } from "./home";
import { openSettings, settings, settingsPane } from "./settings-app";
import { pointerOffList, popupPage, side } from "./sidebar";

test("opens from the logo, showing the model the home has set", async ({ page }) => {
  await open(page);
  await page.locator("#about-btn").click();
  await expect(page.locator("#about")).toBeVisible();
  await expect(page.locator("#about")).toHaveScreenshot("menu.png", { mask: masks(page) });
  await page.locator("#open-settings").click();
  await expect(settings(page).locator("#cfg-model-name")).toHaveValue("claude-code/sonnet");
  await expect(settings(page).locator("#theme [aria-pressed=true]")).toHaveText("Dark"); // the page's look, as it is
  await page.mouse.move(700, 880); // (no hover on the list)
  await expect(settingsPane(page)).toHaveScreenshot("settings.png", { mask: masks(page) });
});

test("System follows the system's look, and as it changes", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await open(page);
  await openSettings(page);
  await settings(page).locator('[data-theme-pick="system"]').click();
  const html = page.locator("html");
  await expect(html).toHaveAttribute("data-theme", "light");
  const page_ = await html.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--page").trim());
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(html).toHaveAttribute("data-theme", "dark");
  await expect
    .poll(() => html.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--page").trim()))
    .not.toBe(page_);
  await expect(settings(page).locator("html")).toHaveAttribute("data-theme", "dark"); // its own frame too
});

test("a look this browser kept under the platform's old name is the page's, kept under its new one", async ({
  page,
}) => {
  await page.addInitScript(() => {
    if (localStorage.getItem("ag-platform-theme") === null) localStorage.setItem("ag-dashboard-theme", "light");
  });
  await open(page);
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  const kept = await page.evaluate(() =>
    ["ag-dashboard-theme", "ag-platform-theme"].map((k) => localStorage.getItem(k)),
  );
  expect(kept).toEqual([null, "light"]); // moved, once (frontend/packages/ui's old-keys.ts)
});

test("switches to the light theme", async ({ page }) => {
  await open(page);
  await openSettings(page);
  await settings(page).locator('[data-theme-pick="light"]').click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(settings(page).locator('[data-theme-pick="light"]')).toHaveAttribute("aria-pressed", "true");
  await expect(settings(page).locator("html")).toHaveAttribute("data-theme", "light");
  await settingsPane(page).locator(".app-x").click(); // its tab closed (its frame kept, out of sight)
  await expect(settingsPane(page)).toBeHidden();
  await side(page).locator("#agents .agent", { hasText: CODEX }).click(); // the page as it opened on it, light
  await expect(chat(page).locator("#pane-here .chat-frame")).toHaveCount(1); // (Chat, in its panel)
  await pointerOffList(page, 700, 880); // (no hover on the list: the actor's card not drawn over the page)
  await expect(popupPage(page).locator("#actor-card")).toBeHidden();
  await expect(page).toHaveScreenshot("light.png", { mask: masks(page) });
});

test("ag's settings in its panel: the model, the harnesses, config.toml; opened again, the same panel", async ({
  page,
}) => {
  await open(page);
  await openSettings(page);
  const model = settings(page).locator("#cfg-model-name");
  await expect(model).toHaveValue("claude-code/sonnet");
  await expect(settings(page).locator("#cfg-harnesses")).toBeVisible();
  await settings(page).getByRole("button", { name: "Edit config.toml…" }).click();
  const file = settings(page).getByRole("textbox", { name: "config.toml" });
  await expect(file).toHaveValue(/claude-code\/sonnet/);
  await settings(page).getByRole("button", { name: "Cancel" }).click();
  await expect(file).toBeHidden();
  await page.locator(".lay-tab-add:visible").click(); // another tab shown
  await expect(settingsPane(page)).toBeHidden();
  await openSettings(page);
  const tabs = page.locator(".lay-tabs:visible .lay-tab");
  await expect(tabs.filter({ hasText: /^Settings$/ })).toHaveCount(1); // its tab shown again, not another
  await expect(tabs.and(page.locator("[aria-selected=true]"))).toHaveText("Settings");
  await expect(settingsPane(page)).toHaveCount(1);
  await expect(settings(page).locator("#cfg-model-name")).toHaveValue("claude-code/sonnet");
});
