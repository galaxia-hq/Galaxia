// An app that starts an agent of its own (its manifest's [agent] offered) -- Scribe, a test app (tests/apps/scribe/) --
// set on the Apps page to open on its own: its one menu entry opens it alone. (Started with its agent from the list's
// menu, its box first: sidebar-starts.spec.ts.)
import { expect, homeAs, test } from "./test";
import { CLAUDE, openActor } from "./home";
import { popupPage, side } from "./sidebar";

test("an app set on the Apps page to open on its own: its one menu entry opens it alone, with no box", async ({
  page,
  request,
}) => {
  // Claude Code set up here, whether or not it is on this machine (CI has no harness: no app could then open with an
  // agent of its own) -- in the home read by request and in each the stream sends, which would otherwise replace it
  const claudeHere = (home: Record<string, unknown>) => {
    const info = home.harness_info as Record<string, Record<string, unknown>>;
    return { ...home, harnesses: ["claude"], harness_info: { ...info, claude: { ...info.claude, runs: true } } };
  };
  await page.route("**/api/home", async (route) =>
    route.fulfill({ json: claudeHere(await (await route.fetch()).json()) }),
  );
  await homeAs(page, claudeHere);
  expect((await request.post("/api/apps/settings", { data: { app: "scribe", agent: false } })).ok()).toBe(true);
  try {
    await openActor(page, CLAUDE);
    const row = side(page).locator("#agents .gatherer-row").first();
    await row.hover();
    await row.locator("button.new-more").click();
    const menu = popupPage(page).locator(".row-menu[role=menu]");
    await expect(menu.getByText("Scribe", { exact: true })).toHaveCount(1); // once, alone: no box to fill in
    await expect(menu.getByText("Scribe…", { exact: true })).toHaveCount(0);
    await expect(menu.getByText("Notepad", { exact: true })).toHaveCount(1); // the others as they were
    await expect(menu.getByText("Shelf", { exact: true })).toHaveCount(1);
    await page.keyboard.press("Escape");
    // an app with no agent of its own to open with can't be set so
    expect((await request.post("/api/apps/settings", { data: { app: "shelf", agent: true } })).status()).toBe(400);
  } finally {
    await request.post("/api/apps/settings", { data: { app: "scribe", agent: true } }); // the home as it was
  }
});
