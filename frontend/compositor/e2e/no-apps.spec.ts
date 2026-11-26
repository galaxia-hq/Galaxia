// The host with no app installed -- none of the test apps, and Galaxia comes with its own alone (Settings, Chat: a dashboard
// started by application_layer/testing/serve.py with no --app: playwright.config.ts's second, the projects
// "<engine>-bare") -- and its own flows: the list and an actor's Chat, a menu with no app in it, Settings' Apps with
// none installed but Galaxia's own, a new tab, tabs and panes, and links to apps or to web pages, which no app is there
// to take.
import type { Page } from "@playwright/test";
import { expect, test } from "./test";
import { CLAUDE, CODEX, GATHERER, open, openActor } from "./home";
import { openSettings, settings } from "./settings-app";

const tabs = (page: Page) => page.locator(".lay-tabs:visible .lay-tab");

/** A message's words in the actor's pane, drawn as Chat draws them (@galaxia/ui's md.ts): its link. */
async function says(page: Page, id: string, md: string) {
  await page.locator("#pane-here").evaluate(
    (here, [id, text]) => {
      const ag = (window as unknown as { agPage: { ui: { markdown: (t: string) => HTMLElement } } }).agPage;
      const box = ag.ui.markdown(text);
      box.id = id;
      Object.assign(box.style, { position: "absolute", left: "40px", top: "60px", zIndex: "50" });
      here.append(box);
    },
    [id, md],
  );
  return page.locator(`#${id} a`);
}

test("no app here but Galaxia's own: the server says so, and the page lists its actors and opens one's Chat", async ({
  page,
  request,
}) => {
  const apps = await (await request.get(`/api/apps?gatherer=${GATHERER}`)).json();
  const own = (apps.apps as { name: string; first_party: boolean }[]).filter((a) => a.first_party).map((a) => a.name);
  expect([apps.apps.length, apps.instances, apps.broken]).toEqual([own.length, [], []]); // Galaxia's own alone
  expect(own).toContain("settings"); // Settings: opened by the page's own controls
  await openActor(page, CLAUDE);
  await expect(page.locator("#agents .agent", { hasText: CODEX })).toHaveCount(1);
  await expect(page.locator("#pane-here")).toBeVisible();
  await expect(page.locator("#pane-here .chat-frame")).toHaveCount(1);
  await expect(page.locator("#top-row > .app-pane")).toHaveCount(0);
  await expect(page.locator("#agents .app-row")).toHaveCount(0);
});

test("the group's menu offers no app, and Settings' Apps shows none installed but Galaxia's own", async ({ page }) => {
  await open(page);
  const row = page.locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-more").click();
  const menu = page.locator(".row-menu[role=menu]");
  await expect(menu).toHaveCount(1);
  await expect(menu.locator('.app-mark, img[src^="/apps/mark/"]')).toHaveCount(0); // no app's entry (Settings' not)
  await page.keyboard.press("Escape");
  await openSettings(page, "manage-apps");
  const apps = settings(page).locator("#part-apps");
  const rows = apps.locator(".ap-row");
  await expect(rows.first()).toBeVisible();
  for (const badge of await rows.locator(".ap-badge:first-child").allTextContents())
    expect(badge).toBe("Comes with Galaxia"); // Galaxia's own alone, itself among them: never uninstalled
  const own = apps.locator('.ap-row[data-app="settings"]');
  await own.locator(".ap-more").click();
  await expect(settings(page).getByRole("menuitem")).toHaveText(["Details"]);
  await expect(page.locator(".lay-tabs:visible .lay-tab[aria-selected=true] .lay-name")).toHaveText("Settings");
});

test("a new tab and the actors' panes, with no app", async ({ page }) => {
  await openActor(page, CLAUDE);
  const before = await tabs(page).count();
  await page.locator(".lay-tab-add").click();
  await expect(tabs(page)).toHaveCount(before + 1);
  await expect(page.locator(".work > .lay-empty.nt:not([hidden])")).toBeVisible();
  await page.locator("#agents .agent", { hasText: CODEX }).click();
  await expect(page.locator("#panes > .pane")).toHaveCount(1);
  await expect(page.locator("#top-row > .app-pane")).toHaveCount(0);
});

test("a link to an app says there is none; a web link is left to the browser", async ({ page }) => {
  await openActor(page, CLAUDE);
  await (await says(page, "said-1", "[a page](ag://notes/page/k3p9x2wq)")).click();
  await expect(page.locator(".pane-note")).toHaveText("No app called notes here, to open ag://notes/page/k3p9x2wq");
  const web = await says(page, "said-2", "[the docs](https://example.com/docs)");
  await web.evaluate((a) =>
    a.addEventListener("click", (ev) => {
      a.dataset.taken = String(ev.defaultPrevented); // whether the page took it: not, with no app to open it
      ev.preventDefault();
    }),
  );
  await web.click();
  await expect(web).toHaveAttribute("data-taken", "false");
  await expect(page.locator("#top-row > .app-pane")).toHaveCount(0);
});
