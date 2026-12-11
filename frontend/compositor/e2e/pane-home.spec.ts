// A pane opened beside the actor shown (features/layout/panes.ts's addPane) draws its Chat with no read of the home
// of its own -- a read of every actor of every group, the longest the platform makes -- nor loads the page again: it
// is Chat's panel (apps/chat), which asks for its actor's view alone (agents.view). Its Chat waited for that read when
// panes were frames of the page: a task's actors beside its first were "Loading…" for seconds each time the task was
// opened.
import { appOrigin, chat, expect, paneChat, test } from "./test";
import { CLAUDE, CODEX, open } from "./home";
import { side } from "./sidebar";

const beside = process.platform === "darwin" ? "Meta" : "Control";

test("a pane opened beside draws its Chat with no read of the home of its own", async ({ page }) => {
  await open(page);
  await side(page).locator("#agents .agent:not([data-of-app])", { hasText: CLAUDE }).click();
  await expect(chat(page).locator("#main")).toContainText("Ahoy, Bob!"); // the page's own actor drawn: its home read
  const asked: string[] = [];
  await page.route("**/api/home", (route) => {
    asked.push(route.request().frame().url()); // held: never answered
  });
  await side(page)
    .locator("#agents .agent:not([data-of-app])", { hasText: CODEX })
    .click({ modifiers: [beside] });
  const pane = page.locator("#panes > .pane").nth(1);
  await expect(pane).toHaveCount(1);
  await expect(paneChat(pane).locator("main")).toContainText(CODEX, { timeout: 5000 });
  expect(asked).toEqual([]);
});

test("a pane opened beside is a frame of Chat's alone: no second load of the page", async ({ page }) => {
  await open(page);
  await side(page).locator("#agents .agent:not([data-of-app])", { hasText: CLAUDE }).click();
  await expect(chat(page).locator("#main")).toContainText("Ahoy, Bob!");
  const documents: string[] = [];
  // (the Sidebar's own popups' -- its hover card, as the pointer rests on the row pressed -- are the list's, not a pane's)
  const sidebarPopup = (url: string) => url.startsWith(appOrigin("sidebar")) && new URL(url).searchParams.has("popup");
  page.on("request", (r) => {
    if (r.resourceType() === "document" && !sidebarPopup(r.url())) documents.push(r.url());
  });
  await side(page)
    .locator("#agents .agent:not([data-of-app])", { hasText: CODEX })
    .click({ modifiers: [beside] });
  const pane = page.locator("#panes > .pane").nth(1);
  await expect(paneChat(pane).locator("main")).toContainText(CODEX, { timeout: 5000 });
  await expect(pane.locator("iframe")).toHaveCount(1); // Chat's panel: its frame, one
  const chatFrame = await (await pane.locator("iframe.app-frame").elementHandle())!.contentFrame();
  expect(documents).toEqual([chatFrame!.url()]); // its document alone loaded: not the page's
  expect(new URL(documents[0]).origin).not.toBe(new URL(page.url()).origin); // (Chat's origin, an app's)
});
